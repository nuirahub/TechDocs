// The thin bar above the header with "PLAN / lab", the link back to the site that lists the
// hosted demos, as in the other demos. VITE_HOME_URL at build time points it elsewhere; an
// empty value removes the bar.
const HOME_URL = (import.meta.env.VITE_HOME_URL ?? "https://planai.priv.pl/").trim();

export default function PortalHomeLink({ section = "lab" }: { section?: string }) {
  if (!HOME_URL) return null;
  const label = `PLAN / ${section}, home page`;
  return (
    <div className="portal-bar">
      <div className="portal-bar-inner">
        <a className="portal-home" href={HOME_URL} rel="noopener" aria-label={label} title={label}>
          <svg
            className="portal-home-mark"
            viewBox="185 105 390 400"
            aria-hidden="true"
            focusable="false"
          >
            <g fill="none" stroke="currentColor" strokeLinecap="round" strokeLinejoin="round">
              <path
                d="M440 170 H285 A70 70 0 0 0 215 240 V405 A70 70 0 0 0 285 475 H435 A70 70 0 0 0 505 405 V265"
                strokeWidth="28"
              />
              <g strokeWidth="26">
                <path d="M280 243 H360" />
                <path d="M272 408 L318 322 L364 408 M292 386 H344" />
                <path d="M425 365 V408" />
              </g>
            </g>
            <g fill="currentColor">
              <circle cx="430" cy="250" r="20" />
              <circle cx="425" cy="320" r="14" />
              <circle cx="487" cy="130" r="12" opacity=".9" />
              <circle cx="540" cy="152" r="13" opacity=".7" />
              <circle cx="487" cy="195" r="12" opacity=".8" />
              <circle cx="555" cy="213" r="10" opacity=".5" />
              <circle cx="548" cy="262" r="9" opacity=".35" />
            </g>
          </svg>
          <span className="portal-home-word">
            PLAN<span>/ {section}</span>
          </span>
        </a>
      </div>
    </div>
  );
}
