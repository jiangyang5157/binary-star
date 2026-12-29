"""Human-gated YAML Patch Applier, Generation Ledger, and One-Command Rollback.

Safety invariants:
  1. Hard allowlist of mutable files (`config/llm_strategy.yaml`, `config/execution.yaml`,
     `config/instruments.yaml`). Any attempt to patch prompts (`config/prompts/*`) or
     Python code (`src/*`) raises `PermissionError`.
  2. Defaults to `execute=False` (dry-run preview with exact unified diff + config validation).
  3. Refuses to apply `advisory_low_sample` proposals unless `force_low_sample=True`.
  4. Saves byte-exact pre-change snapshots under `<DATA_ROOT>/evolution/snapshots/<gen_id>/`
     and logs every generation transition to `<DATA_ROOT>/evolution/generations.jsonl` so
     `rollback_generation()` restores the exact original file (including comments).
"""
from __future__ import annotations

import copy
from datetime import datetime, timezone
import difflib
import json
import os
from pathlib import Path
import secrets
import shutil
import tempfile
from typing import Any, Dict, List, Optional

import yaml

from src.evolution.telemetry import config_fingerprint
from src.execution.exit_policies import load_one_shot_exit_config
from src.pipeline.data import load_system_config
from src.pipeline.llm_strategy.light_gate import load_light_gate_config
from src.pipeline.llm_strategy.validation import load_hard_guard_config
from src.pipeline.symbol_config import load_instruments
from src.store.paths import data_root_for
from src.utils.path_utils import resolve_project_root

ALLOWED_TARGET_FILES = frozenset({
    "config/llm_strategy.yaml",
    "config/execution.yaml",
    "config/instruments.yaml",
})


def _resolve_data_root(cfg: Optional[dict] = None, *, data_root: Optional[Path] = None) -> Path:
    return Path(data_root) if data_root is not None else data_root_for(cfg or load_system_config())


def _generations_path(cfg: Optional[dict] = None, *, data_root: Optional[Path] = None) -> Path:
    return _resolve_data_root(cfg, data_root=data_root) / "evolution" / "generations.jsonl"


def _snapshots_root(cfg: Optional[dict] = None, *, data_root: Optional[Path] = None) -> Path:
    return _resolve_data_root(cfg, data_root=data_root) / "evolution" / "snapshots"


def _set_dotted(doc: dict, dotted_path: str, value: Any) -> Any:
    parts = [p for p in str(dotted_path).split(".") if p]
    if not parts:
        raise ValueError(f"empty patch path: {dotted_path!r}")
    cur: Any = doc
    for part in parts[:-1]:
        if not isinstance(cur, dict):
            raise ValueError(f"cannot traverse non-dict at {part!r} in {dotted_path!r}")
        if part not in cur or cur[part] is None:
            cur[part] = {}
        cur = cur[part]
    if not isinstance(cur, dict):
        raise ValueError(f"target parent is not dict for {dotted_path!r}")
    old = cur.get(parts[-1])
    cur[parts[-1]] = value
    return old


def _validate_candidate_yaml(target_rel: str, tmp_path: Path) -> None:
    """Validate candidate YAML using canonical project loaders before allowing write."""
    if target_rel == "config/llm_strategy.yaml":
        load_light_gate_config(str(tmp_path))
        load_hard_guard_config(str(tmp_path))
    elif target_rel == "config/execution.yaml":
        load_one_shot_exit_config(str(tmp_path))
    elif target_rel == "config/instruments.yaml":
        inst = load_instruments(str(tmp_path))
        if not inst:
            raise ValueError("instruments.yaml produced empty symbol map")


