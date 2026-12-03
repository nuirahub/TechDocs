"""Generate the synthetic sample datasheets and their ground truth.

    python scripts/make_samples.py

Writes `samples/*.pdf` with `eval/ground_truth.jsonl`, and the held-out set
`samples/heldout/*.pdf` with `eval/ground_truth_heldout.jsonl`. Because the documents are
generated,
every fact and its position on the page are known exactly — the ground truth is produced
together with the PDFs instead of being labelled after the fact. One document is rendered
to an image-only PDF to exercise the OCR path.

All products, companies and values are fictional.
"""

from __future__ import annotations

import json
from dataclasses import dataclass, field
from pathlib import Path

import pymupdf

ROOT = Path(__file__).resolve().parents[1]
SAMPLES = ROOT / "samples"
GROUND_TRUTH = ROOT / "eval" / "ground_truth.jsonl"
HELDOUT = SAMPLES / "heldout"
GROUND_TRUTH_HELDOUT = ROOT / "eval" / "ground_truth_heldout.jsonl"

LEFT, VALUE_X = 72, 270
FONT = "helv"
BOLD = "hebo"
SCAN_DPI = 150


@dataclass
class Row:
    """A `label  value` line. `kind` decides which entity the value becomes.

    parameter  entity (parameter, label), grounded on the value; `owner` (default: the
               document's product) has_parameter it
    part / product / standard / organisation / other  entity (kind, value)
    None       plain text, no entity
    """

    label: str
    value: str
    kind: str | None = None
    owner: str | None = None


@dataclass
class Section:
    heading: str
    rows: list[Row]


@dataclass
class SamplePage:
    sections: list[Section]


@dataclass
class Sample:
    file: str
    publisher: str
    doc_code: str
    product_label: str
    product: str
    pages: list[SamplePage]
    relations: list[tuple[str, str, str]] = field(default_factory=list)
    scanned: bool = False
    # The entity type of the code in the title, and the word in the page header.
    product_type: str = "product"
    doc_kind: str = "Datasheet"


