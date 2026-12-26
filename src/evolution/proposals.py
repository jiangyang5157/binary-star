"""0-LLM deterministic Evolution Proposal generator & historical A/B replay verifier.

Reuses `src.execution.bar_simulator.simulate_selected()` on persisted `llm_strategy_run`
orders + `history/15m.jsonl` to produce exact before/after A/B proofs for L1 (Config/Gate/
Hard Guard/FDUSD) and L3 (One-Shot ExitPolicy) proposals in seconds with zero LLM spend.

Strict safety boundaries:
  - Only emits proposals targeting allowlisted YAML files (`config/llm_strategy.yaml`,
    `config/execution.yaml`, `config/instruments.yaml`).
  - NEVER emits patches for System Prompts (`config/prompts/*.md`) or Python code.
  - Marks proposals `status="advisory_low_sample"` whenever `sample_n < min_sample_n`.
"""
from __future__ import annotations

from dataclasses import replace
from typing import Any, Callable, Dict, List, Optional

from src.evolution.analyzer import _metrics_for_rows
from src.execution.audit_params import cost_model
from src.execution.bar_simulator import simulate_selected
from src.execution.exit_policies import OneShotExitConfig, load_one_shot_exit_config
from src.pipeline import profile as _profile
from src.pipeline.data import load_system_config
from src.pipeline.llm_strategy.light_gate import load_light_gate_config
from src.pipeline.llm_strategy.validation import load_hard_guard_config
from src.pipeline.symbol_config import load_instruments
from src.stages.llm_outcome_audit import _selected_from_llm_run
from src.store.history import interval_ms

FDUSD_ELIGIBLE = {
    "BTCUSDT": "BTCFDUSD",
    "ETHUSDT": "ETHFDUSD",
    "SOLUSDT": "SOLFDUSD",
}

GATE_TRIGGER_TO_CONFIG_KEY = {
    "near_prior_day_va": "light_gate.enable_near_prior_day_va",
    "fresh_macro_breakout": "light_gate.enable_fresh_macro_breakout",
    "fresh_macro_volume_surge": "light_gate.enable_fresh_macro_volume_surge",
    "vol_expansion": "light_gate.enable_vol_expansion",
    "positioning_extreme": "light_gate.enable_positioning_extreme",
}


def _replay_runs(
    llm_runs: List[dict],
    bars_by_sym: Dict[str, List[dict]],
    *,
    micro_ms: int,
    macro_minutes: int,
    timeout_macro_bars: int,
    one_shot_cfg: OneShotExitConfig,
    run_filter: Optional[Callable[[dict], bool]] = None,
    cost_override_fn: Optional[Callable[[str, dict, dict], dict]] = None,
    min_sample_n: int = 15,
) -> Dict[str, Any]:
    """Deterministic 0-LLM replay of persisted LLM runs under candidate config."""
    rows: List[dict] = []
    by_sym_r: Dict[str, float] = {}
    for rec in llm_runs:
        if run_filter is not None and not run_filter(rec):
            continue
        sym = str(rec.get("symbol") or "").upper()
        cutoff_ms = int(rec.get("decision_as_of_ms") or 0)
        if not sym or cutoff_ms <= 0:
            continue
        sel = _selected_from_llm_run(rec, micro_ms)
        if sel is None:
            continue
        obs_ts = int(rec.get("observation_bar_open_ms") or (cutoff_ms - micro_ms))
        cost = dict(cost_model(sym))
        if cost_override_fn is not None:
            cost = cost_override_fn(sym, sel, cost)
        sim = simulate_selected(
            sym,
            obs_ts,
            sel,
            bars_by_sym.get(sym, []),
            cost,
            timeout_macro_bars=timeout_macro_bars,
            macro_minutes=macro_minutes,
            one_shot_cfg=one_shot_cfg,
        )
        if sim.get("status") != "resolved":
            continue
        out = sim.get("outcome") or {}
        row = {
            "symbol": sym,
            "ts": obs_ts,
            "exit_ts": int(out.get("exit_ts") or obs_ts),
            "exit_reason": str(out.get("exit_reason") or "").lower(),
            "partial_done": bool(out.get("partial_done")),
            "pnl_r": float(out.get("pnl_r") or 0.0),
            "gross_r": float(out.get("gross_r") or 0.0),
            "fee_r": float(out.get("fee_r") or 0.0),
            "mfe_r": out.get("mfe_r"),
            "mae_r": out.get("mae_r"),
            "capture_ratio": out.get("capture_ratio"),
        }
        rows.append(row)
        by_sym_r[sym] = round(by_sym_r.get(sym, 0.0) + row["pnl_r"], 4)

    m = _metrics_for_rows(rows, min_sample_n=min_sample_n)
    m["by_symbol_net_r"] = by_sym_r
    return m


