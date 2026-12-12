#!/usr/bin/env python3
"""Validate the Phase-1 deterministic pipeline on historical observations.

Runs the PRODUCTION modules (geometry_builder + veto_chain) over every stored
audit observation and reports how selective the new pipeline is:

  * for each (direction, template), does geometry build AND veto pass?
  * for the direction the old LLM actually chose, how many templates survive?
  * what are the dominant rejection reasons?

This is analysis/validation only — it does not trade or modify state.

Run:  python3 scripts/phase1_pipeline_validation.py
"""
from __future__ import annotations

import glob
import json
from collections import Counter, defaultdict

from src.utils.pipeline_utils import load_config
from src.config.loader import load_regime_config, load_risk_config
from src.analyzer.geometry_builder import DIRECTIONAL_TEMPLATES, build_geometry
from src.analyzer.veto_chain import apply_vetoes


def main() -> None:
    cfg = load_config()
    regime_cfg = load_regime_config(cfg)
    risk_cfg = load_risk_config(cfg)

    files = sorted(glob.glob("data/prod/**/audits/*_audit_*.json", recursive=True))
    total = 0
    skipped = 0
    any_viable = 0
    per_template = Counter()
    per_template_total = Counter()
    reject_reasons = defaultdict(Counter)
    old_dir_viable = Counter()
    old_dir_templates = Counter()

    for f in files:
        try:
            d = json.load(open(f))
        except Exception:
            skipped += 1
            continue
        session = d.get("session", {})
        obs = session.get("observation")
        if not obs:
            skipped += 1
            continue
        total += 1

        got_any = False
        old_dir = str((session.get("final_decision", {}) or {}).get("opinion", "")).upper()
        old_dir_ok = 0

        for direction in ("BULLISH", "BEARISH"):
            for template in DIRECTIONAL_TEMPLATES:
                per_template_total[template] += 1
                geom = build_geometry(direction, template, obs, regime_cfg, risk_cfg)
                if geom.geometry is None:
                    reject_reasons[template][f"geometry:{geom.reason}"] += 1
                    continue
                veto = apply_vetoes(direction, template, geom.geometry, obs, regime_cfg, risk_cfg)
                if not veto.passed:
                    reject_reasons[template][f"veto:{veto.layer}"] += 1
                    continue
                per_template[template] += 1
                got_any = True
                if direction == old_dir:
                    old_dir_ok += 1
                    old_dir_templates[template] += 1

        any_viable += int(got_any)
        if old_dir in ("BULLISH", "BEARISH"):
            old_dir_viable["has_any" if old_dir_ok > 0 else "none"] += 1

    print(f"observations: {total} (skipped {skipped})")
    print(f"at least one viable (direction,template) after veto: "
          f"{any_viable} ({any_viable/total*100:.1f}%)\n")

    print(f"{'template':<22}{'pass':>7}{'/slots':>10}{'rate':>8}  top-rejections")
    for t in DIRECTIONAL_TEMPLATES:
        n, tot = per_template[t], per_template_total[t]
        rate = n / tot * 100 if tot else 0
        top = ", ".join(f"{k}:{v}" for k, v in reject_reasons[t].most_common(3))
        print(f"{t:<22}{n:>7}{tot:>10}{rate:>7.1f}%  {top}")

    print("\nold-direction still viable:")
    for k, v in old_dir_viable.items():
        print(f"  {k}: {v}")
    if old_dir_templates:
        print("  templates that pass in the old direction:",
              dict(old_dir_templates.most_common()))


if __name__ == "__main__":
    main()
