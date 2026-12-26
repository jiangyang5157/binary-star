"""Markdown report renderer & optional read-only LLM narrative reviewer for Evolution Layer."""
from __future__ import annotations

import json
from typing import Any, Dict, List, Optional


def _fmt_r(v: Optional[float]) -> str:
    return "—" if v is None else f"{float(v):+.3f}R"


def _fmt_pct(v: Optional[float]) -> str:
    return "—" if v is None else f"{float(v) * 100.0:.1f}%"


def _fmt_num(v: Optional[float], digits: int = 2) -> str:
    return "—" if v is None else f"{float(v):.{digits}f}"


def _render_metric_table(title: str, mapping: Dict[str, Dict[str, Any]]) -> List[str]:
    lines = [
        f"### {title}",
        "",
        "| Bucket | n | Guard | Win% | Net R | Avg R | PF | Max DD | Fee R | Avg MFE |",
        "|---|---:|---|---:|---:|---:|---:|---:|---:|---:|",
    ]
    if not mapping:
        lines.append("| *(no data)* | 0 | — | — | — | — | — | — | — | — |")
    else:
        for k, m in mapping.items():
            guard = "OK" if m.get("sufficient_sample") else "LOW_N"
            lines.append(
                f"| `{k}` | {m['n']} | {guard} | {_fmt_pct(m.get('win_rate'))} | "
                f"{_fmt_r(m.get('net_r'))} | {_fmt_r(m.get('avg_r'))} | {_fmt_num(m.get('pf'))} | "
                f"{_fmt_num(m.get('max_dd_r'))}R | {_fmt_num(m.get('fee_r'), 3)} | {_fmt_num(m.get('avg_mfe_r'))}R |"
            )
    lines.append("")
    return lines


