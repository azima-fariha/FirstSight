"""FirstLight LangGraph. One graph run per user turn; session state carried between turns.

START -> red_flag_check -> (switch | classify | map_answer) -> resolve -> render -> END
Model calls: classify (text -> protocol id) and map_answer (reply -> listed key). Everything
shown to the user is corpus text or the fixed 112 banner from redflags.py.
"""
from __future__ import annotations
import re
import time
from typing import Optional, TypedDict
from langgraph.graph import StateGraph, START, END
from . import kb, llm, person, prompts, redflags
from .log import log, short


class State(TypedDict, total=False):
    session_id: str
    text: str
    protocol_id: Optional[str]
    node_id: Optional[str]
    path: list[str]            # "protocol/node" in visit order
    escalated: bool            # sticky once a red flag fires
    red_flag: Optional[str]
    pending_switch: Optional[str]
    red_flag_protocol: Optional[str]
    classified_as: Optional[str]
    mapped_key: Optional[str]
    retry: bool
    handoff_say: Optional[str]
    response: dict
    off_topic: bool
    candidates: Optional[list]
    who: Optional[str]          # "self" | "other" | None (unknown -> helper wording)


TAP_SYNONYMS = {"not sure": "unsure", "unsure": "unsure", "don't know": "unsure", "dont know": "unsure",
                "y": "yes", "yes": "yes", "n": "no", "no": "no",
                "done": "done", "next": "done", "ok": "done", "okay": "done", "done, next": "done"}


def exact_tap(n: Optional[dict], text: str) -> Optional[str]:
    """Return the key if text is a button tap (key or label), else None."""
    if not n:
        return None
    t = (text or "").strip().lower().rstrip(".!")
    opts = kb.options(n)
    for o in opts:
        if t == o["key"].lower() or t == o["label"].lower():
            return o["key"]
    syn = TAP_SYNONYMS.get(t)
    if syn and any(o["key"] == syn for o in opts):
        return syn
    return None


def _current(s: State) -> Optional[dict]:
    if s.get("protocol_id") and s.get("node_id"):
        return kb.node(s["protocol_id"], s["node_id"])
    return None


# ---------- nodes ----------

def red_flag_check(s: State) -> State:
    out: State = {"pending_switch": None, "red_flag_protocol": None, "off_topic": False, "retry": False, "handoff_say": None,
                  "mapped_key": None, "classified_as": None}
    cur = _current(s)
    if cur and cur["type"] == "end":
        # a new message after an end starts a new case
        out.update(protocol_id=None, node_id=None)
        cur = None
    if exact_tap(cur, s.get("text", "")):
        log.info("      button tap, skipping red-flag scan")
        return out
    hit = redflags.check(s.get("text", ""))
    if hit:
        log.info("      RED FLAG %r -> protocol %s", hit["sign"], hit["protocol"])
        out["escalated"] = True
        out["red_flag"] = hit["sign"]
        # First turn: a red flag with a life-saving protocol (cpr, severe-bleeding, ...) goes
        # straight there, skipping the classifier and any low-value questions. Signs without a
        # protocol (unresponsive, trouble breathing) still go through classify.
        # Mid-flow: banner only; the tree itself asks about breathing/bleeding and hands off.
        if not out.get("protocol_id", s.get("protocol_id")):
            if hit["protocol"]:
                out["pending_switch"] = hit["protocol"]
            out["red_flag_protocol"] = hit["protocol"]
    return out


def route(s: State) -> str:
    if s.get("candidates") and not s.get("protocol_id") and not s.get("pending_switch"):
        return "pick"
    if s.get("pending_switch"):
        return "switch"
    if not s.get("protocol_id"):
        return "classify"
    return "map_answer"


PICK_OTHER = "assess-scene"


def pick(s: State) -> State:
    """Answer to the 'which is closest?' question: a tapped protocol id/title, else classify again."""
    t = (s.get("text") or "").strip().lower()
    for pid in s["candidates"] + [PICK_OTHER]:
        if t in (pid, kb.get(pid)["title"].lower()):
            start = kb.get(pid)["start"]
            return {"candidates": None, "protocol_id": pid, "node_id": start,
                    "path": s.get("path", []) + [f"{pid}/{start}"]}
    out = classify({**s, "candidates": None})
    out.setdefault("candidates", None)
    return out


def switch(s: State) -> State:
    pid = s["pending_switch"]
    start = kb.get(pid)["start"]
    return {"protocol_id": pid, "node_id": start,
            "path": s.get("path", []) + [f"{pid}/{start}"], "pending_switch": None}


_STOP = set("a an the and or but is are was were be been my his her their our your i me he she they it its "
             "to of in on at for with from up down out not no can't cant won't wont don't dont just very so this that "
             "what how who why when where".split())
