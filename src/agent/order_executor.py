import math
import os
from datetime import datetime, timezone
from typing import Optional, List, Dict, Any
from src.infrastructure.binance.margin_client import BinanceMarginClient
from src.infrastructure.exchange.models import MarginOrder
from src.utils.math_utils import effective_entry_delta
from src.utils.logger_utils import setup_logger

logger = setup_logger("OrderExecutor")

# Sentinel returned by sync_with_opinion when the position is emergency-closed
# during a failed synthetic-OCO repair. See MarginOrderExecutor docstring for
# why synthetic OCO is used instead of native OCO (Binance SAPI limitation).
_EMERGENCY_CLOSED_SENTINEL = -1

class MarginOrderExecutor:
    """
    Orchestrates the order management lifecycle for Margin trading.
    Handles OCO/LIMIT executions. Does not intervene with existing positions —
    Guardian owns position protection end-to-end. New sessions that disagree
    with an existing position are silently skipped.

    Architecture: Synthetic OCO via Two-Step Execution
    1. Entry via LIMIT order
    2. Protection via two separate LIMIT orders (TP + SL) treated as a synthetic OCO

    Why synthetic OCO instead of native OCO?
    This account uses Binance Spot Margin (SAPI), which does NOT expose the
    advanced OCO/OTOCO endpoints (those require the Futures or unified API).
    The approach: place a LIMIT entry, then on the NEXT Guardian pulse, place
    two independent LIMIT orders — a take-profit limit and a stop-loss limit.
    Guardian manually cross-manages them: if one fills, the other is cancelled.
    Trailing stop migration = cancel old SL → place new SL.

    RISK: Between cancelling old orders and placing new OCO legs, the position
    is NAKED. If any re-place step fails, Guardian performs an EMERGENCY market
    close to avoid running unprotected. This is the reason for the
    _EMERGENCY_CLOSED_SENTINEL sentinel value — it signals the SniperDaemon
    that the position was force-closed during a failed OCO repair.
    """
    def __init__(self, client: Optional[BinanceMarginClient] = None, manual_balance_usdt: Optional[float] = None, global_config: Optional[dict] = None, risk_per_trade_override: Optional[float] = None):
        self.client = client or BinanceMarginClient()
        self.manual_balance_usdt = manual_balance_usdt
        self.risk_per_trade_override = risk_per_trade_override
        # Cache global_config to avoid re-reading from disk on every guardian/trade call
        self._last_conflict_key: dict[str, str] = {}  # throttle orientation conflict logs
        if global_config is not None:
            self._global_config_raw = global_config
        else:
            import yaml, os
            from src.utils.path_utils import resolve_project_root
            config_path = os.path.join(resolve_project_root(), "config", "global_config.yaml")
            with open(config_path, 'r') as f:
                self._global_config_raw = yaml.safe_load(f)
        self._trace_qty: dict[str, float | None] = {}

    def _is_symbol_whitelisted(self, symbol: str) -> bool:
        """Checks if the symbol is defined in symbol_config.yaml."""
        from src.config.symbol_resolver import is_symbol_configured
        return is_symbol_configured(symbol)

    # ================================================================
    # ENTRY LOGIC: Called when AI issues a new directional opinion
    # ================================================================

    def sync_with_opinion(self, symbol: str, opinion_direction: str, entry_price: float, tp_price: float, sl_price: float) -> Optional[int]:
        """
        The central brain for syncing the current Binance state with a newly generated AI Opinion.
        Returns the entry order_id if a new LIMIT entry was placed, or None.
        """
        logger.info(f"[{symbol}] syncing opinion | dir={opinion_direction} | entry={entry_price} | tp={tp_price} | sl={sl_price}")

        # [SAFETY GUARD] NEUTRAL opinions require no order action
        if opinion_direction == "NEUTRAL":
            logger.info(f"[{symbol}] opinion NEUTRAL — no order placement")
            return None

        # [SAFETY GUARD] Explicit Whitelist Check
        if not self._is_symbol_whitelisted(symbol):
            logger.warning(f"[{symbol}] symbol not in config — aborting")
            return None

        pos = self.client.get_symbol_position(symbol)
        active_orders = self.client.get_active_orders(symbol)

        net_qty = pos.net_qty if pos else 0.0

        # Load logic limits with strict fail-fast error handling
        try:
            cfg = self._get_trade_config(symbol)
            tolerance = cfg["net_qty_tolerance"]
        except Exception as e:
            logger.error(f"[{symbol}] config error — aborting | error={e}")
            return None

        # Determine Current Direction
        current_direction = "FLAT"
        if net_qty > tolerance:
            current_direction = "LONG"
        elif net_qty < -tolerance:
            current_direction = "SHORT"

        logger.info(f"[{symbol}] current state | dir={current_direction} | net_qty={net_qty}")

        # Scenario C: FLAT
        if current_direction == "FLAT":
            if active_orders:
                logger.info(f"[{symbol}] position flat — cleaning orders")
                if not self.client.cancel_all_symbol_orders(symbol):
                    logger.error(f"[{symbol}] failed to clear stale orders — aborting")
                    return None

            logger.info(f"[{symbol}] placing OTOCO entry | dir={opinion_direction}")
            return self._place_otoco_entry(symbol, opinion_direction, entry_price, tp_price, sl_price)

        # Scenario A: PIVOT (Opposite Direction)
        # Position exists — let Guardian manage it. Bot does not intervene with
        # existing positions regardless of origin (manual, previous session, or
        # restart gap). Guardian will protect via OCO or reconstruct trade_state
        # from exchange state.
        if current_direction != opinion_direction:
            logger.warning(
                f"[{symbol}] pivot blocked | current={current_direction} | "
                f"new={opinion_direction} — position exists, Guardian manages"
            )
            return None

        # Scenario B: SAME DIRECTION (Optimization & Net Qty Protection)
        logger.info(f"[{symbol}] same direction — optimizing protection")
        position_intact, state_update = self._optimize_same_direction(
            symbol, current_direction, net_qty, active_orders, tp_price, sl_price
        )
        if not position_intact:
            # Emergency close was triggered — return sentinel to signal caller that trade_state should be cleared
            logger.critical(f"[{symbol}] Guardian CRITICAL — failed OCO, emergency closing")
            return _EMERGENCY_CLOSED_SENTINEL
        # Return state_update so _attempt_trade_execution can merge into trade_state
        return state_update

    # ================================================================
    # GUARDIAN LOGIC: Called every Sniper pulse to protect positions
    # ================================================================

    def init_trace(self, symbol: str):
        """每个 pulse 开始前重置。由 SniperDaemon._guardian_check 调用。"""
        self._trace_qty[symbol] = None

    def _resolve_qty(self, symbol: str) -> float:
        """读取仓位，用 trace 做 min double-check。

        首次调用: 初始化 trace baseline。
        后续调用: min(abs(trace), abs(api)) 保守取小。
        Market close: 不经过此方法，直接读实时 API。
        """
        pos = self.client.get_symbol_position(symbol)
        api_qty = pos.net_qty if pos else 0.0

        trace = self._trace_qty.get(symbol)
        if trace is None:
            self._trace_qty[symbol] = api_qty
            return api_qty

        abs_resolved = min(abs(trace), abs(api_qty))
        sign = 1 if trace >= 0 else -1
        self._trace_qty[symbol] = abs_resolved * sign
        return self._trace_qty[symbol]

    def _update_trace_after_close(self, symbol: str, close_qty: float):
        """部分平仓成功后减少 trace。close_qty 始终为正数。"""
        trace = self._trace_qty.get(symbol)
        if trace is None:
            return
        new_abs = max(0, abs(trace) - close_qty)
        self._trace_qty[symbol] = new_abs * (1 if trace >= 0 else -1)


    def guardian_check(self, symbol: str, trade_state: Dict[str, Any],
                        current_level: int = 0) -> tuple:
        """
        Position Guardian: Runs every Sniper pulse to ensure positions are protected.

        Responsibilities:
        1. If PENDING entry order → check timeout → cancel if expired
        2. If FILLED position with NO OCO → place OCO or emergency close
        3. If position already protected → multi-level partial TP + dynamic trailing

        Args:
            symbol: Trading pair identifier.
            trade_state: Current in-memory trade state dictionary.
            current_level: Partial TP level known to daemon memory.

        Returns (updated_trade_state: dict, level: int|None).
        level is the current partial TP level for the daemon to track.
        """

        # --- STEP 0: Heartbeat Reporting (Always runs if called) ---
        net_qty = self._resolve_qty(symbol)
        active_orders = self.client.get_active_orders(symbol)

        try:
            cfg = self._get_trade_config(symbol)
            tolerance = cfg["net_qty_tolerance"]
        except Exception as e:
            logger.error(f"[{symbol}] guardian config error | error={e}")
            return trade_state, None

        has_position = abs(net_qty) > tolerance
        logger.debug(f"[{symbol}] guardian pulse | net_qty={net_qty} | has_position={has_position} | active_orders={len(active_orders)}")

        # --- STEP 1: Intent Check (Early exit if robot has no skin in the game) ---
        if not trade_state or not trade_state.get("direction"):
            # Restart gap: if position + OCO exist on exchange, reconstruct minimal trade_state
            if has_position:
                has_sl = any(
                    o.type in ("STOP_LOSS", "STOP_LOSS_LIMIT") and o.stop_price > 0
                    for o in active_orders
                )
                if has_sl:
                    reconstructed = {"direction": "LONG" if net_qty > tolerance else "SHORT"}
                    for o in active_orders:
                        if o.type in ("LIMIT", "LIMIT_MAKER") and o.price > 0:
                            reconstructed["tp_price"] = o.price
                        if o.type in ("STOP_LOSS", "STOP_LOSS_LIMIT") and o.stop_price > 0:
                            reconstructed["sl_price"] = o.stop_price
                    logger.info(f"[{symbol}] trade_state reconstructed from exchange | dir={reconstructed['direction']}")
                    trade_state = reconstructed
                else:
                    return trade_state, None
            else:
                return trade_state, None

        direction = trade_state["direction"]

        # Determine if OCO protection exists
        exit_side = self._exit_side(direction)
        has_oco = any(
            o.side == exit_side and o.type in ["STOP_LOSS", "STOP_LOSS_LIMIT"]
            for o in active_orders
        )

        # --- STEP 0: Refresh avg_entry from exchange (cached, only calls API on qty change) ---
        avg_entry = self.client.get_avg_entry_price(symbol, net_qty)

        # --- Case 1: No position yet (OTOCO pending or position closed) ---
        if not has_position:
            return self._guardian_case_1_no_position(symbol, trade_state)

        # --- Case 2: Has position -> Direction Sanity Check ---
        mismatch = self._guardian_case_2_direction_mismatch(symbol, trade_state, net_qty, tolerance)
        if mismatch is not None:
            return mismatch

        # --- Case 3: Has position and direction matches -> Protect Position ---
        if not has_oco:
            return self._guardian_case_3_protect(symbol, trade_state, direction, net_qty, exit_side, cfg)

        # --- Case 4: Position is already protected → Partial TP + Dynamic Trailing ---
        return self._guardian_case_4_protected(
            symbol, trade_state, direction, net_qty, avg_entry,
            exit_side, active_orders, cfg, current_level, tolerance)

    # ================================================================
    # SAME-DIRECTION OPTIMIZATION
    # ================================================================

    def _optimize_same_direction(self, symbol: str, direction: str, net_qty: float, active_orders: List[MarginOrder], new_tp: float, new_sl: float) -> tuple:
        """
        Calculates the best TP/SL comparing existing manual/script orders vs new opinion.
        Protects the ENTIRE net_qty.

        Returns:
            (position_intact: bool, state_update: dict|None)
            state_update carries {tp_price, sl_price} for the caller to merge into trade_state.
        """
        current_tps = []
        current_sls = []

        # Analyze current active orders for existing TP/SL
        exit_side = self._exit_side(direction)
        for order in active_orders:
            if order.side == exit_side:
                if order.type in ["LIMIT", "LIMIT_MAKER"]:
                    current_tps.append(order.price)
                elif order.type in ["STOP_LOSS", "STOP_LOSS_LIMIT"]:
                    current_sls.append(order.stop_price if order.stop_price > 0 else order.price)

        if current_tps:
            logger.info(f"[{symbol}] existing TPs | tps={current_tps}")
        if current_sls:
            logger.info(f"[{symbol}] existing SLs | sls={current_sls}")

        best_tp = new_tp
        best_sl = new_sl

        # TP: greedy mode — keep widest TP (more reward)
        # SL: risk mode — keep tightest SL (less loss)
        if direction == "LONG":
            if current_tps:
                best_tp = max(max(current_tps), new_tp)  # Higher TP = wider
            if current_sls:
                best_sl = max(max(current_sls), new_sl)  # Higher SL = tighter
        else:  # SHORT
            if current_tps:
                best_tp = min(min(current_tps), new_tp)  # Lower TP = wider
            if current_sls:
                best_sl = min(min(current_sls), new_sl)  # Lower SL = tighter

        logger.info(f"[{symbol}] final targets | tp={best_tp} (opinion={new_tp}) | sl={best_sl} (opinion={new_sl})")

        # Clean slate the orders to apply the unified OCO over the entire Net Qty
        logger.info(f"[{symbol}] cancelling orders to wrap net_qty={net_qty} with OCO")
        if not self.client.cancel_all_symbol_orders(symbol):
            # Cancel failed — old OCO still active on exchange. Return no state
            # update to avoid drift: optimized TP/SL were never applied.
            logger.error(f"[{symbol}] optimize — failed to cancel OCOs, original protection remains")
            return True, None

        # Re-verify position after cancel — a fill during the cancel window can change qty
        trade_cfg = self._get_trade_config(symbol)
        pos = self.client.get_symbol_position(symbol)
        live_qty = abs(pos.net_qty) if pos else 0.0
        if live_qty <= 0:
            logger.warning(f"[{symbol}] optimize — position vanished after cancel")
            return True, None
        if abs(live_qty - abs(net_qty)) > trade_cfg.get("net_qty_tolerance", 1e-8):
            logger.warning(f"[{symbol}] optimize — qty changed after cancel | {net_qty} → {live_qty}")

        # Calculate buffered SL Limit (Slippage protection)
        buffer = trade_cfg.get("sl_slippage_buffer", 0.0)
        # LONG SL (Sell): Limit < Trigger | SHORT SL (Buy): Limit > Trigger
        buffered_sl = self._buffered_sl(best_sl, buffer, direction)

        # Place the OCO for the full position
        success = self.client.place_oco_order(
            symbol=symbol,
            side=exit_side,
            qty=live_qty,
            price=best_tp,
            stop_price=best_sl,
            stop_limit_price=buffered_sl
        )
        if not success:
            logger.critical(f"[{symbol}] Guardian CRITICAL — cancelled OCO, failed to place new, emergency closing")
            if not self.client.execute_market_close(symbol):
                logger.critical(f"[{symbol}] emergency close FAILED — position naked, keeping trade_state for retry next pulse")
                return True, None  # Position still open — Guardian Case 3 retries next pulse
            return False, None  # Signal caller: position was emergency-closed

        return True, {"tp_price": best_tp, "sl_price": best_sl}

    # ================================================================
    # GUARDIAN CASE METHODS (extracted from guardian_check)
    # ================================================================

    def _guardian_case_4_protected(self, symbol: str, trade_state: dict,
                                     direction: str, net_qty: float,
                                     avg_entry: float, exit_side: str,
                                     active_orders, cfg: dict,
                                     current_level: int, tolerance: float) -> tuple:
        """Case 4: Position protected. OCO re-align → exit ladder → trailing SL."""
        # Guard: record fill time on first protected pulse (OTOCO skips Case 3 setter)
        if not trade_state.get("entry_filled_at"):
            trade_state["entry_filled_at"] = datetime.now(timezone.utc)
        logger.debug(f"[{symbol}] position protected | dir={direction} | net_qty={net_qty}")

        # ── Holding timeout monitor (log-only, no forced exit) ──
        proj_hold = trade_state.get("projected_holding_hours", 0)
        if proj_hold and proj_hold > 0:
            filled_at = trade_state.get("entry_filled_at")
            if isinstance(filled_at, str):
                filled_at = datetime.fromisoformat(filled_at)
            if filled_at:
                elapsed_h = (datetime.now(timezone.utc) - filled_at).total_seconds() / 3600
                if elapsed_h > proj_hold:
                    logger.warning(
                        f"[{symbol}] holding overdue | elapsed={elapsed_h:.1f}h "
                        f"> projected={proj_hold:.1f}h"
                    )

        # OCO qty sanity: re-align if position changed since OCO was placed
        oco_sl_qty = sum(
            o.orig_qty for o in active_orders
            if o.side == exit_side and o.type in ("STOP_LOSS", "STOP_LOSS_LIMIT")
        )
        if abs(oco_sl_qty - abs(net_qty)) > tolerance:
            logger.info(
                f"[{symbol}] OCO qty mismatch | oco_qty={oco_sl_qty} | position={abs(net_qty)} — re-aligning"
            )
            oco_tp, oco_sl = self._extract_oco_prices(
                active_orders, exit_side,
                default_tp=trade_state.get("tp_price", 0),
                default_sl=trade_state.get("sl_price", 0))
            if oco_tp > 0 and oco_sl > 0:
                if not self.client.cancel_all_symbol_orders(symbol):
                    logger.error(f"[{symbol}] cancel failed before OCO re-align — aborting, retry next pulse")
                    return trade_state, None
                buffer = cfg.get("sl_slippage_buffer", 0.0)
                buffered_sl = self._buffered_sl(oco_sl, buffer, direction)
                success = self.client.place_oco_order(
                    symbol=symbol,
                    side=exit_side,
                    qty=abs(net_qty),
                    price=oco_tp,
                    stop_price=oco_sl,
                    stop_limit_price=buffered_sl
                )
                if success:
                    logger.info(f"[{symbol}] OCO re-aligned | qty={abs(net_qty)} | tp={oco_tp} | sl={oco_sl}")
                    trade_state["tp_price"] = oco_tp
                    trade_state["sl_price"] = oco_sl
                else:
                    logger.critical(f"[{symbol}] OCO re-align failed, emergency closing")
                    if not self.client.cancel_all_symbol_orders(symbol):
                        logger.warning(f"[{symbol}] cancel failed during emergency close — proceeding anyway")
                    if not self.client.execute_market_close(symbol):
                        logger.critical(f"[{symbol}] emergency close FAILED — keeping trade state for retry next pulse")
                        return trade_state, None
                    return {}, None
            else:
                logger.critical(f"[{symbol}] OCO qty mismatch but no TP/SL available | tp={oco_tp} | sl={oco_sl} — single OCO leg remains, emergency closing")
                self.client.cancel_all_symbol_orders(symbol)
                if not self.client.execute_market_close(symbol):
                    logger.critical(f"[{symbol}] emergency close FAILED — keeping trade state for retry next pulse")
                    return trade_state, None
                return {}, None

        new_level = current_level  # unchanged unless partial TP advances it

        # Extract live SL/TP from active orders (source of truth)
        current_tp, current_sl = self._extract_oco_prices(
            active_orders, exit_side,
            default_tp=trade_state.get("tp_price", 0),
            default_sl=trade_state.get("sl_price", 0))

        current_price = self.client.get_ticker_price(symbol)
        if current_price and current_price > 0:
            # Load multi-level config
            gc = self._get_guardian_config()
            breakeven_cfg = gc["breakeven"]
            levels = gc["levels"]

            # Phase 1: Breakeven (dynamic close ratio, SL stays at original risk)
            intact, be_update = self._try_breakeven(
                symbol, direction, net_qty, avg_entry,
                current_sl, current_tp, current_price, cfg,
                breakeven_cfg, trade_state
            )
            if not intact:
                return {}, None
            if be_update is not None:
                if not be_update:
                    return {}, None  # fully closed
                trade_state["sl_price"] = be_update["sl_price"]
                current_sl = trade_state["sl_price"]
                # Re-read exchange qty — breakeven may have partially closed
                net_qty = self._resolve_qty(symbol)
                if abs(net_qty) <= 0:
                    return {}, None

            # Phase 2: Trailing (TP-based — existing logic)
            intact, tp_update = self._try_exit_ladder(
                symbol, direction, net_qty, avg_entry,
                current_sl, current_tp, current_price, cfg,
                levels, current_level
            )
            if not intact:
                return {}, None  # Emergency-closed

            if tp_update is not None:
                if not tp_update:
                    return {}, None  # Position fully closed
                for key in ("sl_price", "tp_price"):
                    if key in tp_update:
                        trade_state[key] = tp_update[key]
                current_sl = trade_state.get("sl_price", current_sl)
                current_tp = trade_state.get("tp_price", current_tp)
                if "exit_ladder_level" in tp_update:
                    new_level = tp_update["exit_ladder_level"]
            else:
                # No new levels triggered — maintain sl_lock from current active level
                active_idx = new_level - 1
                if 0 <= active_idx < len(levels) and levels[active_idx]["sl_lock"] > 0:
                    intact, new_sl = self._apply_sl_lock(
                        symbol, direction, current_sl, current_tp, avg_entry,
                        cfg, levels[active_idx]["sl_lock"]
                    )
                    if not intact:
                        return {}, None
                    if new_sl is not None:
                        trade_state["sl_price"] = new_sl

        return trade_state, new_level

    def _guardian_case_3_protect(self, symbol: str, trade_state: dict,
                                    direction: str, net_qty: float,
                                    exit_side: str, cfg: dict) -> tuple:
        """Case 3: Position unprotected. Check SL breach → place OCO or emergency close."""
        tp = trade_state.get("tp_price")
        sl = trade_state.get("sl_price")

        if not tp or not sl:
            logger.critical(f"[{symbol}] Guardian CRITICAL — position has no TP/SL, emergency closing")
            if not self.client.cancel_all_symbol_orders(symbol):
                logger.warning(f"[{symbol}] cancel failed during emergency close — proceeding anyway")
            if not self.client.execute_market_close(symbol):
                logger.critical(f"[{symbol}] emergency close FAILED — keeping trade state for retry next pulse")
                return trade_state, None
            return {}, None

        # Check if price has already breached SL
        current_price = self.client.get_ticker_price(symbol)
        if not current_price or current_price <= 0:
            logger.error(f"[{symbol}] ticker unavailable (price={current_price}) — deferring SL breach check")
            return trade_state, None

        sl_breached = (
            (direction == "LONG" and current_price <= sl) or
            (direction == "SHORT" and current_price >= sl)
        )

        if sl_breached:
            logger.critical(f"[{symbol}] Guardian EMERGENCY close — price breached SL | price={current_price} | sl={sl}")
            if not self.client.cancel_all_symbol_orders(symbol):
                logger.warning(f"[{symbol}] cancel failed during emergency close — proceeding anyway")
            if not self.client.execute_market_close(symbol):
                logger.critical(f"[{symbol}] emergency close FAILED — keeping trade state for retry next pulse")
                return trade_state, None
            return {}, None  # Clear trade state

        # Normal case: place OCO protection
        logger.info(f"[{symbol}] Guardian activated | dir={direction} | qty={net_qty}")

        # Clear all stale orders before placing OCO (covers both
        # two-step stale entry and OTOCO pending-leg activation race)
        if not self.client.cancel_all_symbol_orders(symbol):
            logger.error(f"[{symbol}] cancel failed before OCO — aborting, retry next pulse")
            return trade_state, None

        buffer = cfg.get("sl_slippage_buffer", 0.0)
        buffered_sl = self._buffered_sl(sl, buffer, direction)

        success = self.client.place_oco_order(
            symbol=symbol,
            side=exit_side,
            qty=abs(net_qty),
            price=tp,
            stop_price=sl,
            stop_limit_price=buffered_sl
        )

        if success:
            logger.info(f"[{symbol}] Guardian OCO placed | tp={tp} | sl={sl}")
            # Update state: remove entry tracking, keep direction/prices
            trade_state.pop("entry_order_id", None)
            trade_state.pop("entry_placed_at", None)
            # Record fill time for time-based stop tracking
            if not trade_state.get("entry_filled_at"):
                trade_state["entry_filled_at"] = datetime.now(timezone.utc)
            return trade_state, None  # Position just protected, defer trailing to next pulse
        else:
            logger.critical(f"[{symbol}] Guardian CRITICAL — failed to place OCO, emergency closing")
            self.client.cancel_all_symbol_orders(symbol)
            if not self.client.execute_market_close(symbol):
                logger.critical(f"[{symbol}] emergency close FAILED — keeping trade state for retry next pulse")
                return trade_state, None
            return {}, None

    def _guardian_case_2_direction_mismatch(self, symbol: str, trade_state: dict,
                                              net_qty: float, tolerance: float):
        """Case 2: Direction mismatch — cancel orders, clear state. Returns None if no conflict."""
        is_long_pos = net_qty > tolerance
        is_short_pos = net_qty < -tolerance
        intent = trade_state["direction"]

        if not ((intent == "LONG" and not is_long_pos) or (intent == "SHORT" and not is_short_pos)):
            return None  # No conflict — caller continues to Case 3/4

        conflict_key = f"{intent}_{net_qty}"
        if self._last_conflict_key.get(symbol) != conflict_key:
            logger.warning(f"[{symbol}] orientation conflict | intent={intent} | net_qty={net_qty} — cancelling all orders")
            self._last_conflict_key[symbol] = conflict_key
        # Direction mismatch: bot's intent disagrees with exchange reality.
        # Cancel wrong-side orders and clear trade_state.  The position is
        # now the operator's responsibility — the bot steps aside and will
        # not interfere until the next AI session issues a fresh opinion.
        self.client.cancel_all_symbol_orders(symbol)
        return {}, None

    def _guardian_case_1_no_position(self, symbol: str, trade_state: dict) -> tuple:
        """Case 1: No position. Handle OTOCO pending timeout or position-closed cleanup."""
        otoco_placed_at = trade_state.get("otoco_placed_at")
        if otoco_placed_at:
            # Position was entered and later closed — clear stale state immediately
            if trade_state.get("entry_filled_at"):
                logger.info(f"[{symbol}] position flat — cleaning orders")
                self.client.cancel_all_symbol_orders(symbol)
                return {}, None
            # OTOCO still pending — check timeout
            timeout_hours = trade_state.get("projected_waiting_hours", 24.0)
            elapsed_hours = (datetime.now(timezone.utc) - otoco_placed_at).total_seconds() / 3600
            if elapsed_hours > timeout_hours:
                logger.warning(f"[{symbol}] OTOCO entry expired | elapsed={elapsed_hours:.1f}h > {timeout_hours}h")
                self.client.cancel_all_symbol_orders(symbol)
                return {}, None  # Clear trade state
            else:
                logger.info(f"[{symbol}] OTOCO entry pending | elapsed={elapsed_hours:.1f}h / {timeout_hours}h")
        else:
            # Position was entered and then closed (net≈0, no pending OTOCO).
            # Cancel any stray orders and clear stale trade state.
            if trade_state.get("entry_filled_at"):
                logger.info(f"[{symbol}] position flat — cleaning orders")
            self.client.cancel_all_symbol_orders(symbol)
            return {}, None
        return trade_state, None

    # ================================================================
    # INTERNAL HELPERS
    # ================================================================

    @staticmethod
    def _exit_side(direction: str) -> str:
        """The side that closes a position: SELL for LONG, BUY for SHORT."""
        return "SELL" if direction == "LONG" else "BUY"

    @staticmethod
    def _entry_side(direction: str) -> str:
        """The side that opens a position: BUY for LONG, SELL for SHORT."""
        return "BUY" if direction == "LONG" else "SELL"

    @staticmethod
    def _price_delta(direction: str, a: float, b: float) -> float:
        """Direction-aware price delta. Positive = in profit.
        LONG:  (a - b)   e.g. current_price - entry
        SHORT: (b - a)   e.g. entry - current_price
        """
        return (a - b) if direction == "LONG" else (b - a)

    @staticmethod
    def _buffered_sl(base_price: float, buffer: float, direction: str) -> float:
        """SL limit offset: +buffer for SHORT (BUY SL above trigger),
        -buffer for LONG (SELL SL below trigger)."""
        return base_price + (buffer if direction == "SHORT" else -buffer)

    @staticmethod
    def _extract_oco_prices(active_orders, exit_side, default_tp=0.0, default_sl=0.0):
        """Extract live TP/SL prices from active OCO orders.
        Returns (tp_price, sl_price) — falls back to defaults if no orders found."""
        tp_price, sl_price = default_tp, default_sl
        for o in active_orders:
            if o.side != exit_side:
                continue
            if o.type in ("LIMIT", "LIMIT_MAKER") and o.price > 0:
                tp_price = o.price
            elif o.type in ("STOP_LOSS", "STOP_LOSS_LIMIT") and o.stop_price > 0:
                sl_price = o.stop_price
        return tp_price, sl_price

    def _get_guardian_config(self) -> dict:
        """Returns exit-ladder levels and breakeven config with validation.

        Levels use TP-relative progress (target) and TP-relative SL locking
        (sl_lock). All values are range-checked at startup.
        """
        gc = self._global_config_raw.get("guardian", {})
        exit_ladder = gc.get("exit_ladder", {})

        # ── Breakeven (Phase 1) ──
        be_cfg = exit_ladder.get("breakeven", {})
        breakeven = {}
        if be_cfg:
            breakeven["rr_target"] = float(be_cfg.get("rr_target", 1.0))
            assert 0.0 < breakeven["rr_target"] <= 5.0, \
                f"exit_ladder breakeven: rr_target={breakeven['rr_target']} must be in (0.0, 5.0]"

        # ── Trailing (Phase 2) ──
        levels = []
        for i, lv in enumerate(exit_ladder.get("levels", []), start=1):
            target = float(lv.get("target", 0.35))
            tp_ratio = float(lv.get("tp_ratio", 0.20))
            sl_lock = float(lv.get("sl_lock", 0.0))

            # startup assertions — catch misconfiguration early
            assert 0.0 <= target < 1.0, \
                f"exit_ladder L{i}: target={target} must be in [0.0, 1.0)"
            assert 0.0 <= tp_ratio <= 1.0, \
                f"exit_ladder L{i}: tp_ratio={tp_ratio} must be in [0.0, 1.0]"
            assert 0.0 <= sl_lock <= 1.0, \
                f"exit_ladder L{i}: sl_lock={sl_lock} must be in [0.0, 1.0]"
            assert sl_lock <= target, \
                f"exit_ladder L{i}: sl_lock={sl_lock} must be <= target={target}"

            levels.append({
                "target": target,
                "tp_ratio": tp_ratio,
                "sl_lock": sl_lock,
            })

        return {"breakeven": breakeven, "levels": levels}

    def _get_trade_config(self, symbol: str):
        """Returns strict trade configuration. Raises KeyError if symbol not configured."""
        from src.config.symbol_resolver import load_symbol_config, get_symbol_trade_params

        full_cfg = self._global_config_raw

        cfg = {}
        # Strict parsing: intentionally raises KeyError if keys are missing
        from src.utils.symbol_utils import get_quote_currency
        cfg["benchmark_symbol"] = "BTC" + get_quote_currency()

        tm = full_cfg["trade_management"]
        cfg["risk_per_trade"] = self.risk_per_trade_override if self.risk_per_trade_override is not None else tm["risk_per_trade"]
        cfg["taker_fee_rate"] = tm.get("taker_fee_rate", 0.0)
        cfg["net_qty_tolerance"] = tm["net_qty_tolerance"]

        # Verify the symbol is explicitly configured (not just getting defaults)
        sym_raw = load_symbol_config().get(symbol, {})
        if "precision_qty" not in sym_raw:
            raise KeyError(
                f"Symbol '{symbol}' is not configured in symbol_config.yaml. "
                f"Add an entry with precision_qty, precision_price, min_order_qty, and sl_slippage_buffer."
            )

        sym_cfg = get_symbol_trade_params(symbol)
        cfg["precision_qty"] = sym_cfg["precision_qty"]
        cfg["precision_price"] = sym_cfg["precision_price"]
        cfg["min_order_qty"] = sym_cfg["min_order_qty"]
        cfg["sl_slippage_buffer"] = sym_cfg["sl_slippage_buffer"]

        return cfg

    def find_level_and_sync_sl(self, symbol: str, trade_state: dict) -> int:
        """
        Called by daemon when level memory is uninitialized (startup, qty change).

        Breakeven is tracked separately via breakeven_close in trade_state.
        This method recovers exit-ladder level progress from exchange state.

        Returns the first un-triggered level index (0=check level 0, 1=all done).
        Does NOT execute any TP closes — that happens on the next pulse.
        """
        direction = trade_state.get("direction")
        if not direction:
            return 0

        net_qty = self._resolve_qty(symbol)
        active_orders = self.client.get_active_orders(symbol)
        avg_entry = self.client.get_avg_entry_price(symbol, net_qty)

        if avg_entry <= 0:
            return 0

        exit_side = self._exit_side(direction)
        current_tp, current_sl = self._extract_oco_prices(
            active_orders, exit_side,
            default_tp=trade_state.get("tp_price", 0),
            default_sl=trade_state.get("sl_price", 0))

        if current_sl <= 0 or current_tp <= 0:
            return 0

        current_price = self.client.get_ticker_price(symbol)
        if not current_price or current_price <= 0:
            return 0

        cfg = self._get_trade_config(symbol)
        gc = self._get_guardian_config()
        levels = gc["levels"]
        if not levels:
            return 0

        p_price = cfg["precision_price"]
        # Direction-aware price progress from entry toward TP.
        # Negative = price on the WRONG side of entry (e.g. below entry for LONG).
        price_progress = self._price_delta(direction, current_price, avg_entry)

        # Step 1: Scan levels (breakeven is separate, tracked in trade_state)
        if price_progress <= 0:
            logger.info(f"[{symbol}] find_level: price on wrong side of entry | "
                        f"price_progress={price_progress:.2f}")
            return 0

        tp_distance = abs(current_tp - avg_entry)
        if tp_distance <= 0:
            return 0

        # next_level = first un-triggered level index (0=level0, 1=all done with 1 level)
        next_level = 0
        for i in range(0, len(levels)):
            progress = price_progress / tp_distance
            if progress >= levels[i]["target"]:
                next_level = i + 1
            else:
                break

        # Step 2: Sync SL to match the last triggered level's locking
        if next_level > 0:
            active_idx = next_level - 1
            sl_lock = levels[active_idx]["sl_lock"]
            if sl_lock > 0:
                intact, new_sl = self._apply_sl_lock(
                    symbol, direction, current_sl, current_tp, avg_entry,
                    cfg, sl_lock
                )
                if not intact:
                    return 0

        return next_level

    def _try_breakeven(self, symbol: str, direction: str, net_qty: float,
                       avg_entry: float, current_sl: float, current_tp: float,
                       current_price: float, cfg: dict,
                       breakeven: dict, trade_state: dict) -> tuple:
        """Phase 1 — Breakeven: dynamically close x% to guarantee true breakeven.

        SL is NEVER moved. The close ratio x is calculated per-trade from
        rr_target, initial risk R, entry price, and taker fee rate so that
        if the remainder hits the original SL, total PnL after all fees = 0.

        Uses a breakeven_close model in trade_state:
          - absent  → first Case 4 visit, compute x and write model (pending)
          - pending → each pulse checks price vs tp_price, executes when reached
          - executed → skip

        Returns (position_intact: bool, state_update: dict|None).
        """
        if not breakeven:
            return True, None

        rr_target = breakeven["rr_target"]
        fee = cfg.get("taker_fee_rate", 0.0)
        p_qty = cfg["precision_qty"]
        p_price = cfg["precision_price"]
        min_qty = cfg.get("min_order_qty", 0.0)

        # ── Step 1: Create breakeven_close model if absent ──
        be_model = trade_state.get("breakeven_close")

        if be_model is None:
            R = abs(avg_entry - current_sl)
            if R <= 0:
                return True, None  # SL not on risk side

            # Breakeven trigger price
            if direction == "LONG":
                P_be = avg_entry + rr_target * R
            else:
                P_be = avg_entry - rr_target * R

            # Skip if breakeven trigger is beyond TP
            if (direction == "LONG" and P_be >= current_tp) or \
               (direction == "SHORT" and P_be <= current_tp):
                op = ">=" if direction == "LONG" else "<="
                logger.info(
                    f"[{symbol}] breakeven skipped | "
                    f"tp_be={P_be:.2f} {op} TP={current_tp:.2f}"
                )
                return True, None

            # Compute dynamic close ratio
            x = (R + 2 * fee * avg_entry) / (R * (rr_target + 1))
            total_qty = abs(net_qty)
            close_qty = x * total_qty

            # Cap at 50% — never let breakeven close the whole position.
            # When x > 0.5 the remainder is no longer fee-breakeven; it keeps
            # the original SL and rides toward TP instead of being dumped.
            close_qty = min(close_qty, 0.5 * total_qty)

            # Boundary checks: full-close if remainder would be dust
            if total_qty - close_qty < min_qty:
                close_qty = total_qty
                logger.info(
                    f"[{symbol}] breakeven full close | "
                    f"x={x:.2f} remainder would be dust → closing all"
                )
            else:
                close_qty = max(math.floor(close_qty * 10**p_qty) / 10**p_qty, min_qty)

            be_price = round(P_be, p_price)
            trade_state["breakeven_close"] = {
                "tp_price": be_price,
                "qty": close_qty,
                "status": "pending",
            }
            be_model = trade_state["breakeven_close"]
            logger.info(
                f"[{symbol}] breakeven plan created | "
                f"tp={be_price} qty={close_qty} x={x:.2f}"
            )

        # ── Step 2: Gate on status ──
        if be_model["status"] == "executed":
            logger.debug(f"[{symbol}] breakeven already executed")
            return True, None

        # ── Step 3: Check price trigger for pending model ──
        tp_price = be_model["tp_price"]
        triggered = (
            (direction == "LONG" and current_price >= tp_price) or
            (direction == "SHORT" and current_price <= tp_price)
        )
        if not triggered:
            op = "<" if direction == "LONG" else ">"
            logger.debug(
                f"[{symbol}] breakeven waiting | "
                f"price={current_price:.2f} {op} tp={tp_price:.2f}"
            )
            return True, None

        # ── Step 4: Execute planned close ──
        # Cap to current position — exit-ladder may have reduced qty since plan creation
        close_qty = min(be_model["qty"], abs(net_qty))
        logger.info(
            f"[{symbol}] breakeven executing | qty={close_qty} | price={current_price:.2f}"
        )

        if not self.client.cancel_all_symbol_orders(symbol):
            logger.error(f"[{symbol}] breakeven — cancel failed, aborting")
            return True, None

        close_side = self._exit_side(direction)
        filled = self.client.execute_partial_market_close(
            symbol=symbol, side=close_side, qty=close_qty
        )
        if filled is None:
            logger.critical(f"[{symbol}] breakeven — close failed, emergency closing all")
            if not self.client.execute_market_close(symbol):
                logger.critical(f"[{symbol}] breakeven — emergency close FAILED, position naked")
            return False, None

        self._update_trace_after_close(symbol, filled)

        remaining_qty = max(0, abs(net_qty) - filled)
        if remaining_qty < min_qty:
            logger.info(f"[{symbol}] breakeven — position fully closed")
            trade_state["breakeven_close"]["status"] = "executed"
            return True, {}

        live_qty = max(round(remaining_qty, p_qty), 0)
        if live_qty <= 0:
            trade_state["breakeven_close"]["status"] = "executed"
            return True, {}

        # Re-place OCO: TP unchanged, SL unchanged (keeps original risk SL)
        exit_side = self._exit_side(direction)
        buffer = cfg.get("sl_slippage_buffer", 0.0)
        buffered_sl = self._buffered_sl(current_sl, buffer, direction)

        if not self.client.place_oco_order(
            symbol=symbol, side=exit_side, qty=live_qty,
            price=current_tp, stop_price=current_sl,
            stop_limit_price=buffered_sl
        ):
            logger.critical(f"[{symbol}] breakeven — OCO re-place failed, emergency closing")
            if not self.client.execute_market_close(symbol):
                logger.critical(f"[{symbol}] breakeven — emergency close FAILED, position naked")
            return False, None

        trade_state["breakeven_close"]["status"] = "executed"
        logger.info(
            f"[{symbol}] breakeven done | remaining={live_qty} | "
            f"filled={filled}/{close_qty} → levels"
        )
        return True, {"sl_price": current_sl, "tp_price": current_tp}

    def _try_exit_ladder(self, symbol: str, direction: str, net_qty: float,
                         avg_entry: float, current_sl: float,
                         current_tp: float, current_price: float,
                         cfg: dict, levels: list,
                         start_level: int) -> tuple:
        """Multi-level exit ladder — sequential TP + SL per triggered level.

        Loops through configured levels sequentially (start_level → end).
        Each level triggers when progress toward TP >= target:
            progress = (current_price - entry) / (tp - entry)   # LONG
            progress = (entry - current_price) / (entry - tp)   # SHORT
        Multiple levels CAN fire in a single pulse if price has gapped.

        Returns (position_intact: bool, trade_state_update: dict|None).
        trade_state_update carries sl_price, tp_price, exit_ladder_level.
        """
        if avg_entry <= 0 or current_sl <= 0 or current_tp <= 0:
            return True, None

        if not levels:
            return True, None

        # Direction-aware deviation: partial TP only triggers when IN profit.
        deviation = self._price_delta(direction, current_price, avg_entry)
        if deviation <= 0:
            return True, None  # Not in profit, nothing to take

        # TP distance for progress calculation
        tp_distance = self._price_delta(direction, current_tp, avg_entry)
        if tp_distance <= 0:
            return True, None  # Guard: malformed TP

        state_update = {}
        live_net_qty = net_qty

        for i in range(start_level, len(levels)):
            level = levels[i]

            # New: TP-relative progress trigger
            target = level["target"]
            progress = deviation / tp_distance
            if progress < target:
                break  # Sequential: stop at first unmet target

            # ── TP ──────────────────────────────────────────────────
            ratio = level["tp_ratio"]
            remaining_if_close = 0.0  # set in ratio>0 branch, checked after
            if ratio == 0:
                logger.info(
                    f"[{symbol}] exit ladder L{i+1} tp skipped (ratio=0) — advancing level"
                )
                state_update["tp_price"] = current_tp
                state_update["exit_ladder_level"] = i + 1
            else:
                tp_qty = abs(live_net_qty) * ratio
                p_qty = cfg["precision_qty"]
                tp_qty = max(math.floor(tp_qty * 10**p_qty) / 10**p_qty, cfg["min_order_qty"])
                tp_qty = min(tp_qty, abs(live_net_qty))

                # Dust-avoidance: closing would leave residual below min_order_qty
                remaining_if_close = abs(live_net_qty) - tp_qty
                if 0 < remaining_if_close < cfg.get("min_order_qty", 0):
                    logger.info(
                        f"[{symbol}] exit ladder L{i+1} tp skipped (dust) — "
                        f"remaining {remaining_if_close} < min {cfg['min_order_qty']}"
                    )
                    state_update["sl_price"] = current_sl
                    state_update["tp_price"] = current_tp
                    state_update["exit_ladder_level"] = i + 1
                    # still apply SL lock below before breaking

                else:
                    logger.info(
                        f"[{symbol}] exit ladder L{i+1} triggered | "
                        f"progress={progress:.1%} | tp_qty={tp_qty}"
                    )

                    if not self.client.cancel_all_symbol_orders(symbol):
                        logger.error(f"[{symbol}] exit ladder L{i+1} — cancel failed, aborting")
                        return True, state_update if state_update else None

                    close_side = self._exit_side(direction)
                    filled = self.client.execute_partial_market_close(
                        symbol=symbol, side=close_side, qty=tp_qty
                    )
                    if filled is None:
                        logger.critical(
                            f"[{symbol}] exit ladder L{i+1} — market close failed, emergency closing all"
                        )
                        if not self.client.execute_market_close(symbol):
                            logger.critical(f"[{symbol}] emergency close FAILED — position naked")
                            return False, None
                        return False, None

                    # ── Update trace with actual filled qty ──
                    self._update_trace_after_close(symbol, filled)

                    remaining_qty = max(0, abs(live_net_qty) - filled)
                    if remaining_qty < cfg.get("min_order_qty", 0):
                        logger.info(f"[{symbol}] exit ladder L{i+1} — position fully closed")
                        return True, {}

                    sign = 1 if direction == "LONG" else -1
                    live_qty = max(round(remaining_qty, p_qty), 0)
                    if live_qty <= 0:
                        return True, {}
                    live_net_qty = live_qty * sign

                    # Re-place OCO for remaining qty (SL back to entry)
                    exit_side = self._exit_side(direction)
                    buffer = cfg.get("sl_slippage_buffer", 0.0)
                    buffered_sl = self._buffered_sl(avg_entry, buffer, direction)

                    if not self.client.place_oco_order(
                        symbol=symbol, side=exit_side, qty=live_qty,
                        price=current_tp, stop_price=avg_entry,
                        stop_limit_price=buffered_sl
                    ):
                        logger.critical(
                            f"[{symbol}] exit ladder L{i+1} — OCO re-place failed, emergency closing"
                        )
                        if not self.client.execute_market_close(symbol):
                            logger.critical(f"[{symbol}] emergency close FAILED — position naked")
                            return False, None
                        return False, None

                    logger.info(
                        f"[{symbol}] exit ladder L{i+1} complete | "
                        f"remaining={live_qty} | sl={avg_entry}"
                    )
                    state_update["sl_price"] = avg_entry
                    state_update["tp_price"] = current_tp
                    state_update["exit_ladder_level"] = i + 1
                    current_sl = avg_entry

            # ── SL lock (every triggered level, independent of TP) ──
            if level["sl_lock"] > 0:
                intact, new_sl = self._apply_sl_lock(
                    symbol, direction, current_sl, current_tp, avg_entry,
                    cfg, level["sl_lock"], live_qty=abs(live_net_qty)
                )
                if not intact:
                    return False, None
                if new_sl is not None:
                    current_sl = new_sl
                    state_update["sl_price"] = new_sl
            else:
                logger.debug(
                    f"[{symbol}] exit ladder L{i+1} sl_lock=0 — SL unchanged"
                )

            # Dust-avoidance: break (SL already applied above)
            if 0 < remaining_if_close < cfg.get("min_order_qty", 0):
                break

        return True, state_update if state_update else None

    def _apply_sl_lock(self, symbol: str, direction: str, current_sl: float,
                             current_tp: float, avg_entry: float,
                             cfg: dict, sl_lock: float,
                             live_qty: float = None) -> tuple:
        """Apply a single level's SL lock — TP-relative profit locking.

        LONG:  new_sl = avg_entry + (current_tp - avg_entry) * sl_lock
        SHORT: new_sl = avg_entry - (avg_entry - current_tp) * sl_lock

        sl_lock is from the active exit-ladder level.
        0.0 = SL at entry. 1.0 = SL at TP (disallowed by config assert).

        Returns (position_intact: bool, new_sl_or_None: float|None).
        None means no migration needed. position_intact=False means emergency-closed.
        """
        if current_sl <= 0 or sl_lock <= 0:
            return True, None

        if direction == "LONG":
            new_sl = avg_entry + (current_tp - avg_entry) * sl_lock
            if new_sl <= current_sl:
                return True, None  # No improvement
        else:
            new_sl = avg_entry - (avg_entry - current_tp) * sl_lock
            if new_sl >= current_sl:
                return True, None  # No improvement

        # Round toward safety: floor for LONG (SELL SL), ceil for SHORT (BUY SL).
        factor = 10 ** cfg["precision_price"]
        if direction == "LONG":
            new_sl = math.floor(new_sl * factor) / factor
        else:
            new_sl = math.ceil(new_sl * factor) / factor

        if abs(new_sl - current_sl) < 1e-8:
            return True, None  # No change

        logger.info(
            f"[{symbol}] dynamic SL migrating | {current_sl:.2f} -> {new_sl:.2f} | "
            f"sl_at={sl_lock:.0%}"
        )

        # Cancel -> re-place
        if not self.client.cancel_all_symbol_orders(symbol):
            logger.error(f"[{symbol}] dynamic SL -- cancel failed, keeping existing")
            return True, None

        pos_qty = self._resolve_qty(symbol)
        if abs(pos_qty) <= 0:
            logger.critical(f"[{symbol}] dynamic SL -- position vanished, emergency closing")
            if not self.client.execute_market_close(symbol):
                logger.critical(f"[{symbol}] emergency close FAILED — keeping trade state for retry next pulse")
                return True, None
            return False, None
        exchange_qty = round(abs(pos_qty), cfg["precision_qty"])

        buffer = cfg.get("sl_slippage_buffer", 0.0)
        exit_side = self._exit_side(direction)
        tp_price = current_tp
        sl_price = new_sl
        buffered_sl = self._buffered_sl(sl_price, buffer, direction)
        qty = live_qty if live_qty is not None else exchange_qty
        if live_qty is not None:
            tol = cfg.get("net_qty_tolerance", 1e-8)
            if abs(live_qty - exchange_qty) > tol:
                logger.warning(
                    f"[{symbol}] dynamic SL — qty divergence | "
                    f"live={live_qty} exchange={exchange_qty} diff={abs(live_qty - exchange_qty):.8f}"
                )
                # Use exchange_qty when live_qty overestimates (safer: smaller qty
                # avoids exchange rejection; missing coverage is caught next pulse).
                if live_qty > exchange_qty:
                    qty = exchange_qty

        if not self.client.place_oco_order(
            symbol=symbol, side=exit_side, qty=qty,
            price=tp_price, stop_price=sl_price, stop_limit_price=buffered_sl
        ):
            logger.critical(f"[{symbol}] dynamic SL -- OCO re-place failed, emergency closing")
            if not self.client.execute_market_close(symbol):
                logger.critical(f"[{symbol}] emergency close FAILED — keeping trade state for retry next pulse")
                return True, None
            return False, None

        return True, new_sl

    def _calculate_target_qty(self, symbol: str, entry_price: float, sl_price: float) -> float:
        """
        Calculates the target quantity based on Risk % and Stop Loss distance.
        """
        # 1. Load config
        trade_cfg = self._get_trade_config(symbol)
        risk_pct = trade_cfg["risk_per_trade"]
        p_qty = trade_cfg["precision_qty"]
        min_qty = trade_cfg["min_order_qty"]
        benchmark_symbol = trade_cfg["benchmark_symbol"]

        # 2. Get Total Net Equity in USDT
        if self.manual_balance_usdt is not None:
            total_equity_usdt = self.manual_balance_usdt
            equity_label = "manual_balance"
        else:
            account = self.client.get_cross_margin_account()
            # Converts absolute BTC equity value into USDT
            current_price = self.client.get_ticker_price(benchmark_symbol)
            if not current_price or current_price <= 0:
                raise ValueError(
                    f"[{symbol}] invalid benchmark price for {benchmark_symbol}: {current_price}"
                )
            total_equity_btc = account.total_net_asset_of_btc
            total_equity_usdt = total_equity_btc * current_price
            equity_label = "live_equity"

        # 3. Calculate Risk Amount
        max_loss_usdt = total_equity_usdt * risk_pct

        # 4. Calculate Effective Delta (SL distance + round-trip fees)
        price_delta = abs(entry_price - sl_price)
        if price_delta < 1e-12:
            logger.error(f"[{symbol}] invalid SL delta=0 | fallback qty={min_qty}")
            return min_qty

        taker_fee_rate = trade_cfg.get("taker_fee_rate", 0.0)
        effective_delta = effective_entry_delta(entry_price, sl_price, taker_fee_rate)

        # 5. Determine Quantity
        target_qty = max_loss_usdt / effective_delta
        target_qty = round(target_qty, p_qty)

        # Ensure it meets minimum.  This floor is a *risk-budget breach*: the
        # per-trade risk was sized to max_loss_usdt, but the exchange minimum is
        # larger, so the realised risk is min_qty x effective_delta.  It is bounded
        # (min_qty is small) and it fails open on purpose — refusing would silently
        # stop trading — but it must not happen silently.
        if target_qty < min_qty:
            logger.warning(
                "[%s] risk-sized qty %.8f below exchange minimum %.8f | "
                "raising to minimum, realised risk=$%.2f vs budget=$%.2f",
                symbol, target_qty, min_qty, min_qty * effective_delta, max_loss_usdt)
        target_qty = max(target_qty, min_qty)

        logger.info(f"[{symbol}] risk check | {equity_label}=${total_equity_usdt:.2f} | risk=%.2f%% | max_loss=${max_loss_usdt:.2f}" % (risk_pct * 100))
        logger.info(f"[{symbol}] position sizing | entry={entry_price} | sl={sl_price} | delta=${price_delta:.2f} | eff_delta=${effective_delta:.2f} | qty={target_qty}")
        return target_qty

    def _place_entry_order(self, symbol: str, direction: str, entry_price: float, sl_price: float) -> Optional[int]:
        """Places a LIMIT entry order. Returns order_id for Guardian tracking."""
        dynamic_qty = self._calculate_target_qty(symbol, entry_price, sl_price)

        logger.info(f"[{symbol}] deploying | dir={direction} | entry={entry_price} | sl={sl_price} | qty={dynamic_qty}")

        side = self._entry_side(direction)
        order_id = self.client.place_limit_order(
            symbol=symbol,
            side=side,
            qty=dynamic_qty,
            price=entry_price
        )
        return order_id

    def _place_otoco_entry(self, symbol: str, direction: str, entry_price: float, tp_price: float, sl_price: float) -> Optional[int]:
        """Places an OTOCO order (entry + nested TP/SL). Returns orderListId for Guardian tracking."""
        dynamic_qty = self._calculate_target_qty(symbol, entry_price, sl_price)

        side = self._entry_side(direction)

        # Calculate buffered SL Limit (same as _place_entry_order direction logic)
        cfg = self._get_trade_config(symbol)
        buffer = cfg.get("sl_slippage_buffer", 0.0)
        # LONG SL (Sell): Limit < Trigger | SHORT SL (Buy): Limit > Trigger
        buffered_sl = self._buffered_sl(sl_price, buffer, direction)

        logger.info(f"[{symbol}] deploying OTOCO | dir={direction} | entry={entry_price} | tp={tp_price} | sl={sl_price} | qty={dynamic_qty}")

        order_list_id = self.client.place_otoco_order(
            symbol=symbol,
            side=side,
            qty=dynamic_qty,
            entry_price=entry_price,
            tp_price=tp_price,
            sl_trigger_price=sl_price,
            sl_limit_price=buffered_sl,
        )
        return order_list_id