def _ab_summary(base: dict, cand: dict) -> Dict[str, Any]:
    def _d(k: str) -> Optional[float]:
        b, c = base.get(k), cand.get(k)
        if b is None or c is None:
            return None
        return round(float(c) - float(b), 4)

    base_syms = base.get("by_symbol_net_r") or {}
    cand_syms = cand.get("by_symbol_net_r") or {}
    improved_syms = sorted(
        s for s in set(base_syms) | set(cand_syms)
        if float(cand_syms.get(s, 0.0)) > float(base_syms.get(s, 0.0)) + 1e-6
    )
    regressed_syms = sorted(
        s for s in set(base_syms) | set(cand_syms)
        if float(cand_syms.get(s, 0.0)) < float(base_syms.get(s, 0.0)) - 1e-6
    )
    return {
        "method": "deterministic_0_llm_replay",
        "baseline": {
            "n": base["n"], "net_r": base["net_r"], "win_rate": base["win_rate"],
            "pf": base["pf"], "max_dd_r": base["max_dd_r"], "fee_r": base["fee_r"],
        },
        "candidate": {
            "n": cand["n"], "net_r": cand["net_r"], "win_rate": cand["win_rate"],
            "pf": cand["pf"], "max_dd_r": cand["max_dd_r"], "fee_r": cand["fee_r"],
        },
        "delta_net_r": _d("net_r"),
        "delta_win_rate": _d("win_rate"),
        "delta_pf": _d("pf"),
        "delta_max_dd_r": _d("max_dd_r"),
        "delta_fee_r": _d("fee_r"),
        "symbols_improved": improved_syms,
        "symbols_regressed": regressed_syms,
    }


