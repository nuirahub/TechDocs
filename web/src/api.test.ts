import { describe, expect, it } from "vitest";
import {
  type Answer,
  type Citation,
  type Entity,
  type Rating,
  citedConflicts,
  documentTitle,
  factLabel,
  relationVerb,
  typeName,
} from "./api";

const citation = (fact_id: number): Citation => ({
  fact_id,
  label: `fact ${fact_id}`,
  file: "pump_p200.pdf",
  page: 1,
  bbox: { x0: 0, y0: 0, x1: 10, y1: 10 },
  quote: "",
});

const rating = (fact_id: number, name: string, value: string, file: string): Rating => ({
  fact_id,
  document_id: file,
  file,
  name,
  value,
  page: 1,
});

// P-200: the datasheet and the bulletin disagree on the temperature, not on the flow rate.
const temperature90 = rating(1, "Max. fluid temperature", "90 °C", "pump_p200.pdf");
const temperature80 = rating(2, "Max. fluid temperature", "80 °C", "bulletin_sb017.pdf");
const flow = rating(3, "Max. flow rate", "12 m3/h", "pump_p200.pdf");
const pump: Entity = {
  key: "p-200",
  name: "P-200",
  type: "product",
  mentions: [],
  ratings: [temperature90, temperature80, flow],
  conflicts: [{ name: "Max. fluid temperature", ratings: [temperature90, temperature80] }],
  documents: ["pump_p200.pdf", "bulletin_sb017.pdf"],
};

const answerCiting = (...ids: number[]): Answer => ({
  question: "",
  answer: "",
  source: "model",
  citations: ids.map(citation),
  facts_considered: ids.length,
});

describe("citedConflicts", () => {
  const entityOf = (id: number) => ([1, 2, 3].includes(id) ? pump : undefined);

  it("reports a conflict once when the answer cites its values", () => {
    const found = citedConflicts(answerCiting(1, 2), entityOf);
    expect(found).toEqual([{ entity: pump, conflict: pump.conflicts[0] }]);
  });

  it("leaves out a conflict on another rating of the same entity", () => {
    expect(citedConflicts(answerCiting(3), entityOf)).toEqual([]);
  });

  it("ignores citations of facts outside the entity view", () => {
    expect(citedConflicts(answerCiting(99), entityOf)).toEqual([]);
  });
});

describe("labels", () => {
  it("reads a relation from either end", () => {
    expect(relationVerb("compatible_with", "out")).toBe("compatible with");
    expect(relationVerb("requires", "in")).toBe("required by");
    expect(relationVerb("compatible_with", "in")).toBe("compatible with");
  });

  it("names facts, types and documents plainly", () => {
    expect(factLabel({ name: "Rated power", value: "7.5 kW" })).toBe("Rated power = 7.5 kW");
    expect(factLabel({ name: "SK-40", value: null })).toBe("SK-40");
    expect(typeName("organisation", true)).toBe("Companies");
    expect(typeName("unknown")).toBe("unknown");
    const document = { id: "a", file: "pump_p200.pdf", pages: 2, ocr_pages: 0, title: null };
    expect(documentTitle(document)).toBe("pump_p200");
  });
});
