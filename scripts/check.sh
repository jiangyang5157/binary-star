#!/usr/bin/env bash
# One-command quality gate for BinaryStar:
#   1) pyflakes static lint
#   2) mypy type check across all of src/
#   3) node --check syntax check on all Dashboard JS modules
#   4) config_validate.py strict YAML & template validation
#   5) full pytest unit test suite
set -euo pipefail

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
cd "$ROOT"

echo "==> [1/5] pyflakes (src/)"
pyflakes src/

echo "==> [2/5] mypy (src/)"
mypy --ignore-missing-imports --no-error-summary src/

echo "==> [3/5] JS syntax check (node --check)"
for f in src/dashboard/static/*.js; do
  node --check "$f"
done

echo "==> [4/5] config_validate.py"
python3 scripts/config_validate.py

echo "==> [5/5] pytest -q"
pytest -q

echo "ALL CHECKS PASSED."
