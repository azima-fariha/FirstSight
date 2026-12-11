#!/bin/sh
# Usage: ./run.sh [profile] [port]   e.g. ./run.sh local   ./run.sh remote
cd "$(dirname "$0")"
[ -n "$1" ] && export PROFILE="$1"
[ -x .venv/bin/python ] && PY=.venv/bin/python || PY=python3
# Local Ollama profiles use firstlight-4b/8b: same weights, context pinned to 4k so a big
# machine-wide Ollama context setting can't push the model onto the CPU. Create once.
MODEL=$($PY -c 'from firstlight import config as c; print(c.LLM_MODEL if ":11434" in c.LLM_BASE_URL else "")') || exit 1
case "$MODEL" in firstlight-*)
  if ! ollama list | grep -q "^$MODEL"; then
    echo "Creating Ollama model $MODEL (4k context)…"
    ollama create "$MODEL" -f "ollama/$MODEL.Modelfile" || exit 1
  fi;;
esac
exec "$PY" -m uvicorn firstlight.api:app --port "${2:-8000}"
