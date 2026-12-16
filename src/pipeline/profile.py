"""Timeframe Profile（周期配置）解析（P1）。

- **legacy profile**（`id=""`，默认；当前 15m/1h）：所有配置/公式/哈希/数据与以前**完全一致**；
- **新 profile**：`config/timeframes/<id>/{profile.yaml, distill.yaml}`；需配合**独立数据根**（manifest 记录 profile）。
  profile 决定周期、决策间隔、窗口时长（→ bars）、指标/regime、pending 超时、派生 lookback、策略覆盖、read 模式。

设计见 docs/notes/design-timeframe-profiles.md。本模块不做 IO 缓存以外的事；不写数据。
"""
from __future__ import annotations

import hashlib
import json
import os
from pathlib import Path
from typing import Any, Dict, Optional

import yaml

from src.utils.path_utils import resolve_project_root
from src.utils.datetime_utils import get_interval_minutes

_CACHE: Dict[tuple, dict] = {}


def _root() -> Path:
    return Path(resolve_project_root())


def _canon(obj: Any) -> str:
    payload = json.dumps(obj, sort_keys=True, ensure_ascii=False, separators=(",", ":"))
    return hashlib.sha256(payload.encode("utf-8")).hexdigest()[:12]


def _H(*parts: Any) -> str:
    return _canon(list(parts))


def _read_yaml(path: Path) -> dict:
    if not path.exists():
        return {}
    return yaml.safe_load(path.read_text(encoding="utf-8")) or {}


def _load_raw_system() -> dict:
    return _read_yaml(_root() / "config" / "system.yaml")


def profile_id_of(cfg: Optional[dict] = None) -> str:
    """当前 profile id：env `BINARY_STAR_PROFILE` > cfg.data.profile > ""（legacy）。"""
    env = os.environ.get("BINARY_STAR_PROFILE")
    if env is not None and env.strip() != "":
        return env.strip()
    cfg = cfg if cfg is not None else _load_raw_system()
    return str(((cfg.get("data") or {}).get("profile")) or "").strip()


def _effective_distill_legacy() -> dict:
    cfg = _read_yaml(_root() / "config" / "distill.yaml")
    if "indicators" not in cfg or "regime" not in cfg:
        raise ValueError("distill.yaml 缺少 indicators / regime 段")
    w = cfg.get("window") or {}
    cfg["window"] = {"macro_bars": int(w.get("macro_bars", 336)),
                     "micro_bars": int(w.get("micro_bars", 240))}
    return cfg


def _derive_bars(hours: float, interval_minutes: float, name: str) -> int:
    if hours is None:
        raise ValueError(f"{name}: 缺少时长")
    raw = float(hours) * 60.0 / float(interval_minutes)
    bars = int(round(raw))
    if bars < 1 or abs(raw - bars) > 1e-6:
        raise ValueError(f"{name}: {hours}h ÷ {interval_minutes}min = {raw} 不是整数 bars")
    return bars


def _warmup_bars(distill: dict) -> int:
    ind = distill.get("indicators") or {}
    vals = []
    ema = ind.get("ema_periods") or []
    if ema:
        vals.append(max(int(x) for x in ema))
    for k in ("rsi_period", "trend_lookback", "volume_ma_period", "cvd_window", "volatility_baseline_window"):
        if ind.get(k):
            vals.append(int(ind[k]))
    for sec in ("bollinger", "keltner"):
        if (ind.get(sec) or {}).get("period"):
            vals.append(int(ind[sec]["period"]))
    if (distill.get("structure") or {}).get("atr_period"):
        vals.append(int(distill["structure"]["atr_period"]))
    return max(vals) if vals else 1


