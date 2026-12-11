# FirstLight app: run guide

Offline first-aid assistant (LangGraph + FastAPI + a plain HTML front end). The model only
(1) picks a protocol from the corpus and (2) maps a typed reply to one of the listed answers.
Every question and step shown is corpus text. Red flags are detected in code (`firstlight/redflags.py`).
For how it all works, see the [project README](../README.md).

## Setup

Prerequisites: [Ollama](https://ollama.com) (installed and running) and Python 3.9+. Nothing else.

```bash
cd app
./run local
```

The first run creates `.venv`, installs `requirements.txt`, pulls `qwen3:4b-instruct` and creates
the `firstlight-4b` Ollama model (needs internet once). After that it runs fully offline.
The local profile needs no API key and no `.env`. The first request after you start it takes about 20 seconds while Ollama loads the model into memory; replies are much faster after that. Remote profiles need a key in `app/.env`,
e.g. `FEATHERLESS_API_KEY=...`.

The corpus is read from `../corpus` (this repo). Outside the repo it falls back to a sibling
`first-aid-ai/corpus`, or set `KB_DIR=/path/to/corpus`.

## Run

```bash
./run local       # local model via Ollama, fully offline
./run remote      # same Qwen3 4B weights via Featherless (needs FEATHERLESS_API_KEY in .env)
```

Other profiles run the same way (`./run local-8b`, `./run lemonade`, ...); an optional second argument sets the port (default 8000).

Open http://localhost:8000 (app UI). The old bare test page is at `/test`.

Profiles are defined in `profiles.yaml`:

| Profile | Endpoint | Model | Key in `.env` |
|---|---|---|---|
| `local` | Ollama `localhost:11434` | `firstlight-4b` (qwen3:4b-instruct, 4k ctx) | none |
| `local-8b` | Ollama `localhost:11434` | `firstlight-8b` (qwen3:8b, 4k ctx) | none |
| `lemonade` | Lemonade `localhost:13305` (AMD Ryzen AI) | `Qwen3-4B-GGUF` | none |
| `remote` | Featherless | `Qwen/Qwen3-4B-Instruct-2507` | `FEATHERLESS_API_KEY` |
| `remote-8b` | Featherless | `Qwen/Qwen3-8B` | `FEATHERLESS_API_KEY` |
| `requesty` | Requesty | Qwen3 30B-A3B Instruct | `REQUESTY_API_KEY` |

`./run` creates the `firstlight-4b` / `firstlight-8b` Ollama models on first use from `ollama/*.Modelfile`.

## `.env` keys

`.env` sits in `app/` and is gitignored. Shell variables win over `.env`.

| Key | Meaning |
|---|---|
| `PROFILE` | Profile used when `./run` gets no argument (otherwise `default:` in `profiles.yaml`, i.e. `local`) |
| `FEATHERLESS_API_KEY` | For `remote` / `remote-8b`. Never commit it. |
| `REQUESTY_API_KEY` | For `requesty` |
| `FIRSTLIGHT_EMERGENCY_MODE` | Banner wording: `unknown` (default: "if you can reach help, call 112; if not, keep following these steps"), `services`, or `none` (no emergency services). The banner never replaces the steps. |
| `LLM_MODEL`, `LLM_BASE_URL`, `LLM_API_KEY` | Override the profile's model, endpoint or key |
| `LOG_LEVEL` | `INFO` (default, one line per graph step), `DEBUG` (adds prompts), `WARNING` (quiet) |


## Context length (speed)

A 4B model is only fast if it fits on the GPU. A large machine-wide context setting in Ollama
(or Lemonade's ctx-size) reserves a huge KV cache: at 256k context qwen3:4b-instruct took 42 GB
and ran 78% on CPU (~17 s per call). The local profiles pin `num_ctx 4096`. Check with `ollama ps`:
CONTEXT should read 4096 and PROCESSOR 100% GPU. With Lemonade, load the model with a 4096 context too.

## API

`POST /ask {"session_id": "abc", "text": "my friend is choking", "who": "self" | "other"}`
(`who` is optional; omitted, it is detected from the first message and kept). Returns:
`type` (question | choice | procedure | end | off_topic), `escalate`, `banner`, `red_flag`,
`protocol {id,title,urgency}`, `node_id`, `ask`, `help`, `options [{key,label}]`, `title`,
`steps [{do,why,improvise,timer_seconds}]`, `say`, `never_do`, `evacuate_if`, `handoff_say`, `retry`, `path`.
Send the tapped option's `key` as `text` next turn (or free text; the model maps it).
On a procedure, send `done`. `POST /reset {"session_id"}` starts over.

## Graph

START → red_flag_check → switch (red flag named a protocol, first turn) | classify (first turn) | map_answer (later)
→ resolve (follows handoffs) → render → END

## Evals

```bash
.venv/bin/python -m evals.run                        # all suites
.venv/bin/python -m evals.run classify --limit 30
PROFILE=local-8b .venv/bin/python -m evals.run       # compare sizes
```

Each case is a decision model: yes/no checks, all must pass. Cases are in `evals/cases/`
(classify, map_answer, red_flag, e2e, who); results in `evals/results/`.

## Front end

`firstlight/static/` (index.html, app.js, app.css, vendor/alpine.min.js). Plain HTML + Alpine.js, no build step,
no CDN: works fully offline. Home → scene safety → pick scenario (or type) → guide (question/choice buttons,
procedure one step at a time with timers and a CPR beat) → handoff summary. The red-flag banner sits above the
guidance and never replaces it. 3-minute breathing check-in; "not breathing" restarts the case so the red-flag
rule jumps to CPR. Voice output uses the browser's built-in speech (on-device).
