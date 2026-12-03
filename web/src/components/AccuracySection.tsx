import type { Evaluation } from "../api";

const METRICS: { key: string; label: string; meaning: string; counts?: [string, string] }[] = [
  {
    key: "entity_precision",
    label: "Entity precision",
    meaning: "extracted facts that are in the documents",
    counts: ["entities_correct", "entities_extracted"],
  },
  {
    key: "entity_recall",
    label: "Entity recall",
    meaning: "facts in the documents that were found",
    counts: ["entities_correct", "entities_gold"],
  },
  {
    key: "type_accuracy",
    label: "Type accuracy",
    meaning: "found facts given the right kind (product, part, …)",
    counts: ["types_correct", "types_total"],
  },
  {
    key: "value_accuracy",
    label: "Value accuracy",
    meaning: "found ratings whose value and unit are read correctly",
    counts: ["values_correct", "values_total"],
  },
  {
    key: "relation_precision",
    label: "Relation precision",
    meaning: "extracted connections that are correct",
    counts: ["relations_correct", "relations_extracted"],
  },
  {
    key: "relation_recall",
    label: "Relation recall",
    meaning: "connections in the documents that were found",
    counts: ["relations_correct", "relations_gold"],
  },
  {
    key: "grounding_hit_rate",
    label: "Grounding hit rate",
    meaning: "found facts placed on the right spot (box overlap ≥ 50%)",
    counts: ["grounding_hits", "grounding_total"],
  },
  { key: "ungrounded", label: "Ungrounded facts", meaning: "facts not found on any page" },
];

const pct = (num: number, den: number) => (den > 0 ? Math.round((num / den) * 100) : 0);

