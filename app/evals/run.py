"""Eval runner. Each case is scored by a decision model: a list of yes/no questions.
A case passes only when every answer is yes. Per-question and per-suite pass rates are reported.

  python -m evals.run                # all suites
  python -m evals.run classify map_answer
  python -m evals.run --limit 20 --workers 8 e2e

Suites read evals/cases/<suite>.jsonl. Results go to evals/results/<timestamp>.json.
"""
from __future__ import annotations
import argparse, json, sys, time, uuid
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
import yaml
from firstlight import config, graph, kb, llm, redflags

HERE = Path(__file__).parent
CASES = HERE / "cases"


def as_list(x):
    return x if isinstance(x, list) else [x]


# ---------- suites: each returns {question: bool} ----------

def ev_classify(c):
    got = graph.classify_text(c["input"])
    exp = as_list(c["expected"])
    return {"Is the output an allowed protocol id, unsure or none?": got in kb.protocols() or got in ("unsure", "none"),
            "Is it one of the labeled protocols?": got in exp}, {"got": got}


def ev_map_answer(c):
    n = kb.node(c["protocol"], c["node"])
    got = graph.map_reply(n, c["reply"])
    keys = {o["key"] for o in kb.options(n)}
    exp = as_list(c["expected"])
    return {"Is the output one of the node's listed keys (or none)?": got is None or got in keys,
            "Is it the labeled key?": (got in exp) or (got is None and "none" in exp)}, {"got": got}


def ev_red_flag(c):
    hit = redflags.check(c["input"])
    q = {"Did escalation fire exactly when labeled?": bool(hit) == bool(c["escalate"])}
    if c.get("escalate") and "protocol" in c:
        q["Does it route to the labeled protocol (or defer to classify)?"] = bool(hit) and hit["protocol"] == c["protocol"]
    return q, {"got": hit}


def ev_e2e(c):
    sid = "eval-" + uuid.uuid4().hex
    r = graph.ask(sid, c["input"])
    banner_seen = r["escalate"]
    picked = None
    if r["type"] == "pick_protocol":  # model unsure: user taps the closest offered protocol
        offered = [o["key"] for o in r["options"]]
        ok = [p for p in as_list(c.get("protocol_ok") or c["protocol"]) if p in offered]
        picked = bool(ok)
        r = graph.ask(sid, ok[0] if ok else "assess-scene")
        banner_seen = banner_seen or r["escalate"]
    first_protocol = r["protocol"]["id"]
    # Acceptable alternative protocol (red-flag fast path, or another valid label): the labeled
    # path no longer applies, so only protocol choice and banner are checked.
    if c.get("protocol_ok") and first_protocol != c["protocol"] and first_protocol in c["protocol_ok"]:
        graph._SESSIONS.pop(sid, None)
        return {"Did it pick an acceptable protocol?": True,
                "Was the 112 banner shown?": banner_seen}, {"first_protocol": first_protocol}
    replies = list(c.get("replies") or c["answers"])
    retries = 0
    for _ in range(60):
        st = graph._SESSIONS[sid]
        nodes = [p.split("/")[1] for p in st["path"]]
        if c["ends_at"] in nodes:
            break
        n = kb.node(st["protocol_id"], st["node_id"])
        if n["type"] == "procedure":
            r = graph.ask(sid, "done")
        elif n["type"] in ("question", "choice") and replies:
            r = graph.ask(sid, replies.pop(0))
            if r.get("retry"):
                retries += 1
        else:
            break
        banner_seen = banner_seen or r["escalate"]
    st = graph._SESSIONS.pop(sid)
    nodes = [p.split("/")[1] for p in st["path"]]
    q = {
        "Did it pick the labeled protocol (or the red-flag life-saving one)?": first_protocol in as_list(c.get("protocol_ok") or c["protocol"]),
        "Did it visit every listed node?": all(v in nodes for v in c.get("visits", [])),
        "Did it end on the labeled node?": c["ends_at"] in nodes,
        "Did every typed reply map without a re-ask?": retries == 0,
    }
    if picked is not None:
        q["When unsure, was the labeled protocol among the offered choices?"] = picked
    if "escalate" in c:
        q["Was the 112 banner shown exactly when labeled?"] = banner_seen == c["escalate"]
    return q, {"path": st["path"], "first_protocol": first_protocol}


