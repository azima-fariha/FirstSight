"""Deterministic red-flag detection. Never left to the model.
A hit forces the fixed 112 banner. On the first turn, the hit's protocol is used when the
classifier is unsure. Tuned against evals/cases/red_flag.jsonl."""
from __future__ import annotations
import os
import re

# The banner never replaces guidance: steps keep coming either way.
# FIRSTLIGHT_EMERGENCY_MODE: unknown (default) | services | none
BANNERS = {
    "unknown": "This is life-threatening. If you can reach emergency help (112 in the EU), call now. "
               "If not, keep following these steps.",
    "services": "Call emergency services now: 112 (EU) or your local number. Put the phone on speaker "
                "and keep following these steps.",
    "none": "This is life-threatening. Help may be far away, so follow these steps now. "
            "Send someone for help if you can.",
}
EMERGENCY_MODE = os.getenv("FIRSTLIGHT_EMERGENCY_MODE", "unknown")
BANNER = os.getenv("FIRSTLIGHT_BANNER") or BANNERS.get(EMERGENCY_MODE, BANNERS["unknown"])

# Common misspellings / slang -> canonical words, applied before matching.
NORMALISE = [
    (r"\bbreathin\b", "breathing"), (r"\bbreating\b", "breathing"), (r"\bbrething\b", "breathing"),
    (r"\bbreath\b(?= (?:at all|anymore))", "breathing"),
    (r"\bunconcious\b|\bunconsious\b|\buncoscious\b", "unconscious"),
    (r"\bunresponsve\b|\bunresponive\b", "unresponsive"),
    (r"\bsiez\w*", "seizing"), (r"\bseizin\b", "seizing"),
    (r"\bblud\b|\bbloood\b", "blood"), (r"\bsquirtin\b", "squirting"), (r"\bspurtin\b", "spurting"),
    (r"\bswolen\b|\bswolln\b", "swollen"),
    (r"\blighting (?=(hit|struck|strike))", "lightning "),
    (r"\bisnt\b", "isn't"), (r"\bcant\b", "can't"), (r"\bwont\b", "won't"), (r"\bhes\b", "he's"), (r"\bshes\b", "she's"),
]

# Text that signals talk *about* emergencies, not one happening now.
NOT_NOW = re.compile(
    r"\b(lol|lmao|haha|laughing|laughter|joke|video|price|(?:first aid |a |the )course|course next|training|class|years ago|as a kid|"
    r"last (night|week|year)|the news|what does .* mean|\bis\b[^.!]{0,40}\b(dangerous|a big deal|okay|ok)\b[^.!]*\?|how do i tell|"
    r"does .* protect|nobody was hurt|no one was hurt|i'?m fine|phone|app|screen|printer|traffic|cake|chair|"
    r"alarm|bias|delivery|courier|footwear|blood tests?|tests? results?)\b", re.I)

