import { type FormEvent } from "react";
import {
  type Answer,
  citedConflicts,
  type DocumentInfo,
  type Entity,
  type EntityGraph,
  previewUrl,
} from "../api";
import { sampleLabel } from "../samples";
import type { PreviewItem } from "./EvidenceLightbox";
import AnswerText from "./AnswerText";

// Crops shown in the chat; the rest are on the map.
const CROPS_IN_CHAT = 3;

interface Props {
  /** True when answers come from a live model, not from recordings. */
  live: boolean;
  model: string | null;
  graph: EntityGraph | null;
  documents: DocumentInfo[];
  /** Sample questions, in the order to offer them. */
  questions: string[];
  question: string;
  /** The question being answered right now. */
  asking: string | null;
  onQuestionChange: (value: string) => void;
  answer: Answer | null;
  loading: boolean;
  error: string | null;
  onAsk: (text: string) => void;
  onShowSourcesOnMap: () => void;
  onSelectEntity: (key: string) => void;
  onJumpToSection: (id: string) => void;
  onPreview: (item: PreviewItem) => void;
}

export default function HeroAskSection({
  live,
  model,
  graph,
  documents,
  questions,
  question,
  asking,
  onQuestionChange,
  answer,
  loading,
  error,
  onAsk,
  onShowSourcesOnMap,
  onSelectEntity,
  onJumpToSection,
  onPreview,
}: Props) {
  const byKey = new Map(graph?.entities.map((e) => [e.key, e]) ?? []);
  const entityOf = (factId: number): Entity | undefined =>
    graph ? byKey.get(graph.facts[factId]) : undefined;

  const disputed = answer ? citedConflicts(answer, entityOf) : [];
  const sourceFiles = answer ? new Set(answer.citations.map((c) => c.file)).size : 0;
  // While a new question loads, the chat shows it; otherwise the question that was answered.
  const asked = (loading && asking) || answer?.question;
  const isSample = asked !== undefined && questions.includes(asked);

  const who =
    answer?.source === "model"
      ? live
        ? "Live answer"
        : "Recorded answer"
      : "From the graph · no model";

  const handleSubmit = (e: FormEvent) => {
    e.preventDefault();
    onAsk(question);
  };

  return (
    <section id="ask" className="hero-section">
      <div className="container hero-grid">
        <div className="chat card" aria-label="Ask the documents">
          <header className="chat-head">
            <span className="chat-avatar" aria-hidden="true">
              <img src="/favicon.svg" alt="" width={22} height={22} />
            </span>
            <div className="chat-id">
              <h2 className="chat-title">Ask the documents</h2>
              <span className="chat-status">
                <span className={`dot ${live ? "live" : "replay"}`} aria-hidden="true" />
                {live
                  ? `Live · ${model ?? "model"} · ${documents.length || "all"} PDFs`
                  : `Demo · recorded answers · ${documents.length || "all"} PDFs`}
              </span>
            </div>
          </header>

          <div className={`chat-window${loading ? " is-loading" : ""}`} aria-live="polite">
            <p className="chat-notice">
              {live
                ? "Answers are written live by the model, only from facts found in the documents."
                : "Demo: pick a sample question; its answer was recorded from the model."}
            </p>

            {!asked && !error && (
              <div className="msg-row bot">
                <span className="chat-avatar small" aria-hidden="true">
                  <img src="/favicon.svg" alt="" width={16} height={16} />
                </span>
                <div className="msg msg-bot">
                  <p>
                    Hi! {live ? "Pick a question below or type your own." : "Pick a question below."}{" "}
                    Each answer shows the places in the documents it comes from.
                  </p>
                </div>
              </div>
            )}

            {asked && (
              <div className="msg-row user">
                <div className="msg msg-user">
                  <p>{asked}</p>
                </div>
                <span className="msg-meta">{isSample && !live ? "Sample question" : "You"}</span>
              </div>
            )}

            {error && <p className="error small">{error}</p>}

            {loading && (
              <div className="msg-row bot">
                <span className="chat-avatar small" aria-hidden="true">
                  <img src="/favicon.svg" alt="" width={16} height={16} />
                </span>
                <div className="msg msg-bot typing" aria-label="Finding the answer">
                  <span />
                  <span />
                  <span />
                </div>
              </div>
            )}

            {answer && !loading && (
              <div className="msg-row bot">
                <span className="chat-avatar small" aria-hidden="true">
                  <img src="/favicon.svg" alt="" width={16} height={16} />
                </span>
                <div className="msg-stack">
                  <span className="msg-meta">{who}</span>
                  <div className="msg msg-bot">
                    <AnswerText answer={answer} />

                    {disputed.map(({ entity: e, conflict: c }) => (
                      <div key={`${e.key}-${c.name}`} className="conflict chat-conflict">
                        <strong>The documents disagree on {c.name.toLowerCase()}.</strong>{" "}
                        <span className="small">
                          {c.ratings.map((r) => `${r.value} in ${r.file} (p. ${r.page})`).join(", ")}.
                          Both values are kept; a person decides which one applies.
                        </span>{" "}
                        <button
                          type="button"
                          className="link-button small"
                          onClick={() => onSelectEntity(e.key)}
                        >
                          Compare on the map →
                        </button>
                      </div>
                    ))}

                    {answer.citations.length > 0 && (
                      <div className="msg-sources">
                        <div className="msg-sources-head">
                          <span className="side-label">
                            Where it says so · {answer.citations.length} place
                            {answer.citations.length === 1 ? "" : "s"} in {sourceFiles} document
                            {sourceFiles === 1 ? "" : "s"}
                            {answer.citations.length > CROPS_IN_CHAT && (
                              <span className="sources-shown">
                                {" "}
                                · {CROPS_IN_CHAT} shown
                              </span>
                            )}
                          </span>
                          <button
                            type="button"
                            className="link-button small"
                            onClick={onShowSourcesOnMap}
                          >
                            {answer.citations.length > CROPS_IN_CHAT
                              ? `See all ${answer.citations.length} on the map ↓`
                              : "See it on the map ↓"}
                          </button>
                        </div>
                        <div className="evidence-strip">
                          {answer.citations.slice(0, CROPS_IN_CHAT).map((c, i) => (
                            <div key={c.fact_id} className="evidence-tile">
                              <button
                                type="button"
                                className="preview-btn"
                                onClick={() =>
                                  onPreview({
                                    imageUrl: previewUrl(c.fact_id),
                                    title: c.label,
                                    subtitle: `${c.file} · page ${c.page}`,
                                    quote: c.quote,
                                  })
                                }
                                title="Enlarge the page region"
                              >
                                <img
                                  className="preview"
                                  src={previewUrl(c.fact_id)}
                                  alt={`Page ${c.page} of ${c.file}, region of “${c.quote}” highlighted`}
                                />
                              </button>
                              <div className="evidence-tile-meta">
                                <span className="citation-n">{i + 1}</span>
                                <div className="evidence-tile-text">
                                  <strong title={c.label}>{c.label}</strong>
                                  <span className="mono muted">
                                    {c.file} · p. {c.page}
                                  </span>
                                </div>
                              </div>
                            </div>
                          ))}
                        </div>
                      </div>
                    )}
                  </div>
                </div>
              </div>
            )}
          </div>

          <div className="chat-composer">
            {questions.length > 0 && (
              <span className="side-label" id="sample-questions-label">
                {answer ? "Another sample question" : "Sample questions"}
              </span>
            )}
            {questions.length > 0 && (
              <div className="presets" aria-labelledby="sample-questions-label">
                {questions.map((q) => (
                  <button
                    key={q}
                    type="button"
                    title={q}
                    className={`chip${answer?.question === q ? " active" : ""}`}
                    onClick={() => onAsk(q)}
                  >
                    {sampleLabel(q)}
                  </button>
                ))}
              </div>
            )}

            {/* The recorded demo offers its sample questions only; a live model takes any question. */}
            {live && (
              <form className="chat-form" onSubmit={handleSubmit}>
                <label htmlFor="hero-question" className="visually-hidden">
                  Your question
                </label>
                <input
                  id="hero-question"
                  value={question}
                  maxLength={500}
                  onChange={(e) => onQuestionChange(e.target.value)}
                  placeholder="Ask a question about parts, ratings or standards…"
                />
                <button
                  type="submit"
                  className="chat-send"
                  disabled={loading || !question.trim()}
                  aria-label={loading ? "Asking…" : "Ask"}
                  title="Ask"
                >
                  <svg
                    width="18"
                    height="18"
                    viewBox="0 0 24 24"
                    fill="none"
                    stroke="currentColor"
                    strokeWidth="2.2"
                    strokeLinecap="round"
                    strokeLinejoin="round"
                    aria-hidden="true"
                  >
                    <path d="M5 12h14M13 6l6 6-6 6" />
                  </svg>
                </button>
              </form>
            )}
          </div>
        </div>

        <div className="hero-copy">
          <div className="eyebrow">
            <span className="eyebrow-dot" aria-hidden="true" />
            Evidence-grounded answers
          </div>
          <h1>Answers from technical PDFs you can check on the page.</h1>
          <p className="hero-lead">
            Datasheets, manuals and service bulletins disagree, go out of date and hide the one
            number you need. Ask in plain words: the answer comes with the exact place in the
            document where it is printed.
          </p>
          <ol className="hero-steps">
            <li>
              <span>
                <strong>Ask</strong> a question about parts, ratings or what fits what.
              </span>
            </li>
            <li>
              <span>
                <strong>Read</strong> a short answer, built only from facts found in the documents.
              </span>
            </li>
            <li>
              <span>
                <strong>Check</strong> it: each source is highlighted on its page, and conflicting
                documents are flagged, not hidden.
              </span>
            </li>
          </ol>
          <div className="hero-actions">
            <button type="button" className="primary" onClick={() => onJumpToSection("map")}>
              Explore the map ↓
            </button>
            <button type="button" className="secondary" onClick={() => onJumpToSection("how")}>
              How it works
            </button>
          </div>
          {graph && (
            <p className="muted small hero-stats tabular">
              {documents.length} documents · {graph.entities.length} named parts, products and standards ·{" "}
              {graph.links.length} connections
            </p>
          )}
        </div>
      </div>
    </section>
  );
}
