#!/usr/bin/env python3
"""按「与 legacy 15m/1h 相同的 regime 占比」校准目标 profile 的 regime 阈值。

原则（预注册）：
- 只校准 **regime 阈值**（trend/vol/squeeze/volume/CVD；LS 与 OI 阈值是持仓比/百分比，不随周期改）；
- 指标 bar 长度保留常规选择（EMA9/21/50/200、RSI14、ATR14、lookback 20…；4h 上 EMA200=33d 等）；
- 用 **校准切片**（目标 profile 前 60% ts）的分位数匹配 legacy regime 占比；holdout 只用于验证，不参与选阈值；
- 不针对收益/门禁调阈值（只用 regime 占比这一结构目标）。
用法:
  python3 scripts/calibrate_profile.py --timeframe 1h_4h --target-root /tmp/bs_1h_4h --apply --out docs/notes/exp-1h_4h-calibration.md
"""
from __future__ import annotations

import argparse
import datetime as _dt
import glob
import json
import sys
from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))


def _load_features(root: str, sym: str = "BTCUSDT"):
    files = sorted(glob.glob(str(Path(root) / sym / "feature" / "*.json")))
    by_ts = {}
    for f in files:
        try:
            d = json.load(open(f, encoding="utf-8"))
            ts = int(d.get("ts") or 0)
            if ts and (ts not in by_ts or str(d.get("created_at") or "") > str(by_ts[ts].get("created_at") or "")):
                by_ts[ts] = d
        except Exception:
            continue
    return [by_ts[k] for k in sorted(by_ts)]


def _q(vals, p):
    """线性插值分位数（p∈[0,1]）。"""
    xs = sorted(float(v) for v in vals if v is not None)
    if not xs:
        return None
    if p <= 0:
        return xs[0]
    if p >= 1:
        return xs[-1]
    pos = p * (len(xs) - 1)
    lo = int(pos); hi = min(len(xs) - 1, lo + 1)
    return xs[lo] + (xs[hi] - xs[lo]) * (pos - lo)


def _frac(regs, key):
    return sum(1 for r in regs if r.get(key)) / len(regs) if regs else 0.0


def _raw(feats):
    mac = [f["features"]["macro"]["indicators"] for f in feats]
    mic = [f["features"]["micro"]["indicators"] for f in feats]
    return {
        "trend": [abs(x.get("trend_intensity") or 0.0) for x in mac],
        "vol_exp": [x.get("volatility_expansion_index") for x in mac if x.get("volatility_expansion_index") is not None],
        "squeeze": [x.get("squeeze_factor") for x in mac if x.get("squeeze_factor") is not None],
        "vol_part": [x.get("volume_participation_ratio") for x in mac if x.get("volume_participation_ratio") is not None],
        "cvd": [abs(x.get("cvd_intensity_ratio") or 0.0) for x in mic],
    }


