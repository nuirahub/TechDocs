# Ground truth

Two sets: the ten samples (`ground_truth.jsonl`, questions in `qa.jsonl`) and a held-out
set of five documents in `samples/heldout/` (`ground_truth_heldout.jsonl`, questions in
`qa_heldout.jsonl`). The held-out set was committed before any model saw it; do not tune
prompts on it.

The ground truth holds one document per line. It is written by `scripts/make_samples.py`
together with the documents, so every fact and box is exact:

```json
{
  "file": "samples/pump_p200.pdf",
  "entities": [
    {"type": "product", "name": "P-200", "page": 1, "bbox": [72.0, 60.5, 210.3, 74.2]},
    {"type": "parameter", "name": "Max. flow rate", "value": "12 m³/h", "page": 1, "bbox": [270.0, 133.3, 303.9, 147.0]},
    {"type": "part", "name": "SK-40", "page": 1, "bbox": [180.1, 96.4, 214.0, 110.1]}
  ],
  "relations": [
    {"source": "SK-40", "type": "compatible_with", "target": "P-200"}
  ]
}
```

- Entities match on normalised `name` (entity precision and recall).
- On the entities that were found, `type` is compared (type accuracy), `value` for ratings
  (value accuracy; NFKC, so `m³` equals `m3`, case and spacing ignored) and `page` with
  `bbox` (grounding: a hit if the predicted box is on the same page with IoU ≥ 0.5).
  Each error is therefore counted once: a wrong type is not also a missed entity.
- Relations match on normalised source name, `type` and normalised target name; direction
  is ignored for `compatible_with`.
- `value`, `page` and `bbox` (PDF points, origin top-left) are optional.

# Questions and expected answers

`qa.jsonl` and `qa_heldout.jsonl` hold one question per line, written by hand from the
documents (the generator does not write them):

```json
{
  "question": "What is the maximum fluid temperature of pump P-200?",
  "answer_includes": ["90 °C", "80 °C"],
  "answer_excludes": [],
  "subjects": ["P-200"],
  "claims": [
    {"names": ["Max. fluid temperature"], "files": ["samples/pump_p200.pdf"]},
    {"names": ["Max. fluid temperature"], "files": ["samples/bulletin_sb017.pdf"]}
  ]
}
```

- `note` is optional and explains the case to a reader; it is not scored.
- An answer is right when it contains every `answer_includes` text and no `answer_excludes`
  text (normalised; spacing ignored).
- A claim is supported when the answer cites a fact named in `names` from one of `files`.
- A citation is relevant when it supports some claim, or names one of the `subjects` (what the
  question is about) in a document that states a claim. Citing the subject is relevant but
  supports nothing on its own.
- `python -m techdocs evaluate-qa` builds the graph from the ground-truth documents, asks every
  question and reports answer accuracy, citation precision and claim support.
