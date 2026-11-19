// The pool's arithmetic in floating point, for drawing. Nothing here decides anything:
// every figure that matters is read from the contract.

const LOG_TICK = Math.log(1.0001);
const TWO_96 = 2 ** 96;

export const sqrtAt = (tick: number) => Math.exp((LOG_TICK * tick) / 2);
export const tickAt = (sqrt: number) => Math.floor((2 * Math.log(sqrt)) / LOG_TICK);
export const fromX96 = (x: bigint) => Number(x) / TWO_96;
export const toX96 = (sqrt: number) => BigInt(Math.floor(sqrt * 2 ** 52)) << 44n;
export const align = (tick: number, spacing = 10) => Math.floor(tick / spacing) * spacing;

export type Position = { lower: number; upper: number; liquidity: bigint };

/// Both tokens a position holds with the pool at a sqrt price, in raw units.
export function amounts(p: Position, sqrt: number): [number, number] {
  const liquidity = Number(p.liquidity);
  if (liquidity === 0 || p.lower === p.upper) return [0, 0];
  const a = sqrtAt(p.lower);
  const b = sqrtAt(p.upper);
  if (sqrt <= a) return [liquidity * (1 / a - 1 / b), 0];
  if (sqrt >= b) return [0, liquidity * (b - a)];
  return [liquidity * (1 / sqrt - 1 / b), liquidity * (sqrt - a)];
}

/// What a set of positions is worth in token1, in raw units.
export function worth(positions: Position[], sqrt: number): number {
  let total = 0;
  for (const p of positions) {
    const [x, y] = amounts(p, sqrt);
    total += x * sqrt * sqrt + y;
  }
  return total;
}

export function compact(n: number, digits = 2): string {
  if (!Number.isFinite(n)) return "0";
  const abs = Math.abs(n);
  if (abs >= 1e9) return (n / 1e9).toFixed(digits) + "b";
  if (abs >= 1e6) return (n / 1e6).toFixed(digits) + "m";
  if (abs >= 1e4) return (n / 1e3).toFixed(1) + "k";
  if (abs >= 100) return n.toFixed(0);
  if (abs >= 1) return n.toFixed(digits);
  if (abs === 0) return "0";
  return n.toPrecision(3);
}

export function countdown(seconds: number): string {
  if (seconds <= 0) return "due";
  const d = Math.floor(seconds / 86400);
  const h = Math.floor((seconds % 86400) / 3600);
  const m = Math.floor((seconds % 3600) / 60);
  const s = Math.floor(seconds % 60);
  if (d > 0) return `${d}d ${h}h`;
  if (h > 0) return `${h}h ${String(m).padStart(2, "0")}m`;
  return `${m}m ${String(s).padStart(2, "0")}s`;
}
