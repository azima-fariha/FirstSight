# FirstSight

**First-aid guidance that works with no signal.** A small language model running on a laptop, with no network, turns a panicked message into the right first-aid protocol, then walks you through it one step at a time. Every question and every step you see was written and checked by people. Code, not the model, decides when a situation is life-threatening.

Built for the Copernicus Berlin x AMD Local Hack, 11 December 2026.

> **Not for real emergencies yet.** No protocol has been reviewed by a medical professional. See [Safety and limits](#safety-and-limits).

---

## Contents

1. [The pitch](#the-pitch)
2. [Quick start](#quick-start)
3. [How the app works](#how-the-app-works)
4. [The role of local AI](#the-role-of-local-ai)
5. [How we built the knowledge base](#how-we-built-the-knowledge-base)
6. [Evaluations](#evaluations)
7. [Repository layout](#repository-layout)
8. [Safety and limits](#safety-and-limits)
9. [Licensing and sources](#licensing-and-sources)
10. [What's next](#whats-next)

---

## The pitch

**The scenario.** A hiker cuts their leg deeply on a rock. They are two hours from the nearest road and there is no phone signal. Their friend knows some first aid, but under stress people forget the steps, and a cloud chatbot is out of reach. Even if it weren't, chatbots improvise medical advice.

**What FirstLight does.** The friend types "my friend cut his leg on a rock and it's pouring blood." Before any model runs, a rule in code spots "pouring blood" and puts up an emergency banner. FirstLight goes straight to the severe-bleeding protocol and shows one step at a time: press hard on the wound, don't lift the cloth to look, what to use if there's no first-aid kit. When signs of shock appear, the protocol hands off to the shock protocol. All of it runs on the laptop with Wi-Fi off.

**Why it is different.**

- **Runs fully offline** on a laptop, with a 4B model served locally by Ollama, or by Lemonade on AMD Ryzen AI machines.
- **The model never writes medical text.** It does two narrow jobs: pick a protocol, and map a typed reply to one of the listed answers. Everything shown on screen is verbatim text from a vetted corpus with cited sources.
- **Escalation is deterministic and measured.** Red flags such as "not breathing" or "blood spurting" are caught by auditable rules, not by the model, and scored on 129 labeled cases.
- **Designed for places without help.** The emergency banner never replaces the steps, and a "no emergency services" mode changes its wording for when calling 112 isn't possible.
- **A 4B model holds its own.** On our evals, Qwen3 4B Instruct matches Qwen3 8B at half the latency, and is within about 6 points end to end of cloud models 8 times its size.

**Prior art and how we differ.** We reviewed Pocket RAG (arXiv 2602.13229), HandsOnAid (arXiv 2611.14059), OASIS (github.com/aaronshin43/OASIS) and AI-dy (github.com/Leeyah-123/ai-dy, MIT). They use models of 2B parameters or fewer, mostly with retrieval and generated answers, and none of them publish how often they correctly escalate to emergency services. FirstLight's edge is traceable steps from vetted decision trees, escalation that we test, and a 4B model running fully offline.

---

## Quick start

The app lives in [`app/`](app/) and reads the corpus from [`corpus/`](corpus/) next to it. Full run guide: [`app/README.md`](app/README.md).

```bash
cd app
python3 -m venv .venv && .venv/bin/pip install -r requirements.txt
ollama pull qwen3:4b-instruct      # once, while online

./run local                        # local model via Ollama, fully offline
./run remote                       # same Qwen3 4B weights in the cloud (needs FEATHERLESS_API_KEY in app/.env)
# open http://localhost:8000
```

Other profiles (`local-8b`, `lemonade`, `remote-8b`, `requesty`) work the same way, for example `./run lemonade` for Lemonade Server on an AMD Ryzen AI machine. See [`app/README.md`](app/README.md).

Check the corpus:

```bash
python3 scripts/validate.py
```

---

## How the app works

### What the user sees

The front end is plain HTML with Alpine.js, vendored into the app, so there is no build step and no CDN. It works with no network at all.

1. **Home and scene safety.** The first screen asks whether the scene is safe before anything else.
2. **Describe or pick.** The user types what happened in their own words, or taps one of the common scenarios.
3. **Guide.** FirstLight asks short tap-style questions (yes / no / not sure, or a list), then shows procedures one step at a time: "Step 2 of 5", with *why* the step matters, how to *improvise* without a first-aid kit, and built-in timers. CPR steps include a compression beat.
4. **Emergency banner.** If a red flag appears in any message, a banner sits above the guidance for the rest of the case. It never hides the steps.
5. **Check-in.** Every 3 minutes the app asks whether the person is still breathing. Answering "not breathing" restarts the case, so the red-flag rule jumps straight to CPR.
6. **Handoff summary.** At the end, a summary of what was done, ready to show to a rescuer.

It also supports:

- **"Me or someone else."** The app detects whether the injured person is using it themselves ("I cut my leg") or helping someone ("my friend cut his leg"). Fixed rules rewrite the wording ("press on the wound" instead of "press on your friend's wound"), drop lines that make no sense for yourself, and mark protocols such as CPR as helper-only with a note to show the screen to someone nearby.
- **Off-topic rejection.** A message that isn't about an injury or illness (coding questions, chit-chat) is turned away with a short note, instead of being forced into a protocol.
- **Voice output.** Steps can be read aloud with the browser's built-in, on-device speech.
- **Exit.** The X button ends the case and clears the session.

### The pipeline

Every message goes through a small LangGraph state machine ([`app/firstlight/graph.py`](app/firstlight/graph.py)). Only two of its nodes call the model.

```
START
  └─> red_flag_check          code: deterministic rules on every message
        ├─> switch            code: jump to a protocol (a red flag named one on the first turn)
        ├─> classify          MODEL: free text -> one protocol id (first turn)
        └─> map_answer        MODEL: typed reply -> one listed answer key (later turns)
              └─> resolve     code: follow handoffs between protocols (bleeding -> shock)
                    └─> render   code: corpus text only -> JSON for the UI
                          └─> END
```

- **red_flag_check** ([`redflags.py`](app/firstlight/redflags.py)) normalises common misspellings ("breathin", "unconcious"), ignores talk that isn't an emergency happening now ("we learned about seizures in class"), and matches rules for signs such as not breathing, trouble breathing, gasping, spurting blood, seizures, lightning strike and throat swelling. A hit sets `escalated`, which stays on for the rest of the case. On the first turn, if the sign points to a life-saving protocol (CPR, severe bleeding, seizure), the graph switches straight there and skips the model. Button taps skip the scan.
- **classify** sends the message and a catalog of the 26 protocols (id, title and a few example phrases each) to the model, which must reply with exactly one protocol id, `unsure`, or `none`. `unsure` goes to the general scene-assessment protocol. `none`, backed up by a medical-vocabulary check, becomes an off-topic reply.
- **map_answer** first tries an exact match against the buttons and common synonyms ("dont know" → `unsure`). Only if the user typed something else does the model see the question, the listed keys and the reply, and it must answer with one key. A reply that maps to nothing asks the question again.
- **resolve** follows `handoff` nodes into the next protocol's start node, carrying the handoff's line of text ("Now check for shock").
- **render** builds the response from the corpus node: question text and options, procedure steps, `never_do` and `evacuate_if` lists, and the banner if escalated. The "me or someone else" rewrite is applied here by [`person.py`](app/firstlight/person.py).

### The API

The UI talks to one endpoint ([`api.py`](app/firstlight/api.py)):

- `POST /ask {"session_id": "...", "text": "my friend is choking"}` returns the screen to draw: `type` (question, choice, procedure, end, off_topic), `escalate`, `banner`, `protocol`, `ask`, `options`, `steps`, `never_do`, `evacuate_if`, `handoff_say`, `retry` and the `path` taken so far.
- `POST /reset {"session_id": "..."}` starts over.

Field-by-field details are in [`app/README.md`](app/README.md).

---

## The role of local AI

### Why local

The people who most need first-aid guidance are often where there is no network: on a trail, at sea, after a disaster, in a rural area. A cloud model is useless there. FirstLight's model runs on the laptop, so the whole app works with Wi-Fi off.

### What the model does, and what it doesn't

The model is the part that understands people. Someone in a panic writes "he's holding his throat and going red, he was eating a sandwich," with typos and no medical words. Turning that into "choking" is a language problem that rules handle badly and a small model handles well. The model does that on the first message, and on every later turn it turns a typed reply such as "I think so but he's not really talking" into the right listed answer.

That is all it does. It outputs a protocol id or an answer key, and code checks each output against the corpus. Anything that isn't a valid id or key becomes `unsure` or a retry. The model never writes a question, a step or advice, and it never decides whether to escalate. Two small, checkable model calls; everything else is code.

We made that split on purpose:

- **A wrong pick is recoverable.** Protocols re-check key signs with their own questions and hand off to each other, and the red-flag rules run on every message whatever the route.
- **Medical text must be vetted.** A small model writing instructions could invent a dangerous one. Showing only reviewed corpus text removes that risk.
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

> _TODO (Azima/jon): describe how the protocol list was chosen (for example, which IFRC chapters were included or left out, and why these 26), and the step-by-step writing workflow: who drafted, whether any drafting was AI-assisted, and how drafts were checked against the guidelines._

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
| `classify` | 209 | Free text → the right protocol (or `none` for off-topic) |
| `map_answer` | 221 | A typed reply → the right listed answer |
| `red_flag` | 129 | The rules fire on real red flags and stay quiet otherwise |
| `e2e` | 92 | A whole conversation follows the expected path |
| `who` | 35 | "Me or someone else" detection |

Results from 11 December 2026 ([`SUMMARY.md`](app/evals/results/model-size-2026-12-11/SUMMARY.md)). Routing and answer mapping were scored on the same seeded 100-case sample; end to end on all 92.

| Model | Routing | Answer mapping | End to end | Seconds per call |
|---|---|---|---|---|
| **Qwen3 4B Instruct, local (our pick)** | **91%** | **96%** | **76%** | 1.0-1.8 |
| Qwen3 8B, local | 91% | 96% | 77% | 1.9-2.8 |
| Qwen3 30B-A3B, cloud | 96% | 97% | 78% | 0.3-0.5 |
| Qwen3 32B, cloud | 95% | 97% | 82% | 0.4-0.6 |

- **Red-flag rules: 129 of 129.** They don't depend on the model. To be honest about it: the rules were tuned on these same 129 cases, so this shows coverage of the cases we wrote, not performance on unseen text. A held-out set is next.
- Local latency was measured on 4 cloud CPU cores, not on the demo laptops.
- Most remaining misses are ambiguous routing labels, where more than one protocol is arguably right, rather than dangerous picks. They are listed for human review in [`app/evals/review/borderline_cases.csv`](app/evals/review/borderline_cases.csv).

---

## Repository layout

```
corpus/protocols/     one YAML decision tree per emergency (26)
corpus/schema/        the protocol file format (JSON Schema)
corpus/sources.yaml   every source, with edition, URL and reuse terms
corpus/planned.yaml   protocols referenced but not written yet
corpus/tests/         92 labeled scenarios with expected paths
scripts/validate.py   checks the corpus and walks the scenarios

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
- **Code licence:** _TODO (jon/Azima): choose a licence for the code and corpus._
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
