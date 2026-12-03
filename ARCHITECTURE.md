# TechDocs: Architecture, Full Setup and Engineering Roadmap

This document is the technical reference for TechDocs: what the public demo and the full version in this repository each do, how the pipeline and its modules fit together and which invariants hold them, the full benchmark with its error analysis, how to run every part, and where the system goes next.

For a product overview and the demo walkthrough, see [README.md](README.md). For the format of the ground truth and how each metric is counted, see [eval/README.md](eval/README.md).

Core principle: **the model reads and writes, but every fact it uses must be found on the page, and the quality of the whole is measured, not assumed.**

---

## System scope: Demo vs Full version vs Planned

| Status | Meaning |
|---|---|
| **Live demo** | Deployed at [tech-docs.planai.priv.pl](https://tech-docs.planai.priv.pl/) with `python -m techdocs demo`: read-only, recorded answers, the ten sample documents. |
| **Full version (in repo)** | Everything in `src/techdocs/`, run locally or in Docker: CLI, HTTP API with uploads, MCP server, live model, benchmark. Not publicly hosted. |
| **B · Next** | The next engineering steps, each with an acceptance criterion. |
| **C · R&D** | Longer-term extensions, outside the reference implementation for now. |

| Capability | Live demo | Full version (in repo) | Planned (B · Next / C · R&D) |
|---|---|---|---|
| **Reading PDFs** | ✅ Ten synthetic documents processed in advance, two of them scanned | ✅ Any PDF through `ingest` or `POST /api/documents`: text layer (PyMuPDF), OCR for pages without one (RapidOCR + OpenVINO) | **C:** table structure, multi-column layout; vision-model escalation for low-confidence scans |
| **Extraction** | Recorded responses replayed | ✅ Gemini live (`--llm gemini`), `--record` saves responses for offline replay | **B:** a second model recorded in full; **B:** a better header rule |
| **Grounding** | ✅ Every fact on its page and box | ✅ Same stage | **B:** the right occurrence of a repeated value; **B:** grounding long documents through an index |
| **Graph and entity view** | ✅ SQLite graph, entities merged by name, conflicts flagged | ✅ Same | **C:** entity resolution beyond the exact name; PostgreSQL or Neo4j |
| **Search** | ✅ FTS5 (BM25) with one-hop graph expansion | ✅ Same | **C:** semantic re-ranking with embeddings |
| **Questions and answers** | ✅ Six sample questions, recorded answers with citations | ✅ Any question with a live model; offline, a graph answer from the matching facts | **B:** a Q&A set large enough to rank pipeline variants |
| **Interfaces** | Web page, read-only (uploads refused with 403) | ✅ Web page, CLI, HTTP API (`/api`, OpenAPI docs), MCP server | — |
| **Benchmark** | ✅ The last results, shown in the Accuracy section and in CI | ✅ `evaluate` and `evaluate-qa`, baseline vs candidate configs, held-out set | **B:** new held-out documents for the next candidate |
| **Delivery** | systemd service on a small VPS; Docker image checked in CI | ✅ Docker Compose, `pip install` | — |

---

## Processing pipeline

```
PDF / scan ──► text layer or OCR ──► entity & relation extraction (LLM, JSON schema)
                                               │
                                               ▼
       Q&A with citations ◄── graph search ◄── grounding: each fact ↔ page + bbox
```

Every stage is declared in [`config/pipeline.yaml`](config/pipeline.yaml) with a mode. The code fixes the order; the config must list every stage, so switching an implementation is an explicit decision (`python -m techdocs stages` prints the table).

| Stage | Mode | Implementation |
|---|---|---|
| `ingest` | real | PDF text layer (PyMuPDF) |
| `ocr` | real | RapidOCR + OpenVINO on CPU, only for pages without a text layer |
| `layout` | real | reading order, single column |
| `vlm_escalation` | mock | selects pages below an OCR confidence threshold; the vision-model call is not included |
| `extraction` | real | LLM with a Pydantic JSON schema; invalid output is retried or rejected |
| `grounding` | real | each value matched to OCR or text tokens → page + bbox; unmatched facts are kept apart and counted |
| `graph_store` | real | SQLite: nodes, typed edges, evidence |
| `search` | real | SQLite FTS5 (BM25), hits expanded to their one-hop graph neighbours |
| `embeddings` | mock | semantic re-ranking not included; BM25 only |
| `qa` | real | answer with citations to facts the model was shown; graph answer when no model answer exists |

A `mock` stage keeps its place and contract in the pipeline, behaves deterministically, logs `[MOCK]` and never changes extracted facts.

### Design decisions

- **No fact without evidence.** Grounding is a pipeline stage, not a UI feature.
- **Cheap first.** The text layer is used when present; OCR runs only on scanned pages.
- **Measure before changing.** A new prompt, model or OCR setting is a candidate config (`extends: ../pipeline.yaml` plus the change), evaluated against the baseline on the same documents.
- **Runs without keys.** Recorded responses make tests, CI and the demo deterministic and free. A recording is keyed by task and model, plus the prompt for answers, or the prompt template and the PDF's content hash for extraction, so a changed prompt or document cannot silently replay an old answer. Extraction is not keyed by the prompt text, because that holds OCR output, which differs slightly between machines: CI on Linux read one scan differently from the Windows machine that recorded it.
- **One core, several interfaces.** The CLI, the HTTP API and the MCP server call the same store and answerer; the web app only talks to the API.

### Code layout

```
src/techdocs/
  ingest/        PDF text layer, OCR for scanned pages
  layout/        reading order
  extraction/    schema, prompts, extraction stage
  grounding/     matching extracted values to tokens -> page + bbox
  graph/         SQLite graph store with FTS5 search; entity view across documents
  qa/            answers with citations, graph answers, evidence previews
  evaluation/    extraction and Q&A metrics, benchmark runner
  api/           FastAPI application under /api, status checks
  mcp_server.py  MCP server: the graph as tools for AI assistants
  demo.py        prepares the sample graph and benchmark for the web demo
  llm.py         providers: recorded (replay) and gemini (live, optional recording)
  stages.py      stage contract and modes
  pipeline.py    stage registry and ingest pipeline
  mocks.py       mocked stages
config/          pipeline.yaml (baseline) and candidate configs
recordings/      recorded LLM responses for offline runs
samples/         synthetic documents, and samples/heldout/
eval/            ground truth and questions with expected answers
scripts/         sample generator, demo GIF
web/             web app (Vite + React + TypeScript)
```

---

## Module boundaries and invariants

### Stage contract and pipeline
- **Where:** `stages.py` (`Stage`, `MockStage`, `StageSpec`, `Mode`, `StageRun`, `PipelineContext`, `Services`), `pipeline.py` (`INGEST_STAGES`, `Pipeline`, `build_services`, `stage_table`), `mocks.py`.
- **What it does:** every step is `Stage.run(ctx) -> note`; the context carries the document, the extraction, the grounded facts and a trace; `Services` holds the LLM provider and the store.
- **Invariants:**
  - A new stage implements the contract, is registered as `{Mode: class}` in `INGEST_STAGES`, is listed in `config/pipeline.yaml` and has a test (pattern: `extraction/stage.py` and `tests/test_stages.py`).
  - Mocks live only in `mocks.py`, are deterministic, log `[MOCK]` and never change facts.

### LLM and recordings
- **Where:** `llm.py` (`LLMProvider`, `RecordedProvider`, `RecordingProvider`, `GeminiProvider`, `build_provider`, `recording_key`), `recordings/`.
- **What it does:** the single point where a model is called. Replay is the default; Gemini runs at temperature 0 with a JSON schema and retries on 429, 500 and 503 and on output that fails the schema, then raises a `TechDocsError`.
- **Invariants:**
  - `recording_key(task, model, key)` is the replay contract: the prompt for Q&A, the prompt template and the document's content hash for extraction. Changing a template or a document breaks its recordings; changing ingest, OCR or layout does not.
  - Prompts hold no row ids or timestamps. Recordings are never edited by hand.

### Document model and evidence
- **Where:** `models.py` (`BBox`, `Token`, `Line`, `Page`, `Document`, `Evidence`).
- **What it does:** one page and evidence model shared by grounding, the store, Q&A and evaluation. `BBox` is in PDF points with a top-left origin (`iou`, `enclosing`).
- **Invariants:** `Evidence` is the only carrier of a fact's provenance, and its fields follow the `evidence` table.

### Ingest, OCR and layout
- **Where:** `ingest/pdf.py`, `ingest/ocr.py`, `layout/reading_order.py`.
- **What it does:** the text layer, OCR of pages without one (the `[ocr]` extra), single-column reading order.
- **Invariants:** a page's source is `text_layer`, `ocr` or `empty`. The OCR engine loads once per process. An OCR setting change is a candidate config compared with the baseline.

### Extraction
- **Where:** `extraction/` (`schema.py`, `prompts.py`, `stage.py`).
- **What it does:** facts from the page text into `ExtractedEntity` and `ExtractedRelation` (types: product, part, parameter, standard, organisation, other; relations: requires, compatible_with, part_of, replaces, has_parameter, complies_with, other).
- **Invariants:** output is always validated by Pydantic; relations that point at a missing entity are dropped. A prompt change is a new candidate config, never an edit of the baseline in place.

### Grounding
- **Where:** `grounding/matcher.py` (`normalize`, `match_on_page`, `ground_entity`, `GroundingStage`).
- **What it does:** finds a fact's value (for a rating) or name on the page: the page the model named first, then the others; an exact match on a window of tokens, otherwise the best `SequenceMatcher` ratio at or above `min_score` (0.85). Windows whose upper bound cannot beat the best so far are not scored, which keeps long pages cheap.
- **Invariants:** below the threshold a fact stays ungrounded and is never stored as grounded. `normalize()` is shared with the metrics, so grounding and evaluation agree on what counts as the same text.

### Graph store
- **Where:** `graph/store.py` (`GraphStore`: `save`, `remove`, `search`, `expand`, `find`, `get`, `document_facts`, `all_facts`, `documents`, `stats`, `revision`; `Fact`, `RelationView`).
- **What it does:** SQLite with `documents`, `nodes`, `evidence`, `edges` and an FTS5 index `nodes_fts` (BM25, `unicode61 tokenchars '-'`, so `SK-40` stays one token).
- **Invariants:**
  - A document's id is the first 12 characters of the SHA-256 of its content; ingesting it again replaces it.
  - Public methods hold a lock, because the API calls one connection from several threads.
  - `revision()` changes on every write, through this store or another connection, and is what every cache built on the graph is keyed by.

### Entity view
- **Where:** `graph/entities.py` (`build_entity_graph`, `EntityGraphCache`, `Entity`, `Rating`, `Conflict`, `Link`).
- **What it does:** merges the per-document facts by normalised name into one entity per name, turns parameters into ratings of their entity, and reports a rating that documents state with different values as a conflict, with every value and its source. It feeds `/api/graph`, the map and the MCP tool `get_entity`.
- **Invariants:** nothing is merged away: every value keeps its fact id and evidence. The cached view is rebuilt only when the store's revision changes.

### Questions and answers
- **Where:** `qa/answer.py` (`Answerer`, `Answer`, `Citation`, `format_fact`, `recorded_questions`), `qa/preview.py`.
- **What it does:** searches the graph, shows the model numbered facts and returns its answer with citations (`source: model`). Without a model answer it returns the matching facts with their relations (`source: graph`, no LLM). Previews crop and highlight the cited region of the page.
- **Invariants:** citations come only from facts the model was shown that have evidence. Rendered previews are cached per file version (path, size, modification time), so a replaced file is never served from the cache.

### Evaluation
- **Where:** `evaluation/` (`metrics.py`, `runner.py`, `qa.py`), `eval/`, `config/candidates/`.
- **What it does:** scores extraction and grounding against `eval/ground_truth*.jsonl`, and answers against `eval/qa*.jsonl`, for the baseline and any candidate config on the same documents.
- **Invariants:** each kind of error is counted once (a wrong type is not also a missed fact). The ground truth is written by the sample generator, never by hand. A metric that moves is updated in the README.

### Configuration
- **Where:** `config.py` (`Settings`, `load_settings`), `config/pipeline.yaml`, `config/candidates/*.yaml`.
- **Invariants:** a missing or unknown stage raises `ConfigError`. A candidate starts with `extends: ../pipeline.yaml` and states only what it changes. Paths are relative to the repository root.

### Interfaces: CLI, HTTP API, MCP server, demo
- **Where:** `cli.py`, `api/app.py`, `api/status.py`, `mcp_server.py`, `demo.py`, `errors.py`.
- **What it does:**
  - CLI: `stages`, `ingest`, `ask`, `questions`, `graph`, `evaluate`, `evaluate-qa`, `api`, `demo`, `mcp`.
  - API under `/api`: `health`, `status`, `stages`, `documents` (list and upload), `documents/{id}/file`, `documents/{id}/facts`, `documents/{id}/pages/{n}.png`, `graph`, `facts`, `facts/{id}`, `facts/{id}/preview.png`, `ask`, `questions`, `evaluation`.
  - MCP tools: `list_documents`, `search_facts`, `get_entity`, `ask`.
- **Invariants:**
  - Errors come from `errors.py`: the CLI prints `error: ...` and exits with 1, the API answers 422. No bare `except`.
  - API responses never contain local file paths. Status checks never call the model and report only the type of an error.
  - `techdocs demo` is read-only (uploads answer 403) and always replays recorded answers, so a public demo cannot ingest files or call a paid model.
  - The MCP tools only read the graph; documents are ingested with the CLI.

### Web app
- **Where:** `web/` (Vite, React, TypeScript, no UI library): `src/App.tsx` (one page with the sections Ask, Map, How it works, Documents and Accuracy, hash links `#/ask`, `#/map`, `#/how`, `#/documents`, `#/accuracy`, and the status page `#/status`), `src/components/`, `src/pages/StatusPage.tsx`, `src/api.ts`, `src/styles/`.
- **Invariants:**
  - It talks only to `/api`; the types in `api.ts` mirror the Pydantic models and change together with them.
  - Dependencies are pinned; `npm run build` type-checks first; `web/dist/` is not committed.
  - State that follows a prop is adjusted while rendering, not in an effect (the `react-hooks` lint rules are on, none disabled).
  - The status bar polls `/api/status` every 30 seconds and never triggers a model call.
  - `VITE_HOME_URL` at build time sets the link back to the site listing the demos; empty removes it.

### Tests
- **Where:** `tests/` (`conftest.py`: `FakeLLM`, `write_pdf` and fixtures), `web/src/**/*.test.ts(x)`.
- **Invariants:** tests use no network and no real model. `tests/test_samples.py` feeds the gold facts of every sample through ingest, OCR, layout and grounding (the oracle test). `tests/test_demo_path.py` runs the quickstart on the real samples and recordings (marker `ocr`, skipped without the extra).

---

## Measured quality

The [`samples/`](samples/) are ten synthetic documents about one pump set: datasheets for two pumps, their motors and drives and a pressure sensor, a spare-parts sheet, a service bulletin and an installation manual. They name each other's parts, two are scanned, image-only pages, and the bulletin contradicts a rating in the pump datasheet on purpose. They are generated by [`scripts/make_samples.py`](scripts/make_samples.py). Because the generator places every fact, the ground truth (106 entities with bounding boxes, 82 relations) is exact rather than hand-labelled.

An oracle test feeds the gold entities through ingest, OCR, layout and grounding: all 106 land on their gold boxes (IoU ≥ 0.5), including the scanned pages. Errors below therefore come from extraction, not from document processing.

Entities match on name; type, value and grounding are then scored on the entities that were found, so a part filed as a product is a type error, not also a missed fact.

### Baseline and one candidate

The baseline extraction prompt names the entity and relation types without saying what they mean. Its errors repeated across documents, so the candidate adds a definition of each type (`extraction/prompts.py`, variant `definitions`; `config/candidates/type_definitions.yaml`). Same model, `gemini-3.1-flash-lite`, both replayed from recordings (`python -m techdocs evaluate --candidate config/candidates/type_definitions.yaml`):

| Metric | Baseline | Candidate: types defined |
|---|---|---|
| Entity precision | 0.991 (105/106) | 1.000 (106/106) |
| Entity recall | 0.991 (105/106) | 1.000 (106/106) |
| Type accuracy | 0.933 (98/105) | 1.000 (106/106) |
| Value accuracy (ratings: value and unit) | 1.000 (36/36) | 1.000 (36/36) |
| Relation precision | 0.964 (80/83) | 1.000 (81/81) |
| Relation recall | 0.976 (80/82) | 0.988 (81/82) |
| Grounding hit rate (found facts, IoU ≥ 0.5) | 1.000 (105/105) | 1.000 (106/106) |
| Ungrounded facts | 0 | 0 |

Names, values and their places on the page are right in both. The baseline's errors are in what a fact **is** and how facts **relate**, and the definitions remove all but one:

- **A product named in another document becomes a part** (all 7 baseline type errors): the pump datasheet lists its drive motor `M-55`, the manual lists the pump, motor, drive and sensor. The definition says a product stays a product wherever it is named.
- **A spare is filed as part of what it fits**: the seal kit `SK-40B`, listed for maintenance, comes back as `part_of` the pump. The definition says a spare is `compatible_with` the product.
- **A document's own number is read as a part** (`KP-SP-040`) and the bulletin's code `SB-017` is missed. The definition separates the document number in the header from the code in the title.
- The candidate still misses that the bulletin's replacement seal kit fits P-200.

**Read this with care.** The definitions were written after the error analysis on these ten documents and are measured on the same ten, so these numbers are optimistic. The held-out set below is the honest test.

### Held-out documents

Five more documents describe another kind of equipment, a compressed air station: a compressor and dryer datasheet, a scanned service kit sheet, a service note that lowers the compressor's maximum pressure, and an installation manual. Their wording differs on purpose ("must be operated with", "designed for", "supersedes", "for use on"). They were generated and committed, with their ground truth (42 entities, 28 relations) and five Q&A cases, before either prompt saw them, and they are not used to tune prompts. Measured once (`evaluate --ground-truth eval/ground_truth_heldout.jsonl --candidate config/candidates/type_definitions.yaml`):

| Metric | Baseline | Candidate: types defined |
|---|---|---|
| Entity precision | 1.000 (41/41) | 1.000 (40/40) |
| Entity recall | 0.976 (41/42) | 0.952 (40/42) |
| Type accuracy | 0.902 (37/41) | 0.975 (39/40) |
| Value accuracy | 1.000 (10/10) | 1.000 (10/10) |
| Relation precision | 0.931 (27/29) | 1.000 (28/28) |
| Relation recall | 0.964 (27/28) | 1.000 (28/28) |
| Grounding hit rate | 1.000 (41/41) | 1.000 (40/40) |

- **The definitions carry over.** On documents it was not written against, the baseline repeats its pattern: the manual's compressor, dryer and pressure switch come back as parts, the spare service kit as `part_of` the compressor, and the service note's code is missed. The candidate gets all of these right.
- **They also cost something.** The candidate misses the publisher printed in the page header of two documents, which the baseline found. The likely cause is the new rule that the document number in the header is not an entity. It did not show on the ten documents the rule was written against.
- **Both still call the service kit `FK-30` a product.** The definition lists seal kits as parts, but a kit with its own code on its own sheet is borderline even for a person.
- The differences are one to three facts on 42, so they show which errors move, not a reliable ranking. A better header rule would be the next candidate, measured on new held-out documents, since these have now been looked at.

**Error analysis also fixed the documents.** An earlier version of the samples printed "Drive motor: M-55" and "Braking resistor: BRK-75" while the ground truth said `requires`. Both models "missed" all four `requires` relations, because the text did not state them. The generator now prints "Required drive motor", and the baseline gets every `requires` right. A ground truth the text cannot support measures the labeller, not the model. The first version of the ground truth also missed the document publisher, which both models extracted correctly.

### Answers and citations

[`eval/qa.jsonl`](eval/qa.jsonl) gives each of the six recorded questions an expected answer, written from the documents (text the answer must contain, and text it must not), and the claims it rests on, each with the documents that state it. A citation is relevant when it points at a supporting fact, or at the question's subject in a supporting document. `python -m techdocs evaluate-qa`, for the baseline and the candidate:

| Metric | Baseline | Candidate |
|---|---|---|
| Answers right | 1.000 (6/6) | 1.000 (6/6) |
| Citation precision | 1.000 (25/25) | 1.000 (25/25) |
| Claim support (claims with a citation) | 1.000 (13/13) | 1.000 (13/13) |

- **The check caught real errors before.** On the earlier documents the baseline got 4 of 6: it gave the datasheet's 90 °C and left out the bulletin's 80 °C, although both facts were in its context, and it listed the spare seal kit as part of the pump set, repeating an extraction error. Both answers came right after the documents and recordings changed, with the same Q&A prompt.
- **The held-out questions do not separate them either.** Five harder cases on the held-out documents (a pressure the service note contradicts, what the station includes but not its spare kit, a requirement followed to the dryer's standard, a replacement, the contents of a scanned kit): both pipelines answer all five correctly, with every citation relevant (17/17) and every claim cited (10/10).
- **So eleven questions, one recorded answer each, cannot tell variants apart.** A single answer can flip when the facts in the context change. Separating them needs more questions and several answers per question.

`evaluate` writes `results.csv` (per document) and `summary.json` (with the counts) to `eval_results/<run>/`, `evaluate-qa` writes `qa_results.csv` and `qa_summary.json`. CI runs both for the baseline and the candidate, on the samples and on the held-out set, from the recordings.

---

## Full setup

Python 3.11+ (CI runs 3.12), from the repository root: paths in the configs are relative to it.

```bash
python -m venv .venv
source .venv/bin/activate                 # Windows: .venv\Scripts\activate
pip install -e ".[ocr,dev]"               # extras: ocr (RapidOCR), gemini (live model), mcp, dev
```

### Command line

![CLI: ingest, a question answered with citations, the benchmark](docs/demo.gif)

```bash
python -m techdocs ingest samples/
python -m techdocs ask "Which pump models are compatible with seal kit SK-40?" --preview out/
python -m techdocs graph SK-40
python -m techdocs questions              # the questions with a recorded answer
python -m techdocs evaluate               # extraction and grounding against the ground truth
python -m techdocs evaluate-qa            # the recorded answers and their citations
```

`questions` lists the six questions with a recorded model answer: one spans two documents (pump → motor → drive), one is answered from a scanned page, and one asks for a rating two documents disagree on. Any other question gets a **graph answer**: the matching facts and their relations, each with its citation, marked as not written by a model. Try `python -m techdocs ask "Which parts belong to motor M-55?"`.

### Live model

```bash
pip install -e ".[gemini]"
# GEMINI_API_KEY in .env (see .env.example)
python -m techdocs ingest samples/ --llm gemini --record
python -m techdocs ask "..." --llm gemini --record
```

With `--record` the responses are saved to `recordings/` and the run can be replayed offline. A live call costs money; the recorded provider never makes one.

### HTTP API

```bash
python -m techdocs api                    # http://localhost:8000/api, docs at /docs
```

The full API accepts uploads (`POST /api/documents`) and answers any question with the configured model. `python -m techdocs demo` serves the same API read-only, together with the built web app.

### MCP server

The same graph as tools for an AI assistant, over the [Model Context Protocol](https://modelcontextprotocol.io): `list_documents`, `search_facts`, `get_entity` (an entity merged across documents, with its ratings, conflicts and links) and `ask` (an answer with its citations). With recorded answers it needs no key and makes no network calls.

```bash
pip install -e ".[mcp]"
python -m techdocs ingest samples/
claude mcp add techdocs -- python -m techdocs mcp    # Claude Code, from the repo root
```

Any other MCP client starts the same command (`python -m techdocs mcp`, stdio) with the repository root as its working directory.

### Web development

Node 22 (the build needs 22.12 or later, the tests 22.22 or later).

```bash
python -m techdocs api                    # terminal 1
cd web && npm ci && npm run dev           # terminal 2: proxies /api to :8000
```

### Docker

```bash
docker compose up -d --build              # the read-only demo on http://localhost:8000
```

The image builds the web app, ingests the samples and runs the benchmark at build time, so it starts serving at once. `DEMO_PORT` changes the host port; an empty `VITE_HOME_URL` (in the environment for Compose, or `--build-arg VITE_HOME_URL=` for `docker build`) removes the link back to the site listing the demos.

### Regenerating the samples and the GIF

```bash
python scripts/make_samples.py            # samples/, samples/heldout/ and their ground truth
python scripts/make_demo_gif.py           # docs/demo.gif from real CLI output (needs Pillow)
```

---

## Verification and CI

```bash
ruff check . && ruff format --check .
mypy
pytest
python -m techdocs evaluate && python -m techdocs evaluate-qa
cd web && npm run lint && npm test && npm run build
```

GitHub Actions ([`ci.yml`](.github/workflows/ci.yml)) runs three jobs on every push and pull request:

| Job | What it checks |
|---|---|
| **test** | Ruff lint and format, mypy, pytest (OCR included), and the benchmark from recordings: baseline and candidate, on the samples and on the held-out set, extraction and Q&A. |
| **web** | ESLint (type-aware), Vitest unit and component tests, TypeScript check and the production build. |
| **docker** | Builds the demo image and checks that it serves: ten documents, the page, every status check healthy, a recorded answer, and an upload refused with 403. |

---

## Engineering roadmap

### B · Next

| Task | Technical goal and acceptance criterion | Size |
|---|---|---|
| **Grounding: the right occurrence of a repeated value** | `ground_entity` (`grounding/matcher.py`) locates a parameter by its value: it searches the page the model named first and takes the first exact match in reading order. When the same value is printed twice on a page (a table row and a note, or two ratings that are both `400 V`), the box can point at the wrong occurrence, and nothing checks that the parameter's name is nearby. Goal: among exact matches, prefer the one on the same line or table row as the parameter name, then the nearest one. Accepted when a generated sample with repeated values is added to the ground truth, its boxes land on the right occurrence (IoU ≥ 0.5), and the oracle test and grounding hit rate on the samples and the held-out set do not drop. | M |
| **Grounding on long documents** | Grounding no longer scores windows that cannot win, but it still reads every token of every page it searches. Goal: an index of the normalised page text, so an exact match is found without scanning, and the fuzzy fallback runs only near candidate tokens. Accepted when the results on the samples are identical (the same comparison as for the current pruning) and the time per entity stays flat from 100 to 1,000 pages, where today it grows with every page searched. | M |
| **A second model, recorded in full** | Compare `gemini-3.5-flash` with the baseline on every sample and on the held-out set. The recording stopped at the provider's free-tier limit; `ingest --record` needs a way to skip documents that are already recorded. | S |
| **A better header rule, on new held-out documents** | The type definitions miss the publisher printed in a page header. A rule that separates a document number from a publisher is the next prompt candidate, measured on held-out documents generated for it, since the current ones have been looked at. | S |
| **Q&A that can rank variants** | Eleven questions with one recorded answer each cannot tell pipelines apart. More questions and several answers per question, with the share of runs that answer correctly. | M |

### C · R&D

| Direction | Technical outline | Size |
|---|---|---|
| **Entity resolution beyond the exact name** | Entities are joined by their normalised name, so `P-200` and `P200` stay apart and one name used by two manufacturers is joined. Candidate pairs from string similarity and shared relations, decided by rules or a model, with a ground truth of merges. | L |
| **Vision-model escalation** | The `vlm_escalation` stage selects scanned pages below an OCR confidence threshold; the call to a vision model on those pages is not built. | M |
| **Semantic search** | The `embeddings` stage is a placeholder; search is BM25 over fact names and values, expanded to graph neighbours. Embeddings would re-rank hits for questions worded unlike the documents. | M |
| **Tables and multi-column layout** | Reading order assumes a single column, and tables are read as lines of text. Table structure recognition would keep a value tied to its row and column header. | L |
| **Storage beyond SQLite** | The schema is a property graph (typed nodes, typed edges, evidence), so it can move to PostgreSQL or Neo4j for many documents and concurrent writers. | L |

### Working principles

- Only synthetic documents are committed.
- Every number in [README.md](README.md) and in this document comes from a command that runs offline from the recordings.
- A task moves from **Next** to built only with tests, and, when it can change extraction, grounding or answers, with the benchmark run before and after on the same documents.
- Prompts are never tuned on `samples/heldout/`: its errors may be described, not fixed against. A new candidate is measured on new held-out documents.

---

## Licensing

TechDocs is released under a **dual-licensing model**:

- **Open source:** [GNU Affero General Public License v3.0 (AGPL-3.0)](LICENSE): personal, evaluation and AGPL-compatible open-source deployments, including the network-use obligation for modified versions run as a service.
- **Commercial license:** paid licenses for closed-source, white-label or proprietary hosted deployments are available directly from the copyright holder ([@nuirahub](https://github.com/nuirahub)).
- **Contributions:** to keep dual licensing possible, external contributions need a copyright and licensing agreement with the maintainer before they are merged.

The PDF reader, PyMuPDF, is itself licensed under AGPL-3.0 or a commercial license from Artifex; a commercial deployment needs that license as well.
