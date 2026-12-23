#!/usr/bin/env python3
"""Config 校验：instruments.yaml 注册表 + strategies/<name>/overrides/*.yaml + observation.yaml。

- 校验 override 文件 schema/symbol/域/known domain 字段；
- 检查 override 引用的 symbol 是否在 instruments/legacy symbols 中（未知 symbol 警告）；
- 校验 Step 2 observation 配置（全局 + 各 profile 覆盖）；不修改任何文件。
"""
from __future__ import annotations
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))
from src.pipeline import overrides  # noqa: E402
from src.pipeline import profile as _profile  # noqa: E402
from src.pipeline.observation.config import load_observation_config, validate_observation_config  # noqa: E402
from src.pipeline.strategy_decision.config import load_decision_config  # noqa: E402
from src.pipeline.symbol_config import all_symbols, load_instruments  # noqa: E402
from src.pipeline.forecast.contract import (  # noqa: E402
    load_forecast_input_spec, load_forecast_model_profile,
    parse_forecast_input_spec, parse_forecast_model_profile,
)


def main() -> int:
    errors = []; warnings = []
    universe = set(all_symbols())
    reg = load_instruments()
    print(f"instruments: {len(reg)} symbols {sorted(reg)}; universe={sorted(universe)}")
    for strat in overrides.list_configured_strategies():
        for sym in overrides.known_override_symbols(strat):
            try:
                overrides.load_override_doc(strat, sym)
            except Exception as e:  # noqa: BLE001
                errors.append(f"{strat}/overrides/{sym}.yaml: {e}"); continue
            if sym not in universe:
                warnings.append(f"{strat}/overrides/{sym}.yaml: symbol {sym} 不在 instruments/legacy 中（orphan/未知）")
        if overrides.default_override_path(strat).is_file():
            try:
                overrides.load_override_doc(strat, "default", default=True)
            except Exception as e:  # noqa: BLE001
                errors.append(f"{strat}/overrides/default.yaml: {e}")
    # Step 1 cross assets 注册校验
    import yaml
    sys_cfg = yaml.safe_load((ROOT / "config" / "system.yaml").read_text(encoding="utf-8")) or {}
    cross_assets = [str(x).upper() for x in ((sys_cfg.get("data") or {}).get("cross_assets") or [])]
    for sym in cross_assets:
        if sym not in universe:
            errors.append(f"system.yaml data.cross_assets: {sym} 不在 instruments/legacy 中")
    if cross_assets:
        print(f"cross_assets: {cross_assets}")
    # Step 2 observation 配置：全局 + 每个 profile 覆盖
    for pid in _profile.list_profiles():
        try:
            oc = validate_observation_config(load_observation_config(profile_id=pid))
            obs_assets = [str(x).upper() for x in (oc.get("cross") or {}).get("assets") or []]
            unknown = [s for s in obs_assets if s not in universe]
            if unknown:
                errors.append(f"observation[{pid}].cross.assets 未注册: {unknown}")
            undeclared = [s for s in obs_assets if s not in set(cross_assets)]
            if undeclared:
                errors.append(f"observation[{pid}].cross.assets 未在 system.yaml data.cross_assets 声明: {undeclared}")
            print(f"observation: {pid} OK (schema={oc['schema']}, ema={oc['trend']['ema_periods']}, rsi={oc['momentum']['rsi_periods']})")
        except Exception as e:  # noqa: BLE001
            errors.append(f"observation[{pid}]: {e}")
    try:
        dc = load_decision_config(symbol="BTCUSDT")
        print(f"strategy_decision: OK (BTCUSDT -> strategy={dc['strategy']} release={dc.get('release')} read_mode={dc['read_mode']} read_support={dc.get('read_support')} exit_overlay={dc.get('exit_overlay')})")
        try:
            xc = load_decision_config(symbol="XAUTUSDT")
            print(f"strategy_decision: OK (XAUTUSDT -> strategy={xc['strategy']} release={xc.get('release')} read_mode={xc['read_mode']} exit_overlay={xc.get('exit_overlay')})")
        except Exception:
            print("strategy_decision: XAUTUSDT unbound")
        load_decision_config(path="research/step4/base/strategy_decision.vp_regime.yaml")
        print("strategy_decision: research base OK (vp_regime)")
    except Exception as e:  # noqa: BLE001
        errors.append(f"strategy_decision: {e}")
    try:
        import yaml
        for path in sorted((ROOT / "config" / "forecast_inputs").glob("*.yaml")):
            spec = parse_forecast_input_spec(yaml.safe_load(path.read_text(encoding="utf-8")) or {})
            load_forecast_input_spec(spec.id)
            print(f"forecast_input: {spec.id} OK")
        for path in sorted((ROOT / "config" / "forecast_models").glob("*.yaml")):
            profile = parse_forecast_model_profile(yaml.safe_load(path.read_text(encoding="utf-8")) or {})
            load_forecast_model_profile(profile.id)
            print(f"forecast_model: {profile.id} OK")
    except Exception as e:  # noqa: BLE001
        errors.append(f"forecast: {e}")
    for w in warnings:
        print("WARN", w)
    for e in errors:
        print("ERROR", e)
    print(f"done: errors={len(errors)} warnings={len(warnings)}")
    return 1 if errors else 0


if __name__ == "__main__":
    raise SystemExit(main())
