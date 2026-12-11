#!/bin/sh
# Usage: ./run.sh [profile] [port]   e.g. ./run.sh local   ./run.sh remote
# First run sets everything up: Python venv + packages, and the Ollama model for local profiles.
cd "$(dirname "$0")"
[ -n "$1" ] && export PROFILE="$1"

command -v python3 >/dev/null 2>&1 || { echo "Error: python3 not found. Install Python 3.9+ and retry." >&2; exit 1; }

# 1. Python environment (created once).
if [ ! -x .venv/bin/python ]; then
  echo "First run: creating .venv and installing requirements..."
  python3 -m venv .venv || { echo "Error: could not create .venv (python3 -m venv)." >&2; exit 1; }
  .venv/bin/pip install -q -r requirements.txt || { echo "Error: pip install failed (are you online?)." >&2; exit 1; }
fi
PY=.venv/bin/python

# 2. Local Ollama profiles use firstlight-4b/8b: same weights, context pinned to 4k so a big
# machine-wide Ollama context setting can't push the model onto the CPU. Created once.
MODEL=$($PY -c 'from firstlight import config as c; print(c.LLM_MODEL if ":11434" in c.LLM_BASE_URL else "")') || exit 1
case "$MODEL" in firstlight-*)
  command -v ollama >/dev/null 2>&1 || { echo "Error: ollama not found. Install it from https://ollama.com and retry." >&2; exit 1; }
  ollama list >/dev/null 2>&1 || { echo "Error: Ollama is not running. Open the Ollama app (or run 'ollama serve') and retry." >&2; exit 1; }
  if ! ollama list | grep -q "^$MODEL"; then
    BASE=$(awk 'toupper($1)=="FROM"{print $2; exit}' "ollama/$MODEL.Modelfile")
    if [ -n "$BASE" ] && ! ollama list | grep -q "^$BASE"; then
      echo "Downloading base model $BASE (once, needs internet)..."
      ollama pull "$BASE" || exit 1
    fi
    echo "Creating Ollama model $MODEL (4k context)..."
    ollama create "$MODEL" -f "ollama/$MODEL.Modelfile" || exit 1
  fi;;
esac

echo "FirstLight starting: open http://localhost:${2:-8000}"
exec "$PY" -m uvicorn firstlight.api:app --port "${2:-8000}"