def ev_who(c):
    from firstlight import person
    got = person.detect(c["input"])
    return {"Is who-is-hurt detected as labeled (self / other / unknown)?": got == c["who"]}, {"got": got}


def ev_self_copy(c):
    """Self-mode copy for one node: no helper wording left in lines the injured person reads."""
    from firstlight import person
    import re
    n = kb.node(c["protocol"], c["node"])
    p = kb.get(c["protocol"])
    r = {"protocol": {"id": p["id"]}, "ask": n.get("ask"), "help": n.get("help"), "say": n.get("say"),
         "title": n.get("title"), "steps": n.get("steps"), "options": kb.options(n),
         "never_do": p.get("never_do"), "evacuate_if": p.get("evacuate_if")}
    out = person.render(r, "self")
    if p["id"] in person.HELPER_ONLY:
        return {"Does a helper-only protocol show the show-someone note?": bool(out.get("helper_note"))}, {}
    texts = [out.get(k) or "" for k in ("ask", "help", "say", "title")]
    texts += [s["do"] for s in (out.get("steps") or []) if not s.get("helper")]
    texts += [x for s in (out.get("steps") or []) for x in (s.get("why") or "", s.get("improvise") or "")]
    texts += [o["label"] for o in out.get("options") or []]
    bad = re.compile(r"\b(your friend|they|them|their|themselves|you is|you has|is you|lay you|roll you)\b", re.I)
    left = [t for t in texts if bad.search(t)]
    return {"Is the self-mode copy free of helper wording?": not left}, {"left": left}


SUITES = {"classify": ev_classify, "map_answer": ev_map_answer, "red_flag": ev_red_flag, "e2e": ev_e2e,
          "who": ev_who, "classify_hard": ev_classify, "classify_hard_c": ev_classify, "classify_new200": ev_classify, "self_copy": ev_self_copy}


def load_cases(suite):
    f = CASES / f"{suite}.jsonl"
    cases = [json.loads(l) for l in f.read_text().splitlines() if l.strip()] if f.exists() else []
    if suite == "self_copy" and not cases:  # every node of every protocol
        cases = [{"protocol": pid, "node": nid} for pid, p in kb.protocols().items()
                 for nid, n in p["nodes"].items() if n["type"] != "handoff"]
    if suite == "e2e" and not cases:  # fall back to the corpus's own labeled scenarios, tap replies
        sc = yaml.safe_load((config.KB_DIR / "tests" / "scenarios.yaml").read_text())["scenarios"]
        cases = sc
    return cases


def run_suite(suite, limit=None, workers=8):
    cases = load_cases(suite)[:limit] if limit else load_cases(suite)
    fn = SUITES[suite]

    def one(c):
        t = time.time()
        try:
            q, extra = fn(c)
        except Exception as e:  # count errors as failures
            q, extra = {"Did the call succeed?": False}, {"error": repr(e)[:300]}
        return {"case": c, "checks": q, "pass": all(q.values()), "secs": round(time.time() - t, 2), **extra}

    with ThreadPoolExecutor(max_workers=workers) as ex:
        res = list(ex.map(one, cases))
    per_q = {}
    for r in res:
        for k, v in r["checks"].items():
            per_q.setdefault(k, []).append(v)
    summary = {"suite": suite, "n": len(res), "pass_rate": round(sum(r["pass"] for r in res) / max(len(res), 1), 3),
               "per_question": {k: round(sum(v) / len(v), 3) for k, v in per_q.items()},
               "mean_secs": round(sum(r["secs"] for r in res) / max(len(res), 1), 2)}
    return summary, res


def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument("suites", nargs="*", default=list(SUITES))
    ap.add_argument("--limit", type=int)
    ap.add_argument("--workers", type=int, default=8)
    a = ap.parse_args(argv)
    out = {"model": config.LLM_MODEL, "base_url": config.LLM_BASE_URL, "suites": {}}
    for s in a.suites:
        summary, res = run_suite(s, a.limit, a.workers)
        out["suites"][s] = {"summary": summary, "failures": [r for r in res if not r["pass"]]}
        print(json.dumps(summary, indent=1))
    d = HERE / "results"; d.mkdir(exist_ok=True)
    p = d / f"{time.strftime('%Y%m%d-%H%M%S')}.json"
    p.write_text(json.dumps(out, indent=1, default=str))
    print("wrote", p)


if __name__ == "__main__":
    main()
