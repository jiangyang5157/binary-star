"""Forecast contracts: data recipe, model profile, and content-addressed identities.

This module has no strategy/execution imports and never imports an ML framework.
"""
from __future__ import annotations

import hashlib
import json
from dataclasses import dataclass
from pathlib import Path
from typing import Any

import yaml

from src.store.history import interval_ms
from src.utils.path_utils import resolve_project_root

FORECAST_INPUT_SCHEMA = "forecast_input/v1"
FORECAST_SCHEMA = "forecast/v1"
FORECAST_INPUT_VERSION = "1"
FORECAST_VERSION = "1"
QUANTILE_LEVELS = (0.1, 0.2, 0.3, 0.4, 0.5, 0.6, 0.7, 0.8, 0.9)
SUPPORTED_TRANSFORMS = (
    "ln_close_v1",
    "ln_rv24_v1", "ln_rv72_v1",
    "ln_range24_v1", "ln_range72_v1",
    "up_excursion24_v1", "up_excursion72_v1",
    "down_excursion24_v1", "down_excursion72_v1",
    "ln_volume24_v1", "ln_volume72_v1",
    "taker_buy_share24_v1", "taker_buy_share72_v1",
    "trend_efficiency24_v1", "trend_efficiency72_v1",
)
ROLLING_TARGET_WINDOW_HOURS = {
    "ln_rv24_v1": 24, "ln_rv72_v1": 72,
    "ln_range24_v1": 24, "ln_range72_v1": 72,
    "up_excursion24_v1": 24, "up_excursion72_v1": 72,
    "down_excursion24_v1": 24, "down_excursion72_v1": 72,
    "ln_volume24_v1": 24, "ln_volume72_v1": 72,
    "taker_buy_share24_v1": 24, "taker_buy_share72_v1": 72,
    "trend_efficiency24_v1": 24, "trend_efficiency72_v1": 72,
}
TARGET_UNITS = {
    "ln_close_v1": "ln_price",
    "ln_rv24_v1": "ln_realized_vol_24h",
    "ln_rv72_v1": "ln_realized_vol_72h",
    "ln_range24_v1": "ln_realized_range_24h",
    "ln_range72_v1": "ln_realized_range_72h",
    "up_excursion24_v1": "ln_future_high_return_24h",
    "up_excursion72_v1": "ln_future_high_return_72h",
    "down_excursion24_v1": "ln_future_low_return_24h",
    "down_excursion72_v1": "ln_future_low_return_72h",
    "ln_volume24_v1": "ln_volume_24h",
    "ln_volume72_v1": "ln_volume_72h",
    "taker_buy_share24_v1": "taker_buy_share_24h",
    "taker_buy_share72_v1": "taker_buy_share_72h",
    "trend_efficiency24_v1": "trend_efficiency_24h",
    "trend_efficiency72_v1": "trend_efficiency_72h",
}
DISTRIBUTION_TARGET_TRANSFORMS = tuple(t for t in SUPPORTED_TRANSFORMS if t != "ln_close_v1")
SUPPORTED_PROVIDER = "local_timesfm"
SUPPORTED_BACKEND = "mlx"
USAGE_SCOPES = ("research_only",)
MAX_VARIATES = 32
PAST_KLINE_FIELDS = ("log_range", "log1p_volume", "taker_buy_share")
PAST_DERIVED_FIELDS = {
    "funding_rate": "funding_rate",
    "log_open_interest": "open_interest",
    "log_long_short_ratio": "long_short_ratio",
}
CALENDAR_FIELDS = ("hour_sin", "hour_cos", "weekday_sin", "weekday_cos")


def _hash16(*parts: Any) -> str:
    payload = json.dumps(parts, sort_keys=True, ensure_ascii=False, separators=(",", ":"))
    return hashlib.sha256(payload.encode("utf-8")).hexdigest()[:16]


def _array_hash(*arrays: Any) -> str:
    """Hash numeric arrays without relying on Python float/repr formatting."""
    import numpy as np

    h = hashlib.sha256()
    for arr in arrays:
        if arr is None:
            h.update(b"none;")
            continue
        a = np.ascontiguousarray(arr, dtype="<f4")
        h.update(f"{a.shape};".encode("ascii"))
        h.update(a.tobytes())
    return h.hexdigest()[:16]


