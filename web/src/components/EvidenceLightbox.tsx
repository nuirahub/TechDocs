import { useEffect, useRef } from "react";

export interface PreviewItem {
  imageUrl: string;
  title: string;
  subtitle: string;
  quote?: string | null;
  pdfUrl?: string;
}

interface Props {
  item: PreviewItem | null;
  onClose: () => void;
}

const FOCUSABLE = 'a[href], button:not([disabled]), [tabindex]:not([tabindex="-1"])';

export default function EvidenceLightbox({ item, onClose }: Props) {
  const dialog = useRef<HTMLDivElement>(null);
  const closeButton = useRef<HTMLButtonElement>(null);
  const open = Boolean(item);

  // A modal dialog: focus moves into it, Tab stays inside, and on close focus returns to the
  // element that opened it (the clicked crop).
  useEffect(() => {
    if (!open) return;
    const opener = document.activeElement as HTMLElement | null;
    closeButton.current?.focus();
    return () => opener?.focus?.();
  }, [open]);

  useEffect(() => {
    if (!open) return;
    const onKey = (e: KeyboardEvent) => {
      if (e.key === "Escape") {
        onClose();
        return;
      }
      if (e.key !== "Tab" || !dialog.current) return;
      const focusable = [...dialog.current.querySelectorAll<HTMLElement>(FOCUSABLE)];
      if (!focusable.length) return;
      const first = focusable[0];
      const last = focusable[focusable.length - 1];
      const inside = dialog.current.contains(document.activeElement);
      if (e.shiftKey && (document.activeElement === first || !inside)) {
        e.preventDefault();
        last.focus();
      } else if (!e.shiftKey && (document.activeElement === last || !inside)) {
        e.preventDefault();
        first.focus();
      }
    };
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  }, [open, onClose]);

  if (!item) return null;

  return (
    <div
      className="lightbox-backdrop"
      role="dialog"
      aria-modal="true"
      aria-label={`Source preview: ${item.title}`}
      onClick={onClose}
    >
      <div ref={dialog} className="lightbox-dialog" onClick={(e) => e.stopPropagation()}>
        <header className="lightbox-head">
          <div className="lightbox-meta">
            <strong>{item.title}</strong>
            <span className="muted mono small">{item.subtitle}</span>
          </div>
          <div className="lightbox-actions">
            {item.pdfUrl && (
              <a
                className="secondary small"
                href={item.pdfUrl}
                target="_blank"
                rel="noreferrer"
              >
                Open PDF ↗
              </a>
            )}
            <button
              ref={closeButton}
              type="button"
              className="icon-btn"
              onClick={onClose}
              aria-label="Close preview"
              title="Close (Esc)"
            >
              <svg width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2.2" strokeLinecap="round" aria-hidden="true">
                <path d="M18 6 6 18M6 6l12 12" />
              </svg>
            </button>
          </div>
        </header>
        <div className="lightbox-body">
          <img src={item.imageUrl} alt={`${item.title} — ${item.subtitle}`} />
        </div>
        {item.quote && (
          <footer className="lightbox-foot">
            <span className="muted small">Matched text:</span>{" "}
            <code className="small">“{item.quote}”</code>
          </footer>
        )}
      </div>
    </div>
  );
}