SAMPLES_SPEC = [
    Sample(
        file="pump_p200.pdf",
        publisher="Kestrel Pumps",
        doc_code="KP-DS-200 rev. C",
        product_label="Centrifugal pump",
        product="P-200",
        pages=[
            SamplePage(
                [
                    Section(
                        "Performance",
                        [
                            Row("Max. flow rate", "12 m³/h", "parameter"),
                            Row("Max. head", "48 m", "parameter"),
                            Row("Rated power", "5.5 kW", "parameter"),
                            Row("Nominal speed", "2900 rpm", "parameter"),
                            Row("Max. fluid temperature", "90 °C", "parameter"),
                        ],
                    ),
                    Section(
                        "Construction",
                        [
                            Row("Impeller", "IM-7", "part"),
                            Row("Bearing set", "BR-12", "part"),
                            Row("Shaft seal", "mechanical, single", None),
                        ],
                    ),
                    Section(
                        "Standards",
                        [
                            Row("Performance tests", "ISO 9906", "standard"),
                            Row("Safety", "EN 809", "standard"),
                        ],
                    ),
                ]
            ),
            SamplePage(
                [
                    Section(
                        "Compatibility",
                        [
                            Row("Seal kit", "SK-40", "part"),
                            Row("Seal kit SK-40 also fits", "P-250", "product"),
                        ],
                    ),
                    Section("Requirements", [Row("Required drive motor", "M-55", "product")]),
                    Section(
                        "Ordering notes",
                        [
                            Row("Replaces model", "P-180", "product"),
                            Row("Service partner", "Lumen Service Group", "organisation"),
                        ],
                    ),
                ]
            ),
        ],
        relations=[
            ("IM-7", "part_of", "P-200"),
            ("BR-12", "part_of", "P-200"),
            ("P-200", "complies_with", "ISO 9906"),
            ("P-200", "complies_with", "EN 809"),
            ("SK-40", "compatible_with", "P-200"),
            ("SK-40", "compatible_with", "P-250"),
            ("P-200", "requires", "M-55"),
            ("P-200", "replaces", "P-180"),
        ],
    ),
    Sample(
        file="motor_m55.pdf",
        publisher="Brightline Motors",
        doc_code="BM-TD-055",
        product_label="Three-phase induction motor",
        product="M-55",
        pages=[
            SamplePage(
                [
                    Section(
                        "Electrical data",
                        [
                            Row("Rated power", "5.5 kW", "parameter"),
                            Row("Rated voltage", "400 V", "parameter"),
                            Row("Rated current", "10.6 A", "parameter"),
                            Row("Efficiency class", "IE3", "parameter"),
                        ],
                    ),
                    Section(
                        "Mechanical data",
                        [
                            Row("Frame size", "132S", "parameter"),
                            Row("Protection rating", "IP55", "parameter"),
                            Row("Terminal box", "TB-2", "part"),
                        ],
                    ),
                    Section(
                        "Compatibility and standards",
                        [
                            Row("Rotating machines", "IEC 60034-1", "standard"),
                            Row("Approved drive", "D7-075", "product"),
                            Row("Typical application", "P-200", "product"),
                        ],
                    ),
                ]
            )
        ],
        relations=[
            ("TB-2", "part_of", "M-55"),
            ("M-55", "complies_with", "IEC 60034-1"),
            ("M-55", "compatible_with", "D7-075"),
            ("M-55", "compatible_with", "P-200"),
        ],
    ),
    Sample(
        file="drive_d7_scan.pdf",
        publisher="Corvid Drives",
        doc_code="CD-7075-EN",
        product_label="Variable-frequency drive",
        product="D7-075",
        scanned=True,
        pages=[
            SamplePage(
                [
                    Section(
                        "Ratings",
                        [
                            Row("Rated output", "7.5 kW", "parameter"),
                            Row("Input voltage", "380-480 V", "parameter"),
                            Row("Max. output frequency", "599 Hz", "parameter"),
                            Row("EMC category", "C2", "parameter"),
                        ],
                    ),
                    Section("Requirements", [Row("Required braking resistor", "BRK-75", "part")]),
                    Section(
                        "Compatibility",
                        [
                            Row("Tested with motor", "M-55", "product"),
                            Row("Successor of", "D5-075", "product"),
                        ],
                    ),
                    Section("Standards", [Row("EMC", "EN 61800-3", "standard")]),
                ]
            )
        ],
        relations=[
            ("D7-075", "requires", "BRK-75"),
            ("D7-075", "compatible_with", "M-55"),
            ("D7-075", "replaces", "D5-075"),
            ("D7-075", "complies_with", "EN 61800-3"),
        ],
    ),
    # The documents below extend the set from one drive train to a pump set. They share
    # parts and products with the first three, so questions and the graph span files, and
    # the bulletin disagrees with the pump datasheet on purpose.
    Sample(
        file="pump_p250.pdf",
        publisher="Kestrel Pumps",
        doc_code="KP-DS-250 rev. A",
        product_label="Centrifugal pump",
        product="P-250",
        pages=[
            SamplePage(
                [
                    Section(
                        "Performance",
                        [
                            Row("Max. flow rate", "18 m³/h", "parameter"),
                            Row("Max. head", "52 m", "parameter"),
                            Row("Rated power", "7.5 kW", "parameter"),
                            Row("Nominal speed", "2900 rpm", "parameter"),
                        ],
                    ),
                    Section(
                        "Construction",
                        [
                            Row("Impeller", "IM-9", "part"),
                            Row("Bearing set", "BR-12", "part"),
                            Row("Shaft seal", "mechanical, single", None),
                        ],
                    ),
                    Section(
                        "Standards",
                        [
                            Row("Performance tests", "ISO 9906", "standard"),
                            Row("Safety", "EN 809", "standard"),
                        ],
                    ),
                ]
            ),
            SamplePage(
                [
                    Section(
                        "Compatibility",
                        [
                            Row("Seal kit", "SK-40", "part"),
                        ],
                    ),
                    Section("Requirements", [Row("Required drive motor", "M-75", "product")]),
                    Section(
                        "Ordering notes",
                        [Row("Service partner", "Lumen Service Group", "organisation")],
                    ),
                ]
            ),
        ],
        relations=[
            ("IM-9", "part_of", "P-250"),
            ("BR-12", "part_of", "P-250"),
            ("P-250", "complies_with", "ISO 9906"),
            ("P-250", "complies_with", "EN 809"),
            ("SK-40", "compatible_with", "P-250"),
            ("P-250", "requires", "M-75"),
        ],
    ),
    Sample(
        file="motor_m75.pdf",
        publisher="Brightline Motors",
        doc_code="BM-TD-075",
        product_label="Three-phase induction motor",
        product="M-75",
        pages=[
            SamplePage(
                [
                    Section(
                        "Electrical data",
                        [
                            Row("Rated power", "7.5 kW", "parameter"),
                            Row("Rated voltage", "400 V", "parameter"),
                            Row("Rated current", "14.2 A", "parameter"),
                            Row("Efficiency class", "IE3", "parameter"),
                        ],
                    ),
                    Section(
                        "Mechanical data",
                        [
                            Row("Frame size", "132M", "parameter"),
                            Row("Protection rating", "IP55", "parameter"),
                            Row("Terminal box", "TB-2", "part"),
                        ],
                    ),
                    Section(
                        "Compatibility and standards",
                        [
                            Row("Rotating machines", "IEC 60034-1", "standard"),
                            Row("Approved drive", "D7-110", "product"),
                            Row("Typical application", "P-250", "product"),
                        ],
                    ),
                ]
            )
        ],
        relations=[
            ("TB-2", "part_of", "M-75"),
            ("M-75", "complies_with", "IEC 60034-1"),
            ("M-75", "compatible_with", "D7-110"),
            ("M-75", "compatible_with", "P-250"),
        ],
    ),
    Sample(
        file="drive_d7_110.pdf",
        publisher="Corvid Drives",
        doc_code="CD-7110-EN",
        product_label="Variable-frequency drive",
        product="D7-110",
        pages=[
            SamplePage(
                [
                    Section(
                        "Ratings",
                        [
                            Row("Rated output", "11 kW", "parameter"),
                            Row("Input voltage", "380-480 V", "parameter"),
                            Row("EMC category", "C2", "parameter"),
                        ],
                    ),
                    Section("Requirements", [Row("Required braking resistor", "BRK-110", "part")]),
                    Section(
                        "Compatibility",
                        [
                            Row("Tested with motor", "M-75", "product"),
                            Row("Pressure sensor input", "PT-10", "product"),
                        ],
                    ),
                    Section("Standards", [Row("EMC", "EN 61800-3", "standard")]),
                ]
            )
        ],
        relations=[
            ("D7-110", "requires", "BRK-110"),
            ("D7-110", "compatible_with", "M-75"),
            ("D7-110", "compatible_with", "PT-10"),
            ("D7-110", "complies_with", "EN 61800-3"),
        ],
    ),
    Sample(
        file="seal_kit_sk40_scan.pdf",
        publisher="Kestrel Pumps",
        doc_code="KP-SP-040",
        doc_kind="Spare parts",
        product_label="Seal kit",
        product="SK-40",
        product_type="part",
        scanned=True,
        pages=[
            SamplePage(
                [
                    Section(
                        "Contents",
                        [
                            Row("Mechanical seal", "MS-40", "part"),
                            Row("O-ring set", "OR-40", "part"),
                            Row("Shaft diameter", "28 mm", "parameter"),
                        ],
                    ),
                    Section(
                        "Fits",
                        [
                            Row("Pump", "P-200", "product"),
                            Row("Pump", "P-250", "product"),
                        ],
                    ),
                ]
            )
        ],
        relations=[
            ("MS-40", "part_of", "SK-40"),
            ("OR-40", "part_of", "SK-40"),
            ("SK-40", "compatible_with", "P-200"),
            ("SK-40", "compatible_with", "P-250"),
        ],
    ),
    Sample(
        file="bulletin_sb017.pdf",
        publisher="Kestrel Pumps",
        doc_code="KP-SVC-17",
        doc_kind="Service bulletin",
        product_label="Service bulletin",
        product="SB-017",
        product_type="other",
        pages=[
            SamplePage(
                [
                    Section(
                        "Applies to",
                        [
                            Row("Pump", "P-200", "product"),
                            Row("Seal kit", "SK-40", "part"),
                        ],
                    ),
                    Section(
                        "Change",
                        [
                            Row("Replacement seal kit", "SK-40B", "part"),
                            Row("Max. fluid temperature", "80 °C", "parameter", owner="P-200"),
                            Row("Reason", "new seal faces", None),
                        ],
                    ),
                ]
            )
        ],
        relations=[
            ("SK-40B", "replaces", "SK-40"),
            ("SK-40B", "compatible_with", "P-200"),
        ],
    ),
    Sample(
        file="sensor_pt10.pdf",
        publisher="Ferrow Instruments",
        doc_code="FI-PT10-DS",
        product_label="Pressure transmitter",
        product="PT-10",
        pages=[
            SamplePage(
                [
                    Section(
                        "Measurement",
                        [
                            Row("Pressure range", "0-10 bar", "parameter"),
                            Row("Output signal", "4-20 mA", "parameter"),
                            Row("Accuracy", "0.5 %", "parameter"),
                        ],
                    ),
                    Section(
                        "Compatibility",
                        [
                            Row("Tested with drive", "D7-075", "product"),
                            Row("Tested with drive", "D7-110", "product"),
                        ],
                    ),
                    Section("Standards", [Row("EMC", "EN 61326-1", "standard")]),
                ]
            )
        ],
        relations=[
            ("PT-10", "compatible_with", "D7-075"),
            ("PT-10", "compatible_with", "D7-110"),
            ("PT-10", "complies_with", "EN 61326-1"),
        ],
    ),
    Sample(
        file="pump_set_ps1_manual.pdf",
        publisher="Lumen Service Group",
        doc_code="LSG-IM-PS1 rev. 2",
        doc_kind="Installation manual",
        product_label="Pump set",
        product="PS-1",
        pages=[
            SamplePage(
                [
                    Section(
                        "Components",
                        [
                            Row("Pump", "P-200", "product"),
                            Row("Motor", "M-55", "product"),
                            Row("Drive", "D7-075", "product"),
                            Row("Pressure sensor", "PT-10", "product"),
                        ],
                    ),
                    Section(
                        "Duty point",
                        [
                            Row("Flow rate", "10 m³/h", "parameter"),
                            Row("Head", "40 m", "parameter"),
                        ],
                    ),
                ]
            ),
            SamplePage(
                [
                    Section(
                        "Electrical installation",
                        [
                            Row("Supply voltage", "400 V", "parameter"),
                            Row("Braking resistor (part of the set)", "BRK-75", "part"),
                        ],
                    ),
                ]
            ),
            SamplePage(
                [
                    Section(
                        "Maintenance",
                        [
                            Row("Spare seal kit for the pump", "SK-40B", "part"),
                            Row("See service bulletin", "SB-017", "other"),
                        ],
                    ),
                    Section("Standards", [Row("Machinery safety", "EN 809", "standard")]),
                ]
            ),
        ],
        relations=[
            ("P-200", "part_of", "PS-1"),
            ("M-55", "part_of", "PS-1"),
            ("D7-075", "part_of", "PS-1"),
            ("PT-10", "part_of", "PS-1"),
            ("BRK-75", "part_of", "PS-1"),
            ("SK-40B", "compatible_with", "P-200"),
            ("PS-1", "complies_with", "EN 809"),
        ],
    ),
]