@dataclass(frozen=True)
class ForecastInputSpec:
    id: str
    scope: tuple[str, ...]
    interval: str
    step_ms: int
    context_bars: int
    horizon_steps: int
    target_name: str
    target_symbol: str
    target_field: str
    transform: str
    past_covariates: tuple[dict, ...] = ()
    past_future_covariates: tuple[dict, ...] = ()

    def normalized(self) -> dict:
        return {
            "id": self.id, "scope": list(self.scope), "interval": self.interval,
            "context_bars": self.context_bars, "horizon_steps": self.horizon_steps,
            "target": {
                "name": self.target_name, "symbol": self.target_symbol,
                "field": self.target_field, "transform": self.transform,
            },
            "past_covariates": list(self.past_covariates),
            "past_future_covariates": list(self.past_future_covariates),
        }


@dataclass(frozen=True)
class ForecastModelProfile:
    id: str
    provider: str
    repo_id: str
    revision: str
    package_version: str
    backend: str
    dtype: str
    weights_sha256: str
    checkpoint_dir: str
    max_context: int
    quantile_levels: tuple[float, ...]
    usage_scope: str

    def normalized(self) -> dict:
        return {
            "id": self.id, "provider": self.provider, "repo_id": self.repo_id,
            "revision": self.revision, "package_version": self.package_version,
            "backend": self.backend, "dtype": self.dtype,
            "weights_sha256": self.weights_sha256,
            "max_context": self.max_context,
            "quantile_levels": list(self.quantile_levels),
            "usage_scope": self.usage_scope,
        }


def _root() -> Path:
    return Path(resolve_project_root())


def _read_yaml(path: Path) -> dict:
    if not path.is_file():
        raise FileNotFoundError(path)
    raw = yaml.safe_load(path.read_text(encoding="utf-8"))
    if not isinstance(raw, dict):
        raise ValueError(f"{path}: config must be a mapping")
    return raw


def _require(cond: bool, msg: str) -> None:
    if not cond:
        raise ValueError(msg)


def _parse_covariates(raw: Any, spec_id: str, *, past_future: bool) -> tuple[dict, ...]:
    if raw is None:
        return ()
    _require(isinstance(raw, list), f"{spec_id}: covariates must be a list")
    out = []
    names: set[str] = set()
    for item in raw:
        _require(isinstance(item, dict), f"{spec_id}: each covariate must be a mapping")
        name = str(item.get("name") or "").strip()
        _require(bool(name), f"{spec_id}: covariate name required")
        _require(name not in names, f"{spec_id}: duplicate covariate name={name}")
        names.add(name)
        source = str(item.get("source") or "")
        field = str(item.get("field") or "")
        if past_future:
            _require(source == "calendar" and field in CALENDAR_FIELDS,
                     f"{spec_id}: {name}: past_future only supports calendar.{field}")
            out.append({"name": name, "source": "calendar", "field": field})
        elif source == "kline" and field in PAST_KLINE_FIELDS:
            out.append({"name": name, "source": "kline", "field": field})
        elif source == "derived" and field in PAST_DERIVED_FIELDS:
            stale = int(item.get("max_staleness_ms") or 0)
            _require(stale > 0, f"{spec_id}: {name}: derived covariate needs max_staleness_ms")
            out.append({"name": name, "source": "derived", "field": field,
                        "max_staleness_ms": stale})
        else:
            raise ValueError(f"{spec_id}: unsupported past covariate {name}: {source}.{field}")
    return tuple(out)


def parse_forecast_input_spec(raw: dict) -> ForecastInputSpec:
    _require(raw.get("schema") == 1, "forecast_inputs: schema must be 1")
    spec_id = str(raw.get("id") or "").strip()
    _require(bool(spec_id), "forecast_inputs: id required")
    scope_raw = raw.get("scope")
    _require(isinstance(scope_raw, list) and len(scope_raw) == 1,
             f"{spec_id}: scope must contain exactly one symbol in v1")
    scope = (str(scope_raw[0]).upper(),)
    grid = raw.get("grid") or {}
    horizon = raw.get("horizon") or {}
    interval = str(grid.get("interval") or "1h")
    step_ms = interval_ms(interval)
    context_bars = int(grid.get("context_bars") or 0)
    horizon_steps = int(horizon.get("steps") or 0)
    _require(context_bars > 0, f"{spec_id}: context_bars must be positive")
    _require(horizon_steps > 0, f"{spec_id}: horizon.steps must be positive")
    targets = raw.get("targets") or []
    _require(isinstance(targets, list) and len(targets) == 1,
             f"{spec_id}: v1 supports exactly one target")
    t = targets[0] or {}
    t_name = str(t.get("name") or "").strip()
    _require(bool(t_name), f"{spec_id}: target name required")
    src = t.get("source") or {}
    t_symbol = str(src.get("symbol") or "").upper()
    t_field = str(src.get("field") or "")
    t_interval = str(src.get("interval") or interval)
    transform = str(t.get("transform") or "")
    _require(t_symbol == scope[0], f"{spec_id}: target symbol must match scope")
    _require(t_field in ("close", "ohlc"), f"{spec_id}: target field must be close or ohlc")
    _require(t_interval == interval, f"{spec_id}: target interval must match grid.interval")
    _require(transform in SUPPORTED_TRANSFORMS,
             f"{spec_id}: unsupported transform={transform}")
    past = _parse_covariates(raw.get("past_covariates"), spec_id, past_future=False)
    future = _parse_covariates(raw.get("past_future_covariates"), spec_id, past_future=True)
    all_names = [c["name"] for c in (*past, *future)]
    _require(len(all_names) == len(set(all_names)), f"{spec_id}: covariate names must be unique")
    _require(1 + len(past) + len(future) <= MAX_VARIATES,
             f"{spec_id}: target + covariates exceed {MAX_VARIATES} variates")
    return ForecastInputSpec(
        id=spec_id, scope=scope, interval=interval, step_ms=step_ms,
        context_bars=context_bars, horizon_steps=horizon_steps,
        target_name=t_name, target_symbol=t_symbol, target_field=t_field,
        transform=transform, past_covariates=past, past_future_covariates=future,
    )


