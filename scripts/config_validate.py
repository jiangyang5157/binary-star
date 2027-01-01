#!/usr/bin/env python3
"""Config validation: instruments.yaml, system.yaml, observation.yaml, llm_strategy.yaml, execution.yaml, forecasts."""
from __future__ import annotations

import sys
from pathlib import Path
import yaml

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from src.execution.exit_policies import load_one_shot_exit_config  # noqa: E402
from src.pipeline import profile as _profile  # noqa: E402
from src.pipeline.forecast.contract import (  # noqa: E402
    load_forecast_input_spec,
    load_forecast_model_profile,
    parse_forecast_input_spec,
    parse_forecast_model_profile,
    standard_forecast_spec_ids,
)
from src.pipeline.forecast.view import supported_symbols  # noqa: E402
from src.pipeline.llm_strategy.light_gate import load_light_gate_config  # noqa: E402
from src.pipeline.llm_strategy.runner import load_llm_strategy_config  # noqa: E402
from src.pipeline.llm_strategy.validation import load_hard_guard_config  # noqa: E402
from src.pipeline.observation.config import load_observation_config, validate_observation_config  # noqa: E402
from src.pipeline.symbol_config import (  # noqa: E402
    all_symbols,
    execution_symbol_for,
    load_instruments,
    max_stablecoin_depeg_pct_for,
)