# Held-out set: another equipment family, written after the prompt candidate was fixed and
# used to measure it once. The wording differs on purpose from the samples above ("must be
# operated with", "designed for", "supersedes"), so a prompt cannot match phrases it was
# written against. Do not tune prompts on these documents.
HELDOUT_SPEC = [
    Sample(
        file="compressor_c30.pdf",
        publisher="Halden Air",
        doc_code="HA-DS-C30 rev. B",
        product_label="Screw compressor",
        product="C-30",
        pages=[
            SamplePage(
                [
                    Section(
                        "Technical data",
                        [
                            Row("Free air delivery", "3.2 m³/min", "parameter"),
                            Row("Max. pressure", "10 bar", "parameter"),
                            Row("Motor power", "22 kW", "parameter"),
                            Row("Noise level", "68 dB(A)", "parameter"),
                        ],
                    ),
                    Section(
                        "Design",
                        [
                            Row("Air end", "AE-30", "part"),
                            Row("Oil separator", "OS-22", "part"),
                        ],
                    ),
                    Section(
                        "Installation",
                        [
                            Row("Must be operated with dryer", "DR-12", "product"),
                            Row("Suitable intake filter", "IF-30", "part"),
                        ],
                    ),
                    Section("Standards", [Row("Acceptance test", "ISO 1217", "standard")]),
                    Section(
                        "Ordering",
                        [
                            Row("Supersedes", "C-28", "product"),
                            Row("Distributor", "Brennick Industrial", "organisation"),
                        ],
                    ),
                ]
            )
        ],
        relations=[
            ("AE-30", "part_of", "C-30"),
            ("OS-22", "part_of", "C-30"),
            ("C-30", "requires", "DR-12"),
            ("IF-30", "compatible_with", "C-30"),
            ("C-30", "complies_with", "ISO 1217"),
            ("C-30", "replaces", "C-28"),
        ],
    ),
    Sample(
        file="dryer_dr12.pdf",
        publisher="Halden Air",
        doc_code="HA-DS-DR12",
        product_label="Refrigeration dryer",
        product="DR-12",
        pages=[
            SamplePage(
                [
                    Section(
                        "Performance",
                        [
                            Row("Capacity", "3.5 m³/min", "parameter"),
                            Row("Pressure dew point", "+3 °C", "parameter"),
                            Row("Power consumption", "0.9 kW", "parameter"),
                        ],
                    ),
                    Section("Built-in components", [Row("Condensate drain", "CD-5", "part")]),
                    Section(
                        "Application",
                        [
                            Row("Designed for compressor", "C-30", "product"),
                            Row("Air quality", "ISO 8573-1", "standard"),
                        ],
                    ),
                ]
            )
        ],
        relations=[
            ("CD-5", "part_of", "DR-12"),
            ("DR-12", "compatible_with", "C-30"),
            ("DR-12", "complies_with", "ISO 8573-1"),
        ],
    ),
    Sample(
        file="service_kit_fk30_scan.pdf",
        publisher="Halden Air",
        doc_code="HA-SP-FK30",
        doc_kind="Spare parts sheet",
        product_label="Service kit",
        product="FK-30",
        product_type="part",
        scanned=True,
        pages=[
            SamplePage(
                [
                    Section(
                        "Kit contents",
                        [
                            Row("Intake filter element", "IF-30", "part"),
                            Row("Oil filter", "OF-30", "part"),
                        ],
                    ),
                    Section(
                        "Use",
                        [
                            Row("For use on", "C-30", "product"),
                            Row("Service interval", "4000 h", "parameter"),
                        ],
                    ),
                ]
            )
        ],
        relations=[
            ("IF-30", "part_of", "FK-30"),
            ("OF-30", "part_of", "FK-30"),
            ("FK-30", "compatible_with", "C-30"),
        ],
    ),
    Sample(
        file="service_note_sn04.pdf",
        publisher="Halden Air",
        doc_code="HA-SVC-04",
        doc_kind="Service note",
        product_label="Service note",
        product="SN-04",
        product_type="other",
        pages=[
            SamplePage(
                [
                    Section("Applies to", [Row("Compressor", "C-30", "product")]),
                    Section(
                        "Change",
                        [
                            Row("Superseded oil separator", "OS-22", "part"),
                            Row("New oil separator", "OS-22B", "part"),
                            Row("Max. pressure", "9 bar", "parameter", owner="C-30"),
                            Row("Reason", "separator rating", None),
                        ],
                    ),
                ]
            )
        ],
        relations=[("OS-22B", "replaces", "OS-22")],
    ),
    Sample(
        file="air_station_as1_manual.pdf",
        publisher="Brennick Industrial",
        doc_code="BI-IM-AS1",
        doc_kind="Installation manual",
        product_label="Compressed air station",
        product="AS-1",
        pages=[
            SamplePage(
                [
                    Section(
                        "Scope of supply",
                        [
                            Row("Compressor", "C-30", "product"),
                            Row("Dryer", "DR-12", "product"),
                            Row("Pressure switch", "PS-8", "product"),
                        ],
                    ),
                    Section("Rated output", [Row("Delivered air", "3.0 m³/min", "parameter")]),
                ]
            ),
            SamplePage(
                [
                    Section(
                        "Maintenance",
                        [
                            Row("Compressor service kit (spare)", "FK-30", "part"),
                            Row("See service note", "SN-04", "other"),
                        ],
                    ),
                    Section("Standards", [Row("Compressor safety", "EN 1012-1", "standard")]),
                ]
            ),
        ],
        relations=[
            ("C-30", "part_of", "AS-1"),
            ("DR-12", "part_of", "AS-1"),
            ("PS-8", "part_of", "AS-1"),
            ("FK-30", "compatible_with", "C-30"),
            ("AS-1", "complies_with", "EN 1012-1"),
        ],
    ),
]


