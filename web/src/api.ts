// Types and calls for the TechDocs API (src/techdocs/api/app.py).

export interface BBox {
  x0: number;
  y0: number;
  x1: number;
  y1: number;
}

export interface Citation {
  fact_id: number;
  label: string;
  file: string;
  page: number;
  bbox: BBox;
  quote: string;
}

export interface Answer {
  question: string;
  answer: string;
  source: "model" | "graph";
  citations: Citation[];
  facts_considered: number;
}

export interface Relation {
  type: string;
  direction: "out" | "in";
  other_id: number;
  other_name: string;
  other_type: string;
}

export interface Fact {
  id: number;
  document_id: string;
  file: string;
  type: string;
  name: string;
  value: string | null;
  evidence: { file: string; page: number; bbox: BBox; quote: string; score: number } | null;
  relations: Relation[];
}

export interface Stage {
  group: string;
  name: string;
  mode: "real" | "mock";
  note: string;
}

export interface DocumentInfo {
  id: string;
  file: string;
  pages: number;
  // Pages read with OCR; null for a document stored before this was recorded.
  ocr_pages: number | null;
  title: string | null;
}

// The entity view (src/techdocs/graph/entities.py): one entity per name across documents.
export interface Mention {
  fact_id: number;
  document_id: string;
  file: string;
  type: string;
  page: number | null;
  quote: string | null;
}

export interface Rating {
  fact_id: number;
  document_id: string;
  file: string;
  name: string;
  value: string | null;
  page: number | null;
}

export interface Conflict {
  name: string;
  ratings: Rating[];
}

export interface Entity {
  key: string;
  name: string;
  type: string;
  mentions: Mention[];
  ratings: Rating[];
  conflicts: Conflict[];
  documents: string[];
}

export interface Link {
  source: string;
  type: string;
  target: string;
  documents: string[];
}

export interface EntityGraph {
  entities: Entity[];
  links: Link[];
  facts: Record<string, string>;
}

export interface Health {
  llm: string;
  model: string;
  read_only: boolean;
  graph: Record<string, number>;
}

// The status page (src/techdocs/api/status.py).
// live: works now. replay: works offline, from saved results. off: switched off on purpose.
// warn: works, but something is missing. down: does not work.
export type CheckState = "live" | "replay" | "off" | "warn" | "down";

export interface Check {
  key: string;
  group: "service" | "model" | "pipeline";
  name: string;
  state: CheckState;
  detail: string;
}

export interface Status {
  state: "ok" | "warn" | "down";
  read_only: boolean;
  version: string;
  started: string;
  checked: string;
  checks: Check[];
}

export interface EvaluationRun {
  label: string;
  model: string;
  metrics: Record<string, number>;
}

export interface QACaseScore {
  question: string;
  source: "model" | "graph";
  answer: string;
  correct: boolean;
  missing: string[];
  wrong: string[];
  citations: number;
  relevant_citations: number;
  claims: number;
  supported_claims: number;
}

export interface Evaluation {
  created: string;
  runs: EvaluationRun[];
  qa?: { metrics: Record<string, number>; cases: QACaseScore[] };
}

async function request<T>(path: string, init?: RequestInit): Promise<T> {
  const response = await fetch(`/api${path}`, init);
  if (!response.ok) {
    // FastAPI puts the reason in "detail"; any other body falls back to the status text.
    const body = (await response.json().catch(() => ({}))) as { detail?: unknown };
    const detail = typeof body.detail === "string" ? body.detail : response.statusText;
    throw new Error(detail);
  }
  return response.json() as Promise<T>;
}

export const api = {
  health: () => request<Health>("/health"),
  status: () => request<Status>("/status"),
  questions: () => request<string[]>("/questions"),
  stages: () => request<Stage[]>("/stages"),
  documents: () => request<DocumentInfo[]>("/documents"),
  evaluation: () => request<Evaluation>("/evaluation"),
  graph: () => request<EntityGraph>("/graph"),
  fact: (id: number) => request<Fact>(`/facts/${id}`),
  findFacts: (name: string) => request<Fact[]>(`/facts?name=${encodeURIComponent(name)}`),
  ask: (question: string) =>
    request<Answer>("/ask", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ question }),
    }),
};

export const previewUrl = (factId: number) => `/api/facts/${factId}/preview.png`;
export const documentUrl = (documentId: string) => `/api/documents/${documentId}/file`;
export const pageUrl = (documentId: string, page: number) =>
  `/api/documents/${documentId}/pages/${page}.png`;

export function factLabel(fact: { name: string; value: string | null }): string {
  return fact.value ? `${fact.name} = ${fact.value}` : fact.name;
}

export const humanize = (relation: string) => relation.replace(/_/g, " ");

// A relation read from the other end: "SK-40 compatible with P-200" seen from P-200.
const INVERSE: Record<string, string> = {
  requires: "required by",
  part_of: "has part",
  replaces: "replaced by",
  complies_with: "met by",
  has_parameter: "parameter of",
};

export const relationVerb = (type: string, direction: "out" | "in") =>
  direction === "out" ? humanize(type) : (INVERSE[type] ?? humanize(type));

/**
 * The conflicts an answer touches: a rating the documents disagree on, where the answer cites
 * one of the disputed values. A conflict on another rating of the same entity is left out, so
 * an answer about the flow rate does not warn about the temperature.
 */
export function citedConflicts(
  answer: Answer,
  entityOf: (factId: number) => Entity | undefined,
): { entity: Entity; conflict: Conflict }[] {
  const cited = new Set(answer.citations.map((c) => c.fact_id));
  const seen = new Set<string>();
  const result: { entity: Entity; conflict: Conflict }[] = [];
  for (const c of answer.citations) {
    const entity = entityOf(c.fact_id);
    for (const conflict of entity?.conflicts ?? []) {
      const id = `${entity!.key}|${conflict.name}`;
      if (seen.has(id) || !conflict.ratings.some((r) => cited.has(r.fact_id))) continue;
      seen.add(id);
      result.push({ entity: entity!, conflict });
    }
  }
  return result;
}

export const isScan = (d: DocumentInfo) => (d.ocr_pages ?? 0) > 0;

export const documentTitle = (d: DocumentInfo) => d.title ?? d.file.replace(/\.pdf$/, "");

export const factsOfDocument = (documentId: string) =>
  request<Fact[]>(`/documents/${documentId}/facts`);

// Plain names for entity types, singular and plural.
const TYPE_NAMES: Record<string, [string, string]> = {
  product: ["Product", "Products"],
  part: ["Part", "Parts"],
  parameter: ["Specification", "Specifications"],
  standard: ["Standard", "Standards"],
  organisation: ["Company", "Companies"],
  other: ["Other", "Other"],
};

export const typeName = (type: string, plural = false) =>
  (TYPE_NAMES[type] ?? [type, type])[plural ? 1 : 0];

export const TYPE_ORDER = Object.keys(TYPE_NAMES);
