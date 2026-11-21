"use client";

import { motion } from "framer-motion";
import { countdown } from "@/lib/math";
import type { Vault } from "@/lib/vault";

type Ready = Extract<Vault, { ready: true }>;

/// Where the vault is in its cycle, and what happens next, in plain words.
export function Guide({ v }: { v: Ready }) {
  const left = v.deadline - v.now;
  // only the share minted to nobody at the start is left
  const empty = v.worth * v.unit1 <= 2 * Number(v.terms.dead);
  const waiting = v.queue.length > 0;
  const bid = v.rival.who !== "0x0000000000000000000000000000000000000000";

  let at = 3;
  let next = "";
  if (left <= 0 && (!empty || waiting || bid)) {
    at = 2;
    next = "The deadline has passed. The keeper closes the epoch within a couple of minutes, or anyone can press Close the epoch.";
  } else if (empty && !waiting) {
    at = 0;
    next = "Nothing is in the vault yet. Get test tokens and queue a deposit: it joins at the next close.";
  } else if (!v.seated && !bid) {
    at = 1;
    next = "Nobody holds the seat. Anyone can bid for it: quote a yield and post a bond. The best bid takes the seat at the close.";
  } else if (empty || waiting || (bid && !v.seated)) {
    at = 2;
    next = `Waiting for the close in ${countdown(left)}. Deposits join, the best bid is seated, and the line for the next epoch is drawn.`;
  } else if (!v.rested) {
    at = 2;
    next = "The epoch has closed. The vault comes to rest as soon as the pool price sits at the mark.";
  } else {
    const gap = v.worth - v.owedLine;
    next =
      Math.abs(gap) < 0.005
        ? "The vault sits level with its line."
        : gap >= 0
        ? `The manager is ${gap.toFixed(2)} ${v.token1.symbol} ahead of the line. If the epoch closed now, that would be theirs to keep.`
        : `The vault is ${(-gap).toFixed(2)} ${v.token1.symbol} under its line. If the epoch closed now, the bond would pay that to depositors.`;
  }

  const steps = [
    { title: "Depositors join", text: "Two tokens go in and wait for the close." },
    { title: "A manager bids", text: "A quoted yield, and a bond that stands behind it." },
    { title: "The epoch closes", text: "The bond pays what the vault is short, or the manager keeps what it is over." },
    { title: "The manager works", text: "Any move the bond does not cover is refused." },
  ];

  return (
    <section className="guide">
      <ol>
        {steps.map((s, i) => (
          <li key={s.title} className={i === at ? "on" : i < at ? "done" : ""}>
            <span className="n">{i + 1}</span>
            <div>
              <strong>{s.title}</strong>
              <small>{s.text}</small>
            </div>
            {i === at && <motion.i layoutId="here" className="here" transition={{ type: "spring", stiffness: 200, damping: 24 }} />}
          </li>
        ))}
      </ol>
      <p className="next">
        <span className="eyebrow">now</span> {next}
      </p>
    </section>
  );
}
