import { useCallback, useEffect, useRef, useState } from "react";
import {
  type Answer,
  api,
  type DocumentInfo,
  documentTitle,
  type EntityGraph,
  type Evaluation,
} from "./api";
import AccuracySection from "./components/AccuracySection";
import DocumentsSection from "./components/DocumentsSection";
import EvidenceLightbox, { type PreviewItem } from "./components/EvidenceLightbox";
import HeroAskSection from "./components/HeroAskSection";
import MapWorkspace, { type Selection } from "./components/MapWorkspace";
import PipelineSection from "./components/PipelineSection";
import PortalHomeLink from "./components/PortalHomeLink";
import { orderSamples } from "./samples";
import StatusPage, { OVERALL_LABEL, overallOf, POLL_SECONDS, type Probe } from "./pages/StatusPage";

const REPO_URL = "https://github.com/nuirahub/techdocs";
const THEME_KEY = "techdocs-theme";

export const SECTIONS = [
  { id: "ask", label: "Ask" },
  { id: "map", label: "Map" },
  { id: "how", label: "How it works" },
  { id: "documents", label: "Documents" },
  { id: "accuracy", label: "Accuracy" },
] as const;

export type SectionId = (typeof SECTIONS)[number]["id"];
type Theme = "light" | "dark";

interface Route {
  view: "home" | "status";
  section: SectionId | null;
}

const SECTION_ALIASES: Record<string, SectionId> = {
  ask: "ask",
  graph: "map",
  map: "map",
  documents: "documents",
  accuracy: "accuracy",
  how: "how",
};

