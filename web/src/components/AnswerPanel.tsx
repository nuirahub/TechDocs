import { type Answer, citedConflicts, type Entity, previewUrl } from "../api";
import type { PreviewItem } from "./EvidenceLightbox";
import AnswerText from "./AnswerText";

interface Props {
  answer: Answer;
  loading: boolean;
  /** True when answers come from a live model, not from recordings. */
  live: boolean;
  /** Entity of each cited fact, if it is on the map. */
  entityOf: (factId: number) => Entity | undefined;
  onSelect: (key: string) => void;
  onPreview: (item: PreviewItem) => void;
  onClose: () => void;
}

export default function AnswerPanel({
  answer,
  loading,
  entityOf,
  onSelect,
  onPreview,
  onClose,
  live,
}: Props) {
  const cited = answer.citations.map((c) => entityOf(c.fact_id));
  // A disputed rating the answer cites: it may give only one of the values.
  const disputed = citedConflicts(answer, entityOf);

  return (
    <div className={loading ? "stale" : undefined} aria-live="polite">
      <div className="panel-head">
        {answer.source === "model" ? (
          <span className="badge model">{live ? "Model answer · live" : "Recorded model answer"}</span>
        ) : (
          <span className="badge graph">Graph facts · no model</span>
        )}
        <p className="muted question">{answer.question}</p>
      </div>
      <AnswerText answer={answer} />
      <p className="hint">
        {answer.source === "model"
          ? `Considered ${answer.facts_considered} facts and cited ${answer.citations.length}. Sources are highlighted on the map.`
          : live
            ? "The model could not answer from the facts found; these are the matching facts instead."
            : "Only the recorded questions have a written answer offline; this shows the matching facts instead."}
      </p>

      {disputed.map(({ entity: e, conflict: c }) => (
          <section key={`${e.key}-${c.name}`} className="conflict">
            <h3>Documents disagree</h3>
            <p className="small">
              On <strong>{c.name}</strong> of {e.name}:{" "}
              {c.ratings.map((r) => `${r.value} (${r.file}, p. ${r.page})`).join(", ")}. Check which
              one applies before relying on the answer.
            </p>
            <button type="button" className="link-button small" onClick={() => onSelect(e.key)}>
              Inspect {e.name} →
            </button>
          </section>
      ))}

      {answer.citations.length > 0 && (
        <section>
          <h3>Sources ({answer.citations.length})</h3>
          <ol className="mentions">
            {answer.citations.map((c, i) => {
              const entity = cited[i];
              return (
                <li key={c.fact_id}>
                  <div className="mention">
                    <span className="mention-head">
                      <span className="citation-n">{i + 1}</span>
                      <strong>{c.label}</strong>
                      <span className="muted mono small">
                        {c.file} · p. {c.page}
                      </span>
                    </span>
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
                      title="Click to enlarge evidence crop"
                    >
                      <img
                        className="preview"
                        src={previewUrl(c.fact_id)}
                        alt={`Page ${c.page} of ${c.file}, region of “${c.quote}” highlighted`}
                        loading="lazy"
                      />
                    </button>
                    {entity && (
                      <button
                        type="button"
                        className="link-button small"
                        onClick={() => onSelect(entity.key)}
                      >
                        {entity.name} on the map →
                      </button>
                    )}
                  </div>
                </li>
              );
            })}
          </ol>
        </section>
      )}
      <button type="button" className="secondary small" onClick={onClose}>
        Clear answer highlight
      </button>
    </div>
  );
}