def render_markdown_report(
    snapshot: Dict[str, Any],
    proposals: List[Dict[str, Any]],
    *,
    llm_review: Optional[str] = None,
) -> str:
    """Render a crisp, mobile-friendly Markdown Evolution Report."""
    s = snapshot["summary"]
    al = s["actual_live"]
    ap = s["actual_paper"]
    cf = s["llm_counterfactual"]
    fp = snapshot["active_fingerprint"]
    leak = snapshot["execution_leak"]
    ex_cf = snapshot["exit_diagnostics"]["llm_counterfactual"]
    ex_al = snapshot["exit_diagnostics"]["actual_live"]
    opp = snapshot["opportunity_cost"]
    gt = opp["gate_telemetry"]

    window_lbl = "All history" if not snapshot.get("window_days") else f"Last {snapshot['window_days']}d"
    al_usdt = "—" if al["net_usdt"] is None else f"${al['net_usdt']:+.2f}"
    ap_usdt = "—" if ap["net_usdt"] is None else f"${ap['net_usdt']:+.2f}"
    lines: List[str] = [
        f"# BinaryStar Evolution Report — `{snapshot['cycle_id']}`",
        "",
        f"- **Generated**: `{snapshot['created_at']}`",
        f"- **Window**: {window_lbl} · **Symbols**: `{', '.join(snapshot['symbols'])}`",
        f"- **Active Config Generation**: `{fp['gen_id']}` (model=`{fp.get('model')}`, prompt=`{fp.get('prompt_id')}`)",
        f"- **Sample-Size Guard**: slices with `n < {snapshot['min_sample_n']}` are flagged `LOW_N` (`INSUFFICIENT_SAMPLE` — do not tune blindly).",
        "",
        "---",
        "",
        "## 1. Executive Scorecard",
        "",
        "| Track | n | Guard | Win% | Net R | Net $ | PF | Max DD | Fee R | One-Shot% |",
        "|---|---:|---|---:|---:|---:|---:|---:|---:|---:|",
        f"| **Actual — Live** | {al['n']} | {'OK' if al['sufficient_sample'] else 'LOW_N'} | {_fmt_pct(al['win_rate'])} | {_fmt_r(al['net_r'])} | {al_usdt} | {_fmt_num(al['pf'])} | {_fmt_num(al['max_dd_r'])}R | {_fmt_num(al['fee_r'], 3)} | {_fmt_pct(al['one_shot_rate'])} |",
        f"| **Actual — Paper** | {ap['n']} | {'OK' if ap['sufficient_sample'] else 'LOW_N'} | {_fmt_pct(ap['win_rate'])} | {_fmt_r(ap['net_r'])} | {ap_usdt} | {_fmt_num(ap['pf'])} | {_fmt_num(ap['max_dd_r'])}R | {_fmt_num(ap['fee_r'], 3)} | {_fmt_pct(ap['one_shot_rate'])} |",
        f"| **LLM Counterfactual** | {cf['n']} | {'OK' if cf['sufficient_sample'] else 'LOW_N'} | {_fmt_pct(cf['win_rate'])} | {_fmt_r(cf['net_r'])} | — | {_fmt_num(cf['pf'])} | {_fmt_num(cf['max_dd_r'])}R | {_fmt_num(cf['fee_r'], 3)} | {_fmt_pct(cf['one_shot_rate'])} |",
        "",
        f"- **LLM Runs**: `{s['llm_runs_ok']}` ok / `{s['llm_runs_total']}` total — `HOLD={s['hold_n']}` ({_fmt_pct(s['hold_rate'])}), `LIMIT={s['limit_n']}`, `MARKET={s['market_n']}`, `Hard Guard blocked={s['hard_guard_blocked_n']}`.",
        "",
    ]

    # Generation comparison
    gen_cf = (snapshot.get("by_generation") or {}).get("llm_counterfactual") or {}
    if gen_cf:
        lines.extend(_render_metric_table("Config Generation Comparison (Counterfactual)", gen_cf))

    # 7-Dim Attribution
    lines.extend([
        f"## 2. Multi-Dimensional Attribution (Source: `{snapshot['primary_attribution_source']}`)",
        "",
    ])
    attr = snapshot.get("attribution") or {}
    for title, key in [
        ("By Symbol", "symbol"),
        ("By Light Gate Trigger", "gate_trigger"),
        ("By Order Type", "order_type"),
        ("By Side", "side"),
        ("By Regime", "regime"),
        ("By UTC Session", "session_utc"),
        ("By Confidence Bucket", "confidence_bucket"),
    ]:
        lines.extend(_render_metric_table(title, attr.get(key) or {}))

    # Execution Leak
    mi = leak["manual_interventions"]
    cr_map = leak.get("actual_cancel_reasons") or {}
    cr_txt = " · reasons: " + ", ".join(f"`{k}={v}`" for k, v in cr_map.items()) if cr_map else ""
    lines.extend([
        "## 3. Execution Leak (Actual vs Counterfactual on Same Decision)",
        "",
        f"- **Paired decisions**: `{leak['paired_count']}` ({'OK' if leak['sufficient_sample'] else 'LOW_N'})",
        f"- **Actual vs Counterfactual Net R**: `{_fmt_r(leak['total_actual_r'])}` vs `{_fmt_r(leak['total_counterfactual_r'])}` → **Total Leak `{_fmt_r(leak['total_leak_r'])}`** (avg `{_fmt_r(leak['avg_leak_r'])}`)",
        f"- **Avg Entry Slippage**: `{_fmt_r(leak['avg_entry_slippage_r'])}` (positive = price improvement) · **Avg Fee Delta**: `{_fmt_r(leak['avg_fee_delta_r'])}`",
        f"- **Manual Closes**: `{mi['count']}` trades — Net impact vs letting strategy run: **`{_fmt_r(mi['net_delta_vs_hold_to_end_r'])}`** (helped `{mi['helped_count']}`, hurt `{mi['hurt_count']}`)",
        f"- **Live Order Mix**: `{leak['live_limit_orders']}` LIMIT / `{leak['live_market_orders']}` MARKET emitted",
        f"- **Actual LIMIT Fill Rate**: `{_fmt_pct(leak.get('actual_limit_fill_rate'))}` (`{leak.get('actual_limit_fills', 0)}` filled / `{leak.get('actual_limit_no_fill', 0)}` cancelled `no_fill`{cr_txt})",
        f"- **Counterfactual LIMIT Fill Rate**: `{_fmt_pct(leak.get('counterfactual_limit_fill_rate'))}` (`{leak.get('counterfactual_limit_filled', 0)}` filled / `{leak.get('counterfactual_limit_no_fill', 0)}` expired `no_fill`)",
        "",
    ])

    # MFE / MAE & Exit Diagnostics
    sl_cf = ex_cf["sl_analysis"]
    la_cf = ex_cf["limit_fill_age"]
    lines.extend([
        "## 4. MFE / MAE & Exit Diagnostics",
        "",
        f"- **Counterfactual (`n={ex_cf['n_trades']}`)**: Avg MFE `{_fmt_num(ex_cf['avg_mfe_r'])}R` (median `{_fmt_num(ex_cf['median_mfe_r'])}R`) · Avg MAE `{_fmt_num(ex_cf['avg_mae_r'])}R` · Profit Capture `{_fmt_pct(ex_cf['avg_capture_ratio'])}`",
        f"- **SL Forensics (`n={sl_cf['sl_total']}`)**: Reached `>=0.8R` before SL `{_fmt_pct(sl_cf['sl_reached_0_8r_pct'])}` · Reached `>=1.0R` `{_fmt_pct(sl_cf['sl_reached_1_0r_pct'])}` · Wrong from start (`MFE < 0.3R`) `{_fmt_pct(sl_cf['sl_immediate_wrong_pct'])}`",
        f"- **LIMIT Fill-Age Decay**: `<=12h` (`n={la_cf['fresh_le_12h']['n']}`, Net `{_fmt_r(la_cf['fresh_le_12h']['net_r'])}`) · `12–24h` (`n={la_cf['mid_12h_to_24h']['n']}`, Net `{_fmt_r(la_cf['mid_12h_to_24h']['net_r'])}`) · `>24h` (`n={la_cf['stale_gt_24h']['n']}`, Net `{_fmt_r(la_cf['stale_gt_24h']['net_r'])}`)",
        f"- **Actual Live (`n={ex_al['n_trades']}`)**: Avg MFE `{_fmt_num(ex_al['avg_mfe_r'])}R` · Avg MAE `{_fmt_num(ex_al['avg_mae_r'])}R` · Profit Capture `{_fmt_pct(ex_al['avg_capture_ratio'])}`",
        "",
    ])

    # Opportunity Cost
    lines.extend([
        "## 5. Opportunity Cost & Anti-Survivorship Check (24h Forward Excursion)",
        "",
        f"- **LLM HOLD Runs (`n={opp['hold_evaluated']}`)**: Avg 24h max move `{_fmt_num(opp['hold_avg_fwd_24h_atr'])}×ATR` · Moves `>= 3×ATR`: `{_fmt_pct(opp['hold_missed_big_move_ge_3atr_pct'])}`",
        f"- **Hard Guard Blocked (`n={opp['hard_guard_blocked_evaluated']}`)**: Avg 24h max move `{_fmt_num(opp['hard_guard_blocked_avg_fwd_24h_atr'])}×ATR`",
        f"- **Light Gate Telemetry (`n={gt['total_events']}`)**: hits=`{gt['hits']}`, misses=`{gt['misses']}`, cooldowns=`{gt['cooldowns']}` (hit rate `{_fmt_pct(gt['hit_rate'])}`) · Misses avg 24h move `{_fmt_num(gt['miss_avg_fwd_24h_atr'])}×ATR` (`>=3×ATR`: `{_fmt_pct(gt['miss_big_move_ge_3atr_pct'])}`)",
        "",
    ])

    # Proposals
    lines.extend([
        "## 6. Structured Evolution Proposals (0-LLM A/B Verified · Human-Gated)",
        "",
    ])
    if not proposals:
        lines.append("_No YAML config proposals beat baseline by the minimum improvement threshold right now. Hold steady and gather more live data._")
        lines.append("")
    else:
        for p in proposals:
            ab = p.get("ab_proof") or {}
            b, c = ab.get("baseline") or {}, ab.get("candidate") or {}
            badge = "READY TO APPLY" if p["status"] == "ready" else "ADVISORY (LOW SAMPLE)"
            lines.extend([
                f"### [{badge}] `{p['id']}` ({p['layer']}) — {p['title']}",
                "",
                f"- **Rationale**: {p['rationale']}",
                f"- **Target**: `{p['target_file']}` · **Sample**: `n={p['sample_n']}` (guard: `{p['min_sample_n']}`)",
                f"- **0-LLM A/B Proof**: Net R `{_fmt_r(b.get('net_r'))} -> {_fmt_r(c.get('net_r'))}` (**`{_fmt_r(ab.get('delta_net_r'))}`**) · Win% `{_fmt_pct(b.get('win_rate'))} -> {_fmt_pct(c.get('win_rate'))}` · Max DD `{_fmt_num(b.get('max_dd_r'))}R -> {_fmt_num(c.get('max_dd_r'))}R` · Improved: `{', '.join(ab.get('symbols_improved') or []) or '—'}`",
                "- **Exact YAML Patch**:",
            ])
            for pt in p.get("patches") or []:
                lines.append(f"  - `{pt['path']}`: `{pt['before']}` → `{pt['after']}`")
            flag = "" if p["status"] == "ready" else " --force-low-sample"
            lines.extend([
                f"- **Preview**: `python3 scripts/evolution_apply.py {snapshot['cycle_id']} {p['id']}{flag}`",
                f"- **Apply**: `python3 scripts/evolution_apply.py {snapshot['cycle_id']} {p['id']}{flag} --execute`",
                "",
            ])

    if llm_review:
        lines.extend([
            "---",
            "",
            "## 7. Read-Only LLM Quant Reviewer Notes",
            "",
            llm_review.strip(),
            "",
        ])

    return "\n".join(lines)


