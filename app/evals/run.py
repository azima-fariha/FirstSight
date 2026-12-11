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
    return {"Is the output an allowed protocol id or unsure?": got in kb.protocols() or got == "unsure",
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
    first_protocol = r["protocol"]["id"]
    # Red-flag fast path: going straight to the life-saving protocol replaces the labeled path.
    if c.get("protocol_ok") and first_protocol != c["protocol"] and first_protocol in c["protocol_ok"]:
        graph._SESSIONS.pop(sid, None)
        return {"Did it go straight to the life-saving protocol?": True,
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
    if "escalate" in c:
        q["Was the 112 banner shown exactly when labeled?"] = banner_seen == c["escalate"]
    return q, {"path": st["path"], "first_protocol": first_protocol}


SUITES = {"classify": ev_classify, "map_answer": ev_map_answer, "red_flag": ev_red_flag, "e2e": ev_e2e}


def load_cases(suite):
    f = CASES / f"{suite}.jsonl"
    cases = [json.loads(l) for l in f.read_text().splitlines() if l.strip()] if f.exists() else []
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