_MED_EXTRA = ("help hurt hurts pain ache sick ill injur wound bleed blood cut broke broken fell fall faint dizzy breath "
              "burn bite bit sting stung swallow poison vomit fever cold hot chest head neck back arm leg hand foot eye "
              "baby child emergency accident unconscious collapse seizure allerg asthma diabet sugar drown chok "
              "snake bee wasp dog swollen swell rash numb weak confused shock heart stroke").split()


def _medical_vocab() -> set:
    words = set(_MED_EXTRA)
    for p in kb.protocols().values():
        for ph in p["match"]["phrases"] + [p["title"]]:
            for w in re.findall(r"[a-z']+", ph.lower()):
                if len(w) > 3 and w not in _STOP:
                    words.add(w[:5])
    return words


_MED_VOCAB: set = set()


def looks_medical(text: str) -> bool:
    """Cheap backstop for the classifier: does the text share any word stem with first aid?"""
    global _MED_VOCAB
    if not _MED_VOCAB:
        _MED_VOCAB = _medical_vocab()
    for w in re.findall(r"[a-z']+", (text or "").lower()):
        if any(w.startswith(m) for m in _MED_VOCAB if len(m) <= len(w)):
            return True
    return False


def candidates(text: str, k: int = 3) -> list:
    """Top-k protocols by word-stem overlap with title, signs and match phrases (no model)."""
    words = {w[:5] for w in re.findall(r"[a-z']+", (text or "").lower()) if len(w) > 2 and w not in _STOP}
    scored = []
    for pid, p in kb.protocols().items():
        if pid in ("assess-scene", "cpr"):
            continue
        blob = " ".join([p["title"], getattr(prompts, "SIGNS", {}).get(pid, "")] + p["match"]["phrases"]).lower()
        vocab = {w[:5] for w in re.findall(r"[a-z']+", blob) if len(w) > 2 and w not in _STOP}
        score = len(words & vocab)
        if score:
            scored.append((score, pid))
    scored.sort(key=lambda x: (-x[0], x[1]))
    return [pid for _, pid in scored[:k]]


def classify_text(text: str) -> str:
    sys_, user = prompts.classify_messages(text)
    raw = llm.chat(sys_, user, max_tokens=24).strip().strip('"`.').lower()
    raw = raw.split()[0].strip('"`.,:;*') if raw else "unsure"
    if raw == "none":
        return "none"
    label = raw if raw in kb.protocols() else "unsure"
    if label == "unsure" and not looks_medical(text):
        return "none"
    log.info("      classify %r -> %s%s", short(text, 60), label, "" if label == raw else f" (model said {raw!r})")
    return label


def classify(s: State) -> State:
    label = classify_text(s.get("text", ""))
    if label == "none" and not s.get("escalated"):
        # Not a first-aid message: don't start a protocol, ask again.
        return {"classified_as": label, "off_topic": True, "protocol_id": None, "node_id": None}
    if label == "none":
        label = "unsure"
    if label == "unsure" and not s.get("red_flag_protocol"):
        cands = candidates(s.get("text", ""))
        if cands:  # let the person pick instead of dropping into the general scene check
            return {"classified_as": label, "candidates": cands, "protocol_id": None, "node_id": None}
    pid = label if label != "unsure" else (s.get("red_flag_protocol") or kb.START_PROTOCOL)
    start = kb.get(pid)["start"]
    return {"classified_as": label, "protocol_id": pid, "node_id": start,
            "path": s.get("path", []) + [f"{pid}/{start}"]}


def map_reply(n: dict, text: str) -> Optional[str]:
    key = exact_tap(n, text)
    if key:
        log.info("      tap %r -> %s", short(text, 40), key)
        return key
    opts = kb.options(n)
    if n["type"] == "procedure":
        log.info("      procedure step, any reply -> done")
        return "done"  # any typed reply on a step sheet moves on
    sys_, user = prompts.map_messages(n.get("ask", ""), opts, text)
    raw = llm.chat(sys_, user, max_tokens=16).strip().strip('"`.').lower()
    raw = raw.split()[0].strip('"`.,:;*') if raw else ""
    keys = {o["key"] for o in opts}
    key = raw if raw in keys else None
    log.info("      map %r on %r %s -> %s%s", short(text, 40), short(n.get("ask", ""), 40), sorted(keys), key,
             "" if key == raw else f" (model said {raw!r})")
    return key


def map_answer(s: State) -> State:
    n = _current(s)
    key = map_reply(n, s.get("text", ""))
    if key is None:
        return {"retry": True}
    nxt = kb.next_node(n, key)
    if not nxt:
        return {"retry": True}
    pid = s["protocol_id"]
    return {"mapped_key": key, "node_id": nxt, "path": s.get("path", []) + [f"{pid}/{nxt}"]}


def resolve(s: State) -> State:
    """Follow handoffs into the target protocol's start node."""
    if s.get("off_topic") or (s.get("candidates") and not s.get("protocol_id")):
        return {}
    out: State = {}
    pid, nid, path = s["protocol_id"], s["node_id"], list(s.get("path", []))
    say = None
    for _ in range(5):
        n = kb.node(pid, nid)
        if n["type"] != "handoff":
            break
        say = n["say"]
        pid = n["protocol"]
        nid = kb.get(pid)["start"]
        path.append(f"{pid}/{nid}")
    out.update(protocol_id=pid, node_id=nid, path=path, handoff_say=say)
    return out


