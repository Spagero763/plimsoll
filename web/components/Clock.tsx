"use client";

import { motion } from "framer-motion";
import { countdown } from "@/lib/math";
import type { Vault } from "@/lib/vault";

type Ready = Extract<Vault, { ready: true }>;

/// One epoch laid out: open, the incumbent's last word, the lock, the deadline.
export function Clock({ v }: { v: Ready }) {
  const { epoch, lock } = v.terms;
  const start = v.deadline - epoch;
  const left = v.deadline - v.now;
  const done = Math.min(1, Math.max(0, (v.now - start) / epoch));
  const settled = 1 - (2 * lock) / epoch;
  const locked = 1 - lock / epoch;
  const phase =
    left <= 0 ? "close due" : v.locked ? "locked: only exits" : left <= 2 * lock ? "incumbent frozen, bids open" : "open";

  return (
    <div className="clock">
      <div className="clock-head">
        <div>
          <span className="eyebrow">this epoch</span>
          <strong>{phase}</strong>
        </div>
        <div className="right">
          <span className="eyebrow">{left > 0 ? "deadline in" : "deadline passed"}</span>
          <strong className="mono">{countdown(Math.abs(left))}</strong>
        </div>
      </div>
      <div className="track">
        <div className="zone settled" style={{ left: `${settled * 100}%`, width: `${(locked - settled) * 100}%` }} />
        <div className="zone lock" style={{ left: `${locked * 100}%`, width: `${(1 - locked) * 100}%` }} />
        <motion.div className="hand" initial={false} animate={{ left: `${done * 100}%` }} transition={{ type: "spring", stiffness: 60, damping: 20 }} />
      </div>
      <div className="track-labels">
        <span>open</span>
        <span style={{ left: `${settled * 100}%` }}>incumbent&apos;s last word</span>
        <span style={{ left: `${locked * 100}%` }}>lock</span>
      </div>
      <p className="note">
        {v.rested
          ? "The vault has come to rest for this epoch."
          : "The vault has not rested since the last close. Anyone can rest it once the pool price sits at the mark."}
      </p>
    </div>
  );
}
