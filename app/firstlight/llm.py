"""Thin OpenAI-compatible client (Requesty, Lemonade, Ollama all speak this)."""
from __future__ import annotations
import re
from typing import Optional
from openai import OpenAI
from . import config

_client: OpenAI | None = None


def client() -> OpenAI:
    global _client
    if _client is None:
        _client = OpenAI(base_url=config.LLM_BASE_URL, api_key=config.LLM_API_KEY,
                         timeout=config.LLM_TIMEOUT)
    return _client


_THINK = re.compile(r"<think>.*?</think>", re.S | re.I)


def chat(system: str, user: str, model: Optional[str] = None, max_tokens: int = 64) -> str:
    if config.LLM_NO_THINK and model is None:
        user = user + "\n/no_think"
    r = client().chat.completions.create(
        model=model or config.LLM_MODEL,
        messages=[{"role": "system", "content": system}, {"role": "user", "content": user}],
        temperature=0,
        max_tokens=max_tokens,
        # qwen3:8b ignores /no_think on Ollama's OpenAI endpoint; this turns thinking off.
        **({"reasoning_effort": "none"} if config.LLM_NO_THINK and config.BACKEND == "ollama" else {}),
    )
    text = r.choices[0].message.content or ""
    return _THINK.sub("", text).strip()
