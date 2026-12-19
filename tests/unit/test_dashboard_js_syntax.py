"""Guard against broken dashboard JS slipping through the Python test suite."""
import shutil
import subprocess
from pathlib import Path

import pytest

NODE = shutil.which("node")
DASHBOARD_JS = sorted((Path(__file__).resolve().parents[2] / "src" / "dashboard" / "static").glob("*.js"))

pytestmark = pytest.mark.skipif(NODE is None, reason="node not installed")


@pytest.mark.parametrize("path", DASHBOARD_JS, ids=[p.name for p in DASHBOARD_JS])
def test_dashboard_javascript_parses(path):
    proc = subprocess.run(
        [NODE, "--check", str(path)],
        capture_output=True,
        text=True,
    )
    assert proc.returncode == 0, proc.stderr