OFF_TOPIC_SAY = ("I can only help with first aid and emergencies. Tell me what happened to "
                 "you or someone near you, or tap the closest match.")


def render(s: State) -> State:
    if s.get("candidates") and not s.get("protocol_id"):
        opts = [{"key": pid, "label": kb.get(pid)["title"]} for pid in s["candidates"]]
        opts.append({"key": PICK_OTHER, "label": "Something else / not sure"})
        esc = bool(s.get("escalated"))
        return {"response": {"type": "pick_protocol", "escalate": esc, "banner": redflags.BANNER if esc else None,
                             "red_flag": s.get("red_flag") if esc else None,
                             "protocol": {"id": None, "title": "FirstLight", "urgency": None},
                             "node_id": None, "handoff_say": None, "retry": False,
                             "ask": "Which is closest to what is happening?", "help": None, "options": opts,
                             "title": None, "steps": None, "say": None, "never_do": None, "evacuate_if": None}}
    if s.get("off_topic"):
        return {"response": {"type": "off_topic", "escalate": False, "banner": None, "red_flag": None,
                             "protocol": {"id": None, "title": "FirstLight", "urgency": None},
                             "node_id": None, "handoff_say": None, "retry": False, "ask": None, "help": None,
                             "options": [], "title": None, "steps": None, "say": OFF_TOPIC_SAY,
                             "never_do": None, "evacuate_if": None}}
    p = kb.get(s["protocol_id"])
    n = kb.node(s["protocol_id"], s["node_id"])
    esc = bool(s.get("escalated"))
    r = {
        "type": n["type"], "escalate": esc, "banner": redflags.BANNER if esc else None,
        "red_flag": s.get("red_flag") if esc else None,
        "protocol": {"id": p["id"], "title": p["title"], "urgency": p["urgency"]},
        "node_id": s["node_id"], "handoff_say": s.get("handoff_say"),
        "retry": bool(s.get("retry")),
        "ask": n.get("ask"), "help": n.get("help"), "options": kb.options(n),
        "title": n.get("title"), "steps": n.get("steps"), "say": n.get("say"),
        "never_do": p.get("never_do") if n["type"] in ("procedure", "end") else None,
        "evacuate_if": p.get("evacuate_if") if n["type"] in ("procedure", "end") else None,
    }
    return {"response": r}


_QUIET = {"path", "response", "text", "session_id"}


def _logged(name, fn):
    def run(s: State) -> State:
        t0 = time.perf_counter()
        out = fn(s)
        bits = [f"{k}={v}" for k, v in out.items() if k not in _QUIET and v not in (None, False, s.get(k))]
        log.info("  %-14s %4.0f ms  %s", name, (time.perf_counter() - t0) * 1000, " ".join(bits))
        return out
    return run


def build():
    g = StateGraph(State)
    for name, fn in [("red_flag_check", red_flag_check), ("switch", switch), ("classify", classify),
                     ("map_answer", map_answer), ("pick", pick), ("resolve", resolve), ("render", render)]:
        g.add_node(name, _logged(name, fn))
    g.add_edge(START, "red_flag_check")
    g.add_conditional_edges("red_flag_check", route, ["switch", "classify", "map_answer", "pick"])
    for n in ("switch", "classify", "map_answer", "pick"):
        g.add_edge(n, "resolve")
    g.add_edge("resolve", "render")
    g.add_edge("render", END)
    return g.compile()


GRAPH = build()
_SESSIONS: dict[str, State] = {}


def ask(session_id: str, text: str, who: Optional[str] = None) -> dict:
    """who: 'self' | 'other' | None. None keeps the session's value, or detects it from the
    first message ("I cut my leg" -> self)."""
    prev = _SESSIONS.get(session_id, {"session_id": session_id, "path": [], "escalated": False})
    if who in ("self", "other"):
        prev = {**prev, "who": who}
    elif not prev.get("who") and not prev.get("protocol_id"):
        prev = {**prev, "who": person.detect(text)}
    log.info("▶ [%s] %r  (at %s/%s)", session_id[-6:], short(text, 80), prev.get("protocol_id"), prev.get("node_id"))
    t0 = time.perf_counter()
    state = GRAPH.invoke({**prev, "text": text})
    _SESSIONS[session_id] = state
    r = state["response"]
    log.info("◀ %s  %s/%s%s%s  %.0f ms total", r["type"], r["protocol"]["id"], r["node_id"],
             "  ESCALATE" if r["escalate"] else "", "  RETRY" if r["retry"] else "", (time.perf_counter() - t0) * 1000)
    return {**person.render(state["response"], state.get("who")), "path": state.get("path", [])}


def reset(session_id: str) -> None:
    _SESSIONS.pop(session_id, None)
