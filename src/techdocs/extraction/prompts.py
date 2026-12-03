"""Prompt for entity and relation extraction."""

from __future__ import annotations

from pathlib import Path

from techdocs.models import Document

EXTRACTION_PROMPT = """\
You extract a knowledge graph from a technical document.

Return JSON that matches the schema. Rules:
- Entity types: product, part, parameter, standard, organisation, other.
- Relation types: compatible_with, part_of, has_parameter, requires, complies_with, replaces, other.
- Copy `name` and `value` exactly as written in the document, so they can be located on the page.
- For products and parts that have a model or part code, use the code as `name`
  (e.g. "P-200", not "Centrifugal pump P-200").
- For a parameter, `name` is its label (e.g. "Max. flow rate") and `value` is the value
  with its unit (e.g. "12 m3/h"). Link it to its product with `has_parameter`.
- Set `page` to the number from the [page N] marker where the entity appears.
- Give each entity a short id (e1, e2, ...). Relations refer to these ids.
- Extract only facts stated in the document. Do not add outside knowledge.

Document: {file}

{text}
"""


# Candidate: the baseline rules plus a definition of each entity and relation type. The
# baseline names the types without saying what they mean, and its errors repeat across
# documents (a product listed in another product's document is called a part; a spare is
# called part of what it fits). The definitions are general, not per document.
EXTRACTION_PROMPT_DEFINITIONS = EXTRACTION_PROMPT.replace(
    "- Extract only facts stated in the document. Do not add outside knowledge.\n",
    """\
- Extract only facts stated in the document. Do not add outside knowledge.

Entity types:
- product: an item specified or sold under its own model code, such as a pump, motor, drive,
  sensor or pump set. It stays a product when another document names it, for example as
  the motor a pump requires or as a component of a set.
- part: a component or spare ordered for a product rather than used on its own, such as an
  impeller, bearing set, seal kit, terminal box or braking resistor.
- parameter: a rated or measured value with its label.
- standard: a norm the product complies with (ISO, EN or IEC number).
- organisation: a company named in the document.
- other: a code that is none of these, such as the number of a service bulletin.
- The document number printed in the page header identifies the document itself and is not
  an entity. The code in the title, the thing the document is about, is.

Relation types (source -> target):
- requires: the document says the source needs the target ("required", "requires").
- compatible_with: the document says the two fit or work together ("fits", "approved",
  "tested with", "compatible"), without one needing the other.
- part_of: the source is a component of the target, built in or supplied with it. A spare
  or replacement is compatible_with the product it fits, not part_of it.
- replaces: the source supersedes the target ("replaces", "successor of", "replacement").
- has_parameter: the source product has the target parameter.
- complies_with: the source complies with the target standard.
- Only link two entities when the document states how they relate. Listing them on the
  same page is not a relation.
""",
)

# Prompt variants, chosen with the extraction stage's `prompt` option in the config. A new
# variant is a candidate: add it here, point a candidate config at it and compare it with the
# baseline. Changing an existing text breaks its recordings (they are keyed by template).
EXTRACTION_PROMPTS: dict[str, str] = {
    "baseline": EXTRACTION_PROMPT,
    "definitions": EXTRACTION_PROMPT_DEFINITIONS,
}


def extraction_prompt(document: Document, variant: str = "baseline") -> str:
    template = EXTRACTION_PROMPTS[variant]
    return template.format(file=Path(document.path).name, text=document.text())
