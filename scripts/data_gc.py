#!/usr/bin/env python3
"""Safe retention & orphan garbage collector for local BinaryStar data roots.

Targets ONLY regenerable per-bar JSON caches:
  1. `<data_root>/<SYMBOL>/observation/*.json` older than `--keep-days`
  2. `<data_root>/forecast_input/<spec_id>/*.json` (orphan specs + older than `--keep-days`)
  3. `<data_root>/forecast/<model>/*.json` (orphan specs + older than `--keep-days`)

HARD-PROTECTED (never scanned or deleted):
  - `<SYM>/history/` (compact Parquet raw OHLCV / funding / OI / taker)
  - `<SYM>/execution/`, `paper_live/` (real & paper trade ledgers)
  - `<SYM>/llm_strategy_run/`, `llm_strategy_eval/`, `llm_strategy_submission/`,
    `llm_strategy_chat_request/`, `execution_outcome_audit/`, `llm_outcome_audit/`
  - `logs/`, `live_presets.json`, `live.lock`, `ROOT_MANIFEST.json`, `manifest.json`

Safe to run while Live loops are active:
  - Defaults to `--dry-run` (pass `--execute` to actually delete).
  - Never deletes any file modified within `--min-mtime-hours` (default 24h).
  - Always preserves at least `--min-keep-per-dir` newest active files per directory.
"""
from __future__ import annotations

import argparse
import json
import os
import re
import sys
import time
from dataclasses import asdict, dataclass, field
from datetime import datetime, timezone
from pathlib import Path
from typing import Dict, Iterable, List, Optional, Set, Tuple

ROOT_DIR = Path(__file__).resolve().parents[1]
if str(ROOT_DIR) not in sys.path:
    sys.path.insert(0, str(ROOT_DIR))

from src.pipeline.data import load_system_config  # noqa: E402
from src.pipeline.forecast.contract import standard_forecast_spec_ids  # noqa: E402
from src.pipeline.forecast.view import supported_symbols  # noqa: E402
from src.pipeline.symbol_config import load_instruments  # noqa: E402
from src.store.paths import data_root_for  # noqa: E402
from src.utils.path_utils import resolve_project_root  # noqa: E402

_TS_PREFIX_RE = re.compile(r"^(\d{8}T\d{6}Z)_")
_SPEC_ID_RE = re.compile(rb'"input_spec"\s*:\s*\{[^{}]*?"id"\s*:\s*"([^"]+)"')


@dataclass
class CategoryStats:
    category: str
    total_files: int = 0
    total_bytes: int = 0
    delete_expired_files: int = 0
    delete_expired_bytes: int = 0
    delete_orphan_files: int = 0
    delete_orphan_bytes: int = 0
    kept_files: int = 0
    kept_bytes: int = 0
    deleted_files: int = 0
    deleted_bytes: int = 0
    errors: List[str] = field(default_factory=list)

    @property
    def delete_files(self) -> int:
        return self.delete_expired_files + self.delete_orphan_files

    @property
    def delete_bytes(self) -> int:
        return self.delete_expired_bytes + self.delete_orphan_bytes


def parse_artifact_ts(filename: str) -> Optional[datetime]:
    """Parse leading UTC timestamp `YYYYMMDDTHHMMSSZ_` from artifact filenames."""
    m = _TS_PREFIX_RE.match(filename)
    if not m:
        return None
    try:
        return datetime.strptime(m.group(1), "%Y%m%dT%H%M%SZ").replace(tzinfo=timezone.utc)
    except ValueError:
        return None


def extract_forecast_spec_id(path: Path) -> Optional[str]:
    """Fast extraction of `input_spec.id` from a forecast JSON without full parse."""
    try:
        with path.open("rb") as fh:
            head = fh.read(2048)
        m = _SPEC_ID_RE.search(head)
        if m:
            return m.group(1).decode("utf-8", errors="ignore")
        # Fallback to full JSON decode if input_spec appears later in file
        data = json.loads(path.read_text(encoding="utf-8"))
        inp = data.get("input_spec")
        if isinstance(inp, dict) and inp.get("id"):
            return str(inp["id"])
        if isinstance(inp, str) and inp:
            return inp
    except Exception:  # noqa: BLE001
        return None
    return None


