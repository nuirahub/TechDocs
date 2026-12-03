"""The entity view merges facts across documents without losing any of their sources."""

from __future__ import annotations

from techdocs.graph.entities import build_entity_graph
from techdocs.graph.store import Fact, RelationView
from techdocs.models import BBox, Evidence


def fact(id_: int, doc: str, type_: str, name: str, value: str | None = None) -> Fact:
    box = BBox(x0=0, y0=0, x1=1, y1=1)
    evidence = Evidence(file=f"{doc}.pdf", page=1, bbox=box, quote=name, score=1.0)
    return Fact(
        id=id_,
        document_id=doc,
        file=f"{doc}.pdf",
        path=f"{doc}.pdf",
        type=type_,
        name=name,
        value=value,
        evidence=evidence,
    )


def relate(source: Fact, type_: str, target: Fact) -> None:
    source.relations.append(
        RelationView(
            type=type_,
            direction="out",
            other_id=target.id,
            other_name=target.name,
            other_type=target.type,
        )
    )
    target.relations.append(
        RelationView(
            type=type_,
            direction="in",
            other_id=source.id,
            other_name=source.name,
            other_type=source.type,
        )
    )


def sample_facts() -> list[Fact]:
    pump = fact(1, "pump", "product", "P-200")
    temp = fact(2, "pump", "parameter", "Max. fluid temperature", "90 °C")
    motor_in_pump = fact(3, "pump", "part", "M-55")
    motor = fact(4, "motor", "product", "M-55")
    pump_in_motor = fact(5, "motor", "product", "P-200")
    pump_in_bulletin = fact(6, "bulletin", "product", "P-200")
    temp_in_bulletin = fact(7, "bulletin", "parameter", "Max. fluid temperature", "80 °C")
    motor_in_drive = fact(8, "drive", "product", "m-55")
    relate(pump, "has_parameter", temp)
    relate(pump, "requires", motor_in_pump)
    relate(motor, "compatible_with", pump_in_motor)
    # The model pointed this one the wrong way; the rating still belongs to the pump.
    relate(temp_in_bulletin, "has_parameter", pump_in_bulletin)
    return [
        pump,
        temp,
        motor_in_pump,
        motor,
        pump_in_motor,
        pump_in_bulletin,
        temp_in_bulletin,
        motor_in_drive,
    ]


def test_one_entity_per_name_with_every_mention():
    graph = build_entity_graph(sample_facts())
    entities = {e.key: e for e in graph.entities}
    assert set(entities) == {"p-200", "m-55"}
    assert {m.fact_id for m in entities["p-200"].mentions} == {1, 5, 6}
    assert entities["m-55"].documents == ["pump", "motor", "drive"]


def test_a_name_any_document_calls_a_product_is_a_product():
    facts = sample_facts()
    facts[7].type = "part"  # now two of three documents call M-55 a part
    graph = build_entity_graph(facts)
    assert {e.key: e.type for e in graph.entities}["m-55"] == "product"


def test_otherwise_the_most_frequent_type_wins():
    facts = [
        fact(1, "a", "part", "SK-40"),
        fact(2, "b", "part", "SK-40"),
        fact(3, "c", "other", "SK-40"),
    ]
    assert build_entity_graph(facts).entities[0].type == "part"


def test_parameters_become_ratings_and_disagreement_a_conflict():
    graph = build_entity_graph(sample_facts())
    pump = next(e for e in graph.entities if e.key == "p-200")
    assert sorted(r.value for r in pump.ratings) == ["80 °C", "90 °C"]
    [conflict] = pump.conflicts
    assert conflict.name == "Max. fluid temperature"
    assert {r.document_id for r in conflict.ratings} == {"pump", "bulletin"}
    # Citations of a parameter fact find the entity it rates.
    assert graph.facts[2] == graph.facts[7] == "p-200"


def test_same_value_in_two_documents_is_not_a_conflict():
    facts = sample_facts()
    facts[6].value = "90 °C"
    pump = next(e for e in build_entity_graph(facts).entities if e.key == "p-200")
    assert pump.conflicts == []


def test_links_join_entities_and_keep_their_documents():
    graph = build_entity_graph(sample_facts())
    links = {(link.source, link.type, link.target): link.documents for link in graph.links}
    assert links == {
        ("p-200", "requires", "m-55"): ["pump"],
        ("m-55", "compatible_with", "p-200"): ["motor"],
    }