def apply_proposal(
    proposal: Dict[str, Any],
    *,
    cycle_id: str = "",
    execute: bool = False,
    force_low_sample: bool = False,
    project_root: Optional[Path] = None,
    data_root: Optional[Path] = None,
) -> Dict[str, Any]:
    """Dry-run (default) or apply a structured evolution proposal with snapshot & generation log."""
    root = Path(project_root) if project_root is not None else Path(resolve_project_root())
    target_rel = str(proposal.get("target_file") or "").strip()
    if target_rel not in ALLOWED_TARGET_FILES:
        raise PermissionError(
            f"Refused to patch non-allowlisted file {target_rel!r}. "
            f"Allowed YAML configs only: {sorted(ALLOWED_TARGET_FILES)}"
        )

    status = str(proposal.get("status") or "advisory_low_sample")
    if status != "ready" and not force_low_sample:
        raise ValueError(
            f"Proposal {proposal.get('id')!r} has status={status!r} "
            f"(sample_n={proposal.get('sample_n')} < min_sample_n={proposal.get('min_sample_n')}). "
            f"Pass force_low_sample=True to override."
        )

    patches = proposal.get("patches") or []
    if not patches:
        raise ValueError(f"Proposal {proposal.get('id')!r} contains no patches")

    target_abs = root / target_rel
    if not target_abs.is_file():
        raise FileNotFoundError(f"Target config not found: {target_abs}")

    before_text = target_abs.read_text(encoding="utf-8")
    before_doc = yaml.safe_load(before_text) or {}
    after_doc = copy.deepcopy(before_doc)

    applied_patches: List[Dict[str, Any]] = []
    for p in patches:
        path = str(p["path"])
        after_val = p["after"]
        actual_before = _set_dotted(after_doc, path, after_val)
        applied_patches.append({"path": path, "before": actual_before, "after": after_val})

    after_text = yaml.safe_dump(after_doc, sort_keys=False, allow_unicode=True)

    # Validate candidate YAML in a temporary sibling file before touching production config
    fd_chk, tmp_chk_name = tempfile.mkstemp(dir=str(target_abs.parent), suffix=".yaml.evo_check")
    tmp_check = Path(tmp_chk_name)
    try:
        with os.fdopen(fd_chk, "w", encoding="utf-8") as fh:
            fh.write(after_text)
        _validate_candidate_yaml(target_rel, tmp_check)
    finally:
        try:
            if tmp_check.exists():
                tmp_check.unlink()
        except OSError:
            pass

    diff = "".join(
        difflib.unified_diff(
            before_text.splitlines(keepends=True),
            after_text.splitlines(keepends=True),
            fromfile=f"a/{target_rel}",
            tofile=f"b/{target_rel}",
        )
    )
    before_fp = config_fingerprint(root)

    if not execute:
        return {
            "mode": "dry_run",
            "validated": True,
            "proposal_id": proposal.get("id"),
            "target_file": target_rel,
            "patches": applied_patches,
            "before_fingerprint": before_fp,
            "diff": diff,
        }

    # Execute: save byte-exact pre-change snapshot, write target atomically, append generation ledger
    snap_id = f"{datetime.now(timezone.utc).strftime('apply_%Y%m%dT%H%M%SZ')}_{secrets.token_hex(4)}"
    base_data_root = _resolve_data_root(data_root=data_root)
    snap_dir = base_data_root / "evolution" / "snapshots" / snap_id
    snap_dir.mkdir(parents=True, exist_ok=True)
    snap_file = snap_dir / Path(target_rel).name
    shutil.copy2(target_abs, snap_file)
    try:
        snap_file_stored = str(snap_file.relative_to(base_data_root))
    except ValueError:
        snap_file_stored = str(snap_file)

    fd_w, tmp_w_name = tempfile.mkstemp(dir=str(target_abs.parent), suffix=".yaml.tmp")
    tmp_write = Path(tmp_w_name)
    try:
        with os.fdopen(fd_w, "w", encoding="utf-8") as fh:
            fh.write(after_text)
        os.replace(tmp_write, target_abs)
    finally:
        try:
            if tmp_write.exists():
                tmp_write.unlink()
        except OSError:
            pass

    after_fp = config_fingerprint(root)
    gen_record = {
        "schema": "evolution_generation/v1",
        "event": "apply",
        "apply_id": snap_id,
        "applied_at": datetime.now(timezone.utc).isoformat(),
        "cycle_id": cycle_id,
        "proposal_id": proposal.get("id"),
        "layer": proposal.get("layer"),
        "title": proposal.get("title"),
        "target_file": target_rel,
        "patches": applied_patches,
        "before_fingerprint": before_fp,
        "after_fingerprint": after_fp,
        "snapshot_file": snap_file_stored,
        "ab_proof": proposal.get("ab_proof"),
    }
    gen_path = _generations_path(data_root=data_root)
    gen_path.parent.mkdir(parents=True, exist_ok=True)
    with gen_path.open("a", encoding="utf-8") as fh:
        fh.write(json.dumps(gen_record, ensure_ascii=False) + "\n")

    return {
        "mode": "execute",
        "validated": True,
        "apply_id": snap_id,
        "proposal_id": proposal.get("id"),
        "target_file": target_rel,
        "patches": applied_patches,
        "before_fingerprint": before_fp,
        "after_fingerprint": after_fp,
        "snapshot_file": snap_file_stored,
        "diff": diff,
    }