def _write(page: pymupdf.Page, x: float, y: float, text: str, size: float, font: str) -> None:
    page.insert_text((x, y), text, fontsize=size, fontname=font)


def _locate(
    page: pymupdf.Page, text: str, x: float, y: float, size: float, font: str = FONT
) -> list[float]:
    """Bounding box of `text` written at baseline (x, y), as the text layer reports it."""
    width = pymupdf.get_text_length(text, fontname=font, fontsize=size)
    clip = pymupdf.Rect(x - 2, y - size * 1.6, x + width + 2, y + size * 0.8)
    hits = page.search_for(text, clip=clip)
    if not hits:
        raise RuntimeError(f"Could not locate {text!r} on page {page.number + 1}")
    return [round(v, 2) for v in hits[0]]


def render(sample: Sample) -> tuple[pymupdf.Document, list[dict]]:
    """Draw the datasheet; return the document and its gold entities."""
    pdf = pymupdf.open()
    entities: list[dict] = []

    for number, spec in enumerate(sample.pages, start=1):
        page = pdf.new_page(width=595, height=842)  # A4
        _write(
            page, LEFT, 50, f"{sample.publisher}  |  {sample.doc_kind} {sample.doc_code}", 8, FONT
        )
        y = 90.0
        if number == 1:
            # The publisher is a fact of the document too (found by error analysis of v1).
            entities.append(
                {
                    "type": "organisation",
                    "name": sample.publisher,
                    "page": 1,
                    "bbox": _locate(page, sample.publisher, LEFT, 50, 8),
                }
            )
            _write(page, LEFT, y, f"{sample.product_label} {sample.product}", 18, BOLD)
            # Locate the product code inside the title line.
            title_x = LEFT + pymupdf.get_text_length(
                f"{sample.product_label} ", fontname=BOLD, fontsize=18
            )
            entities.append(
                {
                    "type": sample.product_type,
                    "name": sample.product,
                    "page": 1,
                    "bbox": _locate(page, sample.product, title_x, y, 18, BOLD),
                }
            )
            y += 34
        else:
            _write(page, LEFT, y, f"{sample.product_label} {sample.product} (continued)", 12, BOLD)
            y += 28

        for section in spec.sections:
            _write(page, LEFT, y, section.heading, 12, BOLD)
            y += 20
            for row in section.rows:
                _write(page, LEFT, y, row.label, 10, FONT)
                _write(page, VALUE_X, y, row.value, 10, FONT)
                if row.kind:
                    entity = {"type": row.kind, "name": row.value}
                    if row.kind == "parameter":
                        entity = {"type": row.kind, "name": row.label, "value": row.value}
                        entity["owner"] = row.owner or sample.product
                    entity["page"] = number
                    entity["bbox"] = _locate(page, row.value, VALUE_X, y, 10)
                    entities.append(entity)
                y += 16
            y += 12

        _write(page, LEFT, 800, f"Page {number} of {len(sample.pages)}", 8, FONT)
        _write(page, 380, 800, "Fictional product data for demonstration.", 8, FONT)

    return pdf, entities


