import { type PointerEvent as ReactPointerEvent, useCallback, useEffect, useMemo, useRef, useState } from "react";
import { type Entity, humanize, type Link, typeName } from "../api";

export type NodeState = "" | "selected" | "dim" | "path" | "focus";
export type LinkState = "" | "active" | "dim" | "path";

interface Props {
  entities: Entity[];
  links: Link[];
  /** Entities that a newer model replaces; drawn dashed. */
  previous: Set<string>;
  nodeState: (key: string) => NodeState;
  linkState: (link: Link) => LinkState;
  onSelect: (key: string) => void;
  fullscreen?: boolean;
  /** Pixels on the right covered by a floating panel; the layout keeps nodes out of them. */
  insetRight?: number;
}

interface Point {
  x: number;
  y: number;
}

interface Transform {
  x: number;
  y: number;
  scale: number;
}

const MIN_SCALE = 0.55;
const MAX_SCALE = 2.6;
const clampScale = (s: number) => Math.min(Math.max(s, MIN_SCALE), MAX_SCALE);

const big = (e: Entity) => e.type === "product";
const nodeWidth = (e: Entity) => e.name.length * (big(e) ? 8.6 : 7.4) + (big(e) ? 40 : 34);
const nodeHeight = (e: Entity) => (big(e) ? 36 : 30);

/**
 * A deterministic force layout: links act as springs of a set length, entities push each
 * other away, and boxes may not overlap. No randomness, so the map looks the same on every
 * visit. Springs to a well-connected entity are weaker, so a hub does not pull its
 * neighbours into a knot.
 */
