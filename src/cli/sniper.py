#!/usr/bin/env python3
import os
import sys
import time
import signal
import argparse
import json
import logging
from datetime import datetime, timezone
from dotenv import load_dotenv

# Setup absolute project paths
PROJECT_ROOT = os.path.dirname(
    os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
if PROJECT_ROOT not in sys.path:
    sys.path.insert(0, PROJECT_ROOT)

# Load environment
load_dotenv()

from src.infrastructure.binance.client import BinanceFuturesClient
from src.sniper.scout import SniperScout
from src.sniper.trigger import (
    SniperTrigger, TriggerResult,
    SIGNAL_SOURCES, DEFAULT_SIGNAL_SOURCE, independent_sources,
)
from src.cli.session import SessionEngine
from src.utils.logger_utils import setup_logger
from src.utils.progress_utils import add_activity_entry, ERROR

# Sentinel matching MarginOrderExecutor.EMERGENCY_CLOSED_SENTINEL
_EMERGENCY_CLOSED_SENTINEL = -1
from src.utils.pipeline_utils import load_global_config

logger = setup_logger("SniperDaemon")

class SniperDaemon:
    """
    The Intelligence-Led Pulse Micro-Orchestrator.
    
    Monitors market topography at high-frequency (Lightweight) and 
    activates the 'Binary Star' reasoning engine (Heavyweight) 
    only when a Wake-Up Matrix condition is met.
    
    When --trade is enabled, also acts as the Position Guardian,
    protecting open positions with OCO orders every pulse cycle.
    """

    # Fixed list of all 10 signal types — ensures every symbol card has identical rows
    _SIGNAL_TYPES = [
        'cvd_momentum', 'cvd_divergence', 'cvd_absorption',
        'large_trade', 'volatility_surge', 'squeeze',
        'boundary_test', 'liquidation_hunt', 'positioning_extreme',
        'leader_sync',
    ]

    _STATE_FILE = ".sniper_state.json"
    _PULSE_FILE = ".sniper_pulse.json"
    _HISTORY_FILE = ".sniper_pulse_history.json"

    def __init__(self, args):
        from src.utils.symbol_utils import resolve_symbols

        self.args = args
        self.global_cfg = load_global_config()
        self._history_max = (
            self.global_cfg.get('sniper', {})
            .get('heartbeat', {})
            .get('pulse_history_max_entries', 120)
        )
        # Long gap (host suspend / network outage) => cross-pulse state is void.
        # Guard the value: gap_reset_minutes <= 0 would reset state and skip the
        # trigger on *every* pulse, silently disabling the daemon.
        _gap_minutes = self.global_cfg.get('sniper', {}).get('heartbeat', {}).get('gap_reset_minutes', 5)
        try:
            _gap_minutes = float(_gap_minutes)
        except (TypeError, ValueError):
            logger.error(f"invalid gap_reset_minutes={_gap_minutes!r} | using 5m")
            _gap_minutes = 5.0
        if _gap_minutes <= 0:
            logger.error(f"non-positive gap_reset_minutes={_gap_minutes} | using 5m")
            _gap_minutes = 5.0
        self._gap_reset_seconds = _gap_minutes * 60
        self._last_loop_end: float | None = None

        # Watchdog: exit if the loop stops making progress.  A hung daemon both
        # manages nothing and still reports itself running, so exiting is what
        # makes the failure visible (a supervisor, if any, restarts it).
        heartbeat_cfg = self.global_cfg.get('sniper', {}).get('heartbeat', {})
        self._watchdog = None
        if heartbeat_cfg.get('watchdog_enabled', True):
            from src.sniper.watchdog import (
                DEFAULT_TIMEOUT_SECONDS,
                PulseWatchdog,
                timeout_seconds_from_minutes,
            )

            self._watchdog = PulseWatchdog(
                timeout_seconds=timeout_seconds_from_minutes(
                    # pass the default explicitly so an *absent* key stays quiet
                    # and only a genuinely invalid value logs an error
                    heartbeat_cfg.get('watchdog_timeout_minutes', DEFAULT_TIMEOUT_SECONDS / 60)
                ),
                # os._exit bypasses the shutdown handler, so mark the state file
                # stopped first or the dashboard keeps showing "running".
                before_exit=lambda: self._write_state(running=False),
                name=f"sniper-watchdog-{os.getpid()}",
            )

        # Parse CSV symbol list (e.g., "XAUT,BTC" → ["XAUTUSDT", "BTCUSDT"])
        raw_symbols = getattr(args, 'symbol', '') or ''
        self.symbols = resolve_symbols(raw_symbols)

        # Validate all symbols are explicitly configured — no silent fallback
        from src.config.symbol_resolver import is_symbol_configured
        for sym in self.symbols:
            if not is_symbol_configured(sym):
                logger.critical(
                    "symbol '%s' is not configured in symbol_config.yaml | "
                    "add precision_qty, precision_price, min_order_qty, sl_slippage_buffer",
                    sym,
                )
                sys.exit(1)

        # 0. Global Forensic Logging Initialization
        from src.utils.path_utils import resolve_project_root
        _project_root = resolve_project_root()
        _data_root = os.path.join(_project_root, args.path)
        session_log_path = os.path.join(_data_root, "sniper.log")
        setup_logger("", log_level=logging.INFO, log_file=session_log_path,
                     max_bytes=10 * 1024 * 1024, backup_count=5,
                     console_color=True)

        # Shared Infrastructure: Centralized client (shared across all symbols)
        self.futures_client = BinanceFuturesClient()

        # 1. Initialize Lightweight Sniper Tools (one per symbol)
        self.scouts: dict[str, SniperScout] = {}
        self.triggers: dict[str, SniperTrigger] = {}
        for sym in self.symbols:
            self.scouts[sym] = SniperScout(sym, exchange_client=self.futures_client)
            self.triggers[sym] = SniperTrigger(
                strategy_cfg=self.scouts[sym].strategy_cfg,
                global_cfg=self.scouts[sym].global_cfg,
                symbol=sym,
            )
            cfg = self.triggers[sym].sniper_cfg.get('signal_stack', {}).get('cooldown', {})
            mins = cfg.get('regime_base_minutes', {})
            logger.info(f"[{sym}] trigger cooldown configured | regime_mins={mins}")

        # 2. Initialize Heavyweight Session Engines (one per symbol, always)
        self.session_engines: dict = {}
        for sym in self.symbols:
            self.session_engines[sym] = SessionEngine(sym, args.path, args=args,
                                                      exchange_client=self.futures_client)

        # 3. LLM / Trade execution
        self.llm_enabled = bool(getattr(args, 'llm', False))
        self.trade_enabled = bool(args.trade)
        self.manual_balance = args.trade if isinstance(args.trade, float) else None
        self.risk_per_trade_override = getattr(args, 'risk_per_trade', None)
        self.executor = None
        self.trade_states: dict[str, dict] = {}
        if self.trade_enabled:
            from src.infrastructure.binance.margin_client import BinanceMarginClient
            from src.agent.order_executor import MarginOrderExecutor
            self.margin_client = BinanceMarginClient()
            self.executor = MarginOrderExecutor(
                client=self.margin_client,
                manual_balance_usdt=self.manual_balance,
                risk_per_trade_override=self.risk_per_trade_override,
            )
            if self.manual_balance:
                logger.info(f"manual balance | ${self.manual_balance:.2f} USDT")
            if self.risk_per_trade_override is not None:
                logger.info(f"risk_per_trade override | {self.risk_per_trade_override} ({self.risk_per_trade_override * 100:.2f}%)")
            logger.info(f"trade execution ENABLED | symbols={self.symbols}")

        # Per-symbol previous metrics for inter-pulse comparison
        self.prev_metrics: dict[str, dict | None] = {sym: None for sym in self.symbols}

        # Per-symbol partial TP level tracking (in-memory only, lost on restart)
        self._symbol_level: dict[str, int] = {}  # next level to check (0 = L1)
        self._symbol_last_qty: dict[str, float] = {}  # detect manual qty changes

        # Sniper Quiet-Monitoring Protocol
        logging.getLogger("src.infrastructure.binance.client").setLevel(logging.CRITICAL)

        # Persistence paths (reuse _data_root from logger setup above)
        os.makedirs(_data_root, exist_ok=True)
        self._state_path = os.path.join(_data_root, self._STATE_FILE)
        self._pulse_path = os.path.join(_data_root, self._PULSE_FILE)
        self._history_path = os.path.join(_data_root, self._HISTORY_FILE)

        self._setup_signals()

    def _setup_signals(self):
        for sig in (signal.SIGINT, signal.SIGTERM):
            signal.signal(sig, self._handle_termination)

    @staticmethod
    def _elapsed_wall_seconds(since: float | None) -> float | None:
        """Real elapsed seconds since `since` (None when there is no baseline).

        Deliberately wall clock, not ``time.monotonic()``: this measures how long
        the *real world* moved on, and a host suspend must count.  Monotonic
        clocks do not reliably advance while the machine is asleep on every
        platform.  A backwards clock step simply yields 0 (fail-safe: no reset).
        """
        if since is None:
            return None
        return max(0.0, time.time() - since)

    def _handle_termination(self, signum, frame):
        logger.warning("termination signal received | shutting down")
        try:
            if self._watchdog is not None:
                # Stop beating checks so a slow teardown can't be mistaken for a hang.
                self._watchdog.stop()
        except Exception:
            pass
        try:
            self._write_state(running=False)
        except Exception:
            pass
        try:
            self.futures_client.close()
        except Exception as e:
            logger.warning(f"failed to close futures client during shutdown | error={e}")
        try:
            if self.executor is not None:
                self.executor.client.close()
        except Exception as e:
            logger.warning(f"failed to close margin client during shutdown | error={e}")
        # NOTE: keep .sniper_pulse_history.json on exit.  It is already truncated
        # to a clean slate on the next start, and deleting it here made the MCP /
        # dashboard unable to answer "what happened?" once the daemon stopped.
        sys.exit(0)

    def run_forever(self):
        pulse_mins = self.global_cfg['sniper']['heartbeat']['pulse_interval_minutes']
        if pulse_mins <= 0:
            raise ValueError(f"pulse_interval_minutes must be > 0, got {pulse_mins}")
        sym_list = ", ".join(self.symbols)
        logger.info(f"═══ SNIPER MONITORING STARTED | symbols={sym_list} | pulse={pulse_mins}m ═══")

        if self._watchdog is not None:
            self._watchdog.start()

        # Truncate pulse history to clean slate on each sniper run
        if not getattr(self, '_history_cleared', False):
            self._history_cleared = True
            try:
                with open(self._history_path, 'w') as f:
                    f.write('[]\n')
            except Exception as e:
                logger.warning(f"history file truncate failed | error={e}")

        while True:
            try:
                metrics: dict[str, dict] = {}
                triggered: list[tuple[str, 'TriggerResult']] = []

                # ── 0. STATE: pulse timestamp (unconditional, zero API calls) ──
                self._write_state(last_pulse_at=datetime.now(timezone.utc).isoformat())

                # ── 0.2 GAP CHECK: did the host stop running us? ──
                # A suspended laptop or a dropped link leaves a long silence.
                # Everything carried across pulses (signal memory, cooldown, and
                # the previous pulse used as a delta baseline) is meaningless
                # after such a gap, so reset it and let this pulse only rebuild
                # the baseline instead of firing on hours-old data.
                if self._watchdog is not None:
                    self._watchdog.beat()

                skip_trigger = False
                gap_secs = self._elapsed_wall_seconds(self._last_loop_end)
                if gap_secs is not None:
                    if gap_secs > self._gap_reset_seconds:
                        logger.warning(
                            f"RESUMED AFTER GAP | {gap_secs / 60:.1f}m since last pulse "
                            f"(threshold {self._gap_reset_seconds / 60:.0f}m) | resetting trigger "
                            f"state; this pulse only re-establishes the baseline"
                        )
                        for sym in self.symbols:
                            self.triggers[sym].reset_state()
                        self.prev_metrics = {sym: None for sym in self.symbols}
                        skip_trigger = True

                # Seed state on first pulse if dashboard didn't pre-populate it
                # (e.g., sniper started from CLI instead of dashboard API)
                if not getattr(self, '_state_seeded', False):
                    self._state_seeded = True
                    if "running" not in self._read_state():
                        self._write_state(
                            running=True,
                            symbols=self.symbols,
                            pid=os.getpid(),
                            trade_enabled=self.trade_enabled,
                            balance=self.manual_balance,
                            risk_per_trade=self.risk_per_trade_override,
                            started_at=datetime.now(timezone.utc).isoformat(),
                        )

                # ── 0.5 GUARDIAN: protect every symbol with skin in the game ──
                guardian_data: dict[str, dict] = {}
                if self.trade_enabled and self.executor:
                    for sym in self.symbols:
                        gs = self._guardian_check(sym)
                        if gs:
                            guardian_data[sym] = gs

                # ── 1. SCOUT: lightweight data collection per symbol (sequential) ──
                for sym in self.symbols:
                    result = self.scouts[sym].scout()
                    if result.metrics:
                        metrics[sym] = result.metrics

                # ── 2. TRIGGER: independent evaluation per symbol ──
                if not metrics:
                    logger.warning("all scouts returned empty metrics | skipping trigger/AI phase")
                symbol_results: dict[str, 'TriggerResult'] = {}

                for sym in self.symbols:
                    if sym not in metrics or skip_trigger:
                        continue

                    result = self.triggers[sym].evaluate(
                        metrics[sym], self.prev_metrics.get(sym)
                    )

                    if self.prev_metrics.get(sym) is None:
                        logger.info(f"[{sym}] initial baseline established")

                    symbol_results[sym] = result

                    if not result.triggered:
                        status = "SLEEPING"
                        logger.debug(f"[{sym}] 💤 {status}")
                    else:
                        logger.info(f"🔫 [{sym}] WAKE UP | dir={result.confluence_direction.value} | "
                                    f"confluence={result.confluence_score:.2f} | "
                                    f"signals={[s.sub_type for s in result.active_signals]}")
                        triggered.append((sym, result))

                # ── 2.5 CROSS-SYMBOL: Leader Sync ──
                # If any symbol triggered, boost correlated followers and re-check
                for sym, result in triggered:
                    for follower_sym in self.symbols:
                        if follower_sym == sym or follower_sym not in symbol_results:
                            continue
                        follower = symbol_results[follower_sym]
                        if follower.triggered:
                            continue  # already firing, no boost needed

                        # Matrix lookup: leader → {follower: coefficient}
                        correlation = self.triggers[follower_sym].CROSS_CORRELATIONS.get(
                            sym, {}
                        ).get(follower_sym, 0)
                        leader_card = self.triggers[follower_sym].apply_leader_sync(
                            own_signals=follower.signals,
                            leader_confluence_score=result.confluence_score,
                            leader_direction=result.confluence_direction,
                            correlation=correlation,
                            now=datetime.now(timezone.utc),
                        )
                        if leader_card:
                            boosted_signals = list(follower.signals) + [leader_card]
                            new_result = self.triggers[follower_sym].reevaluate_with_boost(
                                boosted_signals,
                                metrics.get(follower_sym, {}),
                            )
                            if new_result:
                                symbol_results[follower_sym] = new_result
                                triggered.append((follower_sym, new_result))
                                logger.info(
                                    f"[{follower_sym}] leader sync boost from [{sym}] | "
                                    f"confluence={new_result.confluence_score:.2f} | "
                                    f"was={follower.confluence_score:.2f}"
                                )

                # ── 2.8 PULSE: combined guardian + signal state (single atomic write) ──
                triggered_syms = {sym for sym, _ in triggered}
                self._write_pulse(guardian_data, symbol_results, triggered_syms)
                self._write_pulse_history(symbol_results, triggered_syms)

                # ── 3. AI SESSIONS: serial processing (blocking, ~30-90s each) ──
                for sym, result in triggered:
                    # Block new sessions only when the bot itself has an active trade.
                    # Manual positions (no trade_state) are allowed through — the
                    # session's sync_with_opinion handles conflicts (pivot block or
                    # optimize), and cooldown regulates frequency.
                    has_active = bool(self.trade_states.get(sym, {}).get("direction"))
                    trigger_type: str = "NEUTRAL"  # default fallback

                    if self.session_engines.get(sym) and not has_active:
                        if not self.llm_enabled:
                            trigger_type = "OBSERVE_ONLY"
                            logger.info(
                                f"[{sym}] OBSERVE-ONLY | would fire AI session | "
                                f"dir={result.confluence_direction.value} | "
                                f"confluence={result.confluence_score:.2f} | "
                                f"signals={[s.sub_type for s in result.active_signals]}"
                            )
                        else:
                            logger.info(f"[{sym}] activating Binary Star reasoning loop")
                            logging.getLogger("src.infrastructure.binance.client").setLevel(logging.INFO)

                            # ── Write active_session to state before execution ──
                            triggered_at = datetime.now(timezone.utc)
                            self._write_state(active_session={
                                "symbol": sym,
                                "triggered_at": triggered_at.strftime("%H:%M:%S"),
                                "triggered_at_iso": triggered_at.isoformat(),
                                "progress": {
                                    "status": "running",
                                    "current_stage": 1,
                                    "stage_label": "Data Collection",
                                    "activity": "Fetching kline data…",
                                    "elapsed_seconds": 0,
                                    "activities": [],
                                },
                            })

                            # ── Progress callback for session execution ──
                            def _sniper_progress(stage=None, activity=None, status="running",
                                                  stage_label=None, result=None, error=None):
                                if self._watchdog is not None:
                                    self._watchdog.beat()
                                current = self._read_state()
                                active_session = current.get("active_session") if current else None
                                if not active_session:
                                    return
                                now_utc = datetime.now(timezone.utc)
                                trig_iso = active_session.get("triggered_at_iso", "")
                                elapsed = 0
                                if trig_iso:
                                    try:
                                        trig_dt = datetime.fromisoformat(trig_iso.replace("Z", "+00:00"))
                                        elapsed = round((now_utc - trig_dt).total_seconds())
                                    except Exception:
                                        pass

                                progress = active_session.get("progress", {})
                                if status == "running":
                                    activities = list(progress.get("activities", []))
                                    add_activity_entry(activities, activity, stage=stage)
                                    progress = {
                                        "status": "running",
                                        "current_stage": stage if stage is not None else progress.get("current_stage", 1),
                                        "stage_label": stage_label or progress.get("stage_label", ""),
                                        "activity": activity or progress.get("activity", ""),
                                        "elapsed_seconds": elapsed,
                                        "activities": activities,
                                    }
                                elif status == "completed":
                                    progress = {
                                        "status": "completed",
                                        "current_stage": 5,
                                        "elapsed_seconds": elapsed,
                                        "result": result or {},
                                        "activities": progress.get("activities", []),
                                    }
                                elif status == "failed":
                                    activities = list(progress.get("activities", []))
                                    if activity:
                                        activities.append({
                                            "type": ERROR,
                                            "message": activity,
                                        })
                                    progress = {
                                        "status": "failed",
                                        "current_stage": stage if stage is not None else progress.get("current_stage", 1),
                                        "elapsed_seconds": elapsed,
                                        "error": error or activity or "Unknown error",
                                        "activities": activities,
                                    }
                                active_session["progress"] = progress
                                self._write_state(active_session=active_session)

                            try:
                                session_result = self.session_engines[sym].execute_cycle(
                                    situation_brief=result.situation_brief,
                                    progress_callback=_sniper_progress,
                                )

                                logging.getLogger("src.infrastructure.binance.client").setLevel(logging.CRITICAL)

                                if self.trade_enabled and self.executor and session_result and "error" not in session_result:
                                    self._attempt_trade_execution(sym, session_result)

                                # Outcome-aware cooldown: directional sessions always get
                                # full cooldown regardless of trade_enabled or confidence
                                # level.  FAILED sessions get a short fixed backoff instead
                                # of being lumped into NEUTRAL (which implies valid analysis).
                                if "error" in session_result:
                                    trigger_type = "FAILED"
                                else:
                                    opinion = (
                                        session_result.get("final_decision", {}).get("opinion", "NEUTRAL")
                                        if session_result else "NEUTRAL"
                                    )
                                    trigger_type = (
                                        "TRADED" if opinion in ("BULLISH", "BEARISH")
                                        else "NEUTRAL"
                                    )
                            finally:
                                # ── Always clear active_session, even if execute_cycle raises ──
                                self._write_state(active_session=None)

                            logger.info(f"[{sym}] session complete — returning to monitoring")
                    elif has_active:
                        trigger_type = "ACTIVE_POSITION"
                        logger.info(
                            f"[{sym}] active trade ({self.trade_states[sym]['direction']}) | "
                            f"skipping AI session — Guardian manages")

                    # Always record cooldown, even if execute_cycle raised (circuit breaker).
                    # Without this, _last_trigger_time stays None/stale and cooldown is
                    # permanently disabled until the next restart.
                    try:
                        self.triggers[sym].set_triggered(result, trigger_type)
                    except Exception as cd_err:
                        logger.error(f"[{sym}] set_triggered failed | error={cd_err}")

                # ── 4. HOUSEKEEPING ──
                if metrics:
                    self.prev_metrics = metrics

            except KeyboardInterrupt:
                logger.warning("terminated by user")
                break
            except Exception as e:
                logger.error(f"loop failure | error={e}", exc_info=True)

            # Sleep until next pulse (shorter retry on empty scout).
            if metrics:
                sleep_secs = pulse_mins * 60
            else:
                sleep_secs = 60
            logger.debug(f"waiting {sleep_secs}s for next pulse")
            # Wall clock on purpose: this stamp is compared after a possible host
            # suspend, and monotonic clocks do not reliably advance while asleep.
            self._last_loop_end = time.time()
            time.sleep(sleep_secs)

    # ================================================================
    # TRADE GATE: Evaluates AI decision and triggers entry
    # ================================================================

    def _attempt_trade_execution(self, symbol: str, session_result: dict):
        """
        Evaluates session result against confidence threshold and triggers trade execution.
        Keyed by symbol for multi-symbol trade state management.
        """
        try:
            final_decision = session_result.get('final_decision', {})
            opinion = str(final_decision.get('opinion', 'NEUTRAL')).upper()
            confidence = float(final_decision.get('confidence_score', 0))
            tactical = final_decision.get('tactical_parameters', {})

            logger.info(f"[{symbol}] evaluating session | opinion={opinion} | confidence={confidence}%")

            # Gate 1: Directional opinion required
            if opinion not in ('BULLISH', 'BEARISH'):
                logger.info(f"[{symbol}] opinion is {opinion} | no trade action")
                return

            # Gate 2: Confidence threshold
            threshold = int(self.global_cfg['binary_star']['confidence_threshold'])
            if confidence < threshold:
                logger.info(f"[{symbol}] confidence {confidence}% < threshold {threshold}% | skipping trade")
                return

            # Gate 3: Tactical parameters must be present
            entry = tactical.get('entry')
            tp = tactical.get('take_profit')
            sl = tactical.get('stop_loss')
            if not all([entry, tp, sl]):
                logger.warning(f"[{symbol}] missing tactical parameters | entry={entry} | tp={tp} | sl={sl} | skipping trade")
                return

            # Map AI opinion to executor direction
            direction = 'LONG' if opinion == 'BULLISH' else 'SHORT'

            # Extract projected holding/waiting time and entry ATR for adaptive guardian
            projected_waiting = tactical.get('projected_waiting_hours', 0)
            projected_holding = tactical.get('projected_holding_hours', 0)

            # ── Confidence guard: don't replace a higher-confidence pending OTOCO ──
            existing = self.trade_states.get(symbol, {})
            existing_conf = existing.get("confidence_score", 0)
            if existing_conf > confidence:
                logger.info(
                    f"[{symbol}] keeping existing OTOCO | "
                    f"existing_confidence={existing_conf}% > new={confidence}%"
                )
                return

            logger.info(f"[{symbol}] ALL GATES PASSED | executing {direction} | "
                        f"confidence={confidence}% | entry={entry} | tp={tp} | sl={sl} | "
                        f"wait={projected_waiting}h | hold={projected_holding}h")

            result = self.executor.sync_with_opinion(
                symbol=symbol,
                opinion_direction=direction,
                entry_price=float(entry),
                tp_price=float(tp),
                sl_price=float(sl)
            )

            # Update trade state for Guardian tracking
            if result == _EMERGENCY_CLOSED_SENTINEL:
                self.trade_states.pop(symbol, None)
                logger.warning(f"[{symbol}] emergency-closed by executor (OCO re-place failure) | trade state cleared")
            elif isinstance(result, dict):
                # _optimize_same_direction returned state update — merge into existing trade_state
                existing = self.trade_states.get(symbol, {})
                existing.update(result)
                self.trade_states[symbol] = existing
                logger.info(f"[{symbol}] trade_state updated from optimize | {existing}")
            elif isinstance(result, int) and result > 0:
                self.trade_states[symbol] = {
                    "direction": direction,
                    "entry_price": float(entry),
                    "tp_price": float(tp),
                    "sl_price": float(sl),
                    "otoco_placed_at": datetime.now(timezone.utc),
                    "projected_waiting_hours": float(projected_waiting),
                    "projected_holding_hours": float(projected_holding),
                    "confidence_score": confidence,
                }
                logger.info(f"[{symbol}] trade state updated | order={result}")
            else:
                if not self.trade_states.get(symbol, {}).get("direction"):
                    logger.info(f"[{symbol}] no entry order placed | no active trade state")

        except Exception as e:
            logger.error(f"[{symbol}] trade execution failed | error={e}", exc_info=True)

    # ================================================================
    # GUARDIAN: Position protection every pulse
    # ================================================================

    def _guardian_check(self, symbol: str) -> dict | None:
        """Delegates to MarginOrderExecutor.guardian_check() and updates trade_states[symbol].

        Tracks partial TP level in memory (not persisted to trade_state).
        Detects manual qty changes and re-finds level from exchange state.
        """
        try:
            # Reset pulse-local qty trace for this symbol
            self.executor.init_trace(symbol)

            logger.debug(f"[{symbol}] checking position state")

            trade_state = self.trade_states.get(symbol, {})

            # Detect qty changes that invalidate level memory
            pos = self.executor.client.get_symbol_position(symbol)
            net_qty = abs(pos.net_qty) if pos else 0.0
            last_qty = self._symbol_last_qty.get(symbol, 0.0)
            if net_qty > 1e-8 and abs(net_qty - last_qty) > 1e-8:
                # Qty changed: level may be stale → reset
                self._symbol_level.pop(symbol, None)
            self._symbol_last_qty[symbol] = net_qty

            # Determine current level
            next_level = self._symbol_level.get(symbol)
            if next_level is None and trade_state.get("direction"):
                # Level uninitialized: find from exchange, sync SL, skip TP
                next_level = self.executor.find_level_and_sync_sl(
                    symbol, trade_state
                )
                self._symbol_level[symbol] = next_level
                logger.info(f"[{symbol}] level initialized | next_level={next_level}")

            # Guardian check with known level (default 0 = start from L1)
            updated_state, new_level = self.executor.guardian_check(
                symbol, trade_state, current_level=next_level if next_level is not None else 0
            )

            # Update level if partial TP advanced it
            if new_level is not None and new_level != next_level:
                self._symbol_level[symbol] = new_level

            if not updated_state:
                if trade_state:
                    logger.info(f"[{symbol}] trade state cleared (position closed or entry expired)")
                    self.trade_states.pop(symbol, None)
                    self._symbol_level.pop(symbol, None)
                    self._symbol_last_qty.pop(symbol, None)
                    # Reset cooldown so a fresh signal can fire immediately —
                    # bot has no skin in the game. Emergency close paths
                    # (EMERGENCY_CLOSED_SENTINEL) do not go through here.
                    if symbol in self.triggers:
                        self.triggers[symbol].last_trigger_time = None
                        self.triggers[symbol].cooldown_active = False
                        logger.info(f"[{symbol}] cooldown reset (trade cleared)")
            elif updated_state != trade_state:
                self.trade_states[symbol] = updated_state

            # Return guardian snapshot for heartbeat.
            # Re-fetches orders post-guardian so the snapshot reflects any
            # OCO modifications (cancel/re-place) from this pulse.
            try:
                current_price = self.executor.client.get_ticker_price(symbol)
            except Exception:
                current_price = None
            try:
                # Use updated_state (reconstructed by guardian_check) when available
                ts = updated_state if updated_state else trade_state
                entry_price = ts.get("entry_price") or trade_state.get("entry_price")
                # Fallback to exchange avg entry for manual/restored positions
                pos_qty = pos.net_qty if pos else 0.0
                if entry_price is None and abs(pos_qty) > 1e-8:
                    try:
                        entry_price = self.executor.client.get_avg_entry_price(symbol, pos_qty)
                    except Exception:
                        pass
                orders = self.executor.client.get_active_orders(symbol)
                if entry_price is None and orders:
                    # PENDING: no position yet — entry price from unfilled LIMIT order
                    for o in orders:
                        if o.type == "LIMIT" and o.price > 0:
                            entry_price = o.price
                            logger.info(f"[{symbol}] entry price from pending LIMIT order | price={entry_price}")
                            break
                # ── Live OCO prices from exchange orders ──
                # trade_state cache can be stale (reconstruction drops keys,
                # session execution races with guardian). Prefer exchange.
                direction = ts.get("direction")
                # Fallback: derive direction from position when trade_state
                # lost it (e.g. _optimize_same_direction returns {tp, sl} without direction)
                if not direction:
                    if pos_qty > 1e-8:
                        direction = "LONG"
                    elif pos_qty < -1e-8:
                        direction = "SHORT"
                if direction and orders:
                    exit_side = self.executor._exit_side(direction)
                    live_tp, live_sl = self.executor._extract_oco_prices(orders, exit_side)
                else:
                    live_tp, live_sl = 0.0, 0.0

                cached_tp = ts.get("tp_price")
                cached_sl = ts.get("sl_price")
                tp = live_tp if live_tp > 0 else (cached_tp or 0.0)
                sl = live_sl if live_sl > 0 else (cached_sl or 0.0)
                if live_tp > 0 and cached_tp and abs(live_tp - cached_tp) > 1e-6:
                    logger.warning(
                        f"[{symbol}] tp mismatch | exchange={live_tp} cache={cached_tp}"
                    )
                if live_sl > 0 and cached_sl and abs(live_sl - cached_sl) > 1e-6:
                    logger.warning(
                        f"[{symbol}] sl mismatch | exchange={live_sl} cache={cached_sl}"
                    )
                return {
                    "net_qty": pos_qty,
                    "active_orders": len(orders),
                    "entry_price": entry_price,
                    "tp_price": tp,
                    "sl_price": sl,
                    "current_price": current_price,
                }
            except Exception as e:
                logger.warning(f"[{symbol}] heartbeat snapshot failed | error={e}")
                return {"net_qty": pos.net_qty if pos else 0.0, "active_orders": 0}

        except Exception as e:
            logger.error(f"[{symbol}] guardian check failed | error={e}", exc_info=True)
            return None

    # ── Persistence ───────────────────────────────────────────────────────

    def _read_state(self) -> dict:
        """Read .sniper_state.json, returning empty dict on any failure."""
        try:
            if os.path.exists(self._state_path):
                with open(self._state_path, 'r') as f:
                    return json.load(f)
        except Exception:
            pass
        return {}

    def _write_state(self, **kwargs):
        """Atomically update .sniper_state.json with given key-value pairs.

        Reads current state, merges kwargs, writes atomically via tmp+rename.
        Used for: pulse timestamp (every pulse), active_session lifecycle.
        """
        try:
            state = self._read_state()
            state.update(kwargs)
            tmp = self._state_path + ".tmp"
            with open(tmp, 'w') as f:
                json.dump(state, f, default=str, indent=2)
            os.replace(tmp, self._state_path)
        except Exception as e:
            logger.warning(f"state write failed | error={e}")

    def _write_pulse(self, guardian_data: dict[str, dict] | None,
                     symbol_results: dict, triggered_syms: set):
        """Write .sniper_pulse.json — guardian state + signal diagnostics.

        Guardian data comes from the pre-collected guardian_data dict
        (no extra API calls). Signal data is extracted from trigger
        evaluation results. Single atomic write per pulse.
        """
        try:
            symbols_data = {}
            for sym in self.symbols:
                # ── Guardian fields ──
                gs = (guardian_data or {}).get(sym)
                entry = dict(gs) if gs else {"net_qty": 0.0, "active_orders": 0}

                trigger = self.triggers.get(sym)
                cooldown_active = trigger.cooldown_active if trigger else False

                # ── Signal fields ──
                result = symbol_results.get(sym)
                if result:
                    active_types = {sig.sub_type for sig in result.active_signals}
                    sig_by_type = {sig.sub_type: sig for sig in result.signals}

                    all_signals = []
                    for sub_type in self._SIGNAL_TYPES:
                        sig = sig_by_type.get(sub_type)
                        if sig:
                            all_signals.append({
                                "type": sig.sub_type,
                                "score": round(sig.weighted_score, 2),
                                "strength": round(sig.strength, 2),
                                "direction": sig.direction.value,
                                "is_active": sig.sub_type in active_types,
                                # Provenance: signals sharing a source are not
                                # independent confirmations (see trigger.py).
                                "source": sig.source,
                            })
                        else:
                            all_signals.append({
                                "type": sub_type,
                                "score": 0,
                                "strength": 0,
                                "direction": "NEUTRAL",
                                "is_active": False,
                                "source": SIGNAL_SOURCES.get(sub_type, DEFAULT_SIGNAL_SOURCE),
                            })

                    cooldown_total_s = int(result.cooldown_minutes * 60)
                    if cooldown_active and trigger and trigger.last_trigger_time:
                        elapsed_cd = (datetime.now(timezone.utc) - trigger.last_trigger_time).total_seconds()
                        cooldown_remaining = max(0, int(cooldown_total_s - elapsed_cd))
                    else:
                        cooldown_remaining = cooldown_total_s

                    # Independent information sources behind the dominant
                    # direction — 10 detectors reading one order-flow number are
                    # one observation.  Surfaced so the UI can stop implying
                    # that a long signal strip means many independent votes.
                    # Uses the same helper, list and direction as the pre-AI
                    # gate, so the panel cannot disagree with the gate.
                    _active_src = independent_sources(
                        result.signals, result.confluence_direction)

                    entry.update({
                        "triggered": sym in triggered_syms,
                        "sources": _active_src,
                        "confluence_score": round(result.confluence_score, 2),
                        "threshold": round(trigger.engine.effective_threshold, 2),
                        "direction": result.confluence_direction.value,
                        "signals": all_signals,
                        "cooldown_active": cooldown_active,
                        "cooldown_remaining_seconds": cooldown_remaining,
                        # Why this pulse did (not) wake — "PASS" | "FAIL" | "SKIPPED"
                        "gate_result": getattr(result, "gate_result", "SKIPPED"),
                        "gate_reason": getattr(result, "gate_reason", ""),
                    })
                else:
                    # No trigger result for this symbol — fill defaults
                    if cooldown_active and trigger and trigger.last_trigger_time:
                        cd_cfg = trigger.sniper_cfg.get('signal_stack', {}).get('cooldown', {})
                        regime_mins = cd_cfg['regime_base_minutes']
                        cd_minutes = max(regime_mins.values())
                        cd_remaining = max(0, int(
                            cd_minutes * 60 -
                            (datetime.now(timezone.utc) - trigger.last_trigger_time).total_seconds()
                        ))
                    else:
                        cd_remaining = 0
                    entry.update({
                        "triggered": False,
                        "confluence_score": 0.0,
                        "sources": [],
                        "threshold": round(trigger.engine.effective_threshold, 2),
                        "direction": "NEUTRAL",
                        "signals": [{"type": t, "score": 0, "strength": 0,
                                      "direction": "NEUTRAL", "is_active": False}
                                     for t in self._SIGNAL_TYPES],
                        "cooldown_active": cooldown_active,
                        "cooldown_remaining_seconds": cd_remaining,
                        # Keep the payload contract complete even when nothing was
                        # evaluated (gap reset, or the scout returned no metrics).
                        "gate_result": "SKIPPED",
                        "gate_reason": "no evaluation this pulse (gap reset or empty metrics)",
                    })

                symbols_data[sym] = entry

            payload = {
                "pulse_at": datetime.now(timezone.utc).isoformat(),
                "symbols": symbols_data,
            }

            tmp = self._pulse_path + ".tmp"
            with open(tmp, 'w') as f:
                json.dump(payload, f, default=str, indent=2)
            os.replace(tmp, self._pulse_path)
        except Exception as e:
            logger.warning(f"pulse write failed | error={e}")

    def _write_pulse_history(self, symbol_results: dict, triggered_syms: set):
        """Append current pulse snapshot to .sniper_pulse_history.json ring buffer."""
        try:
            entry = {
                "at": datetime.now(timezone.utc).isoformat(),
                "symbols": {},
            }
            for sym in self.symbols:
                result = symbol_results.get(sym)
                trigger = self.triggers.get(sym)
                entry["symbols"][sym] = {
                    "confluence_score": round(result.confluence_score, 2) if result else 0.0,
                    "threshold": round(trigger.engine.effective_threshold, 2) if trigger and trigger.engine else 0.0,
                    "direction": result.confluence_direction.value if result else "NEUTRAL",
                }

            # Read existing, append, trim
            history = []
            try:
                with open(self._history_path, 'r') as f:
                    history = json.loads(f.read() or '[]')
            except (FileNotFoundError, json.JSONDecodeError):
                pass

            history.append(entry)
            if len(history) > self._history_max:
                history = history[-self._history_max:]

            # Atomic write (tmp + rename)
            tmp = self._history_path + ".tmp"
            with open(tmp, 'w') as f:
                json.dump(history, f, default=str, indent=2)
            os.replace(tmp, self._history_path)
        except Exception as e:
            logger.warning(f"pulse history write failed | error={e}")

def _build_arg_parser() -> argparse.ArgumentParser:
    """CLI for the daemon when invoked directly (``python -m src.cli.sniper``).

    Kept in sync with ``run.py``'s ``sniper`` subcommand, which is the documented
    entry point.  `--llm` was missing here while `--trade`'s help promised
    "Enable automated margin trading": invoking the daemon directly with `--trade`
    therefore ran in OBSERVE-ONLY and placed no orders, silently, because
    `SniperDaemon.__init__` reads `getattr(args, 'llm', False)`.
    """
    parser = argparse.ArgumentParser(description="BinaryStar Sniper Daemon")
    parser.add_argument("--symbol", type=str, required=True, help="Trading pair prefix(es), CSV for multiple (e.g. BTC,XAUT)")
    parser.add_argument("--llm", action="store_true", default=False,
                        help="Enable AI session dispatch on trigger. Without this, signals are "
                             "evaluated and logged but no LLM tokens are spent.")
    parser.add_argument("--trade", nargs='?', const=True, default=False, type=float,
                        help="Enable automated margin trading (implies --llm). Optionally specify "
                             "manual balance (e.g. --trade 1000). Without a value, uses real Binance "
                             "cross-margin balance.")
    parser.add_argument("--risk-per-trade", type=float, default=None,
                        help="Override risk_per_trade config (decimal, e.g. 0.005 = 0.5%%).")
    from src.utils.pipeline_utils import add_data_path_argument
    add_data_path_argument(parser)
    return parser


def _resolve_modes(args):
    """`--trade` implies `--llm`, matching run.py's sniper subcommand."""
    if args.trade and not args.llm:
        args.llm = True
        logger.info("--trade implies --llm | enabling AI session dispatch")
    return args


def main():
    args = _resolve_modes(_build_arg_parser().parse_args())

    if not args.path:
        args.path = "data/prod"

    # ── Singleton guard: prevent multiple daemon instances ──
    from src.utils.path_utils import resolve_project_root
    _state_path = os.path.join(resolve_project_root(), args.path, ".sniper_state.json")
    if os.path.exists(_state_path):
        try:
            with open(_state_path) as f:
                state = json.load(f)
            if state.get("running"):
                pid = state.get("pid")
                if pid:
                    try:
                        os.kill(pid, 0)  # signal 0 = existence check, no signal sent
                        logger.error(
                            "Sniper already running (PID %d, symbols=%s). "
                            "Stop it first or use the dashboard UI.",
                            pid, state.get("symbols", []),
                        )
                        sys.exit(1)
                    except OSError:
                        logger.warning("Clearing stale sniper lock for dead PID %d", pid)
        except (json.JSONDecodeError, KeyError):
            pass

    daemon = SniperDaemon(args)
    daemon.run_forever()

if __name__ == "__main__":
    main()
