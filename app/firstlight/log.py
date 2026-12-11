"""One-line-per-step console logging. LOG_LEVEL=INFO (default) | DEBUG (adds prompts) | WARNING (quiet)."""
from __future__ import annotations
import logging
import os
import sys

log = logging.getLogger("firstlight")
if not log.handlers:
    _h = logging.StreamHandler(sys.stderr)
    _h.setFormatter(logging.Formatter("%(asctime)s.%(msecs)03d  %(message)s", "%H:%M:%S"))
    log.addHandler(_h)
    log.setLevel(os.getenv("LOG_LEVEL", "INFO").upper())
    log.propagate = False


def short(s, n: int = 80) -> str:
    s = " ".join(str(s).split())
    return s if len(s) <= n else s[: n - 1] + "…"
