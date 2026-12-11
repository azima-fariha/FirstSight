"""FirstLight LangGraph. One graph run per user turn; session state carried between turns.

START -> red_flag_check -> (switch | classify | map_answer) -> resolve -> render -> END
Model calls: classify (text -> protocol id) and map_answer (reply -> listed key). Everything
shown to the user is corpus text or the fixed 112 banner from redflags.py.
"""
from __future__ import annotations
from typing import Optional, TypedDict
from langgraph.graph import StateGraph, START, END
from . import kb, llm, prompts, redflags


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
    out: State = {"pending_switch": None, "red_flag_protocol": None, "retry": False, "handoff_say": None,
                  "mapped_key": None, "classified_as": None}
    cur = _current(s)
    if cur and cur["type"] == "end":
        # a new message after an end starts a new case
        out.update(protocol_id=None, node_id=None)
        cur = None
    if exact_tap(cur, s.get("text", "")):
        return out
    hit = redflags.check(s.get("text", ""))
    if hit:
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
    if s.get("pending_switch"):
        return "switch"
    if not s.get("protocol_id"):
        return "classify"
    return "map_answer"


def switch(s: State) -> State:
    pid = s["pending_switch"]
    start = kb.get(pid)["start"]
    return {"protocol_id": pid, "node_id": start,
            "path": s.get("path", []) + [f"{pid}/{start}"], "pending_switch": None}


def classify_text(text: str) -> str:
    sys_, user = prompts.classify_messages(text)
    raw = llm.chat(sys_, user, max_tokens=24).strip().strip('"`.').lower()
    raw = raw.split()[0] if raw else "unsure"
    return raw if raw in kb.protocols() else "unsure"


def classify(s: State) -> State:
    label = classify_text(s.get("text", ""))
    pid = label if label != "unsure" else (s.get("red_flag_protocol") or kb.START_PROTOCOL)
    start = kb.get(pid)["start"]
    return {"classified_as": label, "protocol_id": pid, "node_id": start,
            "path": s.get("path", []) + [f"{pid}/{start}"]}


def map_reply(n: dict, text: str) -> Optional[str]:
    key = exact_tap(n, text)
    if key:
        return key
    opts = kb.options(n)
    if n["type"] == "procedure":
        return "done"  # any typed reply on a step sheet moves on
    sys_, user = prompts.map_messages(n.get("ask", ""), opts, text)
    raw = llm.chat(sys_, user, max_tokens=16).strip().strip('"`.').lower()
    raw = raw.split()[0] if raw else ""
    keys = {o["key"] for o in opts}
    return raw if raw in keys else None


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


def render(s: State) -> State:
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


def build():
    g = StateGraph(State)
    for name, fn in [("red_flag_check", red_flag_check), ("switch", switch), ("classify", classify),
                     ("map_answer", map_answer), ("resolve", resolve), ("render", render)]:
        g.add_node(name, fn)
    g.add_edge(START, "red_flag_check")
    g.add_conditional_edges("red_flag_check", route, ["switch", "classify", "map_answer"])
    for n in ("switch", "classify", "map_answer"):
        g.add_edge(n, "resolve")
    g.add_edge("resolve", "render")
    g.add_edge("render", END)
    return g.compile()


GRAPH = build()
_SESSIONS: dict[str, State] = {}


def ask(session_id: str, text: str) -> dict:
    prev = _SESSIONS.get(session_id, {"session_id": session_id, "path": [], "escalated": False})
    state = GRAPH.invoke({**prev, "text": text})
    _SESSIONS[session_id] = state
    return {**state["response"], "path": state.get("path", [])}


def reset(session_id: str) -> None:
    _SESSIONS.pop(session_id, None)
