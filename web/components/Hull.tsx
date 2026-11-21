"use client";

import { useMemo, useState } from "react";
import { motion } from "framer-motion";
import { compact, sqrtAt } from "@/lib/math";
import type { Vault } from "@/lib/vault";

const W = 960;
const H = 430;
const PAD = { left: 64, right: 24, top: 28, bottom: 44 };

type Ready = Extract<Vault, { ready: true }>;

/// The line against the book at every price: what depositors are owed and what the vault
/// would be worth. Where the book is under the line the bond pays, where it is over the
/// manager keeps the difference.
export function Hull({ v }: { v: Ready }) {
  const [hover, setHover] = useState<number | null>(null);

  const g = useMemo(() => {
    const pts = v.points.filter((p) => p.book > 0 || p.line > 0);
    if (pts.length < 2) return null;
    const xs = pts.map((p) => p.price);
    const ys = pts.flatMap((p) => (v.seated ? [p.book, p.line] : [p.book]));
    const x0 = Math.min(...xs);
    const x1 = Math.max(...xs);
    const lo = Math.min(...ys);
    const hi = Math.max(...ys);
    const y0 = lo - (hi - lo) * 0.12;
    const y1 = hi + (hi - lo) * 0.1;
    const x = (price: number) => PAD.left + ((price - x0) / (x1 - x0)) * (W - PAD.left - PAD.right);
    const y = (value: number) => H - PAD.bottom - ((value - y0) / (y1 - y0 || 1)) * (H - PAD.top - PAD.bottom);
    const path = (pick: (p: (typeof pts)[number]) => number) =>
      pts.map((p, i) => `${i ? "L" : "M"}${x(p.price).toFixed(1)},${y(pick(p)).toFixed(1)}`).join(" ");
    const bands = v.seated
      ? pts.slice(1).map((p, i) => {
          const q = pts[i];
          const short = (p.book + q.book) / 2 < (p.line + q.line) / 2;
          return {
            d: `M${x(q.price)},${y(q.book)} L${x(p.price)},${y(p.book)} L${x(p.price)},${y(p.line)} L${x(q.price)},${y(q.line)} Z`,
            short,
          };
        })
      : [];
    const price = (tick: number) => sqrtAt(tick) ** 2 * v.scale;
    return { pts, x, y, x0, x1, y0, y1, book: path((p) => p.book), line: path((p) => p.line), bands, price };
  }, [v.points, v.seated, v.scale]);

  if (!g) {
    return (
      <div className="hull empty">
        <p>No deposits yet. The first to join bring both tokens in balance around the mark, and the chart appears at the close.</p>
      </div>
    );
  }

  const at = hover === null ? null : g.pts[hover];
  const managed = v.legs[0].liquidity > 0n ? v.legs[0] : null;
  const moved = managed && (managed.lower !== v.frame.lower || managed.upper !== v.frame.upper);
  const ticks = [0, 0.25, 0.5, 0.75, 1].map((t) => g.y0 + (g.y1 - g.y0) * (0.08 + 0.84 * t));

  return (
    <div className="hull">
      <svg
        viewBox={`0 0 ${W} ${H}`}
        onMouseLeave={() => setHover(null)}
        onMouseMove={(e) => {
          const box = e.currentTarget.getBoundingClientRect();
          const px = ((e.clientX - box.left) / box.width) * W;
          let best = 0;
          g.pts.forEach((p, i) => {
            if (Math.abs(g.x(p.price) - px) < Math.abs(g.x(g.pts[best].price) - px)) best = i;
          });
          setHover(best);
        }}
      >
        {ticks.map((t) => (
          <g key={t}>
            <line className="grid" x1={PAD.left} x2={W - PAD.right} y1={g.y(t)} y2={g.y(t)} />
            <text className="axis" x={PAD.left - 10} y={g.y(t) + 4} textAnchor="end">
              {compact(t)}
            </text>
          </g>
        ))}

        {moved && managed && (
          <rect
            className="range"
            x={g.x(Math.max(g.price(managed.lower), g.x0))}
            width={Math.max(0, g.x(Math.min(g.price(managed.upper), g.x1)) - g.x(Math.max(g.price(managed.lower), g.x0)))}
            y={PAD.top}
            height={H - PAD.top - PAD.bottom}
          />
        )}

        {[v.frame.lower, v.frame.upper].map((tick) =>
          tick !== 0 || v.frame.upper !== 0 ? (
            <line
              key={tick}
              className="edge"
              x1={g.x(Math.min(Math.max(g.price(tick), g.x0), g.x1))}
              x2={g.x(Math.min(Math.max(g.price(tick), g.x0), g.x1))}
              y1={PAD.top}
              y2={H - PAD.bottom}
            />
          ) : null,
        )}

        {g.bands.map((b, i) => (
          <path key={i} d={b.d} className={b.short ? "band short" : "band over"} />
        ))}

        <path className="book draw" pathLength={1} d={g.book} />
        {v.seated && <path className="line draw late" pathLength={1} d={g.line} />}

        <motion.g initial={false} animate={{ x: g.x(Math.min(Math.max(v.markPrice, g.x0), g.x1)) }} transition={{ type: "spring", stiffness: 90, damping: 18 }}>
          <line className="mark" y1={PAD.top - 6} y2={H - PAD.bottom} />
          <circle className="mark-dot" cy={PAD.top - 6} r={7} />
          <line className="mark-bar" x1={-11} x2={11} y1={PAD.top - 6} y2={PAD.top - 6} />
        </motion.g>

        {at && (
          <g>
            <line className="probe" x1={g.x(at.price)} x2={g.x(at.price)} y1={PAD.top} y2={H - PAD.bottom} />
            <circle className="probe-dot book" cx={g.x(at.price)} cy={g.y(at.book)} r={4.5} />
            {v.seated && <circle className="probe-dot line" cx={g.x(at.price)} cy={g.y(at.line)} r={4.5} />}
          </g>
        )}

        {[0, 0.5, 1].map((t) => {
          const price = g.x0 + (g.x1 - g.x0) * t;
          return (
            <text key={t} className="axis" x={g.x(price)} y={H - 16} textAnchor={t === 0 ? "start" : t === 1 ? "end" : "middle"}>
              {compact(price)} {v.token1.symbol}
            </text>
          );
        })}
      </svg>

      {v.seated && <Gap v={v} g={g} hover={hover} />}

      <div className="legend">
        <span className="key book">the vault</span>
        {v.seated && <span className="key line">the line it is owed</span>}
        <span className="key mark">the mark</span>
        {moved && <span className="key range">the manager&apos;s range</span>}
        <span className="readout">
          {at ? (
            <>
              at {compact(at.price)}: holds {compact(at.book)}
              {v.seated && (
                <>
                  , owes {compact(at.line)},{" "}
                  <b className={at.book < at.line ? "short" : "over"}>
                    {at.book < at.line ? `bond pays ${compact(at.line - at.book)}` : `manager keeps ${compact(at.book - at.line)}`}
                  </b>
                </>
              )}
            </>
          ) : (
            <>move across the chart to read any price</>
          )}
        </span>
      </div>
    </div>
  );
}

