# FirstLight app (LangGraph)

Offline first-aid assistant. The model only (1) picks a protocol from the corpus and
(2) maps a typed reply to one of the listed answers. All questions and steps are corpus text.
Red flags show a fixed 112 banner, decided in code (`firstlight/redflags.py`).

## Run on your Mac (Ollama)

```bash
ollama pull qwen3:4b-instruct   # or qwen3:8b (qwen3:4b is thinking-only now)
pip install -r requirements.txt
export KB_DIR=/Users/iamjoncannon/first-aid-ai/corpus   # the protocol corpus
FIRSTLIGHT_BACKEND=ollama uvicorn firstlight.api:app --port 8000
# open http://localhost:8000
```

## Switch to Qwen3 via Requesty

```bash
export REQUESTY_API_KEY=...       # never commit
FIRSTLIGHT_BACKEND=requesty uvicorn firstlight.api:app --port 8000
```

Other backends: `FIRSTLIGHT_BACKEND=lemonade` (localhost:13305). Override any preset with
`LLM_MODEL=qwen3:8b`, `LLM_BASE_URL=...`, `LLM_API_KEY=...`.

Emergency banner wording: `FIRSTLIGHT_EMERGENCY_MODE=unknown` (default: "if you can reach help, call 112; if not, keep following these steps"), `services`, or `none`. The banner never replaces the steps.

## API (for the UX screens)

`POST /ask {"session_id": "abc", "text": "my friend is choking"}` → render JSON:
`type` (question | choice | procedure | end), `escalate`, `banner`, `protocol {id,title,urgency}`,
`node_id`, `ask`, `help`, `options [{key,label}]`, `title`, `steps [{do,why,improvise,timer_seconds}]`,
`say`, `never_do`, `evacuate_if`, `handoff_say`, `retry`, `path`.
Send the tapped option's `key` as `text` next turn (or free text; the model maps it).
On a procedure, send `done`. `POST /reset {"session_id"}` starts over.

## Graph

START → red_flag_check → classify (first turn) | map_answer (later) → resolve (follows handoffs) → render → END

## Evals

```bash
python -m evals.run                       # all suites
python -m evals.run classify --limit 30
LLM_MODEL=qwen3:8b python -m evals.run    # compare sizes
```
Each case is a decision model: yes/no questions, all must be yes. Cases live in `evals/cases/`.