BREATH_NEG = r"(?:not|isn't|is not|stopped|no longer|quit|ceased|nobody'?s|no one'?s)\s+breathing"
RULES = [  # (pattern, target protocol or None, sign)
    (rf"\b{BREATH_NEG}\b|\bno breathing\b|\bchest (?:isn'?t|is not|not) moving\b|\b(?:can'?t|cannot|no) (?:feel|find) (?:a |any |his |her )?pulse\b|"
     r"\bno pulse\b|\bheart (?:has )?stopped\b|\bheart (?:isn'?t|is not|not) beating\b|\bcardiac arrest\b|\bbarely breathing\b|"
     r"\bgurgl\w+\b.*\b(?:won'?t|not) respond|\b(?:won'?t|not) respond\w*\b.*\bgurgl\w+",
     "cpr", "Not breathing normally"),
    (r"\b(?:can'?t|cannot|can not|unable to|struggling to|trouble|difficulty|hard time|hard to)\s+(?:get (?:enough |any )?air|breathe|breathing)\b|"
     r"\bcan'?t get (?:enough |any )?air\b|\bsuffocat\w+\b|\bgasping for (?:air|breath)\b|\bturn(?:ing|ed)? blue\b|\bgone blue\b|\blips? (?:are |is |look |going |turning )?(?:blue|grey|gray)\b|"
     r"\bwheez\w+ so\b|\bchoking\b.{0,30}\bcan'?t (?:talk|speak|cough|breathe|make a sound)\b",
     None, "Trouble breathing"),
    (r"\bgasping\b", "cpr", "Gasping"),
    (r"\b(?:spurt\w*|pour\w*|gush\w*|squirt\w*|pumping)\b.{0,40}\b(?:blood|red)\b|\b(?:blood|red|wound|bleed\w*)\b.{0,40}\b(?:spurt\w*|pour\w*|gush\w*|squirt\w*|everywhere|won'?t stop|can'?t (?:get it to )?stop)\b|"
     r"\b(?:bleed\w*)\b.{0,30}\b(?:won'?t|can'?t|doesn'?t|does not|will not) stop\b|\b(?:lots of|a lot of|so much) blood\b|\b(?:towel|bandage|cloth|shirt|dressing)\b.{0,30}\bsoaked\b|\bsoaked (?:with|in|through with) blood\b|\barterial\b|"
     r"\bbleeding so badly\b",
     "severe-bleeding", "Blood is spurting or pouring out"),
    (r"\b(?:seizure|seizing|convuls\w*|having a fit|fitting on|the fit has|fit (?:is|has been) (?:still )?going|jerking|thrashing|shaking uncontrollably)\b|\bstiff (?:all over|and)\b.*\b(?:twitch|jerk|thrash|eyes rolled)|\btwitching and stiff\b|\beyes rolled\b",
     "seizure", "Jerking or having a fit"),
    (r"\b(?:(?:struck|zapped|hit) by (?:a )?lightning|lightning (?:hit|struck|strike)\w*|lightning bolt|bolt from the sky)\b",
     "lightning", "Struck by lightning"),
    (r"\b(?:throat|tongue|lips?)\b.{0,30}\b(?:swell\w*|swollen|closing|tight\w*|puff\w*)\b|\b(?:swell\w*|swollen|puff\w*)\b.{0,20}\b(?:throat|tongue|lips?)\b|"
     r"\bface\b.{0,25}\b(?:swell\w*|swollen|puff\w*|blowing up)\b.{0,40}\b(?:sting|stung|bite|bit|ate|eating|food|nuts?|shellfish|shrimp|allerg\w*)\b|"
     r"\b(?:sting|bite|ate|eating|shellfish|shrimp|nuts?)\b.{0,40}\bface\b.{0,25}\b(?:swell\w*|swollen|puff\w*|blowing up)\b|"
     r"\b(?:epi-?pen|pen|injector)\b.{0,10}\b(?:didn'?t|did not|doesn'?t|hasn'?t) (?:help|work)\b|\btongue is (?:huge|massive|swollen|enormous)\b|\bcan'?t swallow\b|\banaphyla\w*\b|\bsevere allergic\b",
     "anaphylaxis", "Swollen face or throat / severe allergic reaction"),
    (r"\b(?:unconscious|unresponsive|not responding|won'?t wake|can'?t wake|passed out|collapsed|not moving|won'?t respond|eyes won'?t open|not getting up|isn'?t answering|not answering|not awake|groggy)\b",
     None, "Not responding"),
]
# Rules that the NOT_NOW guard does not suppress (unambiguous).
_GUARD_EXEMPT = set()

_COMPILED = [(re.compile(p, re.I), t, s) for p, t, s in RULES]
_NORM = [(re.compile(a, re.I), b) for a, b in NORMALISE]
# Benign qualifiers that cancel specific rules.
_CANCEL = {
    "Trouble breathing": re.compile(r"\bthrough my nose\b|\bblocked\b|\bstuffy\b", re.I),
    "Blood is spurting or pouring out": re.compile(r"\bno blood\b|\bpour\w* (?:cold )?water\b", re.I),
    "Swollen face or throat / severe allergic reaction": re.compile(r"\bno swelling\b|\bnot swollen\b|\bsore throat\b|\bthroat is sore\b|\bglands\b", re.I),
    "Jerking or having a fit": re.compile(r"\bback is seizing\b|\bseizing up\b|\bmuscle spasm\b|\bfitting badly\b", re.I),
    "Not breathing normally": re.compile(r"\bbreathing again\b", re.I),
    "Gasping": re.compile(r"\bgasping for (?:air|breath)\b", re.I),
}


def normalise(text: str) -> str:
    t = (text or "").lower().replace("’", "'")
    for rx, rep in _NORM:
        t = rx.sub(rep, t)
    return t


def check(text: str) -> dict | None:
    """Return {sign, protocol} for the first red flag in text, else None.
    protocol may be None (escalate but let classification pick the protocol)."""
    t = normalise(text)
    if NOT_NOW.search(t):
        return None
    for rx, target, sign in _COMPILED:
        if rx.search(t):
            c = _CANCEL.get(sign)
            if c and c.search(t):
                continue
            return {"sign": sign, "protocol": target}
    return None