def list_generations(
    *,
    cfg: Optional[dict] = None,
    data_root: Optional[Path] = None,
) -> List[Dict[str, Any]]:
    """Read applied evolution generation & rollback history."""
    path = _generations_path(cfg, data_root=data_root)
    if not path.is_file():
        return []
    out: List[Dict[str, Any]] = []
    for line in path.read_text(encoding="utf-8").splitlines():
        line = line.strip()
        if not line:
            continue
        try:
            out.append(json.loads(line))
        except json.JSONDecodeError:
            continue
    return out


def rollback_generation(
    apply_id: str,
    *,
    execute: bool = False,
    project_root: Optional[Path] = None,
    data_root: Optional[Path] = None,
) -> Dict[str, Any]:
    """Restore byte-exact pre-change YAML snapshot for a previously applied generation."""
    root = Path(project_root) if project_root is not None else Path(resolve_project_root())
    gens = list_generations(data_root=data_root)
    match = next((g for g in reversed(gens) if g.get("apply_id") == apply_id and g.get("event") == "apply"), None)
    if match is None:
        raise KeyError(f"Generation apply_id not found: {apply_id!r}")

    target_rel = str(match["target_file"])
    if target_rel not in ALLOWED_TARGET_FILES:
        raise PermissionError(f"Refused to rollback non-allowlisted file: {target_rel!r}")
    raw_snap = Path(match["snapshot_file"])
    snap_file = raw_snap if raw_snap.is_absolute() else (_resolve_data_root(data_root=data_root) / raw_snap)
    if not snap_file.is_file():
        raise FileNotFoundError(f"Snapshot missing: {snap_file}")

    target_abs = root / target_rel
    cur_text = target_abs.read_text(encoding="utf-8")
    restore_text = snap_file.read_text(encoding="utf-8")
    diff = "".join(
        difflib.unified_diff(
            cur_text.splitlines(keepends=True),
            restore_text.splitlines(keepends=True),
            fromfile=f"a/{target_rel}",
            tofile=f"b/{target_rel}",
        )
    )
    if not execute:
        return {
            "mode": "dry_run",
            "rollback_of": apply_id,
            "target_file": target_rel,
            "diff": diff,
        }

    before_fp = config_fingerprint(root)
    fd_rb, tmp_rb_name = tempfile.mkstemp(dir=str(target_abs.parent), suffix=".yaml.tmp")
    tmp_write = Path(tmp_rb_name)
    try:
        with os.fdopen(fd_rb, "w", encoding="utf-8") as fh:
            fh.write(restore_text)
        _validate_candidate_yaml(target_rel, tmp_write)
        os.replace(tmp_write, target_abs)
    finally:
        try:
            if tmp_write.exists():
                tmp_write.unlink()
        except OSError:
            pass
    after_fp = config_fingerprint(root)

    rec = {
        "schema": "evolution_generation/v1",
        "event": "rollback",
        "rollback_of": apply_id,
        "applied_at": datetime.now(timezone.utc).isoformat(),
        "target_file": target_rel,
        "before_fingerprint": before_fp,
        "after_fingerprint": after_fp,
    }
    gen_path = _generations_path(data_root=data_root)
    with gen_path.open("a", encoding="utf-8") as fh:
        fh.write(json.dumps(rec, ensure_ascii=False) + "\n")

    return {
        "mode": "execute",
        "rollback_of": apply_id,
        "target_file": target_rel,
        "before_fingerprint": before_fp,
        "after_fingerprint": after_fp,
        "diff": diff,
    }
