"""Timeframe Profile（周期配置）——所有 profile 显式、平等。

目录：``config/timeframes/<id>/{profile.yaml, distill.yaml}``（可选 prompt）。
- 每个 profile 显式声明：周期（micro/macro）、决策间隔、特征窗口（时长→bars）、pending 超时、派生 lookback、
  策略覆盖、read 模式、key 时代；``distill.yaml`` 是该 profile 的指标/regime/结构配置（单一来源）。
- ``15m_1h`` 是当前生产 profile（``key_era: legacy``）：沿用旧哈希公式，现有 read/decision/audit 全部有效；
  ``config/distill.yaml`` 是指向 ``timeframes/15m_1h/distill.yaml`` 的兼容软链（旧工具/文档仍可读，单一来源）。
- 其他 profile（如 ``1h_4h`` / 未来 ``4h_1d``）用 ``key_era: profile``：distill/read/strategy/audit key 自动带
  profile_hash；需独立数据根（manifest 绑定 scheme_hash = 数据形状；distill 重校准无需新建根）。
- 切换：``python3 -m src.pipeline.profile list|show|validate|use|init``；或 env ``BINARY_STAR_PROFILE`` / system.yaml ``data.profile``。
"""
from __future__ import annotations

import argparse
import hashlib
import json
import os
import re
import shutil
from pathlib import Path
from typing import Any, Dict, List, Optional

import yaml

from src.utils.path_utils import resolve_project_root
from src.utils.datetime_utils import get_interval_minutes

DEFAULT_PROFILE = "15m_1h"
PROFILE_DIR = Path("config/timeframes")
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


def list_profiles() -> List[str]:
    d = _root() / PROFILE_DIR
    if not d.is_dir():
        return []
    return sorted(p.name for p in d.iterdir() if p.is_dir() and (p / "profile.yaml").exists())


def profile_id_of(cfg: Optional[dict] = None) -> str:
    """当前 profile id：env `BINARY_STAR_PROFILE` > cfg.data.profile > 15m_1h。"""
    env = (os.environ.get("BINARY_STAR_PROFILE") or "").strip()
    if env:
        return env
    cfg = cfg if cfg is not None else _load_raw_system()
    return str(((cfg.get("data") or {}).get("profile")) or "").strip() or DEFAULT_PROFILE


