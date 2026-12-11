# First Aid AI

An offline first aid helper for remote places. You describe what happened, it asks questions, and it walks you through the steps one at a time.

> **Not ready for real emergencies.** No entry has been reviewed by a medical professional yet.

## Current state

The corpus is written. A first version of the app (FirstLight, a LangGraph app) is in `app/`; see `app/README.md`.

| Protocol | Status |
|---|---|
| `assess-scene` (the starting point) | written, unreviewed |
| `severe-bleeding` | written, unreviewed |
| `cpr` | written, unreviewed |
| `unresponsive-breathing` | written, unreviewed |
| `choking` | written, unreviewed |
| `drowning` | written, unreviewed |
| `anaphylaxis` | written, unreviewed |
| `shock` | written, unreviewed |
| `head-spine-injury` | written, unreviewed |
| `snake-bite` | written, unreviewed |
| `stings-animal-bites` | written, unreviewed |
| `poisoning` | written, unreviewed |
| `burns` | written, unreviewed |
| `fracture-sprain` | written, unreviewed |
| `wounds-infection` | written, unreviewed |
| `hypothermia` | written, unreviewed |
| `heat-stroke` | written, unreviewed |
| `chest-pain` | written, unreviewed |
| `stroke` | written, unreviewed |
| `asthma` | written, unreviewed |
| `seizure` | written, unreviewed |
| `low-blood-sugar` | written, unreviewed |
| `dehydration` | written, unreviewed |
| `frostbite` | written, unreviewed |
| `lightning` | written, unreviewed |
| `eye-injury` | written, unreviewed |

## Diagrams

Open `docs/diagrams/index.html` to see how the app will work, the corpus schema, the protocol map, the severe bleeding decision tree and the review flow. After changing the corpus, redraw them:

```bash
python3 scripts/make_diagrams.py
```

## Design rule

The AI never writes medical instructions. A local model only picks the protocol and maps your reply to one of the listed answers. All questions and steps are shown exactly as written in the corpus.

## Layout

```
corpus/protocols/    one YAML file per emergency
corpus/schema/       the file format
corpus/sources.yaml  where the content comes from, and reuse terms
corpus/planned.yaml  protocols referenced but not written yet
corpus/tests/        example situations and the path each should take
scripts/validate.py  checks all of the above
```

## Format

A protocol is a decision tree. `start` names the first node. Node types:

| Type | What the app does |
|---|---|
| `question` | Asks yes / no / not sure |
| `choice` | Asks the user to pick from a list |
| `procedure` | Shows steps ("Step 1 of 5"), then goes to `next` |
| `handoff` | Switches to another protocol |
| `end` | Shows closing advice |

A step has `do`, and optionally `why`, `improvise` (what to use without a first aid kit) and `timer_seconds`.

Always quote `"yes"` and `"no"` as keys. Unquoted, YAML reads them as true and false.

## Writing rules

- One action per step. Short, plain sentences.
- "Not sure" takes the safer branch.
- Assume no ambulance is coming soon.
- Write in your own words and cite a source from `sources.yaml`.
- List anything uncertain or not backed by a cited source under `review.check`.

## Validate

```bash
python3 scripts/validate.py
```

Needs Python 3.9+ and PyYAML.

## Review

A doctor, paramedic or certified first aid instructor should read each protocol, work through its `review.check` list, and only then set `status: reviewed` with their name and the date.

## Licensing

The IFRC guidelines allow non-commercial copying with acknowledgement. Selling the app would need their permission checked first. See `corpus/sources.yaml` for every source.
