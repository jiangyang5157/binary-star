"""Version, git-commit and file-hash helpers.

Extracted from the former ``pipeline_utils`` grab-bag.
"""
import hashlib
import os
import subprocess
from functools import lru_cache


def get_file_hash(file_path: str) -> str:
    """Calculates a short MD5 hash of a file's content to track prompt/config versions."""
    try:
        if not os.path.exists(file_path) or not os.path.isfile(file_path):
            return "unavailable"
        with open(file_path, "rb") as f:
            return hashlib.md5(f.read()).hexdigest()[:8]
    except Exception:
        return "unavailable"


@lru_cache(maxsize=1)
def get_project_version() -> str:
    """Return the installed binary-star version from package metadata.

    Reads from importlib.metadata (pyproject.toml).  Falls back to
    ``"0.0.0.dev"`` when the package is not installed (e.g. raw
    ``python run.py`` without ``pip install -e .``).
    """
    try:
        from importlib.metadata import version
        return version("binary-star")
    except Exception:
        return "0.0.0.dev"


@lru_cache(maxsize=1)
def get_git_commit(short: bool = True) -> str:
    """Return the current HEAD commit hash, or ``"unknown"``.

    Uses subprocess to avoid a hard dependency on GitPython.
    """
    try:
        args = ["git", "rev-parse", "--short=8", "HEAD"] if short else ["git", "rev-parse", "HEAD"]
        result = subprocess.run(
            args,
            capture_output=True,
            text=True,
            timeout=5,
        )
        if result.returncode == 0:
            return result.stdout.strip()
    except Exception:
        pass
    return "unknown"