def discover_active_forecast_specs(project_root: Optional[Path] = None) -> Set[str]:
    """Return canonical active forecast spec IDs from dynamic 1h templates + active YAMLs."""
    root = Path(project_root) if project_root is not None else Path(resolve_project_root())
    active: Set[str] = set()
    syms: Set[str] = set()
    try:
        syms.update(str(s).upper() for s in load_instruments().keys())
    except Exception:  # noqa: BLE001
        pass
    try:
        syms.update(str(s).upper() for s in supported_symbols())
    except Exception:  # noqa: BLE001
        pass
    for sym in sorted(syms):
        try:
            spec_map = standard_forecast_spec_ids(sym)
            vals = spec_map.values() if isinstance(spec_map, dict) else spec_map
            active.update(str(v) for v in vals if v)
        except Exception:  # noqa: BLE001
            pass
    fi_cfg_dir = root / "config" / "forecast_inputs"
    if fi_cfg_dir.is_dir():
        for p in fi_cfg_dir.glob("*.yaml"):
            if p.is_file():
                active.add(p.stem)
    return active


def _iter_json_entries(directory: Path) -> List[Tuple[Path, int, float, Optional[datetime]]]:
    entries: List[Tuple[Path, int, float, Optional[datetime]]] = []
    if not directory.is_dir():
        return entries
    with os.scandir(directory) as it:
        for de in it:
            if not de.is_file() or not de.name.endswith(".json"):
                continue
            try:
                st = de.stat()
            except OSError:
                continue
            entries.append((Path(de.path), st.st_size, st.st_mtime, parse_artifact_ts(de.name)))
    return entries


def _plan_directory_prune(
    entries: List[Tuple[Path, int, float, Optional[datetime]]],
    *,
    now_ts: float,
    cutoff_ts: float,
    min_mtime_cutoff: float,
    min_keep: int,
    force_orphan: bool = False,
    active_specs: Optional[Set[str]] = None,
    inspect_forecast_spec: bool = False,
) -> Tuple[List[Tuple[Path, int, str]], List[Tuple[Path, int]]]:
    """Return (to_delete[(path, size, reason)], to_keep[(path, size)])."""
    # Sort newest first so we can always retain the newest `min_keep` active files.
    def _sort_key(item: Tuple[Path, int, float, Optional[datetime]]) -> Tuple[float, str]:
        p, _, mtime, dt = item
        return (dt.timestamp() if dt is not None else mtime, p.name)

    ordered = sorted(entries, key=_sort_key, reverse=True)
    to_delete: List[Tuple[Path, int, str]] = []
    to_keep: List[Tuple[Path, int]] = []
    active_kept = 0

    for path, size, mtime, dt in ordered:
        # Never touch recently written files (protects active LiveLoop / warm worker).
        if mtime >= min_mtime_cutoff:
            to_keep.append((path, size))
            if not force_orphan:
                active_kept += 1
            continue

        if force_orphan:
            to_delete.append((path, size, "orphan"))
            continue

        # Fast-path timestamp check before opening any JSON.
        file_ts = dt.timestamp() if dt is not None else None
        is_expired = file_ts is not None and file_ts < cutoff_ts

        if is_expired:
            if active_kept < min_keep:
                # Peek spec_id if forecast dir so we don't accidentally count an orphan toward min_keep.
                if inspect_forecast_spec and active_specs is not None:
                    sid = extract_forecast_spec_id(path)
                    if sid is not None and sid not in active_specs:
                        to_delete.append((path, size, "orphan"))
                        continue
                to_keep.append((path, size))
                active_kept += 1
            else:
                to_delete.append((path, size, "expired"))
            continue

        # File is within retention window; optionally prune orphan forecast specs.
        if inspect_forecast_spec and active_specs is not None:
            sid = extract_forecast_spec_id(path)
            if sid is not None and sid not in active_specs:
                to_delete.append((path, size, "orphan"))
                continue

        to_keep.append((path, size))
        active_kept += 1

    return to_delete, to_keep