def to_scan(pdf: pymupdf.Document) -> pymupdf.Document:
    """Image-only copy: no text layer, as if the page had been scanned."""
    scan = pymupdf.open()
    for page in pdf:
        pixmap = page.get_pixmap(dpi=SCAN_DPI, colorspace=pymupdf.csGRAY)
        scan.new_page(width=page.rect.width, height=page.rect.height).insert_image(
            page.rect, pixmap=pixmap
        )
    return scan


def ground_truth(sample: Sample, entities: list[dict], folder: str) -> dict:
    relations = [{"source": s, "type": t, "target": o} for s, t, o in sample.relations]
    relations += [
        {"source": e["owner"], "type": "has_parameter", "target": e["name"]}
        for e in entities
        if e["type"] == "parameter"
    ]
    gold = [{k: v for k, v in e.items() if k != "owner"} for e in entities]
    return {"file": f"{folder}/{sample.file}", "entities": gold, "relations": relations}


def write_set(specs: list[Sample], folder: Path, ground_truth_path: Path) -> None:
    folder.mkdir(parents=True, exist_ok=True)
    records = []
    for sample in specs:
        pdf, entities = render(sample)
        if sample.scanned:
            pdf = to_scan(pdf)
        pdf.set_metadata({"title": f"{sample.product_label} {sample.product}"})
        pdf.save(folder / sample.file, garbage=4, deflate=True, no_new_id=True)
        pdf.close()
        records.append(ground_truth(sample, entities, folder.relative_to(ROOT).as_posix()))
        print(f"{sample.file}: {len(entities)} entities, {len(records[-1]['relations'])} relations")

    ground_truth_path.write_text(
        "".join(json.dumps(r, ensure_ascii=False) + "\n" for r in records), encoding="utf-8"
    )
    print(f"ground truth: {ground_truth_path.relative_to(ROOT)}")


def main() -> None:
    write_set(SAMPLES_SPEC, SAMPLES, GROUND_TRUTH)
    write_set(HELDOUT_SPEC, HELDOUT, GROUND_TRUTH_HELDOUT)


if __name__ == "__main__":
    main()