const GH = 190;

/// The same two curves, one taken from the other: what the bond would pay, or the manager
/// would keep, if the epoch closed with the price there.
function Gap({
  v,
  g,
  hover,
}: {
  v: Ready;
  g: { pts: { price: number; book: number; line: number }[]; x: (price: number) => number; x0: number; x1: number };
  hover: number | null;
}) {
  const gaps = g.pts.map((p) => p.book - p.line);
  const lo = Math.min(0, ...gaps);
  const hi = Math.max(0, ...gaps);
  const span = hi - lo || 1;
  const y = (value: number) => 18 + ((hi - value) / span) * (GH - 44);
  const path = g.pts.map((p, i) => `${i ? "L" : "M"}${g.x(p.price).toFixed(1)},${y(gaps[i]).toFixed(1)}`).join(" ");
  const area = `${path} L${g.x(g.x1)},${y(0)} L${g.x(g.x0)},${y(0)} Z`;
  const worst = gaps.indexOf(Math.min(...gaps));
  return (
    <div className="gap">
      <div className="gap-head">
        <span className="eyebrow">the difference, magnified</span>
        <span className="mono">
          {lo < 0 ? (
            <>
              deepest <b className="short">{compact(-lo)}</b> at {compact(g.pts[worst].price)} · bond <b className="over">{compact(v.bond)}</b>
            </>
          ) : (
            <>the vault is over its line at every price shown</>
          )}
        </span>
      </div>
      <svg viewBox={`0 0 ${W} ${GH}`}>
        <defs>
          <clipPath id="under">
            <rect x={0} y={y(0)} width={W} height={GH} />
          </clipPath>
          <clipPath id="over">
            <rect x={0} y={0} width={W} height={y(0)} />
          </clipPath>
        </defs>
        <path d={area} className="band short" clipPath="url(#under)" />
        <path d={area} className="band over" clipPath="url(#over)" />
        <line className="zero" x1={PAD.left} x2={W - PAD.right} y1={y(0)} y2={y(0)} />
        <path d={path} className="difference" />
        <text className="axis" x={PAD.left - 10} y={y(0) + 4} textAnchor="end">
          line
        </text>
        {lo < 0 && (
          <text className="axis" x={PAD.left - 10} y={y(lo) + 4} textAnchor="end">
            -{compact(-lo)}
          </text>
        )}
        {hi > 0 && (
          <text className="axis" x={PAD.left - 10} y={y(hi) + 4} textAnchor="end">
            +{compact(hi)}
          </text>
        )}
        <line className="mark" x1={g.x(Math.min(Math.max(v.markPrice, g.x0), g.x1))} x2={g.x(Math.min(Math.max(v.markPrice, g.x0), g.x1))} y1={10} y2={GH - 20} />
        {hover !== null && <circle className="probe-dot book" cx={g.x(g.pts[hover].price)} cy={y(gaps[hover])} r={4.5} />}
      </svg>
    </div>
  );
}
