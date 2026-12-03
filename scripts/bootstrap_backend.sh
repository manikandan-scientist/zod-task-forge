#!/usr/bin/env bash
set -euo pipefail

ROOT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
BACKEND_DIR="$ROOT_DIR/backend"
VENV_PYTHON="$BACKEND_DIR/.venv/bin/python"

if [ -x "$VENV_PYTHON" ]; then
  exit 0
fi

export PATH="$HOME/.local/bin:/root/.local/bin:$PATH"

if ! command -v uv >/dev/null 2>&1; then
  echo "[bootstrap] Installing uv..."
  curl -LsSf https://astral.sh/uv/install.sh | sh
  export PATH="$HOME/.local/bin:/root/.local/bin:$PATH"
fi

echo "[bootstrap] Creating Python 3.12 venv and installing backend/requirements.txt..."
uv venv "$BACKEND_DIR/.venv" --python 3.12
uv pip install --python "$VENV_PYTHON" -r "$BACKEND_DIR/requirements.txt"
echo "[bootstrap] Backend environment ready."