function parseHash(): Route {
  const raw = window.location.hash.replace(/^#\/?/, "").toLowerCase();
  if (raw === "status") return { view: "status", section: null };
  return { view: "home", section: SECTION_ALIASES[raw] ?? null };
}

function initialTheme(): Theme {
  try {
    const saved = window.localStorage.getItem(THEME_KEY);
    if (saved === "light" || saved === "dark") return saved;
  } catch {
    // Ignore storage errors in restricted environments.
  }
  return window.matchMedia?.("(prefers-color-scheme: dark)").matches ? "dark" : "light";
}

export default function App() {
  const [route, setRoute] = useState<Route>(parseHash);
  const [activeSection, setActiveSection] = useState<SectionId>(
    () => parseHash().section ?? "ask",
  );
  const [theme, setTheme] = useState<Theme>(initialTheme);

  const [probe, setProbe] = useState<Probe>({
    status: null,
    reachable: null,
    latencyMs: null,
    at: null,
  });
  // A status check starts on mount, so the page opens checking.
  const [checking, setChecking] = useState(true);
  const reachable = useRef<boolean | null>(null);

  const [model, setModel] = useState<string | null>(null);
  // The LLM provider: "recorded" replays saved answers; anything else calls a live model.
  const [llm, setLlm] = useState<string | null>(null);
  const [documents, setDocuments] = useState<DocumentInfo[]>([]);
  const [graph, setGraph] = useState<EntityGraph | null>(null);
  const [evaluation, setEvaluation] = useState<Evaluation | null>(null);
  const [selection, setSelection] = useState<Selection>(null);

  // Shared Q&A state (used by HeroAskSection and Fullscreen MapWorkspace)
  const [questions, setQuestions] = useState<string[]>([]);
  // What is typed in the question field; it empties once a question is sent, like a chat.
  const [question, setQuestion] = useState("");
  // The question being answered right now, shown in the chat until its answer arrives.
  const [asking, setAsking] = useState<string | null>(null);
  const [answer, setAnswer] = useState<Answer | null>(null);
  const [answerOpen, setAnswerOpen] = useState(false);
  const [answerLoading, setAnswerLoading] = useState(false);
  const [answerError, setAnswerError] = useState<string | null>(null);
  const preloaded = useRef(false);

  // Global PDF crop / page lightbox
  const [preview, setPreview] = useState<PreviewItem | null>(null);

  // Apply theme to <html>
  useEffect(() => {
    document.documentElement.dataset.theme = theme;
  }, [theme]);

  const toggleTheme = () => {
    setTheme((prev) => {
      const next: Theme = prev === "dark" ? "light" : "dark";
      try {
        window.localStorage.setItem(THEME_KEY, next);
      } catch {
        // Ignore storage errors.
      }
      return next;
    });
  };

  const ask = useCallback(async (text: string) => {
    const trimmed = text.trim();
    if (!trimmed) return;
    setAsking(trimmed);
    setQuestion("");
    setAnswerLoading(true);
    setAnswerError(null);
    try {
      const result = await api.ask(trimmed);
      setAnswer(result);
      // The map follows the conversation: it highlights where the new answer comes from.
      setAnswerOpen(true);
    } catch (e) {
      setAnswerError(e instanceof Error ? e.message : String(e));
      // Give the question back, so it can be sent again.
      setQuestion(trimmed);
    } finally {
      setAsking(null);
      setAnswerLoading(false);
    }
  }, []);

  const load = useCallback(() => {
    api
      .health()
      .then((h) => {
        setModel(h.model);
        setLlm(h.llm);
      })
      .catch(() => setModel(null));
    api
      .documents()
      .then((list) =>
        setDocuments([...list].sort((a, b) => documentTitle(a).localeCompare(documentTitle(b)))),
      )
      .catch(() => setDocuments([]));
    api.graph().then(setGraph).catch(() => setGraph(null));
    api.evaluation().then(setEvaluation).catch(() => setEvaluation(null));
    api.questions().then((list) => setQuestions(orderSamples(list))).catch(() => setQuestions([]));
  }, []);

  // Preload the first sample question so the demo opens on an answer with its evidence. Only
  // when answers are replayed: with a live model it would be a paid call on every page load.
  useEffect(() => {
    if (preloaded.current || llm !== "recorded" || questions.length === 0) return;
    preloaded.current = true;
    void ask(questions[0]);
  }, [llm, questions, ask]);

  // Poll /api/status for the topbar indicator and the Status technical subpage.
  // State is set only in the callbacks, when the response arrives, so the effect that starts
  // the first probe does not render twice.
  const probeStatus = useCallback(() => {
    const started = performance.now();
    return api
      .status()
      .then(
        (status) => {
          const latencyMs = Math.round(performance.now() - started);
          if (reachable.current === false) load();
          reachable.current = true;
          setProbe({ status, reachable: true, latencyMs, at: new Date() });
        },
        () => {
          reachable.current = false;
          setProbe((before) => ({ ...before, reachable: false, latencyMs: null, at: new Date() }));
        },
      )
      .finally(() => setChecking(false));
  }, [load]);

  const check = useCallback(() => {
    setChecking(true);
    return probeStatus();
  }, [probeStatus]);

  useEffect(() => {
    load();
    void probeStatus();
    const timer = window.setInterval(() => void check(), POLL_SECONDS * 1000);
    return () => window.clearInterval(timer);
  }, [load, probeStatus, check]);

  // Listen to hash changes for backwards-compatible links (#/documents, #/accuracy, #/how, #/status).
  useEffect(() => {
    const onHash = () => {
      const next = parseHash();
      setRoute(next);
      if (next.section) setActiveSection(next.section);
    };
    window.addEventListener("hashchange", onHash);
    return () => window.removeEventListener("hashchange", onHash);
  }, []);

  // Scroll to target section when navigating via hash or returning from Status.
  useEffect(() => {
    if (route.view === "status") {
      window.scrollTo({ top: 0, behavior: "instant" });
      return;
    }
    if (!route.section) return;
    const id = route.section;
    window.requestAnimationFrame(() => {
      const el = document.getElementById(id);
      if (el) el.scrollIntoView({ behavior: "smooth", block: "start" });
    });
  }, [route]);

  // Scroll-spy: the active link is the last section whose top has passed a line a third of the
  // way down the window; at the bottom of the page it is the last section, however short.
  // Computed from positions on every scroll (five reads), so a jump lands on the right link too.
  useEffect(() => {
    if (route.view !== "home") return;
    const update = () => {
      const line = window.innerHeight * 0.33;
      let current: SectionId = SECTIONS[0].id;
      for (const s of SECTIONS) {
        const el = document.getElementById(s.id);
        if (el && el.getBoundingClientRect().top <= line) current = s.id;
      }
      const atBottom =
        window.innerHeight + window.scrollY >= document.documentElement.scrollHeight - 4;
      setActiveSection(atBottom ? SECTIONS[SECTIONS.length - 1].id : current);
    };
    update();
    window.addEventListener("scroll", update, { passive: true });
    window.addEventListener("resize", update);
    return () => {
      window.removeEventListener("scroll", update);
      window.removeEventListener("resize", update);
    };
  }, [route.view, graph, evaluation]);

  const scrollToSection = useCallback((id: string) => {
    const section = SECTION_ALIASES[id] ?? "ask";
    setActiveSection(section);
    if (window.location.hash === `#/${section}` || window.location.hash === `#${section}`) {
      const el = document.getElementById(section);
      if (el) el.scrollIntoView({ behavior: "smooth", block: "start" });
    } else {
      window.location.hash = `#/${section}`;
    }
  }, []);

  const showOnMap = useCallback(
    (next: Selection) => {
      setAnswerOpen(false);
      setSelection(next);
      scrollToSection("map");
    },
    [scrollToSection],
  );

  const showSourcesOnMap = useCallback(() => {
    setAnswerOpen(true);
    scrollToSection("map");
  }, [scrollToSection]);

  const overall = overallOf(probe);
  const live = llm !== null && llm !== "recorded";

  return (
    <div className="app-shell">
      {/* A thin row above the header, back to the main site; it scrolls away, the header stays. */}
      <PortalHomeLink />

      <header className="topbar glass">
        <div className="topbar-inner">
          <a
            className="brand"
            href="#/ask"
            onClick={(e) => {
              if (route.view === "home") {
                e.preventDefault();
                window.scrollTo({ top: 0, behavior: "smooth" });
                setActiveSection("ask");
              }
            }}
          >
            <img src="/favicon.svg" alt="" width={26} height={26} />
            <span>TechDocs</span>
          </a>

          <nav aria-label="Page sections">
            <ul className="nav">
              {SECTIONS.map((s) => (
                <li key={s.id}>
                  <a
                    href={`#/${s.id}`}
                    aria-current={route.view === "home" && activeSection === s.id ? "location" : undefined}
                    onClick={(e) => {
                      if (route.view === "home") {
                        e.preventDefault();
                        scrollToSection(s.id);
                      }
                    }}
                  >
                    {s.label}
                  </a>
                </li>
              ))}
            </ul>
          </nav>

          <span className="grow" />

          <div className="topbar-right">
            {/* The status shows here only when something needs attention (and on the status
                page itself); when all works, the footer links to it. */}
            {(overall === "warn" || overall === "down" || route.view === "status") && (
              <a
                className={`status-link ${overall}${route.view === "status" ? " current" : ""}`}
                href="#/status"
                aria-current={route.view === "status" ? "page" : undefined}
                title="Open the technical status page: live checks, latency, and offline replay state"
              >
                <span className={`dot ${overall}`} aria-hidden="true" />
                <span>{probe.reachable === false ? "API down" : OVERALL_LABEL[overall]}</span>
              </a>
            )}

            <button
              type="button"
              className="icon-btn"
              onClick={toggleTheme}
              aria-label={`Switch to ${theme === "dark" ? "light" : "dark"} theme`}
              title={`Switch to ${theme === "dark" ? "light" : "dark"} mode`}
            >
              {theme === "dark" ? (
                <svg width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round" aria-hidden="true">
                  <circle cx="12" cy="12" r="4" />
                  <path d="M12 2v2m0 16v2M4.93 4.93l1.41 1.41m11.32 11.32 1.41 1.41M2 12h2m16 0h2M4.93 19.07l1.41-1.41m11.32-11.32 1.41-1.41" />
                </svg>
              ) : (
                <svg width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round" aria-hidden="true">
                  <path d="M21 12.79A9 9 0 1 1 11.21 3 7 7 0 0 0 21 12.79z" />
                </svg>
              )}
            </button>

            <a className="secondary small" href={REPO_URL} target="_blank" rel="noreferrer">
              GitHub ↗
            </a>
          </div>
        </div>
      </header>

      {probe.reachable === false && (
        <div className="container">
          <p className="banner" role="alert">
            The API is not reachable. In development, start it next to <code>npm run dev</code> with{" "}
            <code>python -m techdocs api</code>; or build the page and run{" "}
            <code>python -m techdocs demo</code>, which serves both.
          </p>
        </div>
      )}

      <main>
        {route.view === "status" ? (
          <StatusPage probe={probe} checking={checking} onRefresh={() => void check()} />
        ) : (
          <>
            <HeroAskSection
              live={live}
              model={model}
              graph={graph}
              documents={documents}
              questions={questions}
              question={question}
              asking={asking}
              onQuestionChange={setQuestion}
              answer={answer}
              loading={answerLoading}
              error={answerError}
              onAsk={(q) => void ask(q)}
              onShowSourcesOnMap={showSourcesOnMap}
              onSelectEntity={(key) => showOnMap({ kind: "entity", key })}
              onJumpToSection={scrollToSection}
              onPreview={setPreview}
            />

            <MapWorkspace
              live={live}
              graph={graph}
              documents={documents}
              selection={selection}
              onSelection={setSelection}
              questions={questions}
              question={question}
              onQuestionChange={setQuestion}
              answer={answer}
              answerOpen={answerOpen}
              onAnswerOpen={setAnswerOpen}
              loading={answerLoading}
              onAsk={(q) => void ask(q)}
              onPreview={setPreview}
              lightboxOpen={Boolean(preview)}
            />

            <PipelineSection />

            <DocumentsSection
              documents={documents}
              graph={graph}
              onShowOnMap={showOnMap}
              onPreview={setPreview}
            />

            <AccuracySection evaluation={evaluation} />

            <footer className="site-footer">
              <div className="container footer-inner">
                <span className="muted small">
                  TechDocs · reference demo on synthetic engineering PDFs
                </span>
                <div className="footer-links">
                  <a href="#/status" className="link-button small">
                    System status
                  </a>
                  <a href={REPO_URL} target="_blank" rel="noreferrer" className="link-button small">
                    Source code ↗
                  </a>
                </div>
              </div>
            </footer>
          </>
        )}
      </main>

      <EvidenceLightbox item={preview} onClose={() => setPreview(null)} />
    </div>
  );
}
