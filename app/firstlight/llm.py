"""Thin OpenAI-compatible client (Requesty, Lemonade, Ollama all speak this)."""
from __future__ import annotations
import re
import time
from typing import Optional
from openai import OpenAI
from . import config
from .log import log, short

_client: OpenAI | None = None


def client() -> OpenAI:
    global _client
    if _client is None:
        _client = OpenAI(base_url=config.LLM_BASE_URL, api_key=config.LLM_API_KEY,
                         timeout=config.LLM_TIMEOUT)
    return _client


_THINK = re.compile(r"<think>.*?</think>", re.S | re.I)


def chat(system: str, user: str, model: Optional[str] = None, max_tokens: int = 64) -> str:
    if config.NO_THINK == "prompt" and model is None:
        user = user + "\n/no_think"
    m = model or config.LLM_MODEL
    log.debug("      llm prompt: %s", short(user, 300))
    t0 = time.perf_counter()
    r = client().chat.completions.create(
        model=model or config.LLM_MODEL,
        messages=[{"role": "system", "content": system}, {"role": "user", "content": user}],
        temperature=0,
        max_tokens=max_tokens,
        # qwen3:8b ignores /no_think on Ollama's OpenAI endpoint; this turns thinking off.
        **({"reasoning_effort": "none"} if config.NO_THINK == "reasoning_effort" else {}),
        # Ollama: keep the model loaded between calls (default unloads after 5 min idle).
        **({"extra_body": {"keep_alive": "60m"}} if ":11434" in config.LLM_BASE_URL else {}),
    )
    text = r.choices[0].message.content or ""
    out = _THINK.sub("", text).strip()
    u = getattr(r, "usage", None)
    toks = f" {u.prompt_tokens}->{u.completion_tokens} tok" if u else ""
    log.info("      llm %s %.0f ms%s -> %r", m, (time.perf_counter() - t0) * 1000, toks, short(out, 60))
    return out
