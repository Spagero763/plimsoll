"use client";

import { useState } from "react";
import { AnimatePresence, motion } from "framer-motion";
import { formatUnits } from "viem";
import { useAccount, useConnect, useDisconnect, useSwitchChain } from "wagmi";
import { Clock } from "@/components/Clock";
import { Door } from "@/components/Door";
import { Feed } from "@/components/Feed";
import { Guide } from "@/components/Guide";
import { Hull } from "@/components/Hull";
import { Keeper } from "@/components/Keeper";
import { Seat } from "@/components/Seat";
import { Trader } from "@/components/Trader";
import { vaultAbi } from "@/lib/abi";
import { chain, VAULT } from "@/lib/chain";
import { compact } from "@/lib/math";
import { TxProvider, useTx } from "@/lib/tx";
import { useVault, type Vault } from "@/lib/vault";

type Ready = Extract<Vault, { ready: true }>;
const vault = { address: VAULT, abi: vaultAbi } as const;

function Logo() {
  return (
    <svg className="logo" viewBox="0 0 40 40" aria-hidden>
      <circle cx="20" cy="20" r="13" />
      <line x1="2" x2="38" y1="20" y2="20" />
    </svg>
  );
}

function Wallet() {
  const { address, chainId } = useAccount();
  const { connect, connectors } = useConnect();
  const { disconnect } = useDisconnect();
  const { switchChain } = useSwitchChain();
  const [open, setOpen] = useState(false);
  if (!address) {
    // a browser with several wallets announces each of them: ask which, rather than take whichever got there first
    const named = connectors.filter((c) => c.id !== "injected");
    const choices = named.length ? named : connectors.slice(0, 1);
    return (
      <div className="wallets">
        <button className="wallet" onClick={() => (choices.length === 1 ? connect({ connector: choices[0] }) : setOpen(!open))}>
          Connect
        </button>
        <AnimatePresence>
          {open && choices.length > 1 && (
            <motion.ul initial={{ opacity: 0, y: -6 }} animate={{ opacity: 1, y: 0 }} exit={{ opacity: 0, y: -6 }} transition={{ duration: 0.18 }}>
              {choices.map((c) => (
                <li key={c.uid}>
                  <button
                    className="ghost"
                    onClick={() => {
                      setOpen(false);
                      connect({ connector: c });
                    }}
                  >
                    {c.icon && <img src={c.icon} alt="" />}
                    {c.name}
                  </button>
                </li>
              ))}
            </motion.ul>
          )}
        </AnimatePresence>
      </div>
    );
  }
  if (chainId !== chain.id) {
    return (
      <button className="wallet warn" onClick={() => switchChain({ chainId: chain.id })}>
        Switch to {chain.name}
      </button>
    );
  }
  return (
    <button className="wallet" onClick={() => disconnect()}>
      {address.slice(0, 6)}…{address.slice(-4)}
    </button>
  );
}

function Dock() {
  const { state, clear } = useTx();
  return (
    <AnimatePresence>
      {state.status !== "idle" && (
        <motion.div
          className={`dock ${state.status}`}
          initial={{ y: 40, opacity: 0 }}
          animate={{ y: 0, opacity: 1 }}
          exit={{ y: 40, opacity: 0 }}
          onClick={state.status === "pending" ? undefined : clear}
        >
          <strong>{state.label}</strong>
          <span>
            {state.status === "pending" && "waiting for the chain…"}
            {state.status === "done" && "done"}
            {state.status === "failed" && state.note}
          </span>
          {state.hash && chain.blockExplorers && (
            <a href={`${chain.blockExplorers.default.url}/tx/${state.hash}`} target="_blank" rel="noreferrer">
              view
            </a>
          )}
        </motion.div>
      )}
    </AnimatePresence>
  );
}

function Everyone({ v }: { v: Ready }) {
  const { send } = useTx();
  const due = v.now >= v.deadline;
  return (
    <section className="card everyone">
      <header>
        <span className="eyebrow">anyone</span>
        <h3>Keep the vault on time</h3>
      </header>
      <div className="row">
        <button className={due ? "" : "ghost"} onClick={() => send("Close the epoch", { ...vault, functionName: "poke" })}>
          {due ? "Close the epoch" : "Poke"}
        </button>
        <button className="ghost" disabled={v.rested} onClick={() => send("Rest the vault", { ...vault, functionName: "rest" })}>
          Rest
        </button>
      </div>
      <p className="note">The close is accounting at the mark as it stood at the deadline. It runs on the way into any call, and a keeper calls it on a timer.</p>
    </section>
  );
}