def _regime_fracs(feats):
    regs = [f["features"].get("regime") or {} for f in feats]
    return {k: round(_frac(regs, k), 3) for k in ("IS_TREND", "IS_TREND_STRONG", "IS_EXPANDING", "IS_CHAOS",
                                                  "IS_SQUEEZING", "HAS_VOLUME_SURGE", "HAS_CVD_MOMENTUM")}


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description="Calibrate a profile's regime thresholds to legacy regime composition")
    ap.add_argument("--legacy-root", default="backtest")
    ap.add_argument("--target-root", default="/tmp/bs_1h_4h")
    ap.add_argument("--symbol", default="BTCUSDT")
    ap.add_argument("--timeframe", "--profile", dest="profile", default="1h_4h")
    ap.add_argument("--calib-frac", type=float, default=0.6)
    ap.add_argument("--apply", action="store_true")
    ap.add_argument("--out", default=None)
    args = ap.parse_args(argv)
    legacy = _load_features(args.legacy_root, args.symbol)
    target = _load_features(args.target_root, args.symbol)
    if not legacy or not target:
        raise SystemExit(f"features missing: legacy={len(legacy)} target={len(target)}")
    ncal = max(2, int(len(target) * args.calib_frac))
    cal, hold = target[:ncal], target[ncal:]
    lreg = [f["features"].get("regime") or {} for f in legacy]
    lind_i = [f["features"]["micro"]["indicators"] for f in legacy]
    f = {k: round(_frac(lreg, k), 4) for k in ("IS_TREND", "IS_TREND_STRONG", "IS_EXPANDING", "IS_CHAOS",
                                               "IS_SQUEEZING", "HAS_VOLUME_SURGE")}
    # legacy CVD 的两个占比（按旧阈值 0.25/0.5，用指标现算，避免依赖旧的布尔）
    lcvd = [abs(x.get("cvd_intensity_ratio") or 0.0) for x in lind_i]
    f_cvd = round(sum(1 for x in lcvd if x > 0.25) / len(lcvd), 4)
    f_cvd_ext = round(sum(1 for x in lcvd if x > 0.5) / len(lcvd), 4)
    raw = _raw(cal)
    trend_th = _q(raw["trend"], 1 - f["IS_TREND"])
    trend_strong = max(_q(raw["trend"], 1 - f["IS_TREND_STRONG"]), trend_th + 0.005)
    vol_base = _q(raw["vol_exp"], 1 - f["IS_EXPANDING"])
    vol_ext = max(_q(raw["vol_exp"], 1 - f["IS_CHAOS"]), vol_base + 0.05)
    squeeze_th = _q(raw["squeeze"], f["IS_SQUEEZING"])
    volpart_th = _q(raw["vol_part"], 1 - f["HAS_VOLUME_SURGE"])
    # CVD：legacy 上旧阈值 0.25/0.5 从不触发（占比 0）→ 没有数据支持新阈值；保留旧值（两周期均禁用 CVD 动量）
    _cfgp = ROOT / "config" / "timeframes" / args.profile / "distill.yaml"
    _old_reg = (yaml.safe_load(_cfgp.read_text(encoding="utf-8")) or {}).get("regime") or {}
    if f_cvd < 0.005 or f_cvd_ext < 0.005:
        cvd_th = float(_old_reg.get("cvd_intensity_threshold", 0.25))
        cvd_ext = float(_old_reg.get("cvd_intensity_extreme", 0.5))
    else:
        cvd_th = _q(raw["cvd"], 1 - f_cvd)
        cvd_ext = max(_q(raw["cvd"], 1 - f_cvd_ext), cvd_th + 0.02)

    def r(x, nd=3):
        return None if x is None else round(float(x), nd)
    new = {
        "trend_intensity_threshold": r(trend_th, 3),
        "trend_intensity_strong": r(trend_strong, 3),
        "volatility_baseline_ratio": r(vol_base, 3),
        "volatility_extreme_ratio": r(vol_ext, 3),
        "squeeze_threshold": r(squeeze_th, 3),
        "min_volume_participation_ratio": r(volpart_th, 3),
        "cvd_intensity_threshold": r(cvd_th, 4),
        "cvd_intensity_extreme": r(cvd_ext, 4),
    }
    # 应用后检查（按新阈值重算 booleans，验证占比匹配；holdout 只观察）
    def fracs_with(feats, th):
        regs = []
        for fe in feats:
            m = fe["features"]["macro"]["indicators"]; i = fe["features"]["micro"]["indicators"]
            tr = abs(m.get("trend_intensity") or 0.0); ve = m.get("volatility_expansion_index")
            sq = m.get("squeeze_factor"); vp = m.get("volume_participation_ratio")
            cv = abs(i.get("cvd_intensity_ratio") or 0.0)
            regs.append({
                "IS_TREND": tr >= th["trend_intensity_threshold"],
                "IS_TREND_STRONG": tr > th["trend_intensity_strong"],
                "IS_EXPANDING": ve is not None and ve > th["volatility_baseline_ratio"],
                "IS_CHAOS": ve is not None and ve > th["volatility_extreme_ratio"],
                "IS_SQUEEZING": sq is not None and sq < th["squeeze_threshold"],
                "HAS_VOLUME_SURGE": vp is not None and vp > th["min_volume_participation_ratio"],
                "HAS_CVD_MOMENTUM": cv > th["cvd_intensity_threshold"],
            })
        return {k: round(_frac(regs, k), 3) for k in regs[0]}
    cal_frac = fracs_with(cal, new); hold_frac = fracs_with(hold, new)
    cfgp = ROOT / "config" / "timeframes" / args.profile / "distill.yaml"
    old_cfg = yaml.safe_load(cfgp.read_text(encoding="utf-8"))
    old_reg = old_cfg.get("regime") or {}
    now = _dt.datetime.now(_dt.timezone.utc)
    L = ["# 1h_4h regime 阈值校准（BTC 180d shadow，4h/1h）", "",
         f"> 生成：{now.isoformat(timespec='seconds')} · legacy features={len(legacy)}（backtest 29.4d）· target features={len(target)}（180d；calib 前 {len(cal)} / holdout {len(hold)}）",
         "> 目标：保持 **regime 占比** 与 legacy 15m/1h 一致；只用 calib 切片选阈值，holdout 仅验证。指标 bar 长度不缩放（EMA9/21/50/200 等）；LS/OI 阈值保留。", "",
         "## 阈值（旧 → 新）", "", "| 阈值 | legacy 旧值 | 目标 profile 校准值 |", "|---|---:|---:|"]
    for k, v in new.items():
        L.append(f"| {k} | {old_reg.get(k)} | **{v}** |")
    L += ["", "## regime 占比对照（legacy / target calib / target holdout）", "",
          "| 布尔 | legacy | target calib | target holdout |", "|---|---:|---:|---:|"]
    for k in ("IS_TREND", "IS_TREND_STRONG", "IS_EXPANDING", "IS_CHAOS", "IS_SQUEEZING", "HAS_VOLUME_SURGE", "HAS_CVD_MOMENTUM"):
        L.append(f"| {k} | {f.get(k, f_cvd if k == 'HAS_CVD_MOMENTUM' else '—')} | {cal_frac.get(k)} | {hold_frac.get(k)} |")
    L += ["", f"- legacy CVD 目标占比：HAS_CVD_MOMENTUM={f_cvd}；extreme={f_cvd_ext}（按旧阈值 0.25/0.5 现算）→ **两周期均≈0，CVD 阈值保留旧值 0.25/0.5**（不强行造阈值）",
          "- 说明：占比匹配是**结构目标**，不保证收益；calib/holdout 占比接近 legacy 表示 regime 定义尺度已对齐；holdout 差异反映市场分布漂移。", ""]
    if args.apply:
        text = cfgp.read_text(encoding="utf-8")
        import re
        for k, v in new.items():
            if v is None:
                continue
            text = re.sub(rf"^(\s*{re.escape(k)}:\s*)[^\s#]+", rf"\g<1>{v}", text, count=1, flags=re.M)
        cfgp.write_text(text, encoding="utf-8")
        L += [f"- **已写回** `{cfgp.relative_to(ROOT)}`（profile hash/distill_version 随之变化 → 需重建目标 profile features）。", ""]
    else:
        L += ["- （dry-run：未写回；加 --apply 才更新 distill.yaml）", ""]
    md = "\n".join(L) + "\n"
    if args.out:
        Path(args.out).write_text(md, encoding="utf-8")
    print(md)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