def _build_profile(cfg: dict, pid: str) -> dict:
    tf = ((cfg.get("data") or {}).get("timeframes") or {})
    micro = str((tf.get("micro") or {}).get("interval", "15m"))
    macro = str((tf.get("macro") or {}).get("interval", "1h"))
    micro_min = float(get_interval_minutes(micro))
    macro_min = float(get_interval_minutes(macro))
    if not pid:
        # ── legacy：完全保持现状 ──
        distill = _effective_distill_legacy()
        w = distill.get("window") or {"micro_bars": 240, "macro_bars": 336}
        ex = _read_yaml(_root() / "config" / "execution.yaml")
        pending = float(ex.get("pending_timeout_macro_bars", 2.0)) * macro_min
        return {
            "id": "", "legacy": True, "micro": micro, "macro": macro,
            "micro_minutes": micro_min, "macro_minutes": macro_min,
            "windows": {"micro_bars": int(w.get("micro_bars", 240)),
                        "macro_bars": int(w.get("macro_bars", 336))},
            "window_hours": {"micro": int(w.get("micro_bars", 240)) * micro_min / 60.0,
                             "macro": int(w.get("macro_bars", 336)) * macro_min / 60.0},
            "decision_interval_minutes": None, "grid_step": None,
            "pending_timeout_minutes": pending,
            "derived_lookbacks": {"open_interest": 2, "long_short_ratio": 1, "funding_rate": 1},
            "read_mode": "llm", "strategy_overrides": {},
            "distill": distill, "distill_path": "config/distill.yaml",
            "prompt_path": "config/prompts/market_read.md",
            "profile_hash": "", "scheme_hash": "",
        }
    # ── 新 profile ──
    base = _root() / "config" / "timeframes" / pid
    pfile = base / "profile.yaml"
    if not pfile.exists():
        raise FileNotFoundError(f"profile 不存在: {pfile}")
    prof = _read_yaml(pfile)
    ptf = prof.get("timeframes") or {}
    micro = str(ptf.get("micro") or micro)
    macro = str(ptf.get("macro") or macro)
    micro_min = float(get_interval_minutes(micro))
    macro_min = float(get_interval_minutes(macro))
    di = prof.get("decision_interval_minutes")
    if di is None:
        raise ValueError(f"profile {pid}: 缺少 decision_interval_minutes")
    di = float(di)
    raw_step = di / micro_min
    step = int(round(raw_step))
    if step < 1 or abs(raw_step - step) > 1e-6:
        raise ValueError(f"profile {pid}: decision_interval_minutes={di} ÷ micro={micro_min} 不是整数 bars")
    # distill 独立文件
    dpath = base / "distill.yaml"
    distill = _read_yaml(dpath)
    if "indicators" not in distill or "regime" not in distill:
        raise ValueError(f"profile {pid}: {dpath} 缺少 indicators / regime 段")
    # windows：时长 → bars（优先 profile.windows；否则 distill.window 显式 bars）
    wins = prof.get("windows") or {}
    if wins.get("micro_hours") is not None or wins.get("macro_hours") is not None:
        mb = _derive_bars(wins.get("micro_hours"), micro_min, f"{pid}.windows.micro_hours")
        mb_macro = _derive_bars(wins.get("macro_hours"), macro_min, f"{pid}.windows.macro_hours")
    else:
        dw = distill.get("window") or {}
        mb, mb_macro = int(dw.get("micro_bars", 0)), int(dw.get("macro_bars", 0))
        if mb < 1 or mb_macro < 1:
            raise ValueError(f"profile {pid}: 缺少 windows 时长或 distill.window bars")
    warm_m = _warmup_bars(distill)
    if mb < warm_m or mb_macro < warm_m:
        raise ValueError(f"profile {pid}: 窗口不足 indicator warmup（micro={mb}, macro={mb_macro}, need≥{warm_m}）")
    distill["window"] = {"micro_bars": mb, "macro_bars": mb_macro}
    # pending 超时（时长优先；否则 macro bars × macro）
    ex = prof.get("execution") or {}
    if ex.get("pending_timeout_minutes") is not None:
        pending = float(ex["pending_timeout_minutes"])
    elif ex.get("pending_timeout_macro_bars") is not None:
        pending = float(ex["pending_timeout_macro_bars"]) * macro_min
    else:
        pending = 2.0 * macro_min
    # 派生 lookback：时长 → 行数（OI/LS 1h 行；funding 8h 行）
    dl = prof.get("derived_lookbacks") or {}
    oi_rows = max(1, int(round(float(dl.get("open_interest_hours", 2)) * 60 / 60)))
    ls_rows = max(1, int(round(float(dl.get("long_short_ratio_hours", 1)) * 60 / 60)))
    fr_rows = max(1, int(round(float(dl.get("funding_hours", 8)) * 60 / 480)))
    # 策略覆盖：quality_lookback_minutes → bars；其余原样
    so = {}
    for sname, ov in (prof.get("strategy_overrides") or {}).items():
        out = dict(ov or {})
        if "quality_lookback_minutes" in out:
            out["quality_lookback_bars"] = max(1, int(round(float(out.pop("quality_lookback_minutes")) / micro_min)))
        so[sname] = out
    read_mode = str((prof.get("read") or {}).get("mode") or "llm")
    if read_mode not in ("llm", "rule_momentum"):
        raise ValueError(f"profile {pid}: 未知 read.mode {read_mode}")
    prompt_rel = str((prof.get("read") or {}).get("prompt") or "config/prompts/market_read.md")
    identity = {
        "id": pid, "micro": micro, "macro": macro, "decision_interval_minutes": di,
        "windows": {"micro_bars": mb, "macro_bars": mb_macro},
        "pending_timeout_minutes": pending,
        "derived_lookbacks": {"open_interest": oi_rows, "long_short_ratio": ls_rows, "funding_rate": fr_rows},
        "read_mode": read_mode, "prompt_path": prompt_rel,
        "strategy_overrides": so, "distill": distill,
    }
    phash = _H("profile", identity)
    # 数据根必须匹配的「数据形状」：只含 raw/窗口/网格/派生 lookback（不含 distill 阈值/策略/read 模式）；
    # 重校准 distill/改策略不需要新建数据根（feature/read/decision/audit key 会随 profile_hash 变）。
    scheme = {"id": pid, "micro": micro, "macro": macro, "decision_interval_minutes": di,
              "windows": {"micro_bars": mb, "macro_bars": mb_macro},
              "derived_lookbacks": {"open_interest": oi_rows, "long_short_ratio": ls_rows, "funding_rate": fr_rows}}
    schash = _H("profile_scheme", scheme)
    return {
        "id": pid, "legacy": False, "micro": micro, "macro": macro,
        "micro_minutes": micro_min, "macro_minutes": macro_min,
        "windows": {"micro_bars": mb, "macro_bars": mb_macro},
        "window_hours": {"micro": mb * micro_min / 60.0, "macro": mb_macro * macro_min / 60.0},
        "decision_interval_minutes": di, "grid_step": step,
        "pending_timeout_minutes": pending,
        "derived_lookbacks": {"open_interest": oi_rows, "long_short_ratio": ls_rows, "funding_rate": fr_rows},
        "read_mode": read_mode, "strategy_overrides": so,
        "distill": distill, "distill_path": f"config/timeframes/{pid}/distill.yaml",
        "prompt_path": prompt_rel, "profile_hash": phash, "scheme_hash": schash,
    }