function Plain() {
  const words = [
    { term: "the line", means: "what depositors are promised: their money left alone, plus the return the manager quoted" },
    { term: "the bond", means: "the manager's own money, locked in the vault. It pays depositors whatever the vault ends short" },
    { term: "the mark", means: "the price everything is settled at. It follows the pool slowly, so nobody can push it for a moment" },
  ];
  return (
    <div className="plain">
      <p>
        You put two tokens in. A manager promises you a return for running them, and locks up their own money as a guarantee. If the vault ends below
        the promise, that money pays you the difference. If it ends above, the manager keeps the extra.
      </p>
      <dl>
        {words.map((w) => (
          <div key={w.term}>
            <dt>{w.term}</dt>
            <dd>{w.means}</dd>
          </div>
        ))}
      </dl>
    </div>
  );
}

function Waiting({ v }: { v: Ready }) {
  const { send } = useTx();
  if (v.owed[0] === 0n && v.owed[1] === 0n) return null;
  return (
    <motion.section className="card waiting" initial={{ opacity: 0, y: 10 }} animate={{ opacity: 1, y: 0 }}>
      <header>
        <span className="eyebrow">waiting for you</span>
        <h3>
          {compact(Number(formatUnits(v.owed[1], v.token1.decimals)))} <small>{v.token1.symbol}</small>
        </h3>
      </header>
      <p className="note">
        {v.owed[0] > 0n ? `And ${compact(Number(formatUnits(v.owed[0], v.token0.decimals)), 4)} ${v.token0.symbol}. ` : ""}
        The vault holds this in your name: a bond that came back, what a close set aside for you as manager, or the part of a deposit that did not fit.
      </p>
      <button onClick={() => send("Collect", { ...vault, functionName: "withdraw" })}>Collect</button>
    </motion.section>
  );
}

function Board({ v }: { v: Ready }) {
  const gap = v.worth - v.owedLine;
  const stats = [
    { label: "vault, at the mark", value: `${compact(v.worth)}`, unit: v.token1.symbol },
    v.seated
      ? Math.abs(gap) < 0.005
        ? { label: "on the line", value: "0", unit: v.token1.symbol }
        : { label: gap >= 0 ? "over the line" : "under the line", value: compact(Math.abs(gap)), unit: v.token1.symbol, tone: gap >= 0 ? "over" : "short" }
      : { label: "the line", value: "none", unit: "seat empty" },
    { label: "the mark", value: compact(v.markPrice), unit: `${v.token1.symbol} per ${v.token0.symbol}` },
    { label: "waiting to join", value: String(v.queue.length), unit: v.queue.length === 1 ? "deposit" : "deposits" },
  ];
  return (
    <>
      <section className="hero">
        <motion.h1 initial={{ opacity: 0, y: 14 }} animate={{ opacity: 1, y: 0 }} transition={{ duration: 0.6 }}>
          The manager owes a line.
          <br />
          <em>The bond covers it at every price.</em>
        </motion.h1>
        <Plain />
        <div className="stats">
          {stats.map((s, i) => (
            <motion.div key={s.label} initial={{ opacity: 0, y: 10 }} animate={{ opacity: 1, y: 0 }} transition={{ delay: 0.1 + i * 0.07 }}>
              <span className="eyebrow">{s.label}</span>
              <strong className={`mono ${s.tone ?? ""}`}>{s.value}</strong>
              <small>{s.unit}</small>
            </motion.div>
          ))}
        </div>
      </section>

      <Guide v={v} />

      <main className="grid">
        <div className="wide">
          <Hull v={v} />
          <Clock v={v} />
          <Feed v={v} />
        </div>
        <div className="side">
          <Waiting v={v} />
          <Door v={v} />
          <Seat v={v} />
          <Trader v={v} />
          <Everyone v={v} />
          <Keeper />
        </div>
      </main>
    </>
  );
}

export default function Page() {
  const v = useVault();
  return (
    <TxProvider after={v.ready ? v.refresh : undefined}>
      <div className="shell">
        <nav>
          <div className="brand">
            <Logo />
            <span>Plimsoll</span>
          </div>
          <div className="right">
            <span className="chain">{chain.name}</span>
            <Wallet />
          </div>
        </nav>
        {v.ready ? (
          <Board v={v} />
        ) : (
          <section className="hero">
            <h1>
              The manager owes a line.
              <br />
              <em>The bond covers it at every price.</em>
            </h1>
            <p className="note">{v.error ? "No vault answers at the configured address on this network." : "Reading the vault…"}</p>
          </section>
        )}
        <footer>
          <span>
            Vault and hook <code>{VAULT}</code>
          </span>
          <span>Never swaps. Every move is tokens taken out of positions and put back into others.</span>
        </footer>
      </div>
      <Dock />
    </TxProvider>
  );
}
