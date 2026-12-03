import { render, screen } from "@testing-library/react";
import { describe, expect, it } from "vitest";
import type { Answer, Citation } from "../api";
import AnswerText from "./AnswerText";

const citation = (fact_id: number, file: string, page: number): Citation => ({
  fact_id,
  label: "",
  file,
  page,
  bbox: { x0: 0, y0: 0, x1: 10, y1: 10 },
  quote: "",
});

describe("AnswerText", () => {
  it("shows a model answer as one paragraph", () => {
    const answer: Answer = {
      question: "Which pumps fit SK-40?",
      answer: "P-200 and P-250.",
      source: "model",
      citations: [citation(1, "pump_p200.pdf", 2)],
      facts_considered: 4,
    };
    render(<AnswerText answer={answer} />);
    expect(screen.getByText("P-200 and P-250.").tagName).toBe("P");
    expect(screen.queryByRole("list")).toBeNull();
  });

  it("lists a graph answer's facts, numbered like their citations", () => {
    const answer: Answer = {
      question: "What is the rated power of M-75?",
      answer: [
        "No model answer is recorded for this question, so these are the matching facts:",
        "- M-75 (product): compatible with P-250",
        "- Rated power = 7.5 kW (parameter): M-75 has parameter it",
      ].join("\n"),
      source: "graph",
      citations: [citation(1, "motor_m75.pdf", 1), citation(2, "motor_m75.pdf", 1)],
      facts_considered: 2,
    };
    render(<AnswerText answer={answer} />);
    expect(screen.getByText(/No model answer is recorded/)).toBeTruthy();
    const items = screen.getAllByRole("listitem");
    expect(items).toHaveLength(2);
    expect(items[0].textContent).toContain("1M-75 product · motor_m75.pdf, p. 1");
    expect(items[1].textContent).toContain("Rated power = 7.5 kW");
    expect(items[1].textContent).toContain("specification");
  });

  it("leaves the facts unnumbered when they do not match the citations", () => {
    const answer: Answer = {
      question: "",
      answer: "Matching facts:\n- SK-40 (part)",
      source: "graph",
      citations: [],
      facts_considered: 1,
    };
    render(<AnswerText answer={answer} />);
    expect(screen.getByRole("listitem").textContent).toBe("SK-40 part");
  });
});