function layout(
  entities: Entity[],
  links: Link[],
  width: number,
  height: number,
  insetRight = 0,
) {
  const n = entities.length;
  if (n === 0) return new Map<string, Point>();
  const index = new Map(entities.map((e, i) => [e.key, i]));
  const edges = links
    .map((l) => [index.get(l.source), index.get(l.target)] as const)
    .filter(
      (pair): pair is readonly [number, number] => pair[0] !== undefined && pair[1] !== undefined,
    );
  const w = entities.map(nodeWidth);
  const h = entities.map(nodeHeight);
  const degree = entities.map(() => 0);
  const adjacency = entities.map(() => [] as number[]);
  edges.forEach(([a, b]) => {
    degree[a] += 1;
    degree[b] += 1;
    adjacency[a].push(b);
    adjacency[b].push(a);
  });

  // Start in breadth-first order on a spiral, so neighbours start close to each other.
  const order: number[] = [];
  const seen = new Set<number>();
  const byDegree = entities.map((_, i) => i).sort((a, b) => degree[b] - degree[a] || a - b);
  for (const start of byDegree) {
    if (seen.has(start)) continue;
    const queue = [start];
    seen.add(start);
    while (queue.length) {
      const i = queue.shift()!;
      order.push(i);
      for (const j of [...adjacency[i]].sort((a, b) => a - b)) {
        if (!seen.has(j)) {
          seen.add(j);
          queue.push(j);
        }
      }
    }
  }
  const x = new Array<number>(n).fill(0);
  const y = new Array<number>(n).fill(0);
  const vx = new Array<number>(n).fill(0);
  const vy = new Array<number>(n).fill(0);
  const golden = Math.PI * (3 - Math.sqrt(5));
  order.forEach((i, rank) => {
    const r = 40 * Math.sqrt(rank + 0.5);
    x[i] = Math.cos(rank * golden) * r;
    y[i] = Math.sin(rank * golden) * r;
  });

  const ticks = 360;
  const decay = 1 - Math.pow(0.001, 1 / ticks);
  let alpha = 1;
  for (let tick = 0; tick < ticks; tick++) {
    alpha += (0 - alpha) * decay;
    for (const [a, b] of edges) {
      const distance = 120 + (w[a] + w[b]) / 4;
      const strength = 1 / Math.min(degree[a], degree[b]);
      const bias = degree[a] / (degree[a] + degree[b]);
      const dx = x[b] + vx[b] - x[a] - vx[a] || 0.01;
      const dy = y[b] + vy[b] - y[a] - vy[a] || 0.01;
      const length = Math.hypot(dx, dy);
      const f = ((length - distance) / length) * alpha * strength;
      vx[b] -= dx * f * bias;
      vy[b] -= dy * f * bias;
      vx[a] += dx * f * (1 - bias);
      vy[a] += dy * f * (1 - bias);
    }
    for (let a = 0; a < n; a++) {
      for (let b = a + 1; b < n; b++) {
        const dx = x[b] - x[a] || 0.01;
        const dy = y[b] - y[a] || 0.01;
        const l2 = Math.max(dx * dx + dy * dy, 100);
        const f = (-1800 * alpha) / l2;
        vx[a] += dx * f;
        vy[a] += dy * f;
        vx[b] -= dx * f;
        vy[b] -= dy * f;
      }
      vx[a] -= x[a] * 0.04 * alpha;
      vy[a] -= y[a] * 0.07 * alpha;
    }
    for (let i = 0; i < n; i++) {
      vx[i] *= 0.6;
      vy[i] *= 0.6;
      x[i] += vx[i];
      y[i] += vy[i];
    }
    separate(x, y, w, h, 30, 1);
  }

  // Fit the drawing inside comfortable margins so floating controls don't obscure nodes.
  // Keep at least half the width for the map, whatever the panel covers.
  const margin = { left: 26, right: 26 + Math.min(insetRight, width / 2), top: 66, bottom: 56 };
  const left = Math.min(...x.map((v, i) => v - w[i] / 2));
  const right = Math.max(...x.map((v, i) => v + w[i] / 2));
  const top = Math.min(...y.map((v, i) => v - h[i] / 2));
  const bottom = Math.max(...y.map((v, i) => v + h[i] / 2));
  const widest = Math.max(...w);
  const tallest = Math.max(...h);
  const availW = Math.max(width - margin.left - margin.right - widest, 1);
  const availH = Math.max(height - margin.top - margin.bottom - tallest, 1);
  const sx = availW / Math.max(right - left - widest, 1);
  const sy = availH / Math.max(bottom - top - tallest, 1);
  const cx = (left + right) / 2;
  const cy = (top + bottom) / 2;
  const centerX = margin.left + (width - margin.left - margin.right) / 2;
  const centerY = margin.top + (height - margin.top - margin.bottom) / 2;
  for (let i = 0; i < n; i++) {
    x[i] = centerX + (x[i] - cx) * sx;
    y[i] = centerY + (y[i] - cy) * sy;
  }
  for (let pass = 0; pass < 60; pass++) {
    const moved = separate(x, y, w, h, 22, 1);
    for (let i = 0; i < n; i++) {
      x[i] = Math.min(Math.max(x[i], margin.left + w[i] / 2), width - margin.right - w[i] / 2);
      y[i] = Math.min(Math.max(y[i], margin.top + h[i] / 2), height - margin.bottom - h[i] / 2);
    }
    if (!moved) break;
  }
  return new Map(entities.map((e, i) => [e.key, { x: x[i], y: y[i] }]));
}

/** Push apart boxes that overlap (with `gap` around them), along the shorter way out. */
function separate(x: number[], y: number[], w: number[], h: number[], gap: number, share: number) {
  let moved = false;
  for (let a = 0; a < x.length; a++) {
    for (let b = a + 1; b < x.length; b++) {
      const ox = (w[a] + w[b]) / 2 + gap - Math.abs(x[a] - x[b]);
      const oy = (h[a] + h[b]) / 2 + gap - Math.abs(y[a] - y[b]);
      if (ox <= 0 || oy <= 0) continue;
      moved = true;
      if (ox < oy * 2.5) {
        const s = (x[a] <= x[b] ? -1 : 1) * (ox / 2) * share;
        x[a] += s;
        x[b] -= s;
      } else {
        const s = (y[a] <= y[b] ? -1 : 1) * (oy / 2) * share;
        y[a] += s;
        y[b] -= s;
      }
    }
  }
  return moved;
}