def load_forecast_input_spec(spec_id: str) -> ForecastInputSpec:
    path = _root() / "config" / "forecast_inputs" / f"{spec_id}.yaml"
    spec = parse_forecast_input_spec(_read_yaml(path))
    _require(spec.id == spec_id, f"{path}: file name and id differ")
    return spec


def parse_forecast_model_profile(raw: dict) -> ForecastModelProfile:
    _require(raw.get("schema") == 1, "forecast_models: schema must be 1")
    profile_id = str(raw.get("id") or "").strip()
    _require(bool(profile_id), "forecast_models: id required")
    provider = str(raw.get("provider") or "")
    backend = str(raw.get("backend") or "")
    dtype = str(raw.get("dtype") or "")
    usage = str(raw.get("usage_scope") or "")
    _require(provider == SUPPORTED_PROVIDER, f"{profile_id}: unsupported provider={provider}")
    _require(backend == SUPPORTED_BACKEND, f"{profile_id}: unsupported backend={backend}")
    _require(dtype == "float32", f"{profile_id}: unsupported dtype={dtype}")
    _require(usage in USAGE_SCOPES, f"{profile_id}: unsupported usage_scope={usage}")
    q_raw = raw.get("quantile_levels") or []
    try:
        q = tuple(float(x) for x in q_raw)
    except (TypeError, ValueError) as exc:
        raise ValueError(f"{profile_id}: invalid quantile_levels") from exc
    _require(q == QUANTILE_LEVELS, f"{profile_id}: quantile_levels must match forecast schema")
    sha = str(raw.get("weights_sha256") or "").lower()
    _require(len(sha) == 64 and all(c in "0123456789abcdef" for c in sha),
             f"{profile_id}: weights_sha256 must be 64 hex chars")
    _require(bool(raw.get("revision")), f"{profile_id}: revision required")
    max_context = int(raw.get("max_context") or 0)
    _require(max_context > 0, f"{profile_id}: max_context must be positive")
    return ForecastModelProfile(
        id=profile_id, provider=provider, repo_id=str(raw.get("repo_id") or ""),
        revision=str(raw.get("revision")), package_version=str(raw.get("package_version") or ""),
        backend=backend, dtype=dtype, weights_sha256=sha,
        checkpoint_dir=str(raw.get("checkpoint_dir") or ""), max_context=max_context,
        quantile_levels=q, usage_scope=usage,
    )


def load_forecast_model_profile(profile_id: str) -> ForecastModelProfile:
    path = _root() / "config" / "forecast_models" / f"{profile_id}.yaml"
    profile = parse_forecast_model_profile(_read_yaml(path))
    _require(profile.id == profile_id, f"{path}: file name and id differ")
    return profile


def forecast_input_spec_hash(spec: ForecastInputSpec) -> str:
    return _hash16("forecast_input_spec", spec.normalized(), FORECAST_INPUT_VERSION)


def forecast_model_hash(profile: ForecastModelProfile) -> str:
    return _hash16("forecast_model", profile.normalized(), FORECAST_VERSION)


def forecast_input_key(spec_hash: str, ts_ms: int, cutoff_ms: int, input_hash: str) -> str:
    return _hash16("forecast_input", spec_hash, int(ts_ms), int(cutoff_ms), input_hash)


def forecast_key(input_key: str, profile_hash: str) -> str:
    return _hash16("forecast", input_key, profile_hash, FORECAST_VERSION)


def data_hash(**arrays: Any) -> str:
    """Public helper used by input/evaluation tests."""
    return _array_hash(*[arrays[k] for k in sorted(arrays)])
