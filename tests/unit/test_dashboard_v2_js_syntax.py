"""Guard against broken dashboard JS slipping through the Python test suite."""
import shutil
import subprocess
from pathlib import Path

import pytest

NODE = shutil.which("node")
V2_JS = sorted((Path(__file__).resolve().parents[2] / "src" / "dashboard" / "static" / "v2").glob("*.js"))

pytestmark = pytest.mark.skipif(NODE is None, reason="node not installed")


@pytest.mark.parametrize("path", V2_JS, ids=[p.name for p in V2_JS])
def test_v2_javascript_parses(path):
    proc = subprocess.run(
        [NODE, "--check", str(path)],
        capture_output=True,
        text=True,
    )
    assert proc.returncode == 0, proc.stderr
