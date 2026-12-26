#!/usr/bin/env bash
# Setup & verify the isolated TimesFM 3.0 (MLX) forecast runtime and local weights.
# Reads repo_id, revision, checkpoint_dir, and weights_sha256 directly from:
#   config/forecast_models/timesfm3_mlx_research.yaml
#
# Usage:
#   ./scripts/setup_timesfm.sh              # create .venv-forecast, install deps, download + verify weights
#   ./scripts/setup_timesfm.sh --check      # read-only check of venv, imports, weights & SHA-256
#   ./scripts/setup_timesfm.sh --skip-venv  # only download + verify model weights
set -euo pipefail

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
cd "$ROOT"

CONFIG_YAML="config/forecast_models/timesfm3_mlx_research.yaml"
VENV_DIR="${FORECAST_VENV:-.venv-forecast}"
PYTHON_BIN="${PYTHON_BIN:-python3}"

CHECK_ONLY=0
SKIP_VENV=0
SKIP_DOWNLOAD=0

for arg in "$@"; do
  case "$arg" in
    -h|--help)
      cat <<'EOF'
Usage: ./scripts/setup_timesfm.sh [--check] [--skip-venv] [--skip-download]

Prepares the isolated TimesFM 3.0 (Apple Silicon MLX) environment and downloads
the pinned checkpoint into the path configured in:
  config/forecast_models/timesfm3_mlx_research.yaml

Default locations:
  - Virtualenv : .venv-forecast/
  - Weights    : .models/timesfm-3.0-pytorch-297aa8f8/ (~1.2 GB)

Options:
  --check          Verify existing venv, imports, weights, and SHA-256 without modifying anything.
  --skip-venv      Skip creating .venv-forecast and pip install.
  --skip-download  Skip downloading weights (still runs SHA-256 check).
EOF
      exit 0
      ;;
    --check) CHECK_ONLY=1 ;;
    --skip-venv) SKIP_VENV=1 ;;
    --skip-download) SKIP_DOWNLOAD=1 ;;
    *) echo "Unknown argument: $arg (use --help)" >&2; exit 2 ;;
  esac
done

if [[ ! -f "$CONFIG_YAML" ]]; then
  echo "ERROR: Missing model profile: $CONFIG_YAML" >&2
  exit 1
fi

# Parse pinned model metadata directly from YAML (single source of truth).
eval "$("$PYTHON_BIN" - "$CONFIG_YAML" <<'PY'
import shlex, sys, yaml
cfg = yaml.safe_load(open(sys.argv[1], encoding="utf-8"))
for k in ("repo_id", "revision", "checkpoint_dir", "weights_sha256", "package_version"):
    print(f"TFM_{k.upper()}={shlex.quote(str(cfg.get(k) or ''))}")
PY
)"

WEIGHTS_FILE="${TFM_CHECKPOINT_DIR}/model.safetensors"
VENV_PY="${VENV_DIR}/bin/python"

echo "TimesFM model profile : $CONFIG_YAML"
echo "  venv                : $VENV_DIR"
echo "  checkpoint_dir      : $TFM_CHECKPOINT_DIR"
echo "  repo_id @ revision  : $TFM_REPO_ID @ $TFM_REVISION"

verify_all() {
  local ok=1
  if [[ ! -x "$VENV_PY" ]]; then
    echo "[FAIL] Forecast virtualenv not found: $VENV_PY" >&2
    return 1
  fi
  if "$VENV_PY" -c "import timesfm, mlx, huggingface_hub; print('[OK]   Imports: timesfm + mlx + huggingface_hub')" 2>/dev/null; then
    :
  else
    echo "[FAIL] Missing timesfm / mlx / huggingface_hub inside $VENV_DIR" >&2
    ok=0
  fi

  if [[ ! -f "$WEIGHTS_FILE" ]]; then
    echo "[FAIL] Weights file not found: $WEIGHTS_FILE" >&2
    return 1
  fi

  local actual_sha
  actual_sha="$("$VENV_PY" - "$WEIGHTS_FILE" <<'PY'
import hashlib, sys
h = hashlib.sha256()
with open(sys.argv[1], "rb") as f:
    for chunk in iter(lambda: f.read(1 << 20), b""):
        h.update(chunk)
print(h.hexdigest())
PY
)"
  if [[ -n "$TFM_WEIGHTS_SHA256" && "$actual_sha" != "$TFM_WEIGHTS_SHA256" ]]; then
    echo "[FAIL] SHA-256 mismatch on $WEIGHTS_FILE" >&2
    echo "       expected: $TFM_WEIGHTS_SHA256" >&2
    echo "       actual  : $actual_sha" >&2
    ok=0
  else
    echo "[OK]   Weights verified: $WEIGHTS_FILE (sha256=${actual_sha:0:12}...)"
  fi
  [[ "$ok" == "1" ]]
}

if [[ "$CHECK_ONLY" == "1" ]]; then
  verify_all
  exit $?
fi

if [[ "$SKIP_VENV" == "0" ]]; then
  if [[ ! -x "$VENV_PY" ]]; then
    echo "==> Creating isolated virtualenv at $VENV_DIR ..."
    "$PYTHON_BIN" -m venv "$VENV_DIR"
  fi
  echo "==> Installing TimesFM MLX dependencies into $VENV_DIR ..."
  "$VENV_DIR/bin/pip" install --upgrade pip >/dev/null
  "$VENV_DIR/bin/pip" install -e '.[forecast-mlx]' huggingface_hub
fi

if [[ "$SKIP_DOWNLOAD" == "0" ]]; then
  mkdir -p "$TFM_CHECKPOINT_DIR"
  echo "==> Downloading pinned weights into $TFM_CHECKPOINT_DIR (~1.2 GB) ..."
  "$VENV_PY" - "$TFM_REPO_ID" "$TFM_REVISION" "$TFM_CHECKPOINT_DIR" <<'PY'
import sys
from huggingface_hub import snapshot_download
repo_id, revision, local_dir = sys.argv[1], sys.argv[2], sys.argv[3]
snapshot_download(
    repo_id=repo_id,
    revision=revision,
    local_dir=local_dir,
    allow_patterns=["config.json", "model.safetensors"],
)
PY
fi

echo "==> Verifying installation & SHA-256 ..."
verify_all
echo "Done! TimesFM 3.0 MLX runtime is ready."
