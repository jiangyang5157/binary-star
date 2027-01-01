"""Timeframe Profile（周期配置）——所有 profile 显式、平等。

目录：``config/timeframes/<id>/{profile.yaml, distill.yaml}``（可选 prompt）。
- 每个 profile 显式声明：周期（micro/macro）、决策间隔、特征窗口（时长→bars）、pending 超时、派生 lookback、
  策略覆盖、read 模式、key 时代；``distill.yaml`` 是该 profile 的指标/regime/结构配置（单一来源）。
- ``15m_1h`` 是当前生产 profile（``key_era: legacy``）：沿用旧哈希公式，现有 read/decision/audit 全部有效；
  ````config/timeframes/15m_1h/distill.yaml`` 是指向 ``timeframes/15m_1h/distill.yaml`` 的兼容软链（旧工具/文档仍可读，单一来源）。
- 其他 profile（如 ``1h_4h`` / 未来 ``4h_1d``）用 ``key_era: profile``：distill/read/strategy/audit key 自动带
  profile_hash；需独立数据根（manifest 绑定 scheme_hash = 数据形状；distill 重校准无需新建根）。
- 切换：``python3 -m src.pipeline.profile list|show|validate|use|init|status``；或 env ``TIMEFRAME_PROFILE``（旧 ``BINARY_STAR_PROFILE`` 兼容）/ system.yaml ``data.profile``；数据根用 ``DATA_ROOT``。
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
    """当前 profile id：env `TIMEFRAME_PROFILE`（旧 `BINARY_STAR_PROFILE` 兼容）> cfg.data.profile > 15m_1h。"""
    from src.utils.env_switch import env_timeframe
    env = env_timeframe()
    if env:
        return env
    cfg = cfg if cfg is not None else _load_raw_system()
    return str(((cfg.get("data") or {}).get("profile")) or "").strip() or DEFAULT_PROFILE


def validate_timeframe_pair(micro: str, macro: str, *, pid: str = "") -> tuple:
    """校验 profile 周期对：macro 必须 >= micro（否则 window_at 的 macro cutoff 会包含未来 bar）。

    返回 (micro_minutes, macro_minutes)。micro==macro 允许（两窗口同粒度、同时收盘），macro<micro 拒绝。
    """
    mm = float(get_interval_minutes(micro)); MM = float(get_interval_minutes(macro))
    if MM < mm:
        prefix = f"profile {pid}: " if pid else ""
        raise ValueError(f"{prefix}macro 周期 {macro} 不能小于 micro 周期 {micro}（否则 macro 窗口会含未收盘/未来 bar）")
    return mm, MM


def _derive_bars(hours: Optional[float], interval_minutes: float, name: str) -> int:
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
    micro_min, macro_min = validate_timeframe_pair(micro, macro, pid=pid)
    dmb_raw = prof.get("decision_micro_bars")
    di = prof.get("decision_interval_minutes")
    if di is None and dmb_raw is not None:
        di = float(dmb_raw) * micro_min
    if di is None:
        raise ValueError(f"profile {pid}: 缺少 decision_interval_minutes / decision_micro_bars")
    di = float(di)
    raw_step = di / micro_min
    step = int(round(raw_step))
    if step < 1 or abs(raw_step - step) > 1e-6:
        raise ValueError(f"profile {pid}: decision_interval_minutes={di} ÷ micro={micro_min} 不是整数 bars")
    dmb = int(dmb_raw) if dmb_raw is not None else step
    if dmb <= 0 or abs(dmb * micro_min - di) > 1e-6:
        raise ValueError(f"profile {pid}: decision_micro_bars={dmb_raw} 与 decision_interval_minutes={di} 不一致（micro={micro_min}）")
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
    audit_cfg = prof.get("audit") or {}
    audit_timeout = audit_cfg.get("timeout_macro_bars")
    if audit_timeout is not None:
        audit_timeout = int(audit_timeout)
        if audit_timeout <= 0:
            raise ValueError(f"profile {pid}: audit.timeout_macro_bars 必须 >0")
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
        "decision_interval_minutes": di, "grid_step": step, "decision_micro_bars": dmb,
        "pending_timeout_minutes": pending,
        "derived_lookbacks": {"open_interest": oi_rows, "long_short_ratio": ls_rows, "funding_rate": fr_rows},
        "read_mode": read_mode, "strategy_overrides": so,
        "distill": distill, "distill_raw": distill_raw,
        "distill_path": str(PROFILE_DIR / pid / "distill.yaml"),
        "prompt_path": prompt_rel, "profile_hash": phash, "scheme_hash": schash,
        # audit horizon（metadata；不进 Step1/2 profile_hash；outcome audit 用）
        "audit_timeout_macro_bars": (int(audit_timeout) if audit_timeout is not None else None),
        # 切换/展示元数据（不进 profile_hash / scheme_hash / key）
        "research": bool(prof.get("research") or False),
        "shadow_root": str(prof.get("shadow_root") or ""),
        "writeback": key_era == "legacy",   # 仅 legacy 15m_1h 允许 apply/evolution 写回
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
    """把当前 profile 的 intervals/limits/grid_step 覆盖进 cfg（15m_1h: 240/336 bars + grid_step 2）。"""
    prof = active_profile(cfg)
    data = cfg.setdefault("data", {})
    tf = data.setdefault("timeframes", {})
    tf.setdefault("micro", {})["interval"] = prof["micro"]
    tf.setdefault("macro", {})["interval"] = prof["macro"]
    tf["micro"]["limit"] = prof["windows"]["micro_bars"]
    tf["macro"]["limit"] = prof["windows"]["macro_bars"]
    data["profile"] = prof["id"]
    data["grid_step"] = prof["grid_step"]
    return cfg


def distill_version_str() -> str:
    """feature 版本：legacy 时代与旧公式一致（raw distill 的 canon hash）；新 profile 含 effective distill + profile_hash。"""
    from src.store import keys as _k

    distill_ver = getattr(_k, "DISTILL_VERSION", "v1")
    prof = active_profile()
    if prof["legacy"]:
        return f"{distill_ver}-{_k.canon_hash(prof['distill_raw'])}"
    return f"{distill_ver}-{_k.canon_hash({'distill': prof['distill'], 'profile': prof['profile_hash']})}"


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
        return float(prof["decision_interval_minutes"])
    return float(step) * prof["micro_minutes"]


def prompt_path(prof: Optional[dict] = None) -> str:
    p = prof or active_profile()
    return p.get("prompt_path") or "config/prompts/market_read.md"


# ── CLI：list / show / validate / use / init ─────────────────────────────
def _profile_dir(pid: str) -> Path:
    return _root() / PROFILE_DIR / pid


def default_data_root(pid: str) -> str:
    """周期切换的约定数据根：默认主 profile 优先取 system.yaml data.root；research→shadow_root；其它→data/live_<id>。"""
    raw = _read_yaml(_profile_dir(pid) / "profile.yaml")
    if pid == DEFAULT_PROFILE or str(raw.get("key_era") or "") == "legacy":
        sys_root = str(((_load_raw_system().get("data") or {}).get("root")) or "").strip()
        return sys_root or f"data/live_{DEFAULT_PROFILE}"
    if raw.get("research") and raw.get("shadow_root"):
        return str(raw["shadow_root"])
    return f"data/live_{pid}"


def _data_root_hint(pid: str) -> str:
    r = default_data_root(pid)
    raw = _read_yaml(_profile_dir(pid) / "profile.yaml")
    if pid == DEFAULT_PROFILE or str(raw.get("key_era") or "") == "legacy":
        return f"{r}（现有主根）"
    if raw.get("research"):
        return f"{r}（research shadow；非生产，ephemeral）"
    return f"{r}（新建；DATA_ROOT={r}）"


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
    p_use.add_argument("--print-env", action="store_true", help="只打印 export 行（TIMEFRAME_PROFILE/DATA_ROOT），不改 system.yaml")
    sub.add_parser("status", help="当前 profile / 数据根 / manifest / 覆盖 / 写回能力（只读）")
    p_init = sub.add_parser("init", help="从现有 profile 复制脚手架（新周期从此开始）")
    p_init.add_argument("new_id", help="新 profile id，如 4h_1d")
    p_init.add_argument("--from", dest="base_id", default=None, help="复制来源（默认当前 profile）")
    args = ap.parse_args(argv)
    if args.cmd == "list":
        cur = profile_id_of()
        print(f"{'id':<12} {'micro':<5} {'macro':<5} {'decision':>8} {'grid':>4} {'warmup':>7} {'read':<13} {'era':<7}")
        for pid in list_profiles():
            try:
                p = active_profile(profile_id=pid)
                print(f"{pid:<12} {p['micro']:<5} {p['macro']:<5} {p['decision_interval_minutes']:>7.0f}m {p['grid_step']:>4} {max(p['window_hours'].values())/24:>6.1f}d {p['read_mode']:<13} {p['key_era']:<7}" + ("  ← 当前" if pid == cur else ""))
            except Exception as e:  # noqa: BLE001
                print(f"{pid:<12} [无效] {e}")
        return 0
    if args.cmd == "show":
        pid = args.id or profile_id_of()
        p = active_profile(profile_id=pid)
        keys_show = {k: p[k] for k in ("id", "key_era", "key_profile", "micro", "macro", "decision_interval_minutes", "grid_step",
                                       "windows", "window_hours", "pending_timeout_minutes", "derived_lookbacks",
                                       "read_mode", "strategy_overrides", "profile_hash", "scheme_hash", "distill_path", "prompt_path",
                                       "research", "shadow_root", "writeback")}
        print(yaml.safe_dump(keys_show, sort_keys=False, allow_unicode=True))
        print(f"数据根: {_data_root_hint(pid)}")
        print(f"归档: raw 需覆盖 target_start − {max(p['window_hours'].values())/24:.1f}d warmup；backfill 命令: "
              f"DATA_ROOT={_data_root_hint(pid).split('（')[0]} python3 scripts/backfill_archive.py --profile {pid} --fresh --symbols BTCUSDT --total-days 180 --to <ISO> --apply")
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
            prof = active_profile(profile_id=args.id)
        except Exception as e:  # noqa: BLE001
            print(f"profile 无效: {e}")
            return 1
        root_hint = default_data_root(args.id)
        env_lines = f"export TIMEFRAME_PROFILE={args.id}\nexport DATA_ROOT={root_hint}"
        if args.print_env:
            print(env_lines)
            return 0
        from src.utils.env_switch import env_timeframe_source
        if env_timeframe_source():
            print(f"注意: 当前 shell 已设置 {env_timeframe_source()}，env 会覆盖 system.yaml；"
                  f"要真正切到 {args.id!r}，请用下面 export 或 unset：")
            print(env_lines)
        if prof.get("research"):
            print(f"注意: {args.id!r} 是 research shadow profile（非生产；数据根通常为 {root_hint}）。")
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
        print("当前 shell 生效：\n" + env_lines)
        if args.id != DEFAULT_PROFILE:
            print("提示: 换 profile 需独立数据根（manifest 会拒绝混用）；先 archive/backfill 或用已有 shadow；"
                  "可用 `python3 -m src.pipeline.profile status` 检查。")
        return 0
    if args.cmd == "status":
        raw_sys = _load_raw_system()
        from src.utils.env_switch import env_data_root_source, env_timeframe_source
        tf_src = env_timeframe_source()
        src = (f"env {tf_src}" if tf_src
               else ("system.yaml data.profile" if (raw_sys.get("data") or {}).get("profile") else "default"))
        try:
            prof = active_profile()
        except Exception as e:  # noqa: BLE001
            print(f"ERROR profile: {e}"); return 1
        from src.pipeline.data import load_system_config
        from src.store.paths import data_root_for
        cfg = load_system_config()
        root = Path(data_root_for(cfg))
        try:
            root_disp = str(root.relative_to(_root()))
        except ValueError:
            root_disp = str(root)
        print(f"profile={prof['id']} source={src} key_era={prof['key_era']} "
              f"micro/macro={prof['micro']}/{prof['macro']} decision={prof['decision_interval_minutes']:.0f}m "
              f"read={prof['read_mode']} research={prof['research']} writeback={prof['writeback']}")
        print(f"root={root_disp} (env {env_data_root_source() or 'DATA_ROOT=-'})")
        print(f"hint: {_data_root_hint(prof['id'])}")
        if prof.get("shadow_root"):
            print(f"shadow_root={prof['shadow_root']}")
        try:
            import importlib
            data_qa = importlib.import_module("src.pipeline.data_qa")
            from src.pipeline.symbol_config import all_symbols
            known = sorted(all_symbols())
            present = [s for s in known if (root / s / "history").is_dir()] if root.is_dir() else []
            if not present:
                print(f"data: 数据根无已注册 symbol history（已知: {known}）；"
                      f"需先 `python3 -m src.stages.history <SYMBOL> --profile {prof['id']} --data-root {root_disp}` "
                      f"或 backfill_archive。")
            for sym in present:
                d = data_qa.summarize_symbol(sym, root, cfg, with_hash=False)
                kl = ", ".join(f"{k['interval']}:{k.get('rows', 0)}" for k in d["klines"])
                dv = ", ".join(f"{k}:{v.get('rows', 0)}" for k, v in d["derived"].items())
                print(f"data {sym}: ok={d['ok']} klines[{kl}] derived[{dv}]")
                for i in d["issues"]:
                    print(f"  ISSUE: {i}")
                for n in d["notes"]:
                    print(f"  note: {n}")
        except Exception as e:  # noqa: BLE001
            print(f"data: 检查失败: {e}")
        return 0
    if args.cmd == "init":
        nid = args.new_id
        if nid in list_profiles():
            print(f"profile {nid!r} 已存在"); return 1
        base_id = args.base_id or profile_id_of()
        src_dir = _profile_dir(base_id)
        if not (src_dir / "profile.yaml").exists():
            print(f"来源 profile {base_id!r} 不存在"); return 1
        dst = _profile_dir(nid)
        shutil.copytree(src_dir, dst)
        pf = dst / "profile.yaml"; prof = _read_yaml(pf)
        prof["id"] = nid
        prof["key_era"] = "profile"          # 新 profile 一律新 key 时代
        prof.pop("research", None); prof.pop("shadow_root", None)   # 新 profile 默认生产候选，不带研究 shadow 标记
        pf.write_text(yaml.safe_dump(prof, sort_keys=False, allow_unicode=True), encoding="utf-8")
        print(f"已创建 {dst.relative_to(_root())}（从 {base_id} 复制）。下一步：")
        print("  1) 编辑 profile.yaml / distill.yaml（周期、windows 需 ≥ 指标 warmup；regime 阈值需按新周期校准）")
        print(f"  2) python3 -m src.pipeline.profile validate {nid}")
        print(f"  3) DATA_ROOT=backtest_{nid} python3 scripts/backfill_archive.py --profile {nid} --fresh --symbols BTCUSDT --total-days 180 --to <ISO> --apply")
        print("  4) 校准/评估：scripts/calibrate_profile.py、scripts/eval_profile_run.py")
        return 0
    return 1


if __name__ == "__main__":
    raise SystemExit(_cli())
