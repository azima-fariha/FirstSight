"""All runtime settings come from env vars so the model endpoint can be swapped
(Requesty -> Lemonade -> Ollama) with no code changes."""
from __future__ import annotations
import os
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent

# Load ROOT/.env (KEY=value lines) without overriding vars already set in the shell.
_env = ROOT / ".env"
if _env.is_file():
    for _line in _env.read_text().splitlines():
        _line = _line.strip()
        if _line and not _line.startswith("#") and "=" in _line:
            _k, _v = _line.split("=", 1)
            os.environ.setdefault(_k.strip(), _v.strip().strip('"').strip("'"))

# Run profiles live in ROOT/profiles.yaml. Pick one with PROFILE=<name> (shell or .env).
# LLM_BASE_URL / LLM_MODEL / LLM_API_KEY still override the profile if set.
import yaml
_cfg = yaml.safe_load((ROOT / "profiles.yaml").read_text())
PROFILE = os.getenv("PROFILE") or os.getenv("FIRSTLIGHT_BACKEND") or _cfg.get("default", "local")
if PROFILE not in _cfg["profiles"]:
    raise SystemExit(f"Unknown PROFILE {PROFILE!r}. Choose one of: {', '.join(_cfg['profiles'])}")
_p = _cfg["profiles"][PROFILE]
BACKEND = PROFILE
LLM_BASE_URL = os.getenv("LLM_BASE_URL", _p["base_url"])
LLM_MODEL = os.getenv("LLM_MODEL", _p["model"])
LLM_API_KEY = os.getenv("LLM_API_KEY") or (os.getenv(_p["key_env"]) if _p.get("key_env") else None) or "local"
LLM_TIMEOUT = float(os.getenv("LLM_TIMEOUT", "60"))
# How to turn Qwen3 thinking off: "off" (model doesn't think), "reasoning_effort", or "prompt" (/no_think).
NO_THINK = str(os.getenv("LLM_NO_THINK_MODE", _p.get("no_think", "off")))
if NO_THINK in ("False", "false"):  # YAML reads bare `off` as False
    NO_THINK = "off"


# In-repo corpus (repo/corpus) first, then a sibling first-aid-ai clone.
_REPO_CORPUS = ROOT.parent / "corpus"
_DEFAULT_KB = _REPO_CORPUS if _REPO_CORPUS.is_dir() else ROOT.parent / "first-aid-ai" / "corpus"
KB_DIR = Path(os.getenv("KB_DIR", str(_DEFAULT_KB)))
