"""Who is being helped: "self" (the injured person is using the app) or "other" (a helper).

The corpus is written for a helper ("your friend", "they"). In self mode we rewrite pronouns with
fixed rules (no model), and mark lines that only a second person can do as helper lines, so the
UI can show them as "Ask someone nearby to: ...". Protocols where the injured person cannot act
(CPR, unresponsive) stay in helper wording with a note to show the screen to someone nearby.
"""
from __future__ import annotations
import re
from typing import Optional

# Protocols the injured person cannot do on themselves.
HELPER_ONLY = {"cpr", "unresponsive-breathing", "drowning", "seizure", "assess-scene", "head-spine-injury"}
HELPER_NOTE = ("You can't do these steps on yourself. Show this screen to anyone nearby, "
               "or shout for help, then keep it open for them.")

# ---------- detecting who from the first message ----------
_OTHER = re.compile(
    r"\b(he|she|him|his|hers?|they|them|their|someone|somebody|some ?one|friend|wife|husband|partner|son|daughter|"
    r"kid|child|baby|toddler|mum|mom|dad|father|mother|brother|sister|grandma|grandpa|man|woman|guy|girl|boy|"
    r"person|people|hiker|climber|colleague|neighbou?r|stranger|patient|victim)\b", re.I)
_SELF = re.compile(r"\b(i|i'm|im|i've|ive|i'd|me|my|myself|mine)\b", re.I)
_MY_OTHER = re.compile(r"\bmy (friend|wife|husband|partner|son|daughter|kid|child|baby|mum|mom|dad|brother|sister|"
                       r"colleague|neighbou?r|grandma|grandpa|boyfriend|girlfriend|dog)\b", re.I)


def detect(text: str) -> Optional[str]:
    """'self', 'other', or None when the message doesn't say."""
    t = text or ""
    if _MY_OTHER.search(t) or _OTHER.search(t):
        return "other"
    if _SELF.search(t):
        return "self"
    return None


# ---------- helper-only lines ----------
_HELPER_LINE = re.compile(
    r"\b(stay with|stand (behind|beside)|kneel|roll (them|your friend)|turn (them|your friend)|carry|drag|"
    r"pull (them|your friend)|lay (them|your friend)|tilt (their|the) head|lift (their|the) chin|"
    r"breaths? into|blow|push hard|chest compressions|press down hard in the middle of (their|the) chest|"
    r"rescue|reach (them|your friend)|throw|talk to (them|your friend)|tell (them|your friend)|ask (them|your friend)|"
    r"watch (them|your friend|their breathing)|check (on )?(them|your friend|their breathing)|between (them|your friend) and|"
    r"put (them|your friend)|move (them|your friend)|hold (them|your friend)|help (them|your friend)|"
    r"have (them|your friend)|let (them|your friend)|search their|look in (their|the) mouth|"
    r"around (their|the) waist|between the shoulder blades|leave (them|your friend))\b", re.I)


def is_helper_line(text: str) -> bool:
    return bool(_HELPER_LINE.search(text or ""))


# ---------- pronoun rewrite (ordered rules) ----------
_VERBS_3S = r"(feels|seems|looks|needs|keeps|starts|stops|gets|becomes|says|wants|knows|vomits|breathes|wakes|responds|answers|moves|falls|coughs|sweats|shivers|takes)"
RULES = [
    (r"\byour friend's\b", "your"),
    (r"\bIs your friend\b", "Are you"), (r"\bis your friend\b", "are you"),
    (r"\bDoes your friend\b", "Do you"), (r"\bdoes your friend\b", "do you"),
    (r"\bHas your friend\b", "Have you"), (r"\bhas your friend\b", "have you"),
    (r"\bWas your friend\b", "Were you"), (r"\bDid your friend\b", "Did you"),
    (r"\bCan your friend\b", "Can you"), (r"\bcan your friend\b", "can you"),
    (r"\byour friend is\b", "you are"), (r"\byour friend has\b", "you have"), (r"\byour friend was\b", "you were"),
    (r"\byour friend yourselves\b", "yourself"),
    (r"\b[Yy]our friend\b", "you"),
    (r"\bAre they\b", "Are you"), (r"\bare they\b", "are you"),
    (r"\bIs it\b", "Is it"),
    (r"\bthey're\b", "you're"), (r"\bThey're\b", "You're"),
    (r"\bthey are\b", "you are"), (r"\bThey are\b", "You are"),
    (r"\bthey have\b", "you have"), (r"\bThey have\b", "You have"),
    (r"\bthey were\b", "you were"), (r"\bthey was\b", "you were"),
    (r"\bthemselves\b", "yourself"),
    (r"\btheirs\b", "yours"),
    (r"\btheir\b", "your"), (r"\bTheir\b", "Your"),
    (r"\bkeep them\b", "keep yourself"), (r"\bKeep them\b", "Keep yourself"),
    (r"\bthem\b", "you"),
    (r"\bthey\b", "you"), (r"\bThey\b", "You"),
    (rf"\byou {_VERBS_3S}\b", None),  # "you feels" -> "you feel"
    (r"\byou is\b", "you are"), (r"\byou has\b", "you have"), (r"\byou does\b", "you do"), (r"\byou was\b", "you were"),
    (r"\bIs you\b", "Are you"), (r"\bis you\b", "are you"), (r"\bDoes you\b", "Do you"), (r"\bHas you\b", "Have you"),
]
_COMPILED = [(re.compile(a), b) for a, b in RULES]