export default function AccuracySection({ evaluation }: { evaluation: Evaluation | null }) {
  if (!evaluation || evaluation.runs.length === 0) {
    return (
      <section id="accuracy" className="section">
        <div className="container">
          <div className="card muted">
            No saved evaluation yet. Run <code>python -m techdocs evaluate</code>.
          </div>
        </div>
      </section>
    );
  }

  const [baseline, candidate] = evaluation.runs;
  const m = baseline.metrics;

  const kpis = [
    {
      label: "Facts found",
      num: m.entities_correct,
      den: m.entities_gold,
      sub: "facts in the documents that were found",
    },
    {
      label: "Ratings accuracy",
      num: m.values_correct,
      den: m.values_total,
      sub: "ratings read with the right value and unit",
    },
    {
      label: "Grounding hit rate",
      num: m.grounding_hits,
      den: m.grounding_total,
      sub: "facts placed on the right spot of the page",
    },
    {
      label: "Connections found",
      num: m.relations_correct,
      den: m.relations_gold,
      sub: "links between parts that were found",
    },
  ];

  const ratioMetrics = METRICS.filter((item) => item.counts);

  return (
    <section id="accuracy" className="section">
      <div className="container">
        <header className="section-head">
          <div>
            <span className="eyebrow-label">04 · Measured quality</span>
            <h2>How often it gets it right</h2>
            <p className="muted">
              The sample documents come with the full list of their facts, so every change is
              scored, not judged by eye. Model: <code>{baseline.model}</code>.
            </p>
          </div>
        </header>

        {/* Row 1: 4 visual KPI tiles */}
        <div className="bento-kpis">
          {kpis.map((k) => {
            const p = pct(k.num, k.den);
            return (
              <div key={k.label} className="card kpi-card hover-card" tabIndex={0}>
                <span className="kpi-top">
                  <span className="kpi-label">{k.label}</span>
                  <span className="kpi-more mono small tabular">
                    {k.num} / {k.den}
                  </span>
                </span>
                <strong className="kpi-value tabular">{p}%</strong>
                <div className="meter" aria-hidden="true">
                  <div className="meter-fill" style={{ width: `${p}%` }} />
                </div>
                <span className="muted small">{k.sub}</span>
              </div>
            );
          })}
        </div>

        {/* Details, collapsed by default */}
        <div className="disclosure-stack">
          <details className="disclosure card">
            <summary>
              <span>
                {candidate
                  ? "Baseline vs. improved prompt, and answer checks"
                  : "Breakdown and answer checks"}
              </span>
              <span className="muted small">Every metric side by side, and each test question</span>
            </summary>
            <div className="disclosure-body">
              <div className="bento-two">
                <section className="card bento-panel">
                  <div className="bento-panel-head">
                    <h3>
                      {candidate ? "Baseline vs. candidate prompt" : "Extraction breakdown"}
                    </h3>
                    {candidate && (
                      <span className="badge model">
                        Candidate: {candidate.label.replace(/_/g, " ")}
                      </span>
                    )}
                  </div>
                  <div className="compare-bars">
                    {ratioMetrics.map((metric) => {
                      const baseVal = baseline.metrics[metric.key] ?? 0;
                      const candVal = candidate ? (candidate.metrics[metric.key] ?? 0) : null;
                      const delta = candVal !== null ? candVal - baseVal : 0;
                      return (
                        <div key={metric.key} className="compare-row">
                          <div className="compare-labels">
                            <span>{metric.label}</span>
                            <span className="tabular compare-nums">
                              <span className="muted">{(baseVal * 100).toFixed(1)}%</span>
                              {candVal !== null && (
                                <>
                                  <span className="muted"> → </span>
                                  <strong>{(candVal * 100).toFixed(1)}%</strong>
                                  {Math.abs(delta) >= 0.0005 && (
                                    <span className={`delta ${delta > 0 ? "up" : "down"}`}>
                                      {delta > 0 ? "+" : ""}
                                      {(delta * 100).toFixed(1)}pp
                                    </span>
                                  )}
                                </>
                              )}
                            </span>
                          </div>
                          <div className="compare-track" aria-hidden="true">
                            <div
                              className="compare-bar base"
                              style={{ width: `${Math.round(baseVal * 100)}%` }}
                            />
                            {candVal !== null && (
                              <div
                                className="compare-bar cand"
                                style={{ width: `${Math.round(candVal * 100)}%` }}
                              />
                            )}
                          </div>
                        </div>
                      );
                    })}
                  </div>
                </section>

                {evaluation.qa && (
                  <section className="card bento-panel">
                    <div className="bento-panel-head">
                      <h3>Q&amp;A verification</h3>
                      <span className="badge model tabular">
                        {evaluation.qa.metrics.answers_correct} / {evaluation.qa.metrics.questions} right
                      </span>
                    </div>
                    <p className="muted small">
                      <strong className="tabular">
                        {evaluation.qa.metrics.citations_relevant}/{evaluation.qa.metrics.citations}
                      </strong>{" "}
                      citations relevant ·{" "}
                      <strong className="tabular">
                        {evaluation.qa.metrics.claims_supported}/{evaluation.qa.metrics.claims}
                      </strong>{" "}
                      supporting claims cited.
                    </p>
                    <ul className="qa-check-list">
                      {evaluation.qa.cases.map((c) => (
                        <li key={c.question} className="qa-check-item">
                          <span className={`dot ${c.correct ? "live" : "down"}`} aria-hidden="true" />
                          <div className="qa-check-body">
                            <span>{c.question}</span>
                            {!c.correct && (
                              <span className="error small">
                                {[
                                  ...c.missing.map((p) => `missing: ${p}`),
                                  ...c.wrong.map((p) => `wrong: ${p}`),
                                ].join("; ")}
                              </span>
                            )}
                          </div>
                          <span className="mono small muted tabular" title="Relevant citations / Support cited">
                            {c.relevant_citations}/{c.citations} cite
                          </span>
                        </li>
                      ))}
                    </ul>
                  </section>
                )}
              </div>
            </div>
          </details>

          <details className="disclosure card">
            <summary>
              <span>Full specialist metrics table</span>
              <span className="muted small">
                Exact ratios and counts across {evaluation.runs.length} run
                {evaluation.runs.length === 1 ? "" : "s"}
              </span>
            </summary>
            <div className="disclosure-body">
              <p className="hint">
                Type, value and grounding are scored on the facts that were found, so each mistake
                counts once. Ten documents are enough to find systematic errors, not to rank models.
              </p>
              <div className="table-scroll">
                <table className="eval">
                  <thead>
                    <tr>
                      <th scope="col">Metric</th>
                      {evaluation.runs.map((run, i) => (
                        <th scope="col" key={run.label}>
                          {i === 0 ? "Baseline" : `Candidate: ${run.label.replace(/_/g, " ")}`}
                          <br />
                          <code>{run.model}</code>
                        </th>
                      ))}
                    </tr>
                  </thead>
                  <tbody>
                    {METRICS.map((metric) => (
                      <tr key={metric.key}>
                        <th scope="row">
                          {metric.label}
                          <span className="meaning">{metric.meaning}</span>
                        </th>
                        {evaluation.runs.map((run) => (
                          <td key={run.label} className="tabular">
                            {metric.counts
                              ? run.metrics[metric.key].toFixed(3)
                              : run.metrics[metric.key]}
                            {metric.counts && (
                              <span className="muted">
                                {" "}
                                ({run.metrics[metric.counts[0]]}/{run.metrics[metric.counts[1]]})
                              </span>
                            )}
                          </td>
                        ))}
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            </div>
          </details>

          <details className="disclosure card">
            <summary>
              <span>Methodology &amp; known extraction failure modes</span>
              <span className="muted small">What goes wrong and how held-out checks validate fixes</span>
            </summary>
            <div className="disclosure-body two-col">
              <div>
                <h4>How it is measured</h4>
                <p className="small muted">
                  The sample documents are generated by a script that knows every fact and where it
                  is printed. The extracted graph is scored against that ground truth: was the fact
                  found, is its type and rating accurate, and does its bounding box overlap the real
                  printed region?
                </p>
              </div>
              <div>
                <h4>What goes wrong</h4>
                <ul className="plain-list small">
                  <li>
                    A product named in another document can be typed as a part (e.g. drive motor{" "}
                    <strong>M-55</strong>); the map reconciles cross-document product types.
                  </li>
                  <li>A spare seal kit listed for maintenance can come back as part of the pump.</li>
                  <li>
                    A document code (<code>KP-SP-040</code>) can be misread as a part, and a
                    bulletin code (<code>SB-017</code>) missed.
                  </li>
                  <li>
                    The candidate prompt defines each entity and relation type, fixing these on both
                    the reference set and a 5-document held-out set (full numbers in the README).
                  </li>
                </ul>
              </div>
            </div>
          </details>
        </div>
      </div>
    </section>
  );
}