def active_profile(cfg: Optional[dict] = None, profile_id: Optional[str] = None) -> dict:
    """解析当前 profile（按 root/profile_id/相关文件 mtime 缓存；legacy 不改配置）。"""
    cfg = cfg if cfg is not None else _load_raw_system()
    pid = profile_id if profile_id is not None else profile_id_of(cfg)
    root = str(_root())
    files = [root + "/config/system.yaml", root + "/config/distill.yaml", root + "/config/execution.yaml"]
    if pid:
        files += [f"{root}/config/timeframes/{pid}/profile.yaml", f"{root}/config/timeframes/{pid}/distill.yaml"]
    try:
        key = (root, pid, tuple(os.path.getmtime(f) if os.path.exists(f) else -1 for f in files))
    except OSError:
        key = (root, pid, ())
    if key in _CACHE:
        return _CACHE[key]
    prof = _build_profile(cfg, pid)
    _CACHE[key] = prof
    return prof


def apply_profile_overrides(cfg: dict) -> dict:
    """非 legacy profile：把 intervals/limits/grid_step 覆盖进 cfg（legacy 原样返回）。"""
    prof = active_profile(cfg)
    if prof["legacy"]:
        return cfg
    data = cfg.setdefault("data", {})
    tf = data.setdefault("timeframes", {})
    tf.setdefault("micro", {})["interval"] = prof["micro"]
    tf.setdefault("macro", {})["interval"] = prof["macro"]
    tf["micro"]["limit"] = prof["windows"]["micro_bars"]
    tf["macro"]["limit"] = prof["windows"]["macro_bars"]
    data["grid_step"] = prof["grid_step"]
    data["profile"] = prof["id"]
    return cfg


def distill_version_str() -> str:
    """feature 版本：legacy 与旧公式完全一致；新 profile 含 effective distill + profile_hash。"""
    from src.store import keys as _k

    prof = active_profile()
    if prof["legacy"]:
        raw = _read_yaml(_root() / "config" / "distill.yaml")
        return f"{_k.DISTILL_VERSION}-{_k.canon_hash(raw)}"
    return f"{_k.DISTILL_VERSION}-{_k.canon_hash({'distill': prof['distill'], 'profile': prof['profile_hash']})}"


def decision_interval_minutes(symbol: Optional[str] = None, cfg: Optional[dict] = None) -> float:
    """决策间隔（分钟）：新 profile 固定；legacy 取 manifest.default_grid_step（否则 config grid_step）× micro。"""
    prof = active_profile(cfg)
    if not prof["legacy"]:
        return float(prof["decision_interval_minutes"])
    cfg2 = cfg if cfg is not None else _load_raw_system()
    step = None
    if symbol:
        try:
            from src.store import paths as _p
            from src.store.io import read_json
            m = read_json(_p.manifest_path(str(symbol).upper(), cfg2), default=None) or {}
            step = m.get("default_grid_step")
        except Exception:
            step = None
    if step is None:
        step = (cfg2.get("data") or {}).get("grid_step", 4)
    return float(step) * prof["micro_minutes"]


def prompt_path(prof: Optional[dict] = None) -> str:
    p = prof or active_profile()
    return p.get("prompt_path") or "config/prompts/market_read.md"
