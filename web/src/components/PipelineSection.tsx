import { type CSSProperties, useEffect, useState } from "react";
import { api, type Stage } from "../api";

const PLAIN: Record<string, string> = {
  ingest: "Read page text and word boxes.",
  ocr: "Recognise text on scanned pages.",
  layout: "Sort words into reading-order lines.",
  vlm_escalation: "Route hard pages to a vision model.",
  extraction: "LLM extracts typed facts & links.",
  grounding: "Match every fact to its page bbox.",
  graph_store: "Store facts, edges & evidence.",
  search: "Retrieve matching facts & neighbours.",
  embeddings: "Semantic search by meaning.",
  qa: "Answer from facts & cite sources.",
};

// Display names; acronyms stay upper case.
const TITLES: Record<string, string> = {
  ingest: "Ingest",
  ocr: "OCR",
  layout: "Layout",
  vlm_escalation: "VLM escalation",
  extraction: "Extraction",
  grounding: "Grounding",
  graph_store: "Graph store",
  search: "Search",
  embeddings: "Embeddings",
  qa: "Q&A",
};

const title = (name: string) => {
  const plain = name.replace(/_/g, " ");
  return TITLES[name] ?? plain.charAt(0).toUpperCase() + plain.slice(1);
};

const GROUPS: Record<string, { title: string; subtitle: string }> = {
  ingest: {
    title: "Ingest pipeline",
    subtitle: "When a PDF enters the knowledge graph",
  },
  query: {
    title: "Query pipeline",
    subtitle: "When a question is answered & verified",
  },
};

export default function PipelineSection() {
  const [stages, setStages] = useState<Stage[]>([]);

  useEffect(() => {
    api.stages().then(setStages).catch(() => setStages([]));
  }, []);

  const groups = [...new Set(stages.map((s) => s.group))];

  return (
    <section id="how" className="section">
      <div className="container">
        <header className="section-head">
          <div>
            <span className="eyebrow-label">02 · How it works</span>
            <h2>From PDF to a verified answer</h2>
            <p className="muted">
              Two pipelines: one turns a PDF into grounded facts, the other answers a question from
              them. Hover a step for its implementation.
            </p>
          </div>
        </header>

        <div className="pipeline-tracks">
          {groups.map((group) => {
            const meta = GROUPS[group] ?? { title: group, subtitle: "" };
            const items = stages.filter((s) => s.group === group);
            return (
              <div key={group} className="card pipeline-track">
                <div className="pipeline-track-head">
                  <h3>{meta.title}</h3>
                  <span className="muted small">{meta.subtitle}</span>
                </div>
                <ol
                  className="pipeline-flow"
                  style={{ "--steps": items.length } as CSSProperties}
                >
                  {items.map((s, idx) => (
                    <li key={s.name} className={`flow-node hover-card ${s.mode}`} tabIndex={0}>
                      <div className="flow-node-top">
                        <span className="flow-step tabular">
                          {String(idx + 1).padStart(2, "0")}
                        </span>
                        {s.mode !== "real" && <span className={`mode ${s.mode}`}>placeholder</span>}
                      </div>
                      <strong className="flow-title">{title(s.name)}</strong>
                      <p className="flow-desc">{PLAIN[s.name] ?? s.note}</p>
                      <span className="flow-more">
                        <span className={`mode ${s.mode}`}>
                          {s.mode === "real" ? "built" : "placeholder"}
                        </span>
                        <span className="mono">{s.note}</span>
                      </span>
                    </li>
                  ))}
                </ol>
              </div>
            );
          })}
        </div>

        <div className="disclosure-stack">
          <details className="disclosure card">
            <summary>
              <span>Limitations</span>
              <span className="muted small">What this demo does not do yet</span>
            </summary>
            <div className="disclosure-body">
              <ul className="plain-list small">
                <li>Ten small, clean, synthetic PDFs; real-world factory scans are noisier.</li>
                <li>
                  Entities merge by exact name — spelling variants stay separate, and homonyms
                  would merge.
                </li>
                <li>
                  Conflicting ratings across documents are preserved and flagged; a human decides
                  which supersedes the other.
                </li>
                <li>Without an API key, only recorded questions produce full written answers.</li>
                <li>No complex table parsing, multi-column layout analysis, or embeddings yet.</li>
              </ul>
            </div>
          </details>
        </div>
      </div>
    </section>
  );
}
