# FirstLight

**First-aid guidance that works with no signal.** A small language model running on a laptop, with no network, turns a panicked message into the right first-aid protocol, then walks you through it one step at a time. Every question and every step you see was written and checked by people. Code, not the model, decides when a situation is life-threatening.

Built for the Copernicus Berlin x AMD Local Hack, 11 December 2026.

## Run it

Prerequisites: [Ollama](https://ollama.com) (installed and running) and Python 3.9+. Nothing else.

```bash
cd app
./run local          # first run creates .venv, installs packages, pulls the model (needs internet once)
# then open http://localhost:8000
```

After the first run it works fully offline. No API key or `.env` is needed for `./run local`. The first request after you start it takes about 20 seconds while Ollama loads the model into memory; replies are much faster after that.

> **Not for real emergencies yet.** No protocol has been reviewed by a medical professional. See [Safety and limits](#safety-and-limits).

---

## Contents

1. [The pitch](#the-pitch)
2. [Quick start](#quick-start)
3. [How the app works](#how-the-app-works)
4. [Architecture](#architecture)
5. [The role of local AI](#the-role-of-local-ai)
6. [How we built the knowledge base](#how-we-built-the-knowledge-base)
7. [Evaluations](#evaluations)
8. [Repository layout](#repository-layout)
9. [Safety and limits](#safety-and-limits)
10. [Licensing and sources](#licensing-and-sources)
11. [What's next](#whats-next)
12. [Diagrams](#diagrams)

---

## The pitch

**The scenario.** A hiker cuts their leg deeply on a rock. They are two hours from the nearest road and there is no phone signal. Their friend knows some first aid, but under stress people forget the steps, and a cloud chatbot is out of reach. Even if it weren't, chatbots improvise medical advice.

**What FirstLight does.** The friend types "my friend cut his leg on a rock and it's pouring blood." Before any model runs, a rule in code spots "pouring blood" and puts up an emergency banner. FirstLight goes straight to the severe-bleeding protocol and shows one step at a time: press hard on the wound, don't lift the cloth to look, what to use if there's no first-aid kit. When signs of shock appear, the protocol hands off to the shock protocol. All of it runs on the laptop with Wi-Fi off.

**Why it is different.**

- **Runs fully offline** on a laptop, with a 4B model served locally by Ollama, or by Lemonade on AMD Ryzen AI machines (that profile is configured but untested on Ryzen hardware).
- **The model never writes medical text.** It does two narrow jobs: pick a protocol, and map a typed reply to one of the listed answers. Everything shown on screen is verbatim text from a vetted corpus with cited sources.
- **Escalation is deterministic and measured.** Red flags such as "not breathing" or "blood spurting" are caught by auditable rules, not by the model, and scored on 129 labeled cases.
- **Designed for places without help.** The emergency banner never replaces the steps, and a "no emergency services" mode changes its wording for when calling 112 isn't possible.
- **A 4B model holds its own.** On our evals, Qwen3 4B Instruct matches Qwen3 8B at half the latency, and is within about 6 points end to end of cloud models 8 times its size.

**Prior art and how we differ.** We reviewed Pocket RAG (arXiv 2602.13229), HandsOnAid (arXiv 2611.14059), OASIS (github.com/aaronshin43/OASIS) and AI-dy (github.com/Leeyah-123/ai-dy, MIT). They use models of 2B parameters or fewer, mostly with retrieval and generated answers, and none of them publish how often they correctly escalate to emergency services. FirstLight's edge is traceable steps from vetted decision trees, escalation that we test, and a 4B model running fully offline.

---

## Quick start

The app lives in [`app/`](app/) and reads the corpus from [`corpus/`](corpus/) next to it. Full run guide: [`app/README.md`](app/README.md).

Prerequisites: Ollama (installed and running) and Python 3.9+. `./run` sets up everything else on first run: it creates `app/.venv`, installs `requirements.txt`, pulls `qwen3:4b-instruct` and creates the `firstlight-4b` Ollama model. The first run needs internet; after that it runs offline.

```bash
cd app
./run local                        # local model via Ollama, fully offline
./run remote                       # optional: same Qwen3 4B weights in the cloud (needs FEATHERLESS_API_KEY in app/.env)
# open http://localhost:8000
```

Other profiles (`local-8b`, `lemonade`, `remote-8b`, `requesty`) work the same way, for example `./run lemonade` for Lemonade Server on an AMD Ryzen AI machine (configured, untested on Ryzen hardware). See [`app/README.md`](app/README.md).

Check the corpus (from the repo root):

```bash
python3 scripts/validate.py
```

---

## How the app works

### What the user sees

The front end is plain HTML with Alpine.js, vendored into the app, so there is no build step and no CDN. It works with no network at all.

1. **Home and scene safety.** The first screen asks whether the scene is safe before anything else.
2. **Describe or pick.** The user types what happened in their own words, or taps one of eight scenario cards. A card sends a preset sentence, so it goes through the same graph as typed text. If the model can't tell which protocol fits, the app asks "Which is closest to what is happening?" with up to three likely protocols, instead of guessing.
3. **Guide.** FirstLight asks short tap-style questions (yes / no / not sure, or a list), then shows procedures one step at a time: "Step 2 of 5", with *why* the step matters, how to *improvise* without a first-aid kit, and built-in timers. CPR steps include a compression beat.
4. **Emergency banner.** If a red flag appears in any message, a banner sits above the guidance for the rest of the case. It never hides the steps.
5. **Check-in.** Every 3 minutes the app asks whether the person is still breathing. Answering "not breathing" restarts the case, so the red-flag rule jumps straight to CPR.
6. **Handoff summary.** A timestamped log of what was done, plus an optional medical profile (allergies, conditions, medication, contact) kept on the device, ready to show to a rescuer.

It also supports:

- **"Me or someone else."** The app detects whether the injured person is using it themselves ("I cut my leg") or helping someone ("my friend cut his leg"). Fixed rules rewrite the wording ("press on the wound" instead of "press on your friend's wound"), drop lines that make no sense for yourself, and mark protocols such as CPR as helper-only with a note to show the screen to someone nearby.
- **Off-topic rejection.** A message that isn't about an injury or illness (coding questions, chit-chat) is turned away with a short note, instead of being forced into a protocol.
- **Voice output.** Questions and steps can be read aloud with the browser's built-in, on-device speech. A CPR metronome click plays on the CPR screen.
- **Exit.** The X button ends the case and clears the session.

---

## Architecture

FirstLight is one Python process: a FastAPI server that serves the offline front end and runs a LangGraph state graph for each message. The graph makes at most one small model call per turn. Everything else, including escalation, wording and what is shown, is deterministic code over the corpus.

| Part | What it is | Where |
|---|---|---|
| App | Python 3, LangGraph `StateGraph` behind FastAPI | [`app/firstlight/`](app/firstlight/) |
| Model | Qwen3-4B-Instruct-2507, via Ollama locally (or Featherless for development) | [`app/profiles.yaml`](app/profiles.yaml) |
| Knowledge base | 26 YAML decision trees, 299 nodes | [`corpus/`](corpus/) |
| Front end | Plain HTML + Alpine.js, vendored, no build step | [`app/firstlight/static/`](app/firstlight/static/) |
| Evals | 7 suites: 793 labeled cases plus 249 generated self-mode checks | [`app/evals/`](app/evals/) |

Pictures of the flow, the corpus schema, the protocol map and a full decision tree are in [Diagrams](#diagrams).

### Request path

1. The browser posts `{session_id, text, who?}` to `POST /ask`.
2. `graph.ask()` loads that session's previous state and sets who is hurt: the explicit `who`, or detected from the first message.
3. The compiled graph runs once on the new message.
4. The new state is stored in an in-memory dict keyed by `session_id`.
5. The render dict goes through `person.render()` for "me or someone else" wording and back to the browser as JSON.

### The state graph

One graph run per user message. Blue nodes may call the local model; everything else is plain code.

```mermaid
flowchart TD
    START([START: user message]) --> RF[red_flag_check<br/>deterministic rules, sets 112 banner]
    RF -->|"answering 'Which is closest?'"| PICK[pick]
    RF -->|first-turn red flag names a protocol| SW[switch]
    RF -->|no protocol yet| CL[classify<br/>text → protocol id, unsure or none]
    RF -->|inside a protocol| MA[map_answer<br/>typed reply → listed answer key]
    PICK --> RES[resolve<br/>follow handoffs between protocols]
    SW --> RES
    CL --> RES
    MA --> RES
    RES --> REN[render<br/>corpus text only → JSON]
    REN --> END([END: question, steps, 'Which is closest?', or off-topic reply])
    classDef model fill:#0A84FF,color:#fff,stroke:#0A84FF;
    class CL,MA,PICK model;
```

The same graph as text:

```
START
  └─> red_flag_check            code: deterministic rules on every message
        ├─> pick                code: the user's answer to "Which is closest?"
        ├─> switch              code: jump to the protocol a first-turn red flag named
        ├─> classify            MODEL: free text -> one protocol id, unsure or none (first turn)
        └─> map_answer          MODEL, only for typed replies: reply -> one listed answer key
              └─> resolve       code: follow handoffs between protocols (bleeding -> shock)
                    └─> render  code: corpus text only -> JSON for the UI
                          └─> END
```

| Node | Model call | What it does |
|---|---|---|
| `red_flag_check` | No | Clears per-turn fields. A message after an `end` node starts a new case. Exact button taps skip the scan. Otherwise runs the red-flag rules: a hit sets `escalated` (sticky for the session) and, on the first turn only, queues a jump to the flag's protocol. |
| route (edge) | No | Open "Which is closest?" question → `pick`; queued jump → `switch`; no protocol yet → `classify`; otherwise → `map_answer`. |
| `pick` | Sometimes | A tapped candidate starts that protocol. Typed text is classified again. |
| `switch` | No | Moves to the red-flag protocol's start node. |
| `classify` | Yes | Text → protocol id, `unsure` or `none`. `none` (when not escalated) → off-topic reply. `unsure` → the red flag's protocol if there is one; else up to 3 candidate protocols, found by word overlap with each protocol's title, signs and example phrases, shown as a "Which is closest to what is happening?" choice with a "Something else / not sure" option; else `assess-scene`. |
| `map_answer` | Sometimes | Exact taps and synonyms ("y", "dont know" → `unsure`, "done") map with no model call. Any reply on a step sheet means done. Otherwise the model maps the reply to one of the node's keys; no valid key → ask again. |
| `resolve` | No | Follows `handoff` nodes into the target protocol's start, up to 5 hops, keeping the handoff's line of text ("Now check for shock"). |
| `render` | No | Builds the response from the corpus node: type, ask, options, steps, say, the banner if escalated, plus `never_do` and `evacuate_if` on procedure and end nodes. |

**Session state** holds `protocol_id`, `node_id`, `path` (every protocol/node visited), `escalated`, `red_flag`, `who` and `candidates`, plus per-turn fields (`pending_switch`, `classified_as`, `mapped_key`, `retry`, `handoff_say`, `off_topic`, `response`). Sessions live in process memory: a server restart forgets them, and `POST /reset` deletes one.

### The model's two jobs

Both calls use temperature 0 and a 16 to 24 token cap, and any output outside the allowed set is thrown away.

- **Routing** ([`prompts.py`](app/firstlight/prompts.py)). The system prompt lists all 26 protocols. Each entry carries its title, a few example phrases from the corpus, and a one-line `SIGNS` description in everyday words of what the condition looks like. For anaphylaxis that line reads "after food, a sting, a bite or a medicine: face, lips, tongue or throat swell, itch, tingle or feel strange; hives; wheeze; feeling faint". The prompt tells the model that people in shock write with slang, typos and vague words, to match their words to the signs, to pick the most dangerous problem, and to say `unsure` only when no protocol plausibly fits. The `SIGNS` lines are for routing only and are never shown to the user.
- **Answer mapping.** The model sees the current question, its listed keys and labels, and the user's reply, and must answer with one key. Hedged replies go to `unsure` when the node lists it.

### Model and backend layer

- [`llm.py`](app/firstlight/llm.py) is a thin OpenAI-compatible client, so Ollama, Lemonade, Featherless and Requesty all work with no code change. On Ollama it sends `keep_alive: 60m` so the model stays loaded between turns.
- [`config.py`](app/firstlight/config.py) picks a run profile from `profiles.yaml` (`local` by default) and reads keys from a gitignored `.env`. `LLM_BASE_URL`, `LLM_MODEL` and `LLM_API_KEY` override the profile.
- [`kb.py`](app/firstlight/kb.py) loads the corpus once, turns YAML's `yes`/`no` booleans back into string keys, and is the only module that knows the corpus format.
- [`log.py`](app/firstlight/log.py) prints one line per graph node with its timing and changed fields, and each model call with its latency and token counts. `LOG_LEVEL=DEBUG` adds the prompts.

### Red flags

[`redflags.py`](app/firstlight/redflags.py) holds eight ordered regex rules. The first match wins and returns a sign and, for some signs, a protocol to jump to. Common misspellings are fixed first ("unconcious", "breathin", "siezure", "cant").

| Sign | Jumps to |
|---|---|
| Not breathing normally (no pulse, heart stopped, barely breathing) | `cpr` |
| Trouble breathing (can't get air, turning blue, choking and can't speak) | classifier decides |
| Gasping | `cpr` |
| Blood spurting or pouring, won't stop | `severe-bleeding` |
| Jerking or having a fit | `seizure` |
| Struck by lightning | `lightning` |
| Swollen face or throat, severe allergic reaction | `anaphylaxis` |
| Not responding (unconscious, collapsed, won't wake) | classifier decides |

Two guards cut false alarms. A `NOT_NOW` pattern turns all rules off when the text is about emergencies rather than in one: jokes, "years ago", a first-aid course, "what does … mean", a phone or printer "not responding". Per-rule cancel patterns drop harmless phrases such as "blocked nose", "pour cold water", "sore throat" and "breathing again".

Escalation is sticky: once a flag fires, the banner stays on every later screen of that session. Mid-conversation flags only add the banner, because the tree itself asks about breathing and bleeding and hands off when needed. The banner wording comes from `FIRSTLIGHT_EMERGENCY_MODE`: `unknown` (default: call if you can, otherwise keep going), `services` (call now, phone on speaker) or `none` (help may be far away, follow these steps). In every mode the steps keep coming.

### Self mode

The corpus is written for a helper ("your friend", "they"). [`person.py`](app/firstlight/person.py) lets the injured person use the app alone, with fixed rules and no model.

- **Detection.** The first message decides. Third-person words or "my friend / son / wife" → other. First-person words only ("I cut my leg") → self. Neither → unknown, which uses helper wording. The front end can also send `who`.
- **Rewrite.** Ordered regex rules turn helper text into second person ("Is your friend" → "Are you", "Have them sit" → "Sit") and fix verb agreement.
- **Helper-only lines.** Steps nobody can do on themselves (compressions, rolling over, back blows) keep helper wording and are marked "ask someone nearby".
- **Helper-only protocols.** For `cpr`, `unresponsive-breathing`, `drowning`, `seizure`, `assess-scene` and `head-spine-injury`, the wording stays as written, with a note to show the screen to someone nearby or shout for help.

### Off-topic input and reset

If the classifier answers `none`, or `unsure` for text that shares no word stem with a first-aid vocabulary built from the corpus, the app returns an `off_topic` response ("I can only help with first aid and emergencies…") and starts no protocol. An escalated message is never treated as off-topic.

The X button is a full exit: it stops speech, clears the event log, timers and the who-is-hurt choice, makes a new session id, and calls `POST /reset` for the old one.

### API

| Route | Body | Returns |
|---|---|---|
| `POST /ask` | `{session_id, text, who?}` | The screen to draw: `type` (question, choice, procedure, end, pick_protocol, off_topic), `protocol {id, title, urgency}`, `node_id`, `ask`, `options [{key, label}]`, `title`, `steps`, `say`, `help`, `handoff_say`, `escalate`, `banner`, `red_flag`, `retry`, `never_do`, `evacuate_if`, `who`, `helper_note`, `path` |
| `POST /reset` | `{session_id}` | `{ok: true}` |
| `GET /` | | The app |
| `GET /test` | | A bare debug page |

Send a tapped option's `key` as the next `text`, or free text for the model to map. On a step sheet, send `done`.

---

## The role of local AI

### Why local

The people who most need first-aid guidance are often where there is no network: on a trail, at sea, after a disaster, in a rural area. A cloud model is useless there. FirstLight's model runs on the laptop, so the whole app works with Wi-Fi off.

### What the model does, and what it doesn't

The model is the part that understands people. Someone in a panic writes "he's holding his throat and going red, he was eating a sandwich," with typos and no medical words. Turning that into "choking" is a language problem that rules handle badly and a small model handles well. The model does that on the first message, and on every later turn it turns a typed reply such as "I think so but he's not really talking" into the right listed answer.

That is all it does. It outputs a protocol id or an answer key, and code checks each output against the corpus. Anything that isn't a valid id or key becomes `unsure` or a retry, and an `unsure` route becomes a "Which is closest?" choice for the user. The model never writes a question, a step or advice, and it never decides whether to escalate. Two small, checkable model calls; everything else is code.

We made that split on purpose:

- **A wrong pick is recoverable.** Protocols re-check key signs with their own questions and hand off to each other, and the red-flag rules run on every message whatever the route.
- **Medical text must be vetted.** A small model writing instructions could invent a dangerous one. Showing only the team's cited corpus text removes that risk.
- **Escalation must never be a guess.** Rules are auditable and give the same answer every time.

### Model choice

We picked **Qwen3 4B Instruct (2507)**, the non-thinking variant. On our evals it ties Qwen3 8B on routing and answer mapping at about half the latency (see [Evaluations](#evaluations)), and speed matters in an emergency. Thinking mode is switched off per backend, since it adds latency and the outputs are single tokens.

### Where it runs

The stage demo runs on the team's Apple Silicon laptops through Ollama. The same app targets AMD Ryzen AI machines through Lemonade Server, AMD's local model server; that profile is configured but we have not benchmarked it on Ryzen hardware. The model is served through an OpenAI-compatible endpoint, so the backend is a config choice, not a code change. Profiles live in [`app/profiles.yaml`](app/profiles.yaml):

| Profile | Where the model runs | Model |
|---|---|---|
| `local` (default) | Ollama on this machine | `firstlight-4b` (qwen3:4b-instruct, 4k context) |
| `lemonade` | Lemonade Server on this machine (AMD) | `Qwen3-4B-GGUF` |
| `local-8b` | Ollama on this machine | `firstlight-8b` (qwen3:8b, 4k context) |
| `remote` | Featherless (development only) | `Qwen/Qwen3-4B-Instruct-2507` |
| `remote-8b` | Featherless (development only) | `Qwen/Qwen3-8B` |
| `requesty` | Requesty router (development only) | Qwen3 30B-A3B Instruct |

**Context length matters for speed.** A 4B model is only fast if it fits on the GPU. A large machine-wide context setting reserves a huge KV cache: at a 256k context, qwen3:4b-instruct took 42 GB and ran mostly on the CPU at about 17 seconds per call. The local profiles pin the context to 4096 tokens (`app/ollama/*.Modelfile`), which `./run` creates on first run. Our prompts are short, so 4k is plenty.

---

## How we built the knowledge base

The knowledge base is the [`corpus/`](corpus/): 26 first-aid protocols written as YAML decision trees. It was built by teammate Azima.

### Starting from the Red Cross guidance

We built the corpus from the first-aid guidance itself, not from other projects. The primary source is the **International Federation of Red Cross and Red Crescent Societies (IFRC) International First Aid, Resuscitation and Education Guidelines 2025**, which 25 of the 26 protocols cite, usually down to the page range (for example, choking cites IFRC 2025 pp. 238-241). Where the IFRC text was thin or a second opinion helped, we cross-checked the **European Resuscitation Council First Aid Guidelines 2025** (cited by 13 protocols) and a few specific pages: St John Ambulance on life-threatening bleeding, the US CDC and National Weather Service on lightning, and the NHS on eye injuries. Every source, edition, URL, reuse terms and the date it was checked are in [`corpus/sources.yaml`](corpus/sources.yaml).

We looked at prior-art projects (AI-dy, Pocket RAG, HandsOnAid, OASIS) for ideas about structure and to compare approaches, but the content of the corpus comes from the guidelines above, written in our own words.


### Why decision trees, not retrieval

Many first-aid assistants retrieve passages from a guideline and let a model write an answer. We didn't, because then the words on screen come from the model. Instead, each protocol is a tree a person can read and check end to end, and the app only ever walks it.

A protocol file has:

- `id`, `title`, `urgency` (19 critical, 6 urgent, 1 non-urgent)
- `match.phrases`: example ways a person might describe it, which also feed the model's catalog
- `red_flags`: signs that should switch to another protocol (choking → CPR if they stop responding)
- `start` and `nodes`: the tree
- `never_do` and `evacuate_if`: shown alongside procedures
- `sources`: source ids with sections
- `review`: status, reviewer, date, and a `check` list of anything uncertain

Node types:

| Type | What the app does |
|---|---|
| `question` | Asks yes / no / not sure |
| `choice` | Asks the user to pick from a list |
| `procedure` | Shows steps one at a time, then moves to `next` |
| `handoff` | Switches to another protocol |
| `end` | Shows closing advice |

Each step has `do`, and optionally `why`, `improvise` (what to use without a kit) and `timer_seconds`. Across the corpus there are 299 nodes and 372 steps. `assess-scene` is the general starting point when the cause is unclear.

### Writing rules

From the corpus README, which every protocol follows:

- One action per step, in short, plain sentences.
- "Not sure" always takes the safer branch.
- Assume no ambulance is coming soon.
- Write in our own words and cite a source from `sources.yaml`.
- List anything uncertain, or not backed by a cited source, under `review.check`. The corpus currently carries 70 such items for a reviewer, for example "chest thrusts for pregnant or very large people" in choking.

### Testing the corpus

- **Schema and graph checks.** [`scripts/validate.py`](scripts/validate.py) checks every file against [`corpus/schema/protocol.schema.json`](corpus/schema/protocol.schema.json), that every node is reachable, every link and handoff target exists, every cited source exists, and that protocols referenced but not yet written are listed in `planned.yaml` (currently none).
- **Labeled scenarios.** [`corpus/tests/scenarios.yaml`](corpus/tests/scenarios.yaml) holds 92 situations, each with what a user might type, the expected protocol, the answers given along the way, nodes the path must visit, and the node it must end on. The validator walks each one through the tree. The same 92 scenarios seed the app's end-to-end evals.

### Review status

All 26 protocols are marked `unreviewed`. The plan is for a doctor, paramedic or certified first-aid instructor to work through each protocol's `review.check` list, then set `status: reviewed` with their name and the date.

---

## Evaluations

The evals live in [`app/evals/`](app/evals/). Each case is a small decision model: a set of yes/no checks that must all pass. Run them with `python -m evals.run` from `app/`.

| Suite | Cases | What it checks |
|---|---|---|
| `classify` | 217 | Free text → the right protocol (or `none` for off-topic) |
| `map_answer` | 221 | A typed reply → the right listed answer |
| `red_flag` | 129 | The rules fire on real red flags and stay quiet otherwise |
| `e2e` | 92 | A whole conversation follows the expected path |
| `classify_hard` | 99 | Odd, slangy, vague and indirect phrasings ("i ate peaches and now my face feels weird wtf") → the right protocol |
| `who` | 35 | "Me or someone else" detection |
| `self_copy` | 249 (generated) | No helper wording left in self-mode text, for every node |

Results from 11 December 2026. Routing and answer mapping were scored on the same seeded 100-case sample; end to end on all 92.

| Model | Routing | Answer mapping | End to end | Seconds per call |
|---|---|---|---|---|
| **Qwen3 4B Instruct, local (our pick)** | **91%** | **96%** | **76%** | 1.0-1.8 |
| Qwen3 8B, local | 91% | 96% | 77% | 1.9-2.8 |
| Qwen3 30B-A3B, cloud | 96% | 97% | 78% | 0.3-0.5 |
| Qwen3 32B, cloud | 95% | 97% | 82% | 0.4-0.6 |

- **Routing, full standard set: 93.1%** of the 217 `classify` cases routed correctly by the 4B model, with the current routing prompt.
- **Hard phrasings: 82.8% → 87.9%** routed correctly by the 4B model on the 99 `classify_hard` cases, after adding the everyday-words `SIGNS` descriptions to the routing prompt. The model-size table above predates that prompt change.
- **Red-flag rules: 129 of 129.** They don't depend on the model. To be honest about it: the rules were tuned on these same 129 cases, so this shows coverage of the cases we wrote, not performance on unseen text. A held-out set is next.
- **Who is hurt: 35 of 35. Self-mode wording: 247 of 249 nodes** (two step sentences in burns and heat-stroke still read oddly).
- Local latency was measured on 4 cloud CPU cores, not on the demo laptops.
- Most remaining misses are ambiguous routing labels, where more than one protocol is arguably right, rather than dangerous picks.

---

## Repository layout

```
corpus/protocols/     one YAML decision tree per emergency (26)
corpus/schema/        the protocol file format (JSON Schema)
corpus/sources.yaml   every source, with edition, URL and reuse terms
corpus/planned.yaml   protocols referenced but not written yet
corpus/tests/         92 labeled scenarios with expected paths
scripts/validate.py   checks the corpus and walks the scenarios
scripts/make_diagrams.py  redraws docs/diagrams/ from the corpus
docs/diagrams/        the diagrams (open index.html)

app/firstlight/       the app: graph.py (LangGraph), redflags.py, person.py,
                      prompts.py, kb.py (corpus loader), llm.py, api.py (FastAPI)
app/firstlight/static/  the offline front end (HTML + Alpine.js, no CDN)
app/evals/            eval runner, cases and results
app/profiles.yaml     model backends (local, lemonade, remote, ...)
app/run               one-word launcher: ./run local | ./run remote
```

---

## Safety and limits

- **No protocol has been medically reviewed.** Do not rely on FirstLight in a real emergency. It is a hackathon prototype.
- It gives guidance that follows established first-aid protocols. It does not diagnose.
- When a red flag appears it always tells the user to reach emergency help if they can, and keeps the steps on screen if they can't.
- The model can still route to the wrong protocol (routing is 91%). The trees re-check key signs and hand off, and the red-flag rules run on every message, but a wrong start is possible.
- The red-flag rules are English-only and were tuned on the cases they are scored on.

---

## Licensing and sources

- **The protocol text is our own wording.** We did not copy text from any source; each protocol cites the guidance it is based on, with sections, in `corpus/sources.yaml`.
- **IFRC Guidelines 2025:** non-commercial copying is allowed with acknowledgement; commercial use needs IFRC's permission. Selling FirstLight would need that checked first. We do not ship the IFRC PDF in this repo.
- **ERC, St John Ambulance:** copyrighted; cited only, no text copied.
- **NHS:** Open Government Licence v3.0, with attribution.
- **CDC, NWS:** reuse terms not checked; cited only.
- Vendored: Alpine.js (MIT).

---

## What's next

- Medical review of all 26 protocols, starting with the 70 open `review.check` items.
- Voice in and out on-device (Whisper and Kokoro through Lemonade).
- Benchmark the Lemonade profile on AMD Ryzen AI hardware, then NPU offload.
- Held-out red-flag and routing test sets.
- More protocols and languages.

---

## Team

Jonathan Cannon: Software Engineer
Azima Islam Fariha: Data Scientist
Ahmet Sevinc: Software Engineer
Yiting Huang: Product Designer (UXUI)

## Diagrams

Open `docs/diagrams/index.html` to see how the app works, the corpus schema, the protocol map, the severe bleeding decision tree and the review flow. After changing the corpus, redraw them:

```bash
python3 scripts/make_diagrams.py
```