def _derive_bars(hours: float, interval_minutes: float, name: str) -> int:
    if hours is None:
        raise ValueError(f"{name}: 缺少时长（hours）")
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
    base = _root() / PROFILE_DIR / pid
    pfile = base / "profile.yaml"
    if not pfile.exists():
        raise FileNotFoundError(f"profile {pid!r} 不存在；可用: {list_profiles()}")
    prof = _read_yaml(pfile)
    dpath = base / "distill.yaml"
    distill_raw = _read_yaml(dpath)
    if "indicators" not in distill_raw or "regime" not in distill_raw:
        raise ValueError(f"profile {pid}: {dpath} 缺少 indicators / regime 段")
    key_era = str(prof.get("key_era") or "profile").strip()
    if key_era not in ("legacy", "profile"):
        raise ValueError(f"profile {pid}: 未知 key_era={key_era!r}（legacy|profile）")
    if key_era == "legacy" and pid != DEFAULT_PROFILE:
        raise ValueError(f"profile {pid}: key_era=legacy 仅允许用于 {DEFAULT_PROFILE}")
    # ── 周期 / 决策间隔 ──
    ptf = prof.get("timeframes") or {}
    micro = str(ptf.get("micro") or "15m")
    macro = str(ptf.get("macro") or "1h")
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
    # ── 窗口：时长 → bars；校验 warmup ──
    wins = prof.get("windows") or {}
    mb = _derive_bars(wins.get("micro_hours"), micro_min, f"{pid}.windows.micro_hours")
    mb_macro = _derive_bars(wins.get("macro_hours"), macro_min, f"{pid}.windows.macro_hours")
    warm_m = _warmup_bars(distill_raw)
    if mb < warm_m or mb_macro < warm_m:
        raise ValueError(f"profile {pid}: 窗口不足 indicator warmup（micro={mb}, macro={mb_macro}, need≥{warm_m}）")
    distill = dict(distill_raw)
    distill["window"] = {"micro_bars": mb, "macro_bars": mb_macro}
    # ── pending / derived / strategy overrides ──
    ex = prof.get("execution") or {}
    if ex.get("pending_timeout_minutes") is not None:
        pending = float(ex["pending_timeout_minutes"])
    elif ex.get("pending_timeout_macro_bars") is not None:
        pending = float(ex["pending_timeout_macro_bars"]) * macro_min
    else:
        pending = 2.0 * macro_min
    dl = prof.get("derived_lookbacks") or {}
    oi_rows = max(1, int(round(float(dl.get("open_interest_hours", 2)) * 60 / 60)))
    ls_rows = max(1, int(round(float(dl.get("long_short_ratio_hours", 1)) * 60 / 60)))
    fr_rows = max(1, int(round(float(dl.get("funding_hours", 8)) * 60 / 480)))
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
    # ── key 时代 ──
    if key_era == "legacy":
        key_profile = ""; phash = ""; schash = ""
    else:
        key_profile = pid
        identity = {
            "id": pid, "micro": micro, "macro": macro, "decision_interval_minutes": di,
            "windows": {"micro_bars": mb, "macro_bars": mb_macro},
            "pending_timeout_minutes": pending,
            "derived_lookbacks": {"open_interest": oi_rows, "long_short_ratio": ls_rows, "funding_rate": fr_rows},
            "read_mode": read_mode, "prompt_path": prompt_rel,
            "strategy_overrides": so, "distill": distill,
        }
        phash = _H("profile", identity)
        scheme = {"micro": micro, "macro": macro, "decision_interval_minutes": di,
                  "windows": {"micro_bars": mb, "macro_bars": mb_macro},
                  "derived_lookbacks": {"open_interest": oi_rows, "long_short_ratio": ls_rows, "funding_rate": fr_rows}}
        schash = _H("profile_scheme", scheme)
    return {
        "id": pid, "legacy": key_era == "legacy", "key_era": key_era, "key_profile": key_profile,
        "micro": micro, "macro": macro, "micro_minutes": micro_min, "macro_minutes": macro_min,
        "windows": {"micro_bars": mb, "macro_bars": mb_macro},
        "window_hours": {"micro": mb * micro_min / 60.0, "macro": mb_macro * macro_min / 60.0},
        "decision_interval_minutes": di, "grid_step": step,
        "pending_timeout_minutes": pending,
        "derived_lookbacks": {"open_interest": oi_rows, "long_short_ratio": ls_rows, "funding_rate": fr_rows},
        "read_mode": read_mode, "strategy_overrides": so,
        "distill": distill, "distill_raw": distill_raw,
        "distill_path": str(PROFILE_DIR / pid / "distill.yaml"),
        "prompt_path": prompt_rel, "profile_hash": phash, "scheme_hash": schash,
        "description": str(prof.get("description") or ""),
    }


def active_profile(cfg: Optional[dict] = None, profile_id: Optional[str] = None) -> dict:
    """解析当前 profile（按 root/profile_id/相关文件 mtime 缓存）。"""
    cfg = cfg if cfg is not None else _load_raw_system()
    pid = profile_id if profile_id is not None else profile_id_of(cfg)
    root = str(_root())
    files = [root + "/config/system.yaml", root + "/config/execution.yaml"]
    b = _root() / PROFILE_DIR / pid
    files += [str(b / "profile.yaml"), str(b / "distill.yaml")]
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
    """把当前 profile 的 intervals/limits/grid_step 覆盖进 cfg（15m_1h 与旧值一致；grid_step 保留 legacy 行为）。"""
    prof = active_profile(cfg)
    data = cfg.setdefault("data", {})
    tf = data.setdefault("timeframes", {})
    tf.setdefault("micro", {})["interval"] = prof["micro"]
    tf.setdefault("macro", {})["interval"] = prof["macro"]
    tf["micro"]["limit"] = prof["windows"]["micro_bars"]
    tf["macro"]["limit"] = prof["windows"]["macro_bars"]
    data["profile"] = prof["id"]
    if not prof["legacy"]:
        data["grid_step"] = prof["grid_step"]
    return cfg