def main() -> int:
    errors: list[str] = []
    warnings: list[str] = []

    universe = set(all_symbols())
    reg = load_instruments()
    print(f"instruments: {len(reg)} symbols {sorted(reg)}; universe={sorted(universe)}")
    for sym, spec in sorted(reg.items()):
        try:
            exec_sym = execution_symbol_for(sym)
            max_depeg_pct_for = max_stablecoin_depeg_pct_for(sym)
            if spec.get("maker_fee_rate") is not None and float(spec["maker_fee_rate"]) < 0:
                errors.append(f"instruments.yaml {sym}: maker_fee_rate must be >= 0")
            if spec.get("taker_fee_rate") is not None and float(spec["taker_fee_rate"]) < 0:
                errors.append(f"instruments.yaml {sym}: taker_fee_rate must be >= 0")
            if exec_sym != sym:
                print(f"execution_mapping: {sym} -> {exec_sym} (max_depeg={max_depeg_pct_for}%)")
        except Exception as e:  # noqa: BLE001
            errors.append(f"instruments.yaml {sym}: {e}")

    # Step 1 cross assets registration
    sys_cfg = yaml.safe_load((ROOT / "config" / "system.yaml").read_text(encoding="utf-8")) or {}
    cross_assets = [str(x).upper() for x in ((sys_cfg.get("data") or {}).get("cross_assets") or [])]
    for sym in cross_assets:
        if sym not in universe:
            errors.append(f"system.yaml data.cross_assets: {sym} not registered in instruments")
    if cross_assets:
        print(f"cross_assets: {cross_assets}")

    # Step 2 observation config: global + each profile override
    for pid in _profile.list_profiles():
        try:
            oc = validate_observation_config(load_observation_config(profile_id=pid))
            obs_assets = [str(x).upper() for x in (oc.get("cross") or {}).get("assets") or []]
            unknown = [s for s in obs_assets if s not in universe]
            if unknown:
                errors.append(f"observation[{pid}].cross.assets unregistered: {unknown}")
            undeclared = [s for s in obs_assets if s not in set(cross_assets)]
            if undeclared:
                errors.append(f"observation[{pid}].cross.assets undeclared in system.yaml: {undeclared}")
            print(f"observation: {pid} OK (schema={oc['schema']}, ema={oc['trend']['ema_periods']}, rsi={oc['momentum']['rsi_periods']})")
        except Exception as e:  # noqa: BLE001
            errors.append(f"observation[{pid}]: {e}")

    # Active LLM Strategy + Light Gate + One-Shot ExitPolicy validation
    try:
        from src.pipeline.llm_strategy.contract import normalize_decision_posture
        from src.pipeline.llm_strategy.input import normalize_payload_profile
        llm_cfg = load_llm_strategy_config()
        p_prof = normalize_payload_profile(llm_cfg.get("payload_profile"))
        posture = normalize_decision_posture(llm_cfg.get("decision_posture"))
        prompt_path = ROOT / str(llm_cfg.get("prompt_path") or "")
        if not prompt_path.is_file():
            errors.append(f"llm_strategy.yaml prompt_path missing: {prompt_path}")
        else:
            fb_note = ""
            fb = llm_cfg.get("fallback")
            if fb is not None:
                if not isinstance(fb, dict):
                    errors.append("llm_strategy.yaml fallback must be a mapping")
                elif bool(fb.get("enabled")):
                    fb_prov = str(fb.get("provider") or "").strip().lower()
                    fb_model = str(fb.get("model") or "").strip()
                    if fb_prov not in ("gemini", "deepseek"):
                        errors.append(f"llm_strategy.yaml fallback.provider invalid: {fb_prov!r}")
                    if not fb_model:
                        errors.append("llm_strategy.yaml fallback.model must be non-empty")
                    if fb_prov == str(llm_cfg.get("provider") or "").strip().lower():
                        errors.append("llm_strategy.yaml fallback.provider must differ from primary provider")
                    fb_note = f" fallback={fb_prov}/{fb_model}"
            print(
                f"llm_strategy: OK (provider={llm_cfg.get('provider')} model={llm_cfg.get('model')} "
                f"prompt={llm_cfg.get('prompt_id')} posture={posture} payload={p_prof} temp={llm_cfg.get('temperature')} "
                f"thinking={llm_cfg.get('thinking')}/{llm_cfg.get('reasoning_effort')}{fb_note})"
            )
        lg = load_light_gate_config()
        hg = load_hard_guard_config()
        print(
            f"light_gate: OK (min_atr={lg.min_micro_atr_pct} "
            f"cooldown={lg.cooldown_macro_bars}x/{lg.hold_cooldown_macro_bars}x macro "
            f"bypass={lg.hold_fresh_event_bypass})"
        )
        print(
            f"hard_guard: OK (max_fee_r={hg.max_fee_r} min_rr_gross={hg.min_rr_gross} "
            f"min_rr_net={hg.min_rr_net} max_stop={hg.max_stop_distance_pct}% "
            f"max_limit={hg.max_limit_distance_pct}% market_ttl={hg.max_market_age_seconds}s "
            f"limit_valid={hg.max_limit_valid_macro_bars}x macro)"
        )
    except Exception as e:  # noqa: BLE001
        errors.append(f"llm_strategy: {e}")

    try:
        from src.execution.exit_policies import load_cancel_pending_on_tp_hit, load_heartbeat_config
        os_cfg = load_one_shot_exit_config()
        cancel_tp = load_cancel_pending_on_tp_hit()
        hb_cfg = load_heartbeat_config()
        print(
            f"execution_exit: OK (one_shot enabled={os_cfg.enabled} trigger={os_cfg.trigger_r}R "
            f"partial={int(round(os_cfg.partial_frac * 100))}% be=+{os_cfg.be_offset_r}R "
            f"min_runner_tp={os_cfg.min_runner_tp_r}R cancel_pending_on_tp_hit={cancel_tp} "
            f"heartbeat={hb_cfg.idle_tick_seconds:g}s/{hb_cfg.active_tick_seconds:g}s)"
        )
    except Exception as e:  # noqa: BLE001
        errors.append(f"execution.yaml: {e}")

    # Validate optional per-profile llm_strategy.yaml / execution.yaml overrides
    for pid in _profile.list_profiles():
        pdir = ROOT / "config" / "timeframes" / pid
        if (pdir / "llm_strategy.yaml").is_file():
            try:
                from src.pipeline.llm_strategy.contract import normalize_decision_posture
                pllm = load_llm_strategy_config(profile_id=pid)
                ppath = ROOT / str(pllm.get("prompt_path") or "")
                if not ppath.is_file():
                    errors.append(f"profile[{pid}] llm_strategy.yaml prompt_path missing: {ppath}")
                pposture = normalize_decision_posture(pllm.get("decision_posture"))
                load_light_gate_config(profile_id=pid)
                load_hard_guard_config(profile_id=pid)
                print(f"profile_override: {pid} llm_strategy OK (prompt={pllm.get('prompt_id')} posture={pposture})")
            except Exception as e:  # noqa: BLE001
                errors.append(f"profile[{pid}] llm_strategy.yaml: {e}")
        if (pdir / "execution.yaml").is_file():
            try:
                from src.execution.exit_policies import load_cancel_pending_on_tp_hit, load_heartbeat_config
                pos = load_one_shot_exit_config(profile_id=pid)
                load_cancel_pending_on_tp_hit(profile_id=pid)
                phb = load_heartbeat_config(profile_id=pid)
                print(
                    f"profile_override: {pid} execution OK "
                    f"(one_shot={pos.enabled} heartbeat={phb.idle_tick_seconds:g}s/{phb.active_tick_seconds:g}s)"
                )
            except Exception as e:  # noqa: BLE001
                errors.append(f"profile[{pid}] execution.yaml: {e}")

    # Forecast input & model specs + LLM universe coverage
    try:
        fc_syms = list(supported_symbols())
        missing_fc = [s for s in sorted(reg) if s not in fc_syms]
        if missing_fc:
            warnings.append(f"instruments missing forecast specs: {missing_fc}")
        for sym in sorted(reg):
            for tid, sid in sorted(standard_forecast_spec_ids(sym).items()):
                spec = load_forecast_input_spec(sid)
                if spec.target_symbol != sym:
                    errors.append(f"forecast dynamic spec {sid}: target_symbol={spec.target_symbol} != {sym}")
            print(f"forecast_templates: {sym} OK (4 dynamic 1h specs)")
        for path in sorted((ROOT / "config" / "forecast_inputs").glob("*.yaml")):
            spec = parse_forecast_input_spec(yaml.safe_load(path.read_text(encoding="utf-8")) or {})
            load_forecast_input_spec(spec.id)
            print(f"forecast_input_override: {spec.id} OK")
        for path in sorted((ROOT / "config" / "forecast_models").glob("*.yaml")):
            profile = parse_forecast_model_profile(yaml.safe_load(path.read_text(encoding="utf-8")) or {})
            load_forecast_model_profile(profile.id)
            print(f"forecast_model: {profile.id} OK")
    except Exception as e:  # noqa: BLE001
        errors.append(f"forecast: {e}")

    for w in warnings:
        print("WARN", w)
    for err in errors:
        print("ERROR", err)
    print(f"done: errors={len(errors)} warnings={len(warnings)}")
    return 1 if errors else 0


if __name__ == "__main__":
    raise SystemExit(main())