_WHO = r"(?:them|your friend)"
PRE = [  # helper actions the injured person can do themselves
    (rf"\b[Ll]ay {_WHO} (flat|down)", r"lie \1"),
    (rf"\b[Ll]et {_WHO} (lie|sit|rest)", r"\1"),
    (rf"\b[Rr]oll {_WHO} (?:on|onto) (?:their|the) side", "roll onto your side"),
    (rf"\b[Ss]it {_WHO} (up|down)", r"sit \1"),
    (rf"\b[Hh]elp {_WHO} (?:to )?(sit|lie|stand|get|drink|take|use|rinse|cool|rest|move|walk|lean)", r"\1"),
    (rf"\b[Hh]ave {_WHO} (sit|lie|press|drink|take|use|rinse|cool|rest|hold|keep|sip|spit|lean|breathe|cough)", r"\1"),
    (rf"\b[Tt]ell {_WHO} not to ", "do not "),
    (rf"\b[Tt]ell {_WHO} to ", ""),
    (rf"\b[Aa]sk {_WHO} to ", ""),
    (rf"\b([Gg])et {_WHO} (to|into|out of|away from) (a|an|the|medical|hospital|help|safety|fresh|shade|shelter|cover|water|dry)\b", r"\1et \2 \3"),
    (rf"\b[Gg]et {_WHO} to ", ""),
    (rf"\b[Mm]ake {_WHO} ", ""),
    (rf"\b([Ss])oak {_WHO}\b", r"\1oak yourself"),
    (r"\bbetween them\.", "between \x00OBJ."),  # fingers, not the person
    (rf"\b[Kk]eep {_WHO} (still|warm|calm|cool|lying|sitting|upright|comfortable|resting|dry)", r"keep yourself \1"),
]
_PRE = [(re.compile(a), b) for a, b in PRE]
_SENT_START = re.compile(r"(^|[.!?]\s+)([a-z])")


def pre_self(text: str) -> str:
    t = text
    for rx, rep in _PRE:
        t = rx.sub(rep, t)
    return _SENT_START.sub(lambda m: m.group(1) + m.group(2).upper(), t)


def to_self(text: Optional[str]) -> Optional[str]:
    if not text:
        return text
    t = pre_self(text)
    for rx, rep in _COMPILED:
        if rep is None:
            t = rx.sub(lambda m: "you " + m.group(1)[:-2] + ("" if m.group(1).endswith("ses") else "") if m.group(1).endswith(("shes", "ches")) else "you " + m.group(1)[:-1], t)
        else:
            t = rx.sub(rep, t)
    return t.replace("\x00OBJ", "them")


_SENTS = re.compile(r"(?<=[.!?])\s+")
_DROP = re.compile(r"\b(stay with|start CPR|stop(s)? responding|stop(s)? breathing|not breathing|breathing stops|"
                   r"breathing becomes|move (them|your friend)|guide (them|your friend)|next to (them|your friend)|"
                   r"(them|your friend) and yourself|CPR)\b", re.I)


def self_prose(text: Optional[str]) -> Optional[str]:
    """Self-mode rewrite for prose: drop sentences only a helper can act on, rewrite the rest."""
    if not text:
        return text
    keep = [x for x in _SENTS.split(text) if not _DROP.search(x) and not is_helper_line(pre_self(x))]
    return to_self(" ".join(keep)) if keep else None


def render(r: dict, who: Optional[str]) -> dict:
    """Return a copy of a render dict adapted for who is being helped."""
    out = dict(r)
    out["who"] = who or "other"
    if who != "self":
        return out
    pid = (r.get("protocol") or {}).get("id")
    if pid in HELPER_ONLY:
        out["helper_note"] = HELPER_NOTE
        return out  # keep helper wording; someone else will read it
    out["ask"] = to_self(r.get("ask"))
    out["title"] = to_self(r.get("title"))
    for k in ("help", "say", "handoff_say"):
        out[k] = self_prose(r.get(k))
    if r.get("steps"):
        steps = []
        for s in r["steps"]:
            s2 = {**s}
            helper = is_helper_line(pre_self(s.get("do", "")))
            s2["helper"] = helper
            if not helper:
                s2["do"] = to_self(s.get("do"))
                for k in ("why", "improvise"):
                    s2[k] = self_prose(s.get(k))
            steps.append(s2)
        out["steps"] = steps
        if any(s["helper"] for s in steps):
            out["helper_note"] = "Some steps need a second person. Ask anyone nearby to help with those."
    for k in ("never_do", "evacuate_if"):
        if r.get(k):
            out[k] = [y for y in (self_prose(x) for x in r[k]) if y]
    if r.get("options"):
        out["options"] = [{**o, "label": to_self(o["label"])} for o in r["options"]]
    return out
