# TechDocs

[![CI](https://github.com/nuirahub/techdocs/actions/workflows/ci.yml/badge.svg)](https://github.com/nuirahub/techdocs/actions/workflows/ci.yml)
![Python](https://img.shields.io/badge/python-3.11%2B-blue)
[![License](https://img.shields.io/badge/license-AGPL--3.0-blue)](LICENSE)

**Answers from technical PDFs you can check on the page.** TechDocs turns datasheets, manuals and service bulletins into a knowledge graph in which every fact keeps the file, page and region it was read from. An answer cites those regions, and when two documents disagree, both values are shown with their sources instead of one being picked silently.

**Live demo:** [tech-docs.planai.priv.pl](https://tech-docs.planai.priv.pl/) *(no login, synthetic documents, sample questions answer instantly)*

| Answers with the page regions they cite | Map of parts, ratings and documents |
|---|---|
| [![Ask: a sample question, its answer and the cropped page regions it cites](docs/screenshots/ask.png)](docs/screenshots/ask.png) | [![Map: the parts and products behind the answer, highlighted, with its sources](docs/screenshots/map.png)](docs/screenshots/map.png) |

---

## Why TechDocs

Engineers, service technicians and buyers look up ratings and compatible parts across many documents, and the documents do not always agree: a service bulletin lowers a temperature limit the datasheet still states, a seal kit is replaced by a newer one. A wrong torque value or an incompatible part copied from a document costs real money. The usual tools fall short in two ways:

- **Keyword search** finds the document, not the answer, and does not notice that another document says something different.
- **Sending the PDFs to a chat model** gives a fluent answer with no way to check where a number came from, and a conflict between documents disappears into one confident sentence.

TechDocs keeps one rule:

> **The model reads and writes, but every fact it uses must be found on the page, and the quality of the whole is measured, not assumed.**

### From a PDF to an answer you can check

```mermaid
flowchart LR
    PDF["1. PDF or scan<br/>text layer, OCR for scans"] --> EX["2. Extraction<br/>LLM into a fixed schema"]
    EX --> GR["3. Grounding<br/>each fact ↔ page + box"]
    GR --> KG["4. Knowledge graph<br/>parts, ratings, standards"]
    KG --> QA["5. Answer<br/>with citations and conflicts"]
```

1. **Documents → text.** The PDF's text layer is used when it has one; scanned pages go through OCR on the CPU.
2. **Text → facts.** A language model extracts products, parts, ratings, standards and how they relate, into a schema that is validated before anything is stored.
3. **Facts → evidence.** Every fact is located on its page, down to a bounding box. A fact that cannot be found on the page is kept apart and counted, never stored as checked.
4. **Evidence → answers.** A question is answered only from facts found in the documents, and the answer points back to the regions it rests on. When documents give different values for the same rating, the answer gives both.

---

## What you can try in the live demo

| Section | What it shows |
|---|---|
| **Ask** | Sample questions with recorded model answers. Each answer lists the places it comes from as cropped page regions; any crop enlarges, and the map highlights the same sources. |
| **Conflicting documents** | "Max. temperature of P-200": the datasheet says 90 °C, a later service bulletin says 80 °C. The answer gives both values, each with its document and page. |
| **Map** | Every part, product, standard and company across the ten documents, one node per name. Selecting one shows where each document prints it, its ratings and any conflicts. It pans, zooms and opens full screen. |
| **How it works** | The processing steps, which of them are built and which are placeholders, and what each one does. |
| **Documents** | Each PDF with its pages and the facts read from it, including the two scanned documents read by OCR. |
| **Accuracy** | The benchmark in four numbers; the full comparison of two pipeline variants and the known limitations open on click. |
| **Status** | Each part of the system: live, replayed from saved results, switched off on purpose, or down. |

---

## Live demo vs full version

The public demo is read-only and costs nothing to run: it answers from recorded model responses, so it needs no API key, and it refuses uploads, so nobody can send files to the server. The full version is everything else in this repository; it runs locally or in Docker and is not publicly hosted.

| Capability | Live demo (`techdocs demo`) | Full version in this repository |
|---|---|---|
| **Questions** | Six sample questions with recorded answers | Any question, answered live by Gemini; without a model, the matching facts from the graph, each with its source |
| **Documents** | Ten synthetic documents, processed in advance | Your own PDFs and scans, through the command line or the upload endpoint of the API |
| **Language model** | Recorded responses replayed, no key, no cost | Gemini live, with `--record` to save responses for offline replay |
| **Interfaces** | Web page, read-only | Web page, command line, HTTP API, and an MCP server that gives AI assistants the graph as tools |
| **Quality measurement** | Results of the last benchmark | The benchmark itself: extraction, grounding and answers against ground truth, and any pipeline variant compared with the baseline on the same documents |

The engineering picture, including the full setup and the planned work (choosing the right occurrence of a repeated value, longer documents, a second model, semantic search), is in **[ARCHITECTURE.md](ARCHITECTURE.md)**.

---

## Measured quality

Every number below comes from a command that runs offline from the recorded model responses, and GitHub Actions runs them on every push. Full tables and the error analysis are in [ARCHITECTURE.md](ARCHITECTURE.md#measured-quality).

| What is checked | How | Result |
|---|---|---|
| **Document processing** | The correct facts are fed through reading, OCR and grounding, without the model | **106 / 106** land on their exact region (IoU ≥ 0.5), scanned pages included; a test fails the build otherwise |
| **Extraction, ten sample documents** | Facts and relations against an exact ground truth: baseline prompt vs a prompt that defines each type | Facts found **99% → 100%**, fact types right **93% → 100%**, relations correct **96% → 100%** |
| **Extraction, five held-out documents** | Another kind of equipment, worded differently, never used to tune the prompts | Fact types right **90% → 98%**, relations correct **93% → 100%**; the new prompt misses a publisher on two documents that the old one found |
| **Answers and citations** | Eleven questions with expected answers and the documents that support them | **11 / 11** answers right, **42 / 42** citations relevant, **23 / 23** claims backed by a citation |
| **Grounding** | Facts the model found, located on their page | **100%** on the right region; **0** facts without evidence |

The prompt that defines each type was written after looking at errors on the ten samples, so its numbers there are optimistic; the held-out documents are the honest test. The sets are small: they show which errors a change fixes, not a reliable ranking.

---

## Quick start (demo)

With Docker, nothing else needed:

```bash
docker compose up -d --build        # http://localhost:8000
```

Or with Python 3.11+ and Node 22:

```bash
python -m venv .venv
source .venv/bin/activate           # Windows: .venv\Scripts\activate
pip install -e ".[ocr]"
cd web && npm ci && npm run build && cd ..
python -m techdocs demo             # http://127.0.0.1:8000
```

The demo processes the sample documents and runs the benchmark on first start, then serves the page. It needs no API key and makes no calls to a model.

---

## For engineers: architecture, full setup and roadmap

| Document | Contents |
|---|---|
| **[ARCHITECTURE.md](ARCHITECTURE.md)** | Demo vs full version vs planned, the processing pipeline and design decisions, module boundaries and invariants, full results with the error analysis, full setup (live model, API, MCP server, web development), verification commands and CI, engineering roadmap. |
| **[eval/README.md](eval/README.md)** | Format of the ground truth and of the questions with expected answers, and how each metric is counted. |
| **[samples/README.md](samples/README.md)** | The synthetic documents, what each one tests, and how they are generated. |
| **[config/pipeline.yaml](config/pipeline.yaml)** | Every processing step with its mode: built, or a placeholder. |
| **[.github/workflows/ci.yml](.github/workflows/ci.yml)** | CI: lint, typecheck, tests and the benchmark for the Python code; lint, tests and build for the web app; the demo image built and checked. |

---

## Scope and limits

- **Synthetic, clean documents:** ten about one pump set and five held-out about a compressed air station. The scanned pages are clean renders, so OCR is not stress-tested.
- **One model recorded in full** (`gemini-3.1-flash-lite`).
- **Layout:** single-column reading order; tables are read as lines of text.
- **Entities are joined by their exact name:** two spellings of one part stay apart.
- **Conflicts are flagged, not resolved:** both values are shown, nothing decides which one applies.
- **The demo answers only its sample questions;** any other question needs the full version with a model.
- Documents and interface in English.

## License

TechDocs is dual-licensed:

- **Open-source license ([GNU AGPL-3.0](LICENSE)):** free for personal, academic and AGPL-compatible open-source use. If you modify TechDocs and run it as a network service, you must make the modified source code available under AGPL-3.0.
- **Commercial license:** for proprietary, closed-source or hosted commercial deployments without the AGPL-3.0 obligations on TechDocs itself, paid commercial licenses are available; contact the author ([@nuirahub](https://github.com/nuirahub)). Note that the PDF reader (PyMuPDF) is separately licensed under AGPL-3.0 or a commercial license from Artifex — see [ARCHITECTURE.md](ARCHITECTURE.md#licensing).

## About

A reference implementation written from scratch, based on experience with document processing in production. It contains no code or data from any employer; all sample documents are synthetic.

Author: [@nuirahub](https://github.com/nuirahub)
