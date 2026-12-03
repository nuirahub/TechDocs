"""Entity view of the graph: one entity per name across documents.

The store keeps facts per document, so "M-55" read from three datasheets is three facts.
This view merges them by normalised name into one entity whose mentions are those facts,
each still with its own evidence. Parameters become ratings of the entity they belong to,
and a rating that documents state with different values is reported as a conflict, with
every value and its source. Nothing is merged away: each value keeps its fact id.
"""

from __future__ import annotations

from collections import Counter, defaultdict

from pydantic import BaseModel, Field

from techdocs.graph.store import Fact, GraphStore
from techdocs.grounding.matcher import normalize

# When documents disagree on an entity's type: a name that any document calls a product is
# a product (a datasheet names its own subject a product, while other documents often list
# it as a part); otherwise the most frequent type wins, ties going to the earlier type here.
TYPE_PRIORITY = ["product", "part", "standard", "organisation", "other"]


class Mention(BaseModel):
    fact_id: int
    document_id: str
    file: str
    type: str
    page: int | None = None
    quote: str | None = None


class Rating(BaseModel):
    """A parameter of an entity, as one document states it."""

    fact_id: int
    document_id: str
    file: str
    name: str
    value: str | None = None
    page: int | None = None


class Conflict(BaseModel):
    """One rating stated with different values by different documents."""

    name: str
    ratings: list[Rating]


class Entity(BaseModel):
    key: str
    name: str
    type: str
    mentions: list[Mention] = Field(default_factory=list)
    ratings: list[Rating] = Field(default_factory=list)
    conflicts: list[Conflict] = Field(default_factory=list)
    documents: list[str] = Field(default_factory=list)


class Link(BaseModel):
    """A relation between two entities, with every document that states it."""

    source: str
    type: str
    target: str
    documents: list[str] = Field(default_factory=list)


class EntityGraph(BaseModel):
    entities: list[Entity] = Field(default_factory=list)
    links: list[Link] = Field(default_factory=list)
    # Fact id -> entity key, so a citation of any fact (a parameter too) finds its entity.
    facts: dict[int, str] = Field(default_factory=dict)


def _entity_type(types: list[str]) -> str:
    if "product" in types:
        return "product"
    counts = Counter(types)
    rank = {t: i for i, t in enumerate(TYPE_PRIORITY)}
    return min(counts, key=lambda t: (-counts[t], rank.get(t, len(rank))))


def _conflicts(ratings: list[Rating]) -> list[Conflict]:
    by_name: dict[str, list[Rating]] = defaultdict(list)
    for rating in ratings:
        by_name[normalize(rating.name)].append(rating)
    conflicts = []
    for group in by_name.values():
        values = {normalize(r.value or "") for r in group}
        documents = {r.document_id for r in group}
        if len(values) > 1 and len(documents) > 1:
            conflicts.append(Conflict(name=group[0].name, ratings=group))
    return conflicts


def build_entity_graph(facts: list[Fact]) -> EntityGraph:
    """Merge per-document facts into entities, ratings, conflicts and links."""
    by_id = {f.id: f for f in facts}
    key_of: dict[int, str] = {}
    members: dict[str, list[Fact]] = defaultdict(list)
    for fact in facts:
        if fact.type == "parameter":
            continue
        key = normalize(fact.name)
        key_of[fact.id] = key
        members[key].append(fact)

    ratings: dict[str, list[Rating]] = defaultdict(list)
    links: dict[tuple[str, str, str], list[str]] = {}
    for fact in facts:
        for r in fact.relations:
            other = by_id.get(r.other_id)
            if other is None:
                continue
            source, target = (fact, other) if r.direction == "out" else (other, fact)
            if r.type == "has_parameter" or "parameter" in (source.type, target.type):
                # Attach the parameter to its owner, whichever way the model pointed it.
                owner, parameter = (
                    (source, target) if target.type == "parameter" else (target, source)
                )
                if parameter.type != "parameter" or owner.id not in key_of or fact is not owner:
                    continue
                key_of.setdefault(parameter.id, key_of[owner.id])
                ratings[key_of[owner.id]].append(
                    Rating(
                        fact_id=parameter.id,
                        document_id=parameter.document_id,
                        file=parameter.file,
                        name=parameter.name,
                        value=parameter.value,
                        page=parameter.evidence.page if parameter.evidence else None,
                    )
                )
                continue
            if r.direction != "out" or source.id not in key_of or target.id not in key_of:
                continue
            a, b = key_of[source.id], key_of[target.id]
            if a == b:
                continue
            documents = links.setdefault((a, r.type, b), [])
            if fact.document_id not in documents:
                documents.append(fact.document_id)

    entities = []
    for key, group in members.items():
        mentions = [
            Mention(
                fact_id=f.id,
                document_id=f.document_id,
                file=f.file,
                type=f.type,
                page=f.evidence.page if f.evidence else None,
                quote=f.evidence.quote if f.evidence else None,
            )
            for f in group
        ]
        entity_ratings = sorted(ratings.get(key, []), key=lambda r: (r.file, r.fact_id))
        entities.append(
            Entity(
                key=key,
                name=group[0].name,
                type=_entity_type([f.type for f in group]),
                mentions=mentions,
                ratings=entity_ratings,
                conflicts=_conflicts(entity_ratings),
                documents=list(dict.fromkeys(f.document_id for f in group)),
            )
        )
    entities.sort(key=lambda e: (-len(e.documents), e.name))
    return EntityGraph(
        entities=entities,
        links=[Link(source=a, type=t, target=b, documents=d) for (a, t, b), d in links.items()],
        facts=key_of,
    )


class EntityGraphCache:
    """The entity view of a store, rebuilt only when the store changes. Building it reads
    every fact, so the API and the MCP server keep one instead of building it per request."""

    def __init__(self, store: GraphStore) -> None:
        self.store = store
        self._built: tuple[tuple[int, int], EntityGraph] | None = None

    def get(self) -> EntityGraph:
        revision = self.store.revision()
        built = self._built
        if built is None or built[0] != revision:
            # Two requests may build it at once after a change; both results are the same.
            built = (revision, build_entity_graph(self.store.all_facts()))
            self._built = built
        return built[1]
