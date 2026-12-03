import { type Answer, typeName } from "../api";

// One line of a graph answer: "- SK-40 (part): compatible with P-200, SK-40B replaces it".
const FACT_LINE = /^- (.+?) \(([a-z_]+)\)(?:: (.*))?$/;

/**
 * The text of an answer. A model answer is one short paragraph. A graph answer (no model) is an
 * intro line and one line per matching fact; it is shown as a list, numbered like the page
 * crops when each line has one.
 */
export default function AnswerText({ answer }: { answer: Answer }) {
  const lines = answer.answer.split("\n").filter((l) => l.trim());
  const facts = lines.filter((l) => l.startsWith("- "));
  if (answer.source !== "graph" || facts.length === 0) {
    return <p className="answer-text">{answer.answer}</p>;
  }
  const intro = lines.filter((l) => !l.startsWith("- ")).join(" ");
  // Each listed fact has evidence, so it has a citation, in the same order.
  const numbered = facts.length === answer.citations.length;

  return (
    <div className="graph-answer">
      {intro && <p className="graph-answer-intro">{intro}</p>}
      <ul className="graph-facts">
        {facts.map((line, i) => {
          const m = FACT_LINE.exec(line);
          return (
            <li key={i}>
              {numbered && <span className="citation-n">{i + 1}</span>}
              <span>
                {m ? (
                  <>
                    <strong>{m[1]}</strong>{" "}
                    <span className="muted small">
                      {typeName(m[2]).toLowerCase()}
                      {numbered &&
                        ` · ${answer.citations[i].file}, p. ${answer.citations[i].page}`}
                    </span>
                    {m[3] && <span className="graph-fact-links">{m[3]}</span>}
                  </>
                ) : (
                  line.slice(2)
                )}
              </span>
            </li>
          );
        })}
      </ul>
    </div>
  );
}