def run_data_gc(
    data_root: Path,
    *,
    keep_days: float = 30.0,
    min_keep_per_dir: int = 8,
    min_mtime_hours: float = 24.0,
    prune_orphan_specs: bool = True,
    categories: Iterable[str] = ("observation", "forecast", "forecast_input"),
    execute: bool = False,
    active_specs: Optional[Set[str]] = None,
    now_ts: Optional[float] = None,
) -> Dict[str, object]:
    """Scan (and optionally prune) old/orphan observation & forecast JSON caches."""
    now = float(now_ts if now_ts is not None else time.time())
    cutoff_ts = now - max(0.0, float(keep_days)) * 86400.0
    min_mtime_cutoff = now - max(0.0, float(min_mtime_hours)) * 3600.0
    cats = set(categories)
    specs = set(active_specs) if active_specs is not None else discover_active_forecast_specs()

    results: Dict[str, CategoryStats] = {}
    empty_orphan_dirs: List[Path] = []

    def _apply(cat: str, to_delete: List[Tuple[Path, int, str]], to_keep: List[Tuple[Path, int]]) -> None:
        st = results.setdefault(cat, CategoryStats(category=cat))
        for p, sz in to_keep:
            st.total_files += 1
            st.total_bytes += sz
            st.kept_files += 1
            st.kept_bytes += sz
        for p, sz, reason in to_delete:
            st.total_files += 1
            st.total_bytes += sz
            if reason == "orphan":
                st.delete_orphan_files += 1
                st.delete_orphan_bytes += sz
            else:
                st.delete_expired_files += 1
                st.delete_expired_bytes += sz
            if execute:
                try:
                    p.unlink()
                    st.deleted_files += 1
                    st.deleted_bytes += sz
                except OSError as exc:
                    st.errors.append(f"{p}: {exc}")

    # 1. Per-symbol observation caches
    if "observation" in cats and data_root.is_dir():
        results.setdefault("observation", CategoryStats(category="observation"))
        for child in sorted(data_root.iterdir()):
            if not child.is_dir() or child.name in ("forecast", "forecast_input", "logs", "paper_live"):
                continue
            obs_dir = child / "observation"
            if not obs_dir.is_dir():
                continue
            entries = _iter_json_entries(obs_dir)
            to_del, to_keep = _plan_directory_prune(
                entries,
                now_ts=now,
                cutoff_ts=cutoff_ts,
                min_mtime_cutoff=min_mtime_cutoff,
                min_keep=min_keep_per_dir,
            )
            _apply("observation", to_del, to_keep)

    # 2. Forecast inputs (one directory per spec_id)
    if "forecast_input" in cats:
        results.setdefault("forecast_input", CategoryStats(category="forecast_input"))
        fi_root = data_root / "forecast_input"
        if fi_root.is_dir():
            for spec_dir in sorted(fi_root.iterdir()):
                if not spec_dir.is_dir():
                    continue
                is_orphan = prune_orphan_specs and bool(specs) and (spec_dir.name not in specs)
                entries = _iter_json_entries(spec_dir)
                to_del, to_keep = _plan_directory_prune(
                    entries,
                    now_ts=now,
                    cutoff_ts=cutoff_ts,
                    min_mtime_cutoff=min_mtime_cutoff,
                    min_keep=0 if is_orphan else min_keep_per_dir,
                    force_orphan=is_orphan,
                )
                _apply("forecast_input", to_del, to_keep)
                if is_orphan and not to_keep:
                    empty_orphan_dirs.append(spec_dir)

    # 3. Forecasts (one directory per model_profile; mixed specs inside — enforce per-spec min_keep floor)
    if "forecast" in cats:
        results.setdefault("forecast", CategoryStats(category="forecast"))
        fc_root = data_root / "forecast"
        if fc_root.is_dir():
            for model_dir in sorted(fc_root.iterdir()):
                if not model_dir.is_dir():
                    continue
                entries = _iter_json_entries(model_dir)
                by_spec: Dict[Optional[str], List[Tuple[Path, int, float, Optional[datetime]]]] = {}
                for item in entries:
                    sid = extract_forecast_spec_id(item[0])
                    by_spec.setdefault(sid, []).append(item)
                for sid, spec_entries in by_spec.items():
                    is_orphan = (
                        prune_orphan_specs
                        and bool(specs)
                        and sid is not None
                        and (sid not in specs)
                    )
                    to_del, to_keep = _plan_directory_prune(
                        spec_entries,
                        now_ts=now,
                        cutoff_ts=cutoff_ts,
                        min_mtime_cutoff=min_mtime_cutoff,
                        min_keep=0 if is_orphan else min_keep_per_dir,
                        force_orphan=is_orphan,
                    )
                    _apply("forecast", to_del, to_keep)

    removed_dirs = 0
    if execute:
        for d in empty_orphan_dirs:
            try:
                if d.is_dir() and not any(d.iterdir()):
                    d.rmdir()
                    removed_dirs += 1
            except OSError:
                pass

    totals = {
        "total_files": sum(s.total_files for s in results.values()),
        "total_bytes": sum(s.total_bytes for s in results.values()),
        "reclaimable_files": sum(s.delete_files for s in results.values()),
        "reclaimable_bytes": sum(s.delete_bytes for s in results.values()),
        "kept_files": sum(s.kept_files for s in results.values()),
        "kept_bytes": sum(s.kept_bytes for s in results.values()),
        "deleted_files": sum(s.deleted_files for s in results.values()),
        "deleted_bytes": sum(s.deleted_bytes for s in results.values()),
        "removed_orphan_dirs": removed_dirs,
    }
    return {
        "mode": "execute" if execute else "dry_run",
        "data_root": str(data_root),
        "keep_days": keep_days,
        "min_keep_per_dir": min_keep_per_dir,
        "min_mtime_hours": min_mtime_hours,
        "prune_orphan_specs": prune_orphan_specs,
        "active_specs_count": len(specs),
        "categories": {k: asdict(v) for k, v in results.items()},
        "totals": totals,
    }


