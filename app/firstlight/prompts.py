"""The two model prompts. These are what the evals tune."""
from __future__ import annotations
from . import kb

CLASSIFY_SYSTEM = """You route first-aid emergencies to a protocol. You never give medical advice.
Read what the user wrote and reply with exactly one protocol id from the list, "unsure", or "none".
Rules:
- Reply with the id only. No other words.
- Pick the protocol for the most dangerous problem mentioned.
- If someone collapsed or is hurt and the cause is unclear, reply assess-scene.
- If it is about an injury or illness but you cannot tell which protocol, reply unsure.
- If the message is not about an injury, illness or emergency at all (coding, chit-chat, general questions), reply none.

Protocols:
{catalog}"""


def catalog() -> str:
    lines = []
    for pid, p in kb.protocols().items():
        ex = "; ".join(p["match"]["phrases"][:5])
        lines.append(f"- {pid}: {p['title']} (e.g. {ex})")
    return "\n".join(lines)


def classify_messages(text: str) -> tuple[str, str]:
    return CLASSIFY_SYSTEM.format(catalog=catalog()), f"User: {text}\nProtocol id:"


MAP_SYSTEM = """You turn a person's reply into one of the listed answer keys for a first-aid question.
Reply with exactly one key from the list. No other words.
Rules:
- If the reply is hedged, unclear, or says they don't know, choose "unsure" if it is listed.
- If none of the keys fit, reply none."""


def map_messages(ask: str, options: list[dict], reply: str) -> tuple[str, str]:
    opts = "\n".join(f"- {o['key']}: {o['label']}" for o in options)
    return MAP_SYSTEM, f"Question: {ask}\nKeys:\n{opts}\nReply: {reply}\nKey:"
