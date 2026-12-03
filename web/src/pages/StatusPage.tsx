import type { Check, CheckState, Status } from "../api";

/** One poll of /api/status, as the browser saw it. */
export interface Probe {
  status: Status | null;
  // null until the first answer (or failure).
  reachable: boolean | null;
  latencyMs: number | null;
  at: Date | null;
}

export type Overall = "ok" | "warn" | "down" | "unknown";

export const POLL_SECONDS = 30;

export function overallOf(probe: Probe): Overall {
  if (probe.reachable === null) return "unknown";
  if (!probe.reachable || !probe.status) return "down";
  return probe.status.state;
}

export const OVERALL_LABEL: Record<Overall, string> = {
  ok: "All working",
  warn: "Working, with warnings",
  down: "Something is down",
  unknown: "Checking…",
};

const STATE_LABEL: Record<CheckState, string> = {
  live: "Live",
  replay: "Offline · replay",
  off: "Off",
  warn: "Attention",
  down: "Down",
};

const STATE_MEANING: Record<CheckState, string> = {
  live: "works now, with what it needs",
  replay: "works without a network, from saved results",
  off: "switched off on purpose",
  warn: "works, but something is missing",
  down: "does not work",
};

const GROUPS: { id: Check["group"]; title: string }[] = [
  { id: "service", title: "Service" },
  { id: "model", title: "Model and answers" },
  { id: "pipeline", title: "Document pipeline" },
];

function headline(probe: Probe, checks: Check[]): { title: string; text: string } {
  if (probe.reachable === null) return { title: "Checking…", text: "Asking the API for its state." };
  if (!probe.reachable || !probe.status) {
    return {
      title: "The API is not answering",
      text: "The page loaded, but the server behind it does not respond, so nothing below can be checked.",
    };
  }
  const count = (state: CheckState) => checks.filter((c) => c.state === state).length;
  const mode = probe.status.read_only
    ? "This is the read-only demo: answers are replayed and no network calls are made."
    : "This is the full API: documents can be added.";
  if (probe.status.state === "down") {
    return { title: `${count("down")} part(s) down`, text: `See the red rows below. ${mode}` };
  }
  if (probe.status.state === "warn") {
    return {
      title: `Working, ${count("warn")} warning(s)`,
      text: `The site answers; the amber rows say what is missing. ${mode}`,
    };
  }
  return {
    title: "Everything works",
    text: `${count("live")} parts live, ${count("replay")} offline from saved results, ${count("off")} off on purpose. ${mode}`,
  };
}

interface Props {
  probe: Probe;
  checking: boolean;
  onRefresh: () => void;
}

export default function StatusPage({ probe, checking, onRefresh }: Props) {
  // The API itself is checked by the browser: the server cannot report that it is unreachable.
  const api: Check = {
    key: "api",
    group: "service",
    name: "HTTP API",
    state: probe.reachable === false ? "down" : "live",
    detail:
      probe.reachable === false
        ? "no answer from /api/status"
        : `answered in ${probe.latencyMs ?? "…"} ms${probe.status ? ` · version ${probe.status.version}` : ""}`,
  };
  // While the API is down, the server's last answer is stale, so only the API row is shown.
  const checks =
    probe.reachable === null ? [] : probe.reachable ? [api, ...(probe.status?.checks ?? [])] : [api];
  const overall = overallOf(probe);
  const head = headline(probe, checks);

  return (
    <div className="container status-page">
      <div className="subpage-back">
        <a href="#/ask" className="link-button small">
          ← Back to TechDocs demo
        </a>
        <span className="muted small">Technical diagnostics</span>
      </div>
      <header className="page-head">
        <h1>System Status</h1>
        <p>
          Which parts of the system work right now, and how: live, offline from saved results, or
          switched off on purpose. Checked every {POLL_SECONDS} seconds; a check never calls the
          model.
        </p>
      </header>

      <section className={`card status-summary ${overall}`} aria-live="polite">
        <span className={`dot big ${overall}`} aria-hidden="true" />
        <div>
          <h2>{head.title}</h2>
          <p className="muted">{head.text}</p>
          {!probe.reachable && probe.reachable !== null && (
            <p className="small">
              Locally: <code>python -m techdocs demo</code> serves the page and the API together.
            </p>
          )}
        </div>
        <button type="button" className="secondary" onClick={onRefresh} disabled={checking}>
          {checking ? "Checking…" : "Check now"}
        </button>
      </section>

      <div className="status-groups">
        {GROUPS.map((group) => {
          const rows = checks.filter((c) => c.group === group.id);
          if (!rows.length) return null;
          return (
            <section key={group.id} className="card">
              <h2>{group.title}</h2>
              <ul className="checks">
                {rows.map((c) => (
                  <li key={c.key} className="check">
                    <span className={`dot ${c.state}`} aria-hidden="true" />
                    <span className="check-text">
                      <strong>{c.name}</strong>
                      <span className="muted small">{c.detail}</span>
                    </span>
                    <span className={`state-tag ${c.state}`}>{STATE_LABEL[c.state]}</span>
                  </li>
                ))}
              </ul>
            </section>
          );
        })}
      </div>

      <section className="card">
        <h2>What the labels mean</h2>
        <ul className="legend">
          {(Object.keys(STATE_LABEL) as CheckState[]).map((state) => (
            <li key={state}>
              <span className={`state-tag ${state}`}>{STATE_LABEL[state]}</span>
              <span className="small">{STATE_MEANING[state]}</span>
            </li>
          ))}
        </ul>
      </section>
    </div>
  );
}
