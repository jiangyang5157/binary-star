"""Evolution telemetry: config generation fingerprints, attribution tags, and Light Gate log.

All telemetry writers are strictly fail-open so diagnostic logging can never disrupt
live trading.
"""
from __future__ import annotations

from datetime import datetime, timezone
import hashlib
import json
import math
from pathlib import Path
from typing import Any, Dict, List, Optional

import yaml

from src.store.paths import data_root_for
from src.utils.path_utils import resolve_project_root

GATE_EVENTS_SCHEMA = "evolution_gate_event/v1"


def _sha256_bytes(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def _hash_yaml_semantic(path: Path) -> str:
    """Hash canonical parsed YAML (insensitive to comments/whitespace) or empty marker."""
    if not path.is_file():
        return "missing"
    try:
        raw = yaml.safe_load(path.read_text(encoding="utf-8"))
        blob = json.dumps(raw, sort_keys=True, ensure_ascii=False, separators=(",", ":")).encode("utf-8")
        return _sha256_bytes(blob)[:16]
    except Exception:  # noqa: BLE001
        return _sha256_bytes(path.read_bytes())[:16]


def _hash_file_text(path: Path) -> str:
    if not path.is_file():
        return "missing"
    return _sha256_bytes(path.read_bytes())[:16]


def _hash_dict_semantic(obj: Any) -> str:
    blob = json.dumps(obj, sort_keys=True, ensure_ascii=False, separators=(",", ":")).encode("utf-8")
    return _sha256_bytes(blob)[:16]


def _load_merged_yaml(base_path: Path, override_path: Optional[Path]) -> tuple[Optional[dict], str]:
    """Load base YAML + optional timeframe override YAML and return (merged_dict, hash)."""
    if not base_path.is_file():
        return None, "missing"
    try:
        from src.utils.config_utils import deep_merge

        raw = yaml.safe_load(base_path.read_text(encoding="utf-8"))
        if isinstance(raw, dict):
            merged = dict(raw)
            if override_path is not None and override_path.is_file():
                ov = yaml.safe_load(override_path.read_text(encoding="utf-8"))
                if isinstance(ov, dict) and ov:
                    merged = deep_merge(merged, ov)
            return merged, _hash_dict_semantic(merged)
        return None, _hash_dict_semantic(raw)
    except Exception:  # noqa: BLE001
        return None, _sha256_bytes(base_path.read_bytes())[:16]


def config_fingerprint(
    project_root: Optional[Path] = None,
    profile_id: Optional[str] = None,
) -> Dict[str, Any]:
    """Return canonical configuration generation fingerprint across active strategy/execution configs."""
    root = Path(project_root) if project_root is not None else Path(resolve_project_root())
    llm_cfg_path = root / "config" / "llm_strategy.yaml"
    exec_cfg_path = root / "config" / "execution.yaml"
    inst_cfg_path = root / "config" / "instruments.yaml"

    pid = str(profile_id or "").strip()
    if not pid:
        try:
            from src.pipeline import profile as _profile
            pid = _profile.profile_id_of()
        except Exception:  # noqa: BLE001
            pid = ""
    tf_dir = (root / "config" / "timeframes" / pid) if pid else None
    llm_ov = (tf_dir / "llm_strategy.yaml") if (tf_dir is not None and tf_dir.is_dir()) else None
    exec_ov = (tf_dir / "execution.yaml") if (tf_dir is not None and tf_dir.is_dir()) else None

    prompt_rel = "config/prompts/llm_strategy_v1.md"
    prompt_id = "llm_strategy_v1"
    model_id = ""
    llm_merged, llm_hash = _load_merged_yaml(llm_cfg_path, llm_ov)
    _, exec_hash = _load_merged_yaml(exec_cfg_path, exec_ov)
    if isinstance(llm_merged, dict):
        prompt_rel = str(llm_merged.get("prompt_path") or prompt_rel)
        prompt_id = str(llm_merged.get("prompt_id") or prompt_id)
        model_id = str(llm_merged.get("model") or "")

    components = {
        "llm_strategy_hash": llm_hash,
        "execution_hash": exec_hash,
        "instruments_hash": _hash_yaml_semantic(inst_cfg_path),
        "prompt_hash": _hash_file_text(root / prompt_rel),
    }
    if pid and tf_dir is not None and tf_dir.is_dir():
        components["profile"] = pid
    combined = json.dumps(components, sort_keys=True, separators=(",", ":")).encode("utf-8")
    gen_id = f"gen_{_sha256_bytes(combined)[:12]}"
    return {
        "gen_id": gen_id,
        "prompt_id": prompt_id,
        "model": model_id,
        **components,
    }


def utc_session_label(ts_ms: Optional[int]) -> str:
    """Map UTC timestamp ms to trading session aligned with Observation builder: asia (00-06), europe (07-12), us (13-20), late (21-23)."""
    if not ts_ms:
        return "unknown"
    try:
        hr = datetime.fromtimestamp(int(ts_ms) / 1000.0, tz=timezone.utc).hour
    except Exception:  # noqa: BLE001
        return "unknown"
    if 0 <= hr < 7:
        return "asia"
    if 7 <= hr < 13:
        return "europe"
    if 13 <= hr < 21:
        return "us"
    return "late"


def sanitize_confidence(conf: Any) -> Optional[float]:
    """Normalize self-reported LLM confidence to [0.0, 1.0] (accepts 0..100 percentages), else None."""
    if conf is None or isinstance(conf, bool):
        return None
    try:
        v = float(conf)
    except (TypeError, ValueError):
        return None
    if not math.isfinite(v):
        return None
    if 1.0 < v <= 100.0:
        v = v / 100.0
    if v < 0.0 or v > 1.0:
        return None
    return round(v, 4)


def confidence_bucket(conf: Optional[float]) -> str:
    """Bucket LLM self-reported confidence into comparable bins."""
    v = sanitize_confidence(conf)
    if v is None:
        return "unknown"
    if v < 0.55:
        return "<0.55"
    if v < 0.65:
        return "0.55-0.65"
    if v < 0.75:
        return "0.65-0.75"
    return ">=0.75"


def extract_attribution_tags(
    rec: Optional[dict],
    *,
    fallback_fingerprint: Optional[str] = None,
) -> Dict[str, Any]:
    """Extract flat, query-friendly evolution attribution tags from a `llm_strategy_run` record."""
    if not isinstance(rec, dict):
        return {
            "gate_triggers": [],
            "regime": "unknown",
            "session_utc": "unknown",
            "confidence": None,
            "confidence_bucket": "unknown",
            "valid_for_hours": None,
            "order_type": None,
            "side": None,
            "model": None,
            "prompt_id": None,
            "transport_kind": None,
            "transport_mode": None,
            "config_fingerprint": fallback_fingerprint,
        }

    lg: dict[str, Any] = rec["light_gate"] if isinstance(rec.get("light_gate"), dict) else {}
    triggers = [str(r) for r in (lg.get("reasons") or []) if r]
    inp: dict[str, Any] = rec["input"] if isinstance(rec.get("input"), dict) else {}
    obs: dict[str, Any] = inp["observation"] if isinstance(inp.get("observation"), dict) else {}
    reg: dict[str, Any] = obs["regime"] if isinstance(obs.get("regime"), dict) else {}
    reg_labels = reg.get("labels") if isinstance(reg.get("labels"), list) else []
    cross_tf = reg.get("cross_timeframe")
    if isinstance(cross_tf, dict):
        cross_lbl = str(cross_tf.get("trend_alignment") or "").strip()
    elif isinstance(cross_tf, str):
        cross_lbl = cross_tf.strip()
    else:
        cross_lbl = ""
    regime_lbl = str(
        cross_lbl
        or (", ".join(str(x) for x in reg_labels[:2] if x) if reg_labels else "")
        or reg.get("label")
        or reg.get("state")
        or reg.get("trend_regime")
        or reg.get("volatility_regime")
        or "unknown"
    )
    dec: dict[str, Any] = rec["decision"] if isinstance(rec.get("decision"), dict) else {}
    order: dict[str, Any] = dec["order"] if isinstance(dec.get("order"), dict) else {}
    action = str(dec.get("action") or "").upper()
    order_type = "limit" if action == "LIMIT" else ("market" if action == "MARKET" else None)
    side = str(order.get("side") or "").upper() or None
    vh = order.get("valid_for_hours")
    conf_f = sanitize_confidence(dec.get("confidence"))

    cutoff_ms = rec.get("decision_as_of_ms") or rec.get("information_cutoff_ms")
    tr: dict[str, Any] = rec["transport"] if isinstance(rec.get("transport"), dict) else {}
    model_info: dict[str, Any] = rec["model"] if isinstance(rec.get("model"), dict) else {}
    fp = rec.get("config_fingerprint")
    if isinstance(fp, dict):
        fp = fp.get("gen_id")
    fp_str = str(fp) if fp else fallback_fingerprint

    return {
        "gate_triggers": triggers,
        "regime": regime_lbl,
        "session_utc": utc_session_label(cutoff_ms),
        "confidence": conf_f,
        "confidence_bucket": confidence_bucket(conf_f),
        "valid_for_hours": int(vh) if isinstance(vh, (int, float)) and not isinstance(vh, bool) else None,
        "order_type": order_type,
        "side": side,
        "model": str(model_info.get("id") or "") or None,
        "prompt_id": str(rec.get("prompt_id") or "") or None,
        "transport_kind": str(tr.get("kind") or "") or None,
        "transport_mode": str(tr.get("mode") or "") or None,
        "config_fingerprint": fp_str,
    }


def gate_events_path(symbol: str, cfg: Optional[dict] = None, *, root: Optional[Path] = None) -> Path:
    base = Path(root) if root is not None else data_root_for(cfg or {})
    return base / str(symbol).upper() / "evolution" / "gate_events.jsonl"


def append_gate_event(
    symbol: str,
    *,
    ts_ms: int,
    cutoff_ms: int,
    outcome: str,
    triggered: bool,
    reasons: Optional[List[str]] = None,
    blocked_reason: Optional[str] = None,
    micro_atr: Optional[float] = None,
    micro_atr_pct: Optional[float] = None,
    close_price: Optional[float] = None,
    mode: Optional[str] = None,
    cooldown_kind: Optional[str] = None,
    hold_cooldown_bypassed: bool = False,
    cfg: Optional[dict] = None,
    root: Optional[Path] = None,
) -> None:
    """Append a lightweight 1-line JSONL Light Gate evaluation event (strictly fail-open)."""
    try:
        path = gate_events_path(symbol, cfg, root=root)
        path.parent.mkdir(parents=True, exist_ok=True)
        row = {
            "schema": GATE_EVENTS_SCHEMA,
            "recorded_at": datetime.now(timezone.utc).isoformat(),
            "symbol": str(symbol).upper(),
            "ts_ms": int(ts_ms),
            "cutoff_ms": int(cutoff_ms),
            "outcome": str(outcome),  # hit | miss | cooldown
            "triggered": bool(triggered),
            "reasons": list(reasons or ()),
            "blocked_reason": blocked_reason,
            "micro_atr": round(float(micro_atr), 8) if micro_atr is not None else None,
            "micro_atr_pct": round(float(micro_atr_pct), 4) if micro_atr_pct is not None else None,
            "close": round(float(close_price), 8) if close_price is not None else None,
            "mode": mode,
            "cooldown_kind": cooldown_kind,
            "hold_cooldown_bypassed": bool(hold_cooldown_bypassed),
        }
        with path.open("a", encoding="utf-8") as fh:
            fh.write(json.dumps(row, ensure_ascii=False, separators=(",", ":")) + "\n")
    except Exception:  # noqa: BLE001 - telemetry must never disrupt trading
        return


def read_gate_events(
    symbol: str,
    cfg: Optional[dict] = None,
    *,
    root: Optional[Path] = None,
    ts_from: Optional[int] = None,
    ts_to: Optional[int] = None,
) -> List[Dict[str, Any]]:
    """Read persisted Light Gate events for a symbol, deduplicating by (cutoff_ms, mode)."""
    path = gate_events_path(symbol, cfg, root=root)
    if not path.is_file():
        return []
    # Deduplicate by (cutoff_ms, mode), preferring highest-precedence outcome: hit > cooldown > miss
    _prio = {"hit": 3, "cooldown": 2, "miss": 1}
    by_key: Dict[tuple, Dict[str, Any]] = {}
    try:
        for line in path.read_text(encoding="utf-8").splitlines():
            line = line.strip()
            if not line:
                continue
            try:
                rec = json.loads(line)
            except json.JSONDecodeError:
                continue
            cm = int(rec.get("cutoff_ms") or rec.get("ts_ms") or 0)
            if ts_from is not None and cm < int(ts_from):
                continue
            if ts_to is not None and cm > int(ts_to):
                continue
            dedup_key = (cm, str(rec.get("mode") or ""))
            prev = by_key.get(dedup_key)
            if prev is None or _prio.get(str(rec.get("outcome") or ""), 0) >= _prio.get(str(prev.get("outcome") or ""), 0):
                by_key[dedup_key] = rec
    except OSError:
        return []
    out = list(by_key.values())
    out.sort(key=lambda r: int(r.get("cutoff_ms") or r.get("ts_ms") or 0))
    return out
