"""Knowledge-base loader for the first-aid-ai corpus (corpus/protocols/*.yaml).
Swap this module to change KB source; the graph only uses the functions below."""
from __future__ import annotations
from functools import lru_cache
from typing import Optional
from pathlib import Path
import yaml
from . import config


@lru_cache(maxsize=1)
def load(kb_dir: Optional[str] = None) -> dict[str, dict]:
    d = Path(kb_dir or config.KB_DIR) / "protocols"
    out = {}
    for f in sorted(d.glob("*.yaml")):
        p = yaml.safe_load(f.read_text())
        # YAML may read unquoted yes/no as booleans; normalise answer keys.
        for node in p["nodes"].values():
            if node.get("type") == "question":
                node["answers"] = {_k(k): v for k, v in node["answers"].items()}
        out[p["id"]] = p
    return out


def _k(k) -> str:
    if k is True:
        return "yes"
    if k is False:
        return "no"
    return str(k)


def protocols() -> dict[str, dict]:
    return load()


def get(pid: str) -> dict:
    return load()[pid]


def node(pid: str, nid: str) -> dict:
    return load()[pid]["nodes"][nid]


def options(n: dict) -> list[dict]:
    """Listed answers for a node as [{key,label}]."""
    t = n["type"]
    if t == "question":
        labels = {"yes": "Yes", "no": "No", "unsure": "Not sure"}
        return [{"key": k, "label": labels.get(k, k)} for k in n["answers"]]
    if t == "choice":
        return [{"key": o["key"], "label": o["label"]} for o in n["options"]]
    if t == "procedure":
        return [{"key": "done", "label": "Done, next"}]
    return []


def next_node(n: dict, key: str) -> Optional[str]:
    t = n["type"]
    if t == "question":
        return n["answers"].get(key)
    if t == "choice":
        for o in n["options"]:
            if o["key"] == key:
                return o["next"]
        return None
    if t == "procedure":
        return n["next"]
    return None


START_PROTOCOL = "assess-scene"