def distill_version_str() -> str:
    """feature 版本：legacy 时代与旧公式一致（raw distill 的 canon hash）；新 profile 含 effective distill + profile_hash。"""
    from src.store import keys as _k

    prof = active_profile()
    if prof["legacy"]:
        return f"{_k.DISTILL_VERSION}-{_k.canon_hash(prof['distill_raw'])}"
    return f"{_k.DISTILL_VERSION}-{_k.canon_hash({'distill': prof['distill'], 'profile': prof['profile_hash']})}"


def decision_interval_minutes(symbol: Optional[str] = None, cfg: Optional[dict] = None) -> float:
    """决策间隔（分钟）：新 profile 固定；15m_1h（legacy 时代）沿用 manifest.default_grid_step/config.grid_step × micro。"""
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


# ── CLI：list / show / validate / use / init ─────────────────────────────
def _profile_dir(pid: str) -> Path:
    return _root() / PROFILE_DIR / pid


def _data_root_hint(pid: str) -> str:
    if pid == DEFAULT_PROFILE:
        return "backtest（现有主根）"
    return f"backtest_{pid}（新建；BINARY_STAR_DATA_ROOT=backtest_{pid}）"


def _cli(argv=None) -> int:
    ap = argparse.ArgumentParser(prog="python -m src.pipeline.profile", description="Timeframe Profile 管理")
    sub = ap.add_subparsers(dest="cmd", required=True)
    sub.add_parser("list", help="列出所有 profile")
    p_show = sub.add_parser("show", help="显示解析后的 profile（默认当前）")
    p_show.add_argument("id", nargs="?", default=None)
    p_val = sub.add_parser("validate", help="校验 profile（文件/周期/warmup/grid 等）")
    p_val.add_argument("id", nargs="?", default=None)
    p_use = sub.add_parser("use", help="切换 system.yaml 的 data.profile")
    p_use.add_argument("id", help="目标 profile")
    p_use.add_argument("--dry-run", action="store_true")
    p_init = sub.add_parser("init", help="从现有 profile 复制脚手架（新周期从此开始）")
    p_init.add_argument("new_id", help="新 profile id，如 4h_1d")
    p_init.add_argument("--from", dest="base_id", default=None, help="复制来源（默认当前 profile）")
    args = ap.parse_args(argv)
    if args.cmd == "list":
        cur = profile_id_of()
        print(f"{'id':<12} {'micro':<5} {'macro':<5} {'decision':>8} {'grid':>4} {'warmup':>7} {'read':<13} {'era':<7} 说明")
        for pid in list_profiles():
            try:
                p = active_profile(profile_id=pid)
                print(f"{pid:<12} {p['micro']:<5} {p['macro']:<5} {p['decision_interval_minutes']:>7.0f}m {p['grid_step']:>4} {max(p['window_hours'].values())/24:>6.1f}d {p['read_mode']:<13} {p['key_era']:<7} {p['description']}" + ("  ← 当前" if pid == cur else ""))
            except Exception as e:  # noqa: BLE001
                print(f"{pid:<12} [无效] {e}")
        return 0
    if args.cmd == "show":
        pid = args.id or profile_id_of()
        p = active_profile(profile_id=pid)
        keys_show = {k: p[k] for k in ("id", "key_era", "key_profile", "micro", "macro", "decision_interval_minutes", "grid_step",
                                       "windows", "window_hours", "pending_timeout_minutes", "derived_lookbacks",
                                       "read_mode", "strategy_overrides", "profile_hash", "scheme_hash", "distill_path", "prompt_path")}
        print(yaml.safe_dump(keys_show, sort_keys=False, allow_unicode=True))
        print(f"数据根: {_data_root_hint(pid)}")
        print(f"归档: raw 需覆盖 target_start − {max(p['window_hours'].values())/24:.1f}d warmup；backfill 命令: "
              f"BINARY_STAR_DATA_ROOT={_data_root_hint(pid).split('（')[0]} python3 scripts/backfill_archive.py --profile {pid} --fresh --symbols BTCUSDT --total-days 180 --to <ISO> --apply")
        return 0
    if args.cmd == "validate":
        pid = args.id or profile_id_of()
        try:
            p = active_profile(profile_id=pid)
            print(f"OK {pid}: micro={p['micro']} macro={p['macro']} decision={p['decision_interval_minutes']:.0f}m grid={p['grid_step']} "
                  f"windows={p['windows']} warmup={max(p['window_hours'].values())/24:.1f}d pending={p['pending_timeout_minutes']:.0f}m "
                  f"derived={p['derived_lookbacks']} read={p['read_mode']} era={p['key_era']}")
            return 0
        except Exception as e:  # noqa: BLE001
            print(f"ERROR {pid}: {e}")
            return 1
    if args.cmd == "use":
        if args.id not in list_profiles():
            print(f"profile {args.id!r} 不存在；可用: {list_profiles()}")
            return 1
        try:
            active_profile(profile_id=args.id)
        except Exception as e:  # noqa: BLE001
            print(f"profile 无效: {e}")
            return 1
        sp = _root() / "config" / "system.yaml"
        text = sp.read_text(encoding="utf-8")
        if re.search(r"^\s*profile:\s*.*$", text, flags=re.M):
            text2 = re.sub(r"^(\s*profile:\s*).*$", rf'\g<1>"{args.id}"', text, count=1, flags=re.M)
        else:
            text2 = text.replace("data:\n", f'data:\n  profile: "{args.id}"\n', 1)
        if args.dry_run:
            print(f"[dry-run] system.yaml data.profile → {args.id}")
            return 0
        sp.write_text(text2, encoding="utf-8")
        print(f"已切换 system.yaml data.profile → {args.id}；数据根: {_data_root_hint(args.id)}")
        if args.id != DEFAULT_PROFILE:
            print("提示: 换 profile 需独立数据根（manifest 会拒绝混用）；先 archive/feature 或用已有 shadow。")
        return 0
    if args.cmd == "init":
        nid = args.new_id
        if nid in list_profiles():
            print(f"profile {nid!r} 已存在"); return 1
        base_id = args.base_id or profile_id_of()
        src = _profile_dir(base_id)
        if not (src / "profile.yaml").exists():
            print(f"来源 profile {base_id!r} 不存在"); return 1
        dst = _profile_dir(nid)
        shutil.copytree(src, dst)
        pf = dst / "profile.yaml"; prof = _read_yaml(pf)
        prof["id"] = nid
        prof["key_era"] = "profile"          # 新 profile 一律新 key 时代
        prof["description"] = str(prof.get("description") or "") + f" (from {base_id})"
        pf.write_text("# Timeframe Profile: " + nid + "（由 `profile init` 从 " + base_id + " 复制；请检查周期/窗口/warmup/regime 校准）\n" + yaml.safe_dump(prof, sort_keys=False, allow_unicode=True), encoding="utf-8")
        print(f"已创建 {dst.relative_to(_root())}（从 {base_id} 复制）。下一步：")
        print("  1) 编辑 profile.yaml / distill.yaml（周期、windows 需 ≥ 指标 warmup；regime 阈值需按新周期校准）")
        print(f"  2) python3 -m src.pipeline.profile validate {nid}")
        print(f"  3) BINARY_STAR_DATA_ROOT=backtest_{nid} python3 scripts/backfill_archive.py --profile {nid} --fresh --symbols BTCUSDT --total-days 180 --to <ISO> --apply")
        print("  4) 校准/评估：scripts/calibrate_swing_profile.py、scripts/eval_profile_run.py（按需泛化）")
        return 0
    return 1


if __name__ == "__main__":
    raise SystemExit(_cli())
