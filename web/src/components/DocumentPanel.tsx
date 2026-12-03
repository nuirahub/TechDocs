import {
  type DocumentInfo,
  documentTitle,
  documentUrl,
  type EntityGraph,
  isScan,
  pageUrl,
} from "../api";
import type { PreviewItem } from "./EvidenceLightbox";

interface Props {
  document: DocumentInfo;
  documents: DocumentInfo[];
  graph: EntityGraph;
  onSelect: (key: string) => void;
  onPreview: (item: PreviewItem) => void;
  onClose: () => void;
}

/** Entities read from each document, by document id. */
export function entitiesByDocument(graph: EntityGraph) {
  const result = new Map<string, Set<string>>();
  for (const e of graph.entities) {
    for (const id of e.documents) {
      if (!result.has(id)) result.set(id, new Set());
      result.get(id)!.add(e.key);
    }
  }
  return result;
}

export default function DocumentPanel({
  document,
  documents,
  graph,
  onSelect,
  onPreview,
  onClose,
}: Props) {
  const byDocument = entitiesByDocument(graph);
  const mine = byDocument.get(document.id) ?? new Set<string>();
  const entities = graph.entities.filter((e) => mine.has(e.key));
  const shared = documents
    .filter((d) => d.id !== document.id)
    .map((d) => ({
      document: d,
      count: [...(byDocument.get(d.id) ?? [])].filter((k) => mine.has(k)).length,
    }))
    .filter((s) => s.count > 0)
    .sort((a, b) => b.count - a.count);

  return (
    <>
      <div className="panel-head">
        <span className="kind">
          Document{isScan(document) ? " · scanned, OCR" : ""}
        </span>
        <h2>{documentTitle(document)}</h2>
        <p className="muted mono small">
          {document.file} · {document.pages} page{document.pages === 1 ? "" : "s"}
        </p>
      </div>
      <div className="doc-thumb-row">
        <button
          type="button"
          className="page-thumb preview-btn"
          onClick={() =>
            onPreview({
              imageUrl: pageUrl(document.id, 1),
              title: documentTitle(document),
              subtitle: `${document.file} · page 1 of ${document.pages}`,
              pdfUrl: `${documentUrl(document.id)}#page=1`,
            })
          }
          title="Click to enlarge first page"
        >
          <img
            src={pageUrl(document.id, 1)}
            alt={`First page of ${document.file}`}
            className={isScan(document) ? "scan" : undefined}
          />
        </button>
        <a
          className="secondary small"
          href={documentUrl(document.id)}
          target="_blank"
          rel="noreferrer"
        >
          Open PDF ↗
        </a>
      </div>
      <section>
        <h3>Read from it ({entities.length})</h3>
        <div className="chips">
          {entities.map((e) => (
            <button
              key={e.key}
              type="button"
              className={`chip chip-${e.type}`}
              onClick={() => onSelect(e.key)}
            >
              {e.name}
            </button>
          ))}
        </div>
      </section>
      <section>
        <h3>Shares names with</h3>
        {shared.length === 0 && <p className="muted small">No other document.</p>}
        <ul className="shared">
          {shared.map((s) => (
            <li key={s.document.id}>
              <span>{documentTitle(s.document)}</span>
              <span className="muted small tabular">{s.count} shared</span>
            </li>
          ))}
        </ul>
      </section>
      <button type="button" className="secondary small" onClick={onClose}>
        Back to whole map
      </button>
    </>
  );
}