def generate_readonly_llm_review(snapshot: Dict[str, Any], proposals: List[Dict[str, Any]]) -> str:
    """Optional read-only narrative review from the configured LLM (zero write authority)."""
    from src.pipeline.llm_strategy.client import call_llm
    from src.pipeline.llm_strategy.contract import load_llm_strategy_config

    compact = {
        "cycle_id": snapshot["cycle_id"],
        "min_sample_n": snapshot["min_sample_n"],
        "summary": snapshot["summary"],
        "attribution": snapshot["attribution"],
        "execution_leak": {k: v for k, v in snapshot["execution_leak"].items() if k != "paired_trades"},
        "exit_diagnostics": snapshot["exit_diagnostics"],
        "opportunity_cost": snapshot["opportunity_cost"],
        "proposals": [
            {k: p[k] for k in ("id", "layer", "status", "title", "sample_n", "ab_proof") if k in p}
            for p in proposals
        ],
    }
    sys_prompt = (
        "You are a disciplined quantitative risk & trading systems auditor. "
        "Review the JSON evolution metrics below and write a concise 5-8 bullet review covering: "
        "(1) biggest statistical edge or leak, (2) whether sample sizes are sufficient or premature, "
        "(3) execution vs counterfactual takeaways, and (4) priority next experiment under the 4-layer "
        "evolution principle (Config/Gate -> Objective Context -> Exit -> Model; never suggest ad-hoc "
        "trading rules in the strategy System Prompt). Be blunt about low sample sizes."
    )
    cfg = dict(load_llm_strategy_config())
    cfg["structured_output"] = False
    cfg["response_mime_type"] = "text/plain"
    cfg["response_format"] = None
    messages = [
        {"role": "system", "content": sys_prompt},
        {"role": "user", "content": json.dumps(compact, ensure_ascii=False)},
    ]
    res = call_llm(messages, cfg)
    return str(res.get("content") or res.get("text") or "").strip()
