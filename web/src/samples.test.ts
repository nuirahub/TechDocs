import { describe, expect, it } from "vitest";
import { orderSamples, sampleLabel } from "./samples";

describe("sample questions", () => {
  const recorded = [
    "What is the maximum fluid temperature of pump P-200?",
    "A question the demo does not know",
    "Which pump models are compatible with seal kit SK-40?",
  ];

  it("opens on the seal kit question and puts unknown questions last", () => {
    expect(orderSamples(recorded)).toEqual([
      "Which pump models are compatible with seal kit SK-40?",
      "What is the maximum fluid temperature of pump P-200?",
      "A question the demo does not know",
    ]);
  });

  it("does not reorder the list it is given", () => {
    const copy = [...recorded];
    orderSamples(recorded);
    expect(recorded).toEqual(copy);
  });

  it("gives a known question its short label and keeps the text of an unknown one", () => {
    expect(sampleLabel(recorded[0])).toBe("Max. temperature of P-200 (sources disagree)");
    expect(sampleLabel(recorded[1])).toBe(recorded[1]);
  });
});