def _fmt_mb(n_bytes: int) -> str:
    if n_bytes >= 1_000_000_000:
        return f"{n_bytes / 1e9:.2f} GB"
    return f"{n_bytes / 1e6:.1f} MB"


def _print_report(report: Dict[str, object]) -> None:
    mode = "EXECUTE (deleted)" if report["mode"] == "execute" else "DRY-RUN (no files modified)"
    print(f"=== BinaryStar Data GC [{mode}] ===")
    print(
        f"root={report['data_root']} | keep_days={report['keep_days']} | "
        f"min_mtime_hours={report['min_mtime_hours']} | min_keep={report['min_keep_per_dir']} | "
        f"active_specs={report['active_specs_count']}"
    )
    print(f"{'Category':<16} {'Total':>18} {'Expired':>18} {'Orphan':>18} {'Keep':>18}")
    print("-" * 92)
    cats = report["categories"]
    assert isinstance(cats, dict)
    for name, s in cats.items():
        print(
            f"{name:<16} "
            f"{s['total_files']:>7d} ({_fmt_mb(s['total_bytes']):>8}) "
            f"{s['delete_expired_files']:>7d} ({_fmt_mb(s['delete_expired_bytes']):>8}) "
            f"{s['delete_orphan_files']:>7d} ({_fmt_mb(s['delete_orphan_bytes']):>8}) "
            f"{s['kept_files']:>7d} ({_fmt_mb(s['kept_bytes']):>8})"
        )
    tot = report["totals"]
    assert isinstance(tot, dict)
    print("-" * 92)
    action_label = "Deleted" if report["mode"] == "execute" else "Reclaimable"
    action_files = tot["deleted_files"] if report["mode"] == "execute" else tot["reclaimable_files"]
    action_bytes = tot["deleted_bytes"] if report["mode"] == "execute" else tot["reclaimable_bytes"]
    print(
        f"TOTAL: {tot['total_files']} files ({_fmt_mb(tot['total_bytes'])}) | "
        f"{action_label}: {action_files} files ({_fmt_mb(action_bytes)}) | "
        f"Remaining: {tot['kept_files']} files ({_fmt_mb(tot['kept_bytes'])})"
    )


def main(argv: Optional[List[str]] = None) -> int:
    ap = argparse.ArgumentParser(description="Safe GC for regenerable observation & forecast JSON caches.")
    ap.add_argument("--data-root", default=None, help="Override data root (defaults to config/system.yaml data.root)")
    ap.add_argument("--keep-days", type=float, default=30.0, help="Retention window in days (default: 30)")
    ap.add_argument("--min-keep-per-dir", type=int, default=8, help="Always retain at least N newest active files per dir")
    ap.add_argument("--min-mtime-hours", type=float, default=24.0, help="Never delete files modified within N hours (default: 24)")
    ap.add_argument("--no-orphan-specs", action="store_true", help="Do not prune files from archived/inactive forecast specs")
    ap.add_argument(
        "--categories",
        default="observation,forecast,forecast_input",
        help="Comma-separated subset of: observation,forecast,forecast_input",
    )
    ap.add_argument("--execute", action="store_true", help="Actually delete matched files (default is dry-run)")
    ap.add_argument("--json", action="store_true", help="Emit JSON summary")
    args = ap.parse_args(argv)

    data_root = Path(args.data_root) if args.data_root else data_root_for(load_system_config())
    cats = [c.strip() for c in str(args.categories).split(",") if c.strip()]
    report = run_data_gc(
        data_root,
        keep_days=args.keep_days,
        min_keep_per_dir=args.min_keep_per_dir,
        min_mtime_hours=args.min_mtime_hours,
        prune_orphan_specs=not args.no_orphan_specs,
        categories=cats,
        execute=args.execute,
    )
    if args.json:
        print(json.dumps(report, indent=2))
    else:
        _print_report(report)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