function useSize<T extends HTMLElement>() {
  const ref = useRef<T>(null);
  const [size, setSize] = useState({ width: 0, height: 0 });
  useEffect(() => {
    const element = ref.current;
    if (!element) return;
    const observer = new ResizeObserver(([entry]) =>
      setSize({
        width: Math.round(entry.contentRect.width),
        height: Math.round(entry.contentRect.height),
      }),
    );
    observer.observe(element);
    return () => observer.disconnect();
  }, []);
  return [ref, size] as const;
}

export default function SystemMap({
  entities,
  links,
  previous,
  nodeState,
  linkState,
  onSelect,
  fullscreen = false,
  insetRight = 0,
}: Props) {
  const [ref, size] = useSize<HTMLDivElement>();
  const [transform, setTransform] = useState<Transform>({ x: 0, y: 0, scale: 1 });
  const [dragging, setDragging] = useState(false);
  const dragRef = useRef<{ startX: number; startY: number; origX: number; origY: number } | null>(
    null,
  );

  // On a touch screen the inline map lets vertical swipes scroll the page (touch-action in the
  // CSS), so only sideways swipes pan it; full screen gives the map every gesture.
  const touch = useMemo(() => window.matchMedia?.("(pointer: coarse)").matches ?? false, []);

  const width = size.width;
  const height = fullscreen
    ? Math.max(size.height, 460)
    : width < 640
      ? Math.max(Math.round(width * 1.4), 520)
      : Math.min(Math.max(Math.round(width * 0.56), 540), 680);

  const positions = useMemo(
    () =>
      width > 0 ? layout(entities, links, width, height, insetRight) : new Map<string, Point>(),
    [entities, links, width, height, insetRight],
  );

  // Reset pan/zoom when fullscreen is toggled, so the nodes stay framed. Adjusted while
  // rendering rather than in an effect, so the map is not drawn first with the old view.
  const [framedFor, setFramedFor] = useState(fullscreen);
  if (framedFor !== fullscreen) {
    setFramedFor(fullscreen);
    setTransform({ x: 0, y: 0, scale: 1 });
  }

  const zoomAt = useCallback(
    (factor: number, pivotX: number, pivotY: number) => {
      setTransform((t) => {
        const nextScale = clampScale(t.scale * factor);
        if (nextScale === t.scale) return t;
        const ratio = nextScale / t.scale;
        return {
          scale: nextScale,
          x: pivotX - (pivotX - t.x) * ratio,
          y: pivotY - (pivotY - t.y) * ratio,
        };
      });
    },
    [],
  );

  // Native non-passive wheel listener: zooms directly in fullscreen, or with Ctrl/Cmd inline.
  useEffect(() => {
    const el = ref.current;
    if (!el) return;
    const onWheel = (e: WheelEvent) => {
      if (!fullscreen && !e.ctrlKey && !e.metaKey) return;
      e.preventDefault();
      const rect = el.getBoundingClientRect();
      const factor = e.deltaY < 0 ? 1.12 : 1 / 1.12;
      zoomAt(factor, e.clientX - rect.left, e.clientY - rect.top);
    };
    el.addEventListener("wheel", onWheel, { passive: false });
    return () => el.removeEventListener("wheel", onWheel);
  }, [ref, fullscreen, zoomAt]);

  const onPointerDown = (e: ReactPointerEvent<HTMLDivElement>) => {
    if (e.button !== 0) return;
    if ((e.target as HTMLElement).closest("button, a, input")) return;
    e.currentTarget.setPointerCapture(e.pointerId);
    dragRef.current = {
      startX: e.clientX,
      startY: e.clientY,
      origX: transform.x,
      origY: transform.y,
    };
    setDragging(true);
  };

  const onPointerMove = (e: ReactPointerEvent<HTMLDivElement>) => {
    const drag = dragRef.current;
    if (!drag) return;
    setTransform((t) => ({
      ...t,
      x: drag.origX + (e.clientX - drag.startX),
      y: drag.origY + (e.clientY - drag.startY),
    }));
  };

  const endDrag = () => {
    dragRef.current = null;
    setDragging(false);
  };

  const reset = () => setTransform({ x: 0, y: 0, scale: 1 });
  const zoomCenter = (factor: number) => zoomAt(factor, width / 2, height / 2);
  const isTransformed = transform.scale !== 1 || transform.x !== 0 || transform.y !== 0;

  return (
    <div
      ref={ref}
      className={`map-viewport${dragging ? " dragging" : ""}`}
      style={fullscreen ? undefined : { height }}
      onPointerDown={onPointerDown}
      onPointerMove={onPointerMove}
      onPointerUp={endDrag}
      onPointerCancel={endDrag}
    >
      {width > 0 && (
        <div
          className="map-stage"
          style={{
            width,
            height,
            transform: `translate(${transform.x}px, ${transform.y}px) scale(${transform.scale})`,
          }}
        >
          <svg width={width} height={height} aria-hidden="true">
            <defs>
              <marker
                id="map-arrow"
                viewBox="0 0 10 10"
                refX="5"
                refY="5"
                markerWidth="5"
                markerHeight="5"
                orient="auto"
              >
                <path d="M1 1 9 5 1 9z" className="map-arrow" />
              </marker>
            </defs>
            {links.map((l) => {
              const a = positions.get(l.source);
              const b = positions.get(l.target);
              if (!a || !b) return null;
              const mx = (a.x + b.x) / 2;
              const my = (a.y + b.y) / 2;
              const state = linkState(l);
              return (
                <polyline
                  key={`${l.source}-${l.type}-${l.target}`}
                  points={`${a.x},${a.y} ${mx},${my} ${b.x},${b.y}`}
                  className={`link link-${l.type}${l.documents.length > 1 ? " link-multi" : ""} ${state}`}
                />
              );
            })}
            {links.map((l) => {
              const a = positions.get(l.source);
              const b = positions.get(l.target);
              const state = linkState(l);
              if (!a || !b || state !== "path") return null;
              return (
                <text
                  key={`${l.source}-${l.type}-${l.target}-label`}
                  x={(a.x + b.x) / 2}
                  y={(a.y + b.y) / 2 - 9}
                  className="link-label"
                >
                  {humanize(l.type)}
                </text>
              );
            })}
          </svg>
          {entities.map((e) => {
            const p = positions.get(e.key);
            if (!p) return null;
            const documents = e.documents.length;
            return (
              <button
                key={e.key}
                type="button"
                className={`node node-${e.type}${previous.has(e.key) ? " node-previous" : ""} ${nodeState(e.key)}`}
                style={{ left: p.x, top: p.y }}
                onClick={() => onSelect(e.key)}
                aria-label={`${e.name}, ${typeName(e.type).toLowerCase()}, found in ${documents} document${documents === 1 ? "" : "s"}${e.conflicts.length ? ", documents disagree" : ""}`}
              >
                <i className="node-dot" aria-hidden="true" />
                {e.name}
                {documents > 1 && (
                  <span className="node-count" aria-hidden="true">
                    {documents}
                  </span>
                )}
                {e.conflicts.length > 0 && (
                  <span className="node-warn" aria-hidden="true">
                    !
                  </span>
                )}
              </button>
            );
          })}
        </div>
      )}

      <div className="map-zoom glass" role="group" aria-label="Map zoom and pan">
        <button
          type="button"
          className="zoom-btn"
          onClick={() => zoomCenter(1 / 1.2)}
          aria-label="Zoom out"
          title="Zoom out"
        >
          −
        </button>
        <span className="zoom-pct tabular">{Math.round(transform.scale * 100)}%</span>
        <button
          type="button"
          className="zoom-btn"
          onClick={() => zoomCenter(1.2)}
          aria-label="Zoom in"
          title="Zoom in"
        >
          +
        </button>
        {isTransformed && (
          <button
            type="button"
            className="zoom-btn zoom-fit"
            onClick={reset}
            title="Reset view"
          >
            Fit
          </button>
        )}
      </div>
      <span className="map-hint-badge">
        {touch
          ? fullscreen
            ? "Drag to pan · buttons to zoom"
            : "Swipe sideways to pan · Expand for the full map"
          : `Drag to pan · ${fullscreen ? "scroll to zoom" : "Ctrl + scroll to zoom"}`}
      </span>
    </div>
  );
}