def generate_proposals(
    snapshot: Dict[str, Any],
    cfg: Optional[dict] = None,
    *,
    min_delta_r: float = 0.5,
) -> List[Dict[str, Any]]:
    """Generate structured, 0-LLM A/B-verified YAML evolution proposals from an analysis snapshot."""
    cfg = cfg or load_system_config()
    internal = snapshot.get("_internal") or {}
    llm_runs: List[dict] = internal.get("llm_runs") or []
    bars_by_sym: Dict[str, List[dict]] = internal.get("bars_by_sym") or {}
    min_sample_n = int(snapshot.get("min_sample_n") or 15)

    prof = _profile.active_profile(cfg)
    micro_ms = interval_ms(str(prof.get("micro") or "15m"))
    macro_minutes = int(prof.get("macro_minutes") or (interval_ms(str(prof.get("macro") or "1h")) // 60_000))
    timeout_macro_bars = int(prof.get("audit_timeout_macro_bars") or 48)

    os_cfg = load_one_shot_exit_config()
    lg_cfg = load_light_gate_config()
    hg_cfg = load_hard_guard_config()
    instruments = load_instruments()

    proposals: List[Dict[str, Any]] = []
    if not llm_runs:
        return proposals

    # Baseline 0-LLM replay of all hard-guard-allowed orders
    def _base_filter(rec: dict) -> bool:
        return bool((rec.get("hard_guard") or {}).get("allowed", True))

    base = _replay_runs(
        llm_runs,
        bars_by_sym,
        micro_ms=micro_ms,
        macro_minutes=macro_minutes,
        timeout_macro_bars=timeout_macro_bars,
        one_shot_cfg=os_cfg,
        run_filter=_base_filter,
        min_sample_n=min_sample_n,
    )
    if base["n"] == 0:
        return proposals

    # ── 1. L3 One-Shot ExitPolicy Grid Search (0-LLM exact replay) ──
    best_os = None
    best_os_delta = float(min_delta_r)
    for trig in (0.85, 1.0, 1.2, 1.4):
        for pfrac in (0.60, 0.70, 0.80):
            for rtp in (1.8, 2.0, 2.5):
                if (
                    abs(trig - os_cfg.trigger_r) < 1e-6
                    and abs(pfrac - os_cfg.partial_frac) < 1e-6
                    and abs(rtp - os_cfg.min_runner_tp_r) < 1e-6
                ):
                    continue
                cand_cfg = replace(os_cfg, enabled=True, trigger_r=trig, partial_frac=pfrac, min_runner_tp_r=rtp)
                cand = _replay_runs(
                    llm_runs,
                    bars_by_sym,
                    micro_ms=micro_ms,
                    macro_minutes=macro_minutes,
                    timeout_macro_bars=timeout_macro_bars,
                    one_shot_cfg=cand_cfg,
                    run_filter=_base_filter,
                    min_sample_n=min_sample_n,
                )
                delta_r = float(cand["net_r"]) - float(base["net_r"])
                delta_dd = float(cand["max_dd_r"]) - float(base["max_dd_r"])
                if delta_r >= best_os_delta and delta_dd <= 0.25:
                    best_os_delta = delta_r
                    best_os = (cand_cfg, cand)

    if best_os is not None:
        cand_cfg, cand = best_os
        patches = []
        if abs(cand_cfg.trigger_r - os_cfg.trigger_r) > 1e-6:
            patches.append({"path": "one_shot_exit.trigger_r", "before": os_cfg.trigger_r, "after": cand_cfg.trigger_r})
        if abs(cand_cfg.partial_frac - os_cfg.partial_frac) > 1e-6:
            patches.append({"path": "one_shot_exit.partial_frac", "before": os_cfg.partial_frac, "after": cand_cfg.partial_frac})
        if abs(cand_cfg.min_runner_tp_r - os_cfg.min_runner_tp_r) > 1e-6:
            patches.append({"path": "one_shot_exit.min_runner_tp_r", "before": os_cfg.min_runner_tp_r, "after": cand_cfg.min_runner_tp_r})
        proposals.append({
            "id": "L3_one_shot_tune",
            "layer": "L3_EXIT",
            "status": "ready" if base["n"] >= min_sample_n else "advisory_low_sample",
            "title": (
                f"Tune One-Shot ExitPolicy (trigger={cand_cfg.trigger_r}R, "
                f"partial={int(round(cand_cfg.partial_frac * 100))}%, runner_tp>={cand_cfg.min_runner_tp_r}R)"
            ),
            "rationale": (
                f"0-LLM 15m replay across {base['n']} resolved LLM trades shows Net R improving "
                f"from {base['net_r']:+.3f}R to {cand['net_r']:+.3f}R ({cand['net_r'] - base['net_r']:+.3f}R) "
                f"with Max DD {base['max_dd_r']:.2f}R -> {cand['max_dd_r']:.2f}R."
            ),
            "sample_n": base["n"],
            "min_sample_n": min_sample_n,
            "target_file": "config/execution.yaml",
            "patches": patches,
            "ab_proof": _ab_summary(base, cand),
        })

    # ── 2. L1 Light Gate Negative-Expectancy Trigger Pruning (0-LLM replay) ──
    for trig, cfg_path in GATE_TRIGGER_TO_CONFIG_KEY.items():
        attr_name = cfg_path.split(".", 1)[1]
        if not bool(getattr(lg_cfg, attr_name, False)):
            continue

        def _without_only_trigger(rec: dict, _t: str = trig) -> bool:
            if not _base_filter(rec):
                return False
            reasons = list(((rec.get("light_gate") or {}).get("reasons") or ()))
            if not reasons:
                return True
            remaining = [r for r in reasons if r != _t]
            return len(remaining) > 0

        cand = _replay_runs(
            llm_runs,
            bars_by_sym,
            micro_ms=micro_ms,
            macro_minutes=macro_minutes,
            timeout_macro_bars=timeout_macro_bars,
            one_shot_cfg=os_cfg,
            run_filter=_without_only_trigger,
            min_sample_n=min_sample_n,
        )
        dropped_n = base["n"] - cand["n"]
        delta_r = float(cand["net_r"]) - float(base["net_r"])
        if dropped_n >= 3 and delta_r >= float(min_delta_r):
            proposals.append({
                "id": f"L1_disable_gate_{trig}",
                "layer": "L1_CONFIG",
                "status": "ready" if dropped_n >= min_sample_n else "advisory_low_sample",
                "title": f"Disable negative-expectancy Light Gate trigger `{trig}`",
                "rationale": (
                    f"Trades solely triggered by `{trig}` (n={dropped_n}) dragged Net R by "
                    f"{-delta_r:+.3f}R; disabling it lifts replayed Net R from {base['net_r']:+.3f}R to {cand['net_r']:+.3f}R."
                ),
                "sample_n": dropped_n,
                "min_sample_n": min_sample_n,
                "target_file": "config/llm_strategy.yaml",
                "patches": [{"path": cfg_path, "before": True, "after": False}],
                "ab_proof": _ab_summary(base, cand),
            })

    # ── 3. L1 Hard Guard Calibration (max_fee_r / min_rr_gross) ──
    for max_fee_cand in (0.18, 0.20):
        if max_fee_cand >= hg_cfg.max_fee_r - 1e-6:
            continue

        def _fee_filter(rec: dict, _mf: float = max_fee_cand) -> bool:
            if not _base_filter(rec):
                return False
            fr = (rec.get("facts") or {}).get("fee_r_estimate")
            return fr is None or float(fr) <= _mf

        cand = _replay_runs(
            llm_runs, bars_by_sym,
            micro_ms=micro_ms, macro_minutes=macro_minutes, timeout_macro_bars=timeout_macro_bars,
            one_shot_cfg=os_cfg, run_filter=_fee_filter, min_sample_n=min_sample_n,
        )
        dropped = base["n"] - cand["n"]
        delta_r = float(cand["net_r"]) - float(base["net_r"])
        if dropped >= 2 and delta_r >= float(min_delta_r):
            proposals.append({
                "id": f"L1_hard_guard_fee_{int(round(max_fee_cand * 100))}",
                "layer": "L1_CONFIG",
                "status": "ready" if base["n"] >= min_sample_n else "advisory_low_sample",
                "title": f"Tighten Hard Guard `max_fee_r` ({hg_cfg.max_fee_r} -> {max_fee_cand})",
                "rationale": (
                    f"Blocking {dropped} high-fee-drag trades (fee_r > {max_fee_cand}) lifts Net R "
                    f"by {delta_r:+.3f}R ({base['net_r']:+.3f}R -> {cand['net_r']:+.3f}R)."
                ),
                "sample_n": base["n"],
                "min_sample_n": min_sample_n,
                "target_file": "config/llm_strategy.yaml",
                "patches": [{"path": "hard_guard.max_fee_r", "before": hg_cfg.max_fee_r, "after": max_fee_cand}],
                "ab_proof": _ab_summary(base, cand),
            })
            break

    for rr_cand in (1.25, 1.5):
        if rr_cand <= hg_cfg.min_rr_gross + 1e-6:
            continue

        def _rr_filter(rec: dict, _rr: float = rr_cand) -> bool:
            if not _base_filter(rec):
                return False
            rr = (rec.get("facts") or {}).get("rr_gross")
            return rr is None or float(rr) >= _rr

        cand = _replay_runs(
            llm_runs, bars_by_sym,
            micro_ms=micro_ms, macro_minutes=macro_minutes, timeout_macro_bars=timeout_macro_bars,
            one_shot_cfg=os_cfg, run_filter=_rr_filter, min_sample_n=min_sample_n,
        )
        dropped = base["n"] - cand["n"]
        delta_r = float(cand["net_r"]) - float(base["net_r"])
        if dropped >= 2 and delta_r >= float(min_delta_r):
            proposals.append({
                "id": f"L1_hard_guard_rr_{int(round(rr_cand * 100))}",
                "layer": "L1_CONFIG",
                "status": "ready" if base["n"] >= min_sample_n else "advisory_low_sample",
                "title": f"Raise Hard Guard `min_rr_gross` ({hg_cfg.min_rr_gross} -> {rr_cand})",
                "rationale": (
                    f"Filtering {dropped} low-R:R setups (< {rr_cand}) improves replayed Net R "
                    f"by {delta_r:+.3f}R ({base['net_r']:+.3f}R -> {cand['net_r']:+.3f}R)."
                ),
                "sample_n": base["n"],
                "min_sample_n": min_sample_n,
                "target_file": "config/llm_strategy.yaml",
                "patches": [{"path": "hard_guard.min_rr_gross", "before": hg_cfg.min_rr_gross, "after": rr_cand}],
                "ab_proof": _ab_summary(base, cand),
            })
            break

    # ── 4. L1 Zero-Maker-Fee Stablecoin Routing (USDT -> FDUSD) ──
    for sym, fdusd_pair in FDUSD_ELIGIBLE.items():
        inst = instruments.get(sym)
        if not isinstance(inst, dict):
            continue
        cur_exec = str(inst.get("execution_symbol") or sym).upper()
        if cur_exec == fdusd_pair:
            continue
        sym_runs = [r for r in llm_runs if str(r.get("symbol") or "").upper() == sym]
        if not sym_runs:
            continue

        def _fdusd_cost(s: str, sel: dict, c: dict, _sym: str = sym) -> dict:
            if s != _sym:
                return c
            oi = sel.get("order_intent") or {}
            # LIMIT entry pays 0% maker; exit still pays taker (approx half total fee rate)
            if str(oi.get("order_type") or "").lower() == "limit":
                nc = dict(c)
                nc["taker_fee_rate"] = float(c.get("taker_fee_rate") or 0.00075) * 0.5
                return nc
            return c

        cand = _replay_runs(
            llm_runs, bars_by_sym,
            micro_ms=micro_ms, macro_minutes=macro_minutes, timeout_macro_bars=timeout_macro_bars,
            one_shot_cfg=os_cfg, run_filter=_base_filter, cost_override_fn=_fdusd_cost,
            min_sample_n=min_sample_n,
        )
        sym_n = sum(1 for r in sym_runs if _base_filter(r) and str((r.get("decision") or {}).get("action") or "").upper() == "LIMIT")
        delta_r = float(cand["net_r"]) - float(base["net_r"])
        if sym_n >= 3 and delta_r >= 0.15:
            cur_maker = inst.get("maker_fee_rate")
            proposals.append({
                "id": f"L1_route_{sym.lower()}_fdusd",
                "layer": "L1_CONFIG",
                "status": "ready" if sym_n >= min_sample_n else "advisory_low_sample",
                "title": f"Route `{sym}` execution to `{fdusd_pair}` (0% Maker fee)",
                "rationale": (
                    f"{sym} emitted {sym_n} LIMIT orders; routing execution to {fdusd_pair} while keeping "
                    f"USDT perpetual market data saves {delta_r:+.3f}R in round-trip fee drag."
                ),
                "sample_n": sym_n,
                "min_sample_n": min_sample_n,
                "target_file": "config/instruments.yaml",
                "patches": [
                    {"path": f"symbols.{sym}.execution_symbol", "before": cur_exec, "after": fdusd_pair},
                    {"path": f"symbols.{sym}.maker_fee_rate", "before": cur_maker, "after": 0.0},
                ],
                "ab_proof": _ab_summary(base, cand),
            })

    # Rank ready proposals first, then by delta_net_r descending
    proposals.sort(
        key=lambda p: (
            0 if p["status"] == "ready" else 1,
            -float((p.get("ab_proof") or {}).get("delta_net_r") or 0.0),
        )
    )
    return proposals
