"""All runtime settings come from env vars so the model endpoint can be swapped
(Requesty -> Lemonade -> Ollama) with no code changes."""
from __future__ import annotations
import os
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent

# One switch: FIRSTLIGHT_BACKEND=ollama | requesty | lemonade. LLM_BASE_URL / LLM_MODEL /
# LLM_API_KEY override the preset if set.
PRESETS = {
    "ollama":   {"base_url": "http://localhost:11434/v1", "model": "qwen3:4b-instruct", "key_env": None},
    "requesty": {"base_url": "https://router.requesty.ai/v1", "model": os.getenv("REQUESTY_MODEL", "nebius/qwen/qwen3-30b-a3b-instruct-2507"), "key_env": "REQUESTY_API_KEY"},
    # Same open weights as Ollama's qwen3:4b / qwen3:8b. Needs OPENROUTER_API_KEY.
    "openrouter": {"base_url": "https://openrouter.ai/api/v1", "model": "qwen/qwen3-8b", "key_env": "OPENROUTER_API_KEY"},
    "lemonade": {"base_url": "http://localhost:13305/api/v1", "model": "Qwen3-4B-GGUF", "key_env": None},
}
BACKEND = os.getenv("FIRSTLIGHT_BACKEND", "ollama")
_p = PRESETS[BACKEND]
LLM_BASE_URL = os.getenv("LLM_BASE_URL", _p["base_url"])
LLM_MODEL = os.getenv("LLM_MODEL", _p["model"])
LLM_API_KEY = os.getenv("LLM_API_KEY") or (os.getenv(_p["key_env"]) if _p["key_env"] else None) or "local"
LLM_TIMEOUT = float(os.getenv("LLM_TIMEOUT", "60"))
# Qwen3 thinks by default; "/no_think" in the prompt turns it off (faster, label-only output).
LLM_NO_THINK = os.getenv("LLM_NO_THINK", "1") == "1"


# In-repo corpus (repo/corpus) first, then a sibling first-aid-ai clone.
_REPO_CORPUS = ROOT.parent / "corpus"
_DEFAULT_KB = _REPO_CORPUS if _REPO_CORPUS.is_dir() else ROOT.parent / "first-aid-ai" / "corpus"
KB_DIR = Path(os.getenv("KB_DIR", str(_DEFAULT_KB)))
