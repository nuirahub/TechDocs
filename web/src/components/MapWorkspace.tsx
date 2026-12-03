import { type FormEvent, useEffect, useMemo, useRef, useState } from "react";
import {
  type Answer,
  type DocumentInfo,
  documentTitle,
  type Entity,
  type EntityGraph,
  isScan,
  type Link,
  typeName,
} from "../api";
import AnswerPanel from "./AnswerPanel";
import DocumentPanel, { entitiesByDocument } from "./DocumentPanel";
import EntityPanel from "./EntityPanel";
import type { PreviewItem } from "./EvidenceLightbox";
import { sampleLabel } from "../samples";
import SystemMap, { type LinkState, type NodeState } from "./SystemMap";

export type Selection = { kind: "entity"; key: string } | { kind: "document"; id: string } | null;

interface Props {
  /** True when answers come from a live model, not from recordings. */
  live: boolean;
  graph: EntityGraph | null;
  documents: DocumentInfo[];
  selection: Selection;
  onSelection: (selection: Selection) => void;
  questions: string[];
  question: string;
  onQuestionChange: (q: string) => void;
  answer: Answer | null;
  answerOpen: boolean;
  onAnswerOpen: (open: boolean) => void;
  loading: boolean;
  onAsk: (text: string) => void;
  onPreview: (item: PreviewItem) => void;
  lightboxOpen: boolean;
}

const TYPES = ["product", "part", "standard", "organisation", "other"] as const;
const SHOWN_AT_START: Record<string, boolean> = {
  product: true,
  part: true,
  standard: false,
  organisation: false,
  other: true,
};

const LEGEND_LINKS = [
  ["requires", "requires"],
  ["compatible_with", "compatible with"],
  ["part_of", "part of"],
  ["replaces", "replaces"],
  ["complies_with", "complies with"],
] as const;

