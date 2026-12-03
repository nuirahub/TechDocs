import { useEffect, useState } from "react";
import {
  type DocumentInfo,
  documentTitle,
  documentUrl,
  type EntityGraph,
  type Fact,
  factLabel,
  factsOfDocument,
  isScan,
  pageUrl,
  previewUrl,
  TYPE_ORDER,
  typeName,
} from "../api";
import { entitiesByDocument } from "./DocumentPanel";
import type { PreviewItem } from "./EvidenceLightbox";
import type { Selection } from "./MapWorkspace";

interface Props {
  documents: DocumentInfo[];
  graph: EntityGraph | null;
  onShowOnMap: (selection: Selection) => void;
  onPreview: (item: PreviewItem) => void;
}

const short = (d: DocumentInfo) => d.file.replace(/\.pdf$/, "");

export default function DocumentsSection({ documents, graph, onShowOnMap, onPreview }: Props) {
  const [documentId, setDocumentId] = useState<string | null>(null);
  const [facts, setFacts] = useState<Fact[]>([]);
  const [selected, setSelected] = useState<Fact | null>(null);

  // Opening another document clears the fact chosen in the previous one.
  const openDocument = (id: string | null) => {
    setDocumentId(id);
    if (id) setSelected(null);
  };

  useEffect(() => {
    if (!documentId) return;
    factsOfDocument(documentId)
      .then(setFacts)
      .catch(() => setFacts([]));
  }, [documentId]);

  const byDocument = graph ? entitiesByDocument(graph) : new Map<string, Set<string>>();
  const shared = (a: string, b: string) =>
    [...(byDocument.get(a) ?? [])].filter((k) => byDocument.get(b)?.has(k)).length;
  const companies = graph ? graph.entities.filter((e) => e.type === "organisation").length : 0;
  const scanCount = documents.filter(isScan).length;
  const activeDoc = documents.find((d) => d.id === documentId);

  return (
    <section id="documents" className="section">
      <div className="container">
        <header className="section-head">
          <div>
            <span className="eyebrow-label">03 · Source documents</span>
            <h2>The documents behind the answers</h2>
            <p className="muted">
              {documents.length} synthetic PDFs about one pump system
              {companies ? ` from ${companies} companies` : ""}
              {scanCount ? `, ${scanCount} of them scanned` : ""}. Click a document to see every
              fact taken from its pages.
            </p>
          </div>
        </header>

        <div className="doc-grid">
          {documents.map((d) => {
            const partners = documents
              .filter((o) => o.id !== d.id && shared(d.id, o.id) > 0)
              .sort((a, b) => shared(d.id, b.id) - shared(d.id, a.id));
            const isOpen = d.id === documentId;
            return (
              <article key={d.id} className={`card doc-card hover-card${isOpen ? " on" : ""}`}>
                <button
                  type="button"
                  className="doc-open"
                  aria-pressed={isOpen}
                  onClick={() => openDocument(isOpen ? null : d.id)}
                >
                  <span className="doc-thumb-wrap">
                    <img src={pageUrl(d.id, 1)} alt="" className={isScan(d) ? "scan" : ""} />
                    {isScan(d) && <span className="tag tag-scan thumb-badge">OCR scan</span>}
                  </span>
                  <span className="doc-title">{documentTitle(d)}</span>
                </button>
                <div className="doc-more">
                  <span className="small tabular">
                    {d.pages} page{d.pages === 1 ? "" : "s"} · {byDocument.get(d.id)?.size ?? "…"}{" "}
                    entities
                  </span>
                  {partners.length > 0 && (
                    <span className="small doc-more-shared" title={partners.map(short).join(", ")}>
                      Shared with {partners.length} other document{partners.length === 1 ? "" : "s"}
                    </span>
                  )}
                  <span className="doc-more-actions">
                    <button
                      type="button"
                      className="link-button small"
                      onClick={() => onShowOnMap({ kind: "document", id: d.id })}
                    >
                      Show on map ↑
                    </button>
                    <button
                      type="button"
                      className="link-button small"
                      onClick={() => openDocument(isOpen ? null : d.id)}
                    >
                      {isOpen ? "Close facts" : "Inspect facts"}
                    </button>
                  </span>
                </div>
              </article>
            );
          })}
        </div>

        {activeDoc && (
          <div className="doc-detail card-panel">
            <section className="card">
              <div className="panel-row-head">
                <h3>Pages · {activeDoc.file}</h3>
                <a
                  className="link-button small"
                  href={documentUrl(activeDoc.id)}
                  target="_blank"
                  rel="noreferrer"
                >
                  Open PDF ↗
                </a>
              </div>
              <div className="pages">
                {Array.from({ length: activeDoc.pages }, (_, i) => i + 1).map((n) => (
                  <button
                    key={n}
                    type="button"
                    className="page-card preview-btn"
                    onClick={() =>
                      onPreview({
                        imageUrl: pageUrl(activeDoc.id, n),
                        title: documentTitle(activeDoc),
                        subtitle: `${activeDoc.file} · page ${n} of ${activeDoc.pages}`,
                        pdfUrl: `${documentUrl(activeDoc.id)}#page=${n}`,
                      })
                    }
                  >
                    <img
                      src={pageUrl(activeDoc.id, n)}
                      alt={`Page ${n} of ${activeDoc.file}`}
                    />
                    <span className="muted small">Page {n} · enlarge</span>
                  </button>
                ))}
              </div>
            </section>

            <section className="card">
              <div className="panel-row-head">
                <h3>Facts extracted from {documentTitle(activeDoc)}</h3>
                <button
                  type="button"
                  className="link-button small"
                  onClick={() => openDocument(null)}
                >
                  Close ✕
                </button>
              </div>
              {selected?.evidence ? (
                <div className="evidence">
                  <div className="evidence-head">
                    <span>
                      <strong>{factLabel(selected)}</strong>{" "}
                      <span className="muted small">
                        · {typeName(selected.type)} · p. {selected.evidence.page}
                      </span>
                    </span>
                    {graph?.facts[selected.id] && (
                      <button
                        type="button"
                        className="link-button small"
                        onClick={() =>
                          onShowOnMap({ kind: "entity", key: graph.facts[selected.id] })
                        }
                      >
                        Show on map ↑
                      </button>
                    )}
                  </div>
                  <button
                    type="button"
                    className="preview-btn"
                    onClick={() =>
                      onPreview({
                        imageUrl: previewUrl(selected.id),
                        title: factLabel(selected),
                        subtitle: `${activeDoc.file} · page ${selected.evidence!.page}`,
                        quote: selected.evidence!.quote,
                        pdfUrl: `${documentUrl(activeDoc.id)}#page=${selected.evidence!.page}`,
                      })
                    }
                    title="Click to enlarge evidence crop"
                  >
                    <img
                      className="preview"
                      src={previewUrl(selected.id)}
                      alt={`${selected.name} marked on page ${selected.evidence.page}`}
                    />
                  </button>
                </div>
              ) : (
                <p className="hint">Pick any fact chip below to preview its bounding box on the page.</p>
              )}
              {TYPE_ORDER.filter((t) => facts.some((f) => f.type === t)).map((type) => (
                <div key={type} className="fact-group">
                  <h4>{typeName(type, true)}</h4>
                  <div className="chips">
                    {facts
                      .filter((f) => f.type === type)
                      .map((f) => (
                        <button
                          key={f.id}
                          type="button"
                          className={`chip${selected?.id === f.id ? " active" : ""}`}
                          onClick={() => setSelected(f)}
                        >
                          {factLabel(f)}
                        </button>
                      ))}
                  </div>
                </div>
              ))}
            </section>
          </div>
        )}

        {graph && documents.length > 1 && (
          <details className="disclosure card">
            <summary>
              <span>Cross-document overlap matrix</span>
              <span className="muted small">
                How many entities each pair of PDFs shares in common
              </span>
            </summary>
            <div className="disclosure-body">
              <div className="table-scroll">
                <table className="matrix">
                  <thead>
                    <tr>
                      <th scope="col">
                        <span className="visually-hidden">Document</span>
                      </th>
                      {documents.map((d, i) => (
                        <th key={d.id} scope="col" title={d.file} className="tabular">
                          {i + 1}
                        </th>
                      ))}
                    </tr>
                  </thead>
                  <tbody>
                    {documents.map((a, i) => (
                      <tr key={a.id}>
                        <th scope="row">
                          <span className="muted tabular">{i + 1}</span> {short(a)}
                        </th>
                        {documents.map((b) => {
                          if (a.id === b.id) return <td key={b.id} className="self" />;
                          const n = shared(a.id, b.id);
                          return (
                            <td key={b.id} className={`tabular level-${Math.min(n, 4)}`}>
                              {n || ""}
                            </td>
                          );
                        })}
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            </div>
          </details>
        )}
      </div>
    </section>
  );
}
