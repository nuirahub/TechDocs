import {
  type DocumentInfo,
  documentUrl,
  type Entity,
  type EntityGraph,
  isScan,
  previewUrl,
  type Rating,
  relationVerb,
  typeName,
} from "../api";
import type { PreviewItem } from "./EvidenceLightbox";

interface Props {
  entity: Entity;
  graph: EntityGraph;
  documents: DocumentInfo[];
  onSelect: (key: string) => void;
  onFocusDocument: (documentId: string) => void;
  onPreview: (item: PreviewItem) => void;
}

const where = (r: { file: string; page: number | null }) =>
  r.page ? `${r.file} · p. ${r.page}` : r.file;

export default function EntityPanel({
  entity,
  graph,
  documents: library,
  onSelect,
  onFocusDocument,
  onPreview,
}: Props) {
  const scanned = new Set(library.filter(isScan).map((d) => d.id));
  const names = new Map(graph.entities.map((e) => [e.key, e.name]));
  const conflicted = new Set(entity.conflicts.flatMap((c) => c.ratings.map((r) => r.fact_id)));
  const links = graph.links
    .filter((l) => l.source === entity.key || l.target === entity.key)
    .map((l) => {
      const out = l.source === entity.key;
      return {
        link: l,
        other: out ? l.target : l.source,
        verb: relationVerb(l.type, out ? "out" : "in"),
      };
    });
  const standards = links.filter(
    (l) => l.link.type === "complies_with" && l.link.source === entity.key,
  );
  const others = links.filter((l) => !standards.includes(l));
  const docCount = entity.documents.length;

  // One row per rating name and value; the same value from two documents is one row.
  const ratings = entity.ratings.reduce<Rating[][]>((rows, r) => {
    const same = rows.find(
      (row) => row[0].name === r.name && row[0].value === r.value && !conflicted.has(r.fact_id),
    );
    if (same) same.push(r);
    else rows.push([r]);
    return rows;
  }, []);

  return (
    <>
      <div className="panel-head">
        <span className={`kind kind-${entity.type}`}>{typeName(entity.type)}</span>
        <h2>{entity.name}</h2>
        <p className="muted small">
          Found in <strong className="tabular">{docCount}</strong> document
          {docCount === 1 ? "" : "s"}
        </p>
      </div>

      {entity.conflicts.map((c) => (
        <section key={c.name} className="conflict" aria-label={`Documents disagree on ${c.name}`}>
          <h3>Documents disagree</h3>
          <strong>{c.name}</strong>
          <dl>
            {c.ratings.map((r) => (
              <div key={r.fact_id}>
                <dt className="tabular">{r.value}</dt>
                <dd>
                  <button
                    type="button"
                    className="link-button small"
                    onClick={() => onFocusDocument(r.document_id)}
                  >
                    {where(r)}
                  </button>
                </dd>
              </div>
            ))}
          </dl>
          <p className="small">
            Both values stay in the graph with their page boxes. A person decides which applies.
          </p>
        </section>
      ))}

      <section>
        <h3>Where it is printed</h3>
        <ul className="mentions">
          {entity.mentions.map((m) => (
            <li key={m.fact_id}>
              <div className="mention">
                <span className="mention-head">
                  <button
                    type="button"
                    className="link-button mono small"
                    onClick={() => onFocusDocument(m.document_id)}
                  >
                    {m.file}
                  </button>
                  <span className="muted small">
                    {m.page ? `p. ${m.page}` : "not grounded"}
                    {scanned.has(m.document_id) && <span className="tag tag-scan">scan</span>}
                  </span>
                </span>
                {m.page && (
                  <button
                    type="button"
                    className="preview-btn"
                    onClick={() =>
                      onPreview({
                        imageUrl: previewUrl(m.fact_id),
                        title: entity.name,
                        subtitle: `${m.file} · page ${m.page}`,
                        quote: m.quote,
                        pdfUrl: `${documentUrl(m.document_id)}#page=${m.page}`,
                      })
                    }
                    title="Click to enlarge evidence crop"
                  >
                    <img
                      className="preview"
                      src={previewUrl(m.fact_id)}
                      alt={`${entity.name} marked on page ${m.page} of ${m.file}`}
                      loading="lazy"
                    />
                  </button>
                )}
                {m.type !== entity.type && (
                  <span className="small muted">
                    Read here as a {typeName(m.type).toLowerCase()}.
                  </span>
                )}
              </div>
            </li>
          ))}
        </ul>
      </section>

      {ratings.length > 0 && (
        <section>
          <h3>Ratings</h3>
          <ul className="ratings">
            {ratings.map((row) => (
              <li key={row[0].fact_id} className={conflicted.has(row[0].fact_id) ? "bad" : ""}>
                <span>{row[0].name}</span>
                <strong className="tabular">{row[0].value}</strong>
                <span className="small muted mono">{row.map(where).join(" · ")}</span>
              </li>
            ))}
          </ul>
        </section>
      )}

      {standards.length > 0 && (
        <section>
          <h3>Complies with</h3>
          <div className="chips">
            {standards.map((s) => (
              <button
                key={s.other}
                type="button"
                className="chip chip-standard"
                onClick={() => onSelect(s.other)}
              >
                {names.get(s.other)}
              </button>
            ))}
          </div>
        </section>
      )}

      <section>
        <h3>Connections</h3>
        {others.length === 0 && <p className="muted small">None.</p>}
        <ul className="connections">
          {others.map(({ link, other, verb }) => (
            <li key={`${link.source}-${link.type}-${link.target}`}>
              <span className="muted small">{verb}</span>
              <button type="button" className="link-button" onClick={() => onSelect(other)}>
                {names.get(other)}
              </button>
              <span className={`small tabular ${link.documents.length > 1 ? "ok" : "muted"}`}>
                {link.documents.length > 1 ? `${link.documents.length} docs` : "1 doc"}
              </span>
            </li>
          ))}
        </ul>
      </section>
    </>
  );
}