export default function MapWorkspace({
  graph,
  documents,
  selection,
  onSelection,
  questions,
  question,
  onQuestionChange,
  answer,
  answerOpen,
  onAnswerOpen,
  loading,
  onAsk,
  onPreview,
  lightboxOpen,
  live,
}: Props) {
  const [shown, setShown] = useState(SHOWN_AT_START);
  const [query, setQuery] = useState("");
  const [fullscreen, setFullscreen] = useState(false);
  const [drawerOpen, setDrawerOpen] = useState(true);
  const [docsPopover, setDocsPopover] = useState(false);
  const [legendOpen, setLegendOpen] = useState(false);
  const [presetsOpen, setPresetsOpen] = useState(false);
  // Width the drawer covers on the right of the map, when it floats over it (wide screens).
  const drawerRef = useRef<HTMLElement>(null);
  const [drawerInset, setDrawerInset] = useState(0);

  const byKey = useMemo(() => new Map(graph?.entities.map((e) => [e.key, e]) ?? []), [graph]);

  // The two blocks below react to new props by adjusting state while rendering, not in an
  // effect, so the map is drawn once with the result (react.dev, "You might not need an
  // effect": adjusting some state when a prop changes).

  // When an answer is shown on the map, the types it cites become visible and the drawer opens.
  const [answerShown, setAnswerShown] = useState<{ answer: Answer; graph: EntityGraph } | null>(
    null,
  );
  if (!answerOpen && answerShown) setAnswerShown(null);
  if (
    answerOpen &&
    answer &&
    graph &&
    (answerShown?.answer !== answer || answerShown.graph !== graph)
  ) {
    setAnswerShown({ answer, graph });
    const needed = answer.citations
      .map((c) => byKey.get(graph.facts[c.fact_id])?.type)
      .filter((t): t is string => Boolean(t));
    if (needed.length) {
      setShown((s) =>
        needed.every((t) => s[t]) ? s : { ...s, ...Object.fromEntries(needed.map((t) => [t, true])) },
      );
    }
    setDrawerOpen(true);
  }

  // A selection made elsewhere (Documents, the answer) opens the drawer and shows its type.
  const [selectionShown, setSelectionShown] = useState<{
    selection: Selection;
    byKey: Map<string, Entity>;
  } | null>(null);
  if (selectionShown?.selection !== selection || selectionShown.byKey !== byKey) {
    setSelectionShown({ selection, byKey });
    if (selection) {
      setDrawerOpen(true);
      const entity = selection.kind === "entity" ? byKey.get(selection.key) : undefined;
      if (entity) setShown((s) => (s[entity.type] ? s : { ...s, [entity.type]: true }));
    }
  }

  // The map leaves room for a floating drawer, so no node is hidden under it. Below the map (on a
  // narrow screen) the drawer covers nothing.
  useEffect(() => {
    const el = drawerRef.current;
    if (!drawerOpen || !el) {
      setDrawerInset(0);
      return;
    }
    const measure = () => {
      const floating = getComputedStyle(el).position === "absolute";
      const width = el.getBoundingClientRect().width;
      const frame = el.parentElement?.getBoundingClientRect().width ?? width;
      // A side panel narrows the map; a bottom sheet as wide as the map (phones) does not.
      const side = floating && width < frame * 0.6;
      setDrawerInset(side ? Math.round(width) + 12 : 0);
    };
    measure();
    const observer = new ResizeObserver(measure);
    observer.observe(el);
    return () => observer.disconnect();
  }, [drawerOpen, fullscreen, graph]);

  // Lock body scroll and listen for Esc in fullscreen mode.
  useEffect(() => {
    if (!fullscreen) return;
    const prev = document.body.style.overflow;
    document.body.style.overflow = "hidden";
    const onKey = (e: KeyboardEvent) => {
      if (e.key === "Escape" && !lightboxOpen) {
        setFullscreen(false);
      }
    };
    window.addEventListener("keydown", onKey);
    return () => {
      document.body.style.overflow = prev;
      window.removeEventListener("keydown", onKey);
    };
  }, [fullscreen, lightboxOpen]);

  const show = (types: string[]) =>
    setShown((s) =>
      types.every((t) => s[t]) ? s : { ...s, ...Object.fromEntries(types.map((t) => [t, true])) },
    );

  const select = (key: string) => {
    const entity = byKey.get(key);
    if (entity) show([entity.type]);
    onAnswerOpen(false);
    onSelection({ kind: "entity", key });
    setDrawerOpen(true);
    setQuery("");
  };

  const focusDocument = (id: string) => {
    onAnswerOpen(false);
    const next = selection?.kind === "document" && selection.id === id ? null : { kind: "document" as const, id };
    onSelection(next);
    if (next) setDrawerOpen(true);
    setDocsPopover(false);
  };

  const matches = useMemo(() => {
    const q = query.trim().toLowerCase();
    return q && graph ? graph.entities.filter((e) => e.name.toLowerCase().includes(q)) : [];
  }, [query, graph]);

  const submitFind = (event: FormEvent) => {
    event.preventDefault();
    if (matches.length > 0) select(matches[0].key);
  };

  const submitAsk = (event: FormEvent) => {
    event.preventDefault();
    if (!question.trim()) return;
    onAsk(question);
    onAnswerOpen(true);
    setPresetsOpen(false);
  };

  if (!graph) {
    return (
      <section id="map" className="section">
        <div className="container">
          <p className="card muted">Loading the interactive graph…</p>
        </div>
      </section>
    );
  }

  const entities = graph.entities.filter((e) => shown[e.type] ?? true);
  const visible = new Set(entities.map((e) => e.key));
  const links = graph.links.filter((l) => visible.has(l.source) && visible.has(l.target));
  const previous = new Set(graph.links.filter((l) => l.type === "replaces").map((l) => l.target));
  const byDocument = entitiesByDocument(graph);

  const cited = new Set(
    answerOpen && answer ? answer.citations.map((c) => graph.facts[c.fact_id]).filter(Boolean) : [],
  );
  const mode = answerOpen && answer ? "answer" : (selection?.kind ?? "none");
  const selected = selection?.kind === "entity" ? byKey.get(selection.key) : undefined;
  const focusedDoc =
    selection?.kind === "document" ? documents.find((d) => d.id === selection.id) : undefined;
  const inDocument = focusedDoc ? (byDocument.get(focusedDoc.id) ?? new Set<string>()) : null;
  const neighbours = new Set(
    selected
      ? graph.links.flatMap((l) =>
          l.source === selected.key ? [l.target] : l.target === selected.key ? [l.source] : [],
        )
      : [],
  );

  const nodeState = (key: string): NodeState => {
    if (mode === "answer") return cited.has(key) ? "path" : "dim";
    if (mode === "document" && inDocument) return inDocument.has(key) ? "focus" : "dim";
    if (mode === "entity" && selected) {
      if (key === selected.key) return "selected";
      return neighbours.has(key) ? "" : "dim";
    }
    return "";
  };

  const linkState = (l: Link): LinkState => {
    if (mode === "answer") return cited.has(l.source) && cited.has(l.target) ? "path" : "dim";
    if (mode === "document" && focusedDoc) return l.documents.includes(focusedDoc.id) ? "active" : "dim";
    if (mode === "entity" && selected) {
      return l.source === selected.key || l.target === selected.key ? "active" : "dim";
    }
    return "";
  };

  const counts = Object.fromEntries(
    TYPES.map((t) => [t, graph.entities.filter((e) => e.type === t).length]),
  );

  const hasDetails =
    (mode === "answer" && Boolean(answer)) ||
    (mode === "document" && Boolean(focusedDoc)) ||
    (mode === "entity" && Boolean(selected));

  return (
    <section id="map" className="section map-section">
      <div className="container">
        <header className="section-head">
          <div>
            <span className="eyebrow-label">01 · Interactive Map</span>
            <h2>How parts, specs, and documents connect</h2>
            <p className="muted">
              {answerOpen && answer ? (
                <>
                  Highlighted: where the answer to “{answer.question}” comes from. Click any other
                  node to see what the documents say about it.
                </>
              ) : (
                <>
                  Every part, product and standard found in the documents, and how they connect.
                  Click a node to see where it is printed.
                </>
              )}
            </p>
          </div>
          {answer && !answerOpen && (
            <div className="section-head-actions">
              <button
                type="button"
                className="secondary small"
                onClick={() => {
                  onAnswerOpen(true);
                  setDrawerOpen(true);
                }}
              >
                Highlight last answer ({answer.citations.length} sources)
              </button>
            </div>
          )}
        </header>
      </div>

      <div className={fullscreen ? "workspace-fullscreen" : "container"}>
        <div className={`map-frame${fullscreen ? " is-fullscreen" : ""}`}>
          {/* Top-left floating controls: Search, Type filters, Documents filter */}
          <div className="map-toolbar map-toolbar-left">
            <form className="floating-search glass" onSubmit={submitFind}>
              <svg
                width="14"
                height="14"
                viewBox="0 0 24 24"
                fill="none"
                stroke="currentColor"
                strokeWidth="2.2"
                strokeLinecap="round"
                aria-hidden="true"
              >
                <circle cx="11" cy="11" r="7" />
                <path d="m20 20-3.5-3.5" />
              </svg>
              <input
                type="search"
                value={query}
                onChange={(e) => setQuery(e.target.value)}
                placeholder="Find entity…"
                aria-label="Find part, product or standard"
              />
              {query.trim() && (
                <div className="search-dropdown glass">
                  {matches.length === 0 ? (
                    <span className="muted small">No matches</span>
                  ) : (
                    matches.slice(0, 8).map((m) => (
                      <button
                        key={m.key}
                        type="button"
                        className="dropdown-row"
                        onClick={() => select(m.key)}
                      >
                        <i className={`swatch swatch-${m.type}`} aria-hidden="true" />
                        <span>{m.name}</span>
                        <span className="muted small">{typeName(m.type)}</span>
                      </button>
                    ))
                  )}
                </div>
              )}
            </form>

            <div className="filter-pills glass" role="group" aria-label="Filter entity types">
              {TYPES.filter((t) => counts[t] > 0).map((t) => (
                <button
                  key={t}
                  type="button"
                  className={`filter-pill${shown[t] ? " on" : ""}`}
                  aria-pressed={shown[t]}
                  onClick={() => setShown((s) => ({ ...s, [t]: !s[t] }))}
                >
                  <i className={`swatch swatch-${t}`} aria-hidden="true" />
                  <span>{typeName(t, true)}</span>
                  <span className="tabular pill-count">{counts[t]}</span>
                </button>
              ))}
            </div>

            <div className="popover-anchor">
              <button
                type="button"
                className={`glass toolbar-btn${focusedDoc ? " active" : ""}`}
                aria-expanded={docsPopover}
                onClick={() => {
                  setDocsPopover((v) => !v);
                  setLegendOpen(false);
                }}
              >
                <span>{focusedDoc ? documentTitle(focusedDoc) : `Docs (${documents.length})`}</span>
                <span aria-hidden="true">▾</span>
              </button>
              {docsPopover && (
                <div className="floating-popover glass docs-popover">
                  <div className="popover-head">
                    <span className="side-label">Filter by document</span>
                    {focusedDoc && (
                      <button
                        type="button"
                        className="link-button small"
                        onClick={() => {
                          onSelection(null);
                          setDocsPopover(false);
                        }}
                      >
                        Clear
                      </button>
                    )}
                  </div>
                  <ul className="doc-list">
                    {documents.map((d) => {
                      const on = mode === "document" && focusedDoc?.id === d.id;
                      return (
                        <li key={d.id}>
                          <button
                            type="button"
                            className={`doc-row${on ? " on" : ""}`}
                            onClick={() => focusDocument(d.id)}
                          >
                            <span className="doc-title">{documentTitle(d)}</span>
                            <span className="count tabular">{byDocument.get(d.id)?.size ?? 0}</span>
                            <span className="doc-meta mono">
                              {d.file}
                              {isScan(d) && <span className="tag tag-scan">scan</span>}
                            </span>
                          </button>
                        </li>
                      );
                    })}
                  </ul>
                </div>
              )}
            </div>
          </div>

          {/* Top-right floating controls: Legend, Inspector toggle, Fullscreen toggle */}
          <div className="map-toolbar map-toolbar-right">
            <div className="popover-anchor">
              <button
                type="button"
                className={`glass toolbar-btn${legendOpen ? " active" : ""}`}
                aria-expanded={legendOpen}
                onClick={() => {
                  setLegendOpen((v) => !v);
                  setDocsPopover(false);
                }}
              >
                Legend
              </button>
              {legendOpen && (
                <div className="floating-popover glass legend-popover">
                  <span className="side-label">Nodes &amp; connections</span>
                  <div className="map-legend-grid">
                    {TYPES.filter((t) => counts[t] > 0).map((t) => (
                      <span key={t}>
                        <i className={`swatch swatch-${t}`} />
                        {typeName(t)}
                      </span>
                    ))}
                    {LEGEND_LINKS.map(([type, label]) => (
                      <span key={type}>
                        <svg width="24" height="8" aria-hidden="true">
                          <line x1="0" y1="4" x2="24" y2="4" className={`link link-${type}`} />
                        </svg>
                        {label}
                      </span>
                    ))}
                    <span>
                      <svg width="24" height="8" aria-hidden="true">
                        <line x1="0" y1="4" x2="24" y2="4" className="link link-requires link-multi" />
                      </svg>
                      2+ documents
                    </span>
                    <span>
                      <i className="node-count legend-count">3</i>in 3 docs
                    </span>
                    <span>
                      <i className="node-warn legend-count">!</i>conflict
                    </span>
                  </div>
                </div>
              )}
            </div>

            <button
              type="button"
              className={`glass toolbar-btn${drawerOpen ? " active" : ""}`}
              onClick={() => setDrawerOpen((v) => !v)}
              aria-pressed={drawerOpen}
              title={drawerOpen ? "Hide inspector drawer" : "Show inspector drawer"}
            >
              {drawerOpen ? "Hide panel" : "Inspector"}
            </button>

            <button
              type="button"
              className="glass toolbar-btn toolbar-btn-strong"
              onClick={() => setFullscreen((f) => !f)}
              title={fullscreen ? "Exit fullscreen (Esc)" : "Expand to fullscreen canvas"}
            >
              {fullscreen ? "Exit ✕" : "Expand ⤢"}
            </button>
          </div>

          {/* Canvas area */}
          <div className="map-canvas-wrap">
            <SystemMap
              entities={entities}
              links={links}
              previous={previous}
              nodeState={nodeState}
              linkState={linkState}
              onSelect={select}
              fullscreen={fullscreen}
              insetRight={drawerInset}
            />
          </div>

          {/* Fullscreen floating Ask Command Bar */}
          {fullscreen && (
            <div className="fullscreen-command-wrap">
              {presetsOpen && questions.length > 0 && (
                <div className="fullscreen-presets glass">
                  {questions.map((q) => (
                    <button
                      key={q}
                      type="button"
                      className={`chip${answerOpen && answer?.question === q ? " active" : ""}`}
                      onClick={() => {
                        onAsk(q);
                        onAnswerOpen(true);
                        setPresetsOpen(false);
                      }}
                    >
                      {sampleLabel(q)}
                    </button>
                  ))}
                </div>
              )}
              <form className="fullscreen-command glass" onSubmit={submitAsk}>
                <button
                  type="button"
                  className="toolbar-btn small"
                  onClick={() => setPresetsOpen((v) => !v)}
                  title="Recorded sample questions"
                >
                  Presets ▴
                </button>
                {/* As on the page: the recorded demo offers its sample questions only, a live
                    model takes any question. */}
                {live ? (
                  <>
                    <input
                      value={question}
                      maxLength={500}
                      onChange={(e) => onQuestionChange(e.target.value)}
                      placeholder="Ask a question to highlight sources on the canvas…"
                      aria-label="Ask a question"
                    />
                    <button
                      type="submit"
                      className="primary small"
                      disabled={loading || !question.trim()}
                    >
                      {loading ? "…" : "Ask"}
                    </button>
                  </>
                ) : (
                  <span className="fullscreen-command-hint">
                    {loading
                      ? "Answering…"
                      : "Pick a sample question to highlight where its answer comes from"}
                  </span>
                )}
              </form>
            </div>
          )}

          {/* Slide-over Inspector Drawer */}
          {drawerOpen && (
            <aside ref={drawerRef} className="inspector-drawer glass" aria-label="Details inspector">
              <div className="drawer-bar">
                <span className="side-label">
                  {mode === "answer"
                    ? "Answer sources"
                    : mode === "document"
                      ? "Document focus"
                      : "Entity inspector"}
                </span>
                <button
                  type="button"
                  className="icon-btn"
                  onClick={() => setDrawerOpen(false)}
                  aria-label="Collapse inspector panel"
                  title="Collapse panel"
                >
                  <svg
                    width="15"
                    height="15"
                    viewBox="0 0 24 24"
                    fill="none"
                    stroke="currentColor"
                    strokeWidth="2.2"
                    strokeLinecap="round"
                    aria-hidden="true"
                  >
                    <path d="M18 6 6 18M6 6l12 12" />
                  </svg>
                </button>
              </div>
              <div className="drawer-scroll">
                {mode === "answer" && answer && (
                  <AnswerPanel
                    answer={answer}
                    loading={loading}
                    entityOf={(id) => byKey.get(graph.facts[id])}
                    onSelect={select}
                    onPreview={onPreview}
                    onClose={() => onAnswerOpen(false)}
                    live={live}
                  />
                )}
                {mode === "document" && focusedDoc && (
                  <DocumentPanel
                    document={focusedDoc}
                    documents={documents}
                    graph={graph}
                    onSelect={select}
                    onPreview={onPreview}
                    onClose={() => onSelection(null)}
                  />
                )}
                {mode === "entity" && selected && (
                  <EntityPanel
                    entity={selected}
                    graph={graph}
                    documents={documents}
                    onSelect={select}
                    onFocusDocument={focusDocument}
                    onPreview={onPreview}
                  />
                )}
                {!hasDetails && (
                  <p className="muted small">
                    Click any node on the map to inspect its printed page crops, ratings, and
                    connections.
                  </p>
                )}
              </div>
            </aside>
          )}
        </div>
      </div>
    </section>
  );
}
