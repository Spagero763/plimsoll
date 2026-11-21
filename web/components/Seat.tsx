"use client";

import { useState } from "react";
import { motion } from "framer-motion";
import { erc20Abi, parseUnits } from "viem";
import { vaultAbi } from "@/lib/abi";
import { VAULT } from "@/lib/chain";
import { align, compact, countdown, sqrtAt, tickAt } from "@/lib/math";
import { useTx } from "@/lib/tx";
import type { Vault } from "@/lib/vault";

type Ready = Extract<Vault, { ready: true }>;
const vault = { address: VAULT, abi: vaultAbi } as const;
const short = (a: string) => `${a.slice(0, 6)}…${a.slice(-4)}`;
const pct = (wad: bigint) => (Number(wad) / 1e16).toFixed(2);
const FOREVER = 2n ** 256n - 1n;

/// What a seat has to post per unit of capital: the worst any book could do against a line
/// struck at this mark, plus a basis point.
function posts(v: Ready, quote: number) {
  const tick = tickAt(v.mark);
  const up = align(tick) + 10;
  const top = Math.ceil((tick + 1823) / 10) * 10;
  return ((1 + quote) * sqrtAt(up) * sqrtAt(top)) / (v.mark * v.mark) - 1 + 0.0001;
}

export function Seat({ v }: { v: Ready }) {
  const { send } = useTx();
  const [quote, setQuote] = useState(v.terms.epoch < 86400 ? "0.02" : "0.30");
  const [bond, setBond] = useState("");
  const [width, setWidth] = useState("3");
  const [amount, setAmount] = useState("");
  const mine = v.seated && v.wallet.address?.toLowerCase() === v.seat.holder.toLowerCase();
  // enough for the vault as it stands and for the deposits waiting to join at the close
  const base = v.seated ? Math.min(v.worth, v.owedLine) : v.worth;
  const capital = Math.max(Number(v.terms.least) / v.unit1, base + v.queuedWorth);
  const needed = posts(v, Number(quote) / 100) * capital * 1.12;
  const spare = Math.max(0, v.bond - Math.max(0, v.requirement));
  const cover = v.bond > 0 ? Math.min(1, Math.max(0, v.requirement) / v.bond) : 0;

  const approveThen = async (wanted: bigint, label: string, request: object) => {
    if (v.wallet.allowance1 < wanted) {
      const ok = await send(`Allow ${v.token1.symbol}`, {
        address: v.token1.address,
        abi: erc20Abi,
        functionName: "approve",
        args: [VAULT, FOREVER],
      });
      if (!ok) return;
    }
    await send(label, request);
  };

  const placeBid = () => {
    const posted = parseUnits(bond || needed.toFixed(v.token1.decimals > 6 ? 6 : v.token1.decimals), v.token1.decimals);
    const q = BigInt(Math.round(Number(quote) * 1e16));
    approveThen(posted, "Bid for the seat", { ...vault, functionName: "bid", args: [q, posted, FOREVER] });
  };

  const move = () => {
    // around the pool price as it is now, which the mark only follows
    const tick = tickAt(v.poolSqrt);
    const half = Math.round(Math.log(1 + Number(width) / 100) / Math.log(1.0001));
    const lower = Math.max(v.frame.lower, align(tick - half));
    const upper = Math.min(v.frame.upper, align(tick + half) + 10);
    send(`Move to ±${width}%`, { ...vault, functionName: "reposition", args: [lower, upper, 0n, 2n ** 160n - 1n] });
  };

  return (
    <section className="card seat">
      <header>
        <span className="eyebrow">the seat</span>
        <h3>{v.seated ? short(v.seat.holder) : "empty"}</h3>
      </header>

      {v.seated ? (
        <>
          <dl className="figures">
            <div>
              <dt>quote</dt>
              <dd>
                {pct(v.seat.quote)}% <small>an epoch over the vault at rest</small>
              </dd>
            </div>
            <div>
              <dt>bond</dt>
              <dd>
                {compact(v.bond)} <small>{v.token1.symbol}</small>
              </dd>
            </div>
            <div>
              <dt>the book could fall short by</dt>
              <dd>
                {compact(Math.max(0, v.requirement))} <small>at the worst price</small>
              </dd>
            </div>
          </dl>
          <div className="freeboard" title="How much of the bond the book already needs">
            <motion.div className="needed" initial={false} animate={{ width: `${cover * 100}%` }} transition={{ type: "spring", stiffness: 80, damping: 18 }} />
          </div>
          <p className="note">
            The hook refuses any move that would push the red past the end of the bar.
            {v.seat.resigned ? " The holder has resigned and leaves at the close." : ""}
            {v.seat.standing > v.seat.quote ? ` Standing quote for the next epoch: ${pct(v.seat.standing)}%.` : ""}
          </p>
        </>
      ) : (
        <p className="note">No line is owed while the seat is empty. All fees go to the holders, and the vault rests across the whole range.</p>
      )}

      {v.rival.who !== "0x0000000000000000000000000000000000000000" && (
        <p className="rival">
          Standing bid: <b>{pct(v.rival.quote)}%</b> from {short(v.rival.who)}, {compact(Number(v.rival.bond) / v.unit1)} {v.token1.symbol} posted.
        </p>
      )}

      {mine ? (
        <div className="actions">
          <label>
            concentrate to ± %
            <input value={width} onChange={(e) => setWidth(e.target.value)} inputMode="decimal" />
          </label>
          <button onClick={move} disabled={v.locked || !v.rested}>
            Move the book
          </button>
          {v.locked ? (
            <p className="hold">The book cannot move in the last stretch before a close. {countdown(v.deadline - v.now)} to go.</p>
          ) : (
            !v.rested && <p className="hold">The vault has to come to rest before the book can move. Press Rest once the pool price sits at the mark.</p>
          )}
          <label>
            bond, {v.token1.symbol} <small>({compact(spare)} spare)</small>
            <input value={amount} onChange={(e) => setAmount(e.target.value)} placeholder="0.0" inputMode="decimal" />
          </label>
          <div className="row">
            <button
              className="ghost"
              onClick={() => {
                const add = parseUnits(amount || "0", v.token1.decimals);
                approveThen(add, "Add to the bond", { ...vault, functionName: "addBond", args: [add] });
              }}
            >
              Add
            </button>
            <button className="ghost" onClick={() => send("Withdraw bond", { ...vault, functionName: "withdrawBond", args: [parseUnits(amount || "0", v.token1.decimals)] })}>
              Withdraw
            </button>
          </div>
          <div className="row">
            <button className="ghost" onClick={() => send("Raise the quote", { ...vault, functionName: "requote", args: [BigInt(Math.round(Number(quote) * 1e16))] })}>
              Requote to {quote}%
            </button>
            <button className="ghost" onClick={() => send("Resign", { ...vault, functionName: "resign" })}>
              Resign
            </button>
          </div>
        </div>
      ) : (
        <div className="actions">
          <label>
            your quote, % an epoch
            <input value={quote} onChange={(e) => setQuote(e.target.value)} inputMode="decimal" />
          </label>
          <label>
            bond, {v.token1.symbol} <small>(at least {compact(needed)})</small>
            <input value={bond} onChange={(e) => setBond(e.target.value)} placeholder={needed.toFixed(2)} inputMode="decimal" />
          </label>
          <button onClick={placeBid} disabled={v.locked}>
            Bid for the next epoch
          </button>
          {v.locked && <p className="hold">Bids are shut for the last stretch before a close. They open again in {countdown(v.deadline - v.now)}.</p>}
          <p className="note">
            The bond is what pays depositors if the vault ends under its line, so it has to cover the worst any book could do: about a tenth of the
            vault{v.queuedWorth > 0 ? ", counting the deposits waiting to join" : ""}. A bid cannot be withdrawn. It wins the seat at the close or
            comes back to you.
          </p>
        </div>
      )}
    </section>
  );
}
