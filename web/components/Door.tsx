"use client";

import { useState } from "react";
import { erc20Abi, formatUnits, parseUnits } from "viem";
import { vaultAbi } from "@/lib/abi";
import { MINTABLE, VAULT } from "@/lib/chain";
import { compact, toX96 } from "@/lib/math";
import { useTx } from "@/lib/tx";
import type { Vault } from "@/lib/vault";

type Ready = Extract<Vault, { ready: true }>;
const vault = { address: VAULT, abi: vaultAbi } as const;
const FOREVER = 2n ** 256n - 1n;
const mintAbi = [
  { type: "function", name: "mint", stateMutability: "nonpayable", inputs: [{ type: "address" }, { type: "uint256" }], outputs: [] },
] as const;

/// The way in and the way out.
export function Door({ v }: { v: Ready }) {
  const { send } = useTx();
  const [tab, setTab] = useState<"in" | "out">("in");
  const [amount0, setAmount0] = useState("");
  const [amount1, setAmount1] = useState("");
  const [part, setPart] = useState(100);

  const queued = v.queue.find((c) => c.who.toLowerCase() === v.wallet.address?.toLowerCase());
  const share = v.totalShares > 0n ? Number(v.shares) / Number(v.totalShares) : 0;
  const owes = v.owed[0] > 0n || v.owed[1] > 0n;

  // the other side of a balanced deposit at the mark, for a first deposit or as a hint
  const balance = (from: "0" | "1", value: string) => {
    const n = Number(value);
    if (!Number.isFinite(n) || n <= 0) return "";
    const here = v.points.reduce((a, b) => (Math.abs(b.sqrt - v.mark) < Math.abs(a.sqrt - v.mark) ? b : a), v.points[0]);
    const ratio = v.worth > 0 && here ? undefined : 1;
    const price = v.markPrice;
    return from === "0" ? (n * price * (ratio ?? 1)).toFixed(Math.min(6, v.token1.decimals)) : (n / price).toFixed(6);
  };

  const deposit = async () => {
    const a0 = parseUnits(amount0 || "0", v.token0.decimals);
    const a1 = parseUnits(amount1 || "0", v.token1.decimals);
    if (a1 > 0n && v.wallet.allowance1 < a1) {
      const ok = await send(`Allow ${v.token1.symbol}`, { address: v.token1.address, abi: erc20Abi, functionName: "approve", args: [VAULT, FOREVER] });
      if (!ok) return;
    }
    if (!v.token0.native && a0 > 0n && v.wallet.allowance0 < a0) {
      const ok = await send(`Allow ${v.token0.symbol}`, { address: v.token0.address, abi: erc20Abi, functionName: "approve", args: [VAULT, FOREVER] });
      if (!ok) return;
    }
    await send("Queue the deposit", {
      ...vault,
      functionName: "commit",
      args: [a0, a1, toX96(v.mark / 1.004), toX96(v.mark * 1.004)],
      value: v.token0.native ? a0 : 0n,
    });
  };

  const leave = () => {
    const shares = (v.shares * BigInt(part)) / 100n;
    send(`Exit ${part}%`, { ...vault, functionName: "exit", args: [shares, 0n, 0n] });
  };

  return (
    <section className="card door">
      <header>
        <span className="eyebrow">depositors</span>
        <div className="tabs">
          <button className={tab === "in" ? "on" : ""} onClick={() => setTab("in")}>
            Join
          </button>
          <button className={tab === "out" ? "on" : ""} onClick={() => setTab("out")}>
            Leave
          </button>
        </div>
      </header>

      {tab === "in" ? (
        <div className="actions">
          <label>
            {v.token0.symbol} <small>you have {compact(Number(formatUnits(v.wallet.balance0, v.token0.decimals)), 4)}</small>
            <input
              value={amount0}
              onChange={(e) => {
                setAmount0(e.target.value);
                if (!amount1) setAmount1(balance("0", e.target.value));
              }}
              placeholder="0.0"
              inputMode="decimal"
            />
          </label>
          <label>
            {v.token1.symbol} <small>you have {compact(Number(formatUnits(v.wallet.balance1, v.token1.decimals)))}</small>
            <input value={amount1} onChange={(e) => setAmount1(e.target.value)} placeholder="0.0" inputMode="decimal" />
          </label>
          <button onClick={deposit} disabled={v.locked}>
            Queue for the next close
          </button>
          <p className="note">
            Deposits join at the close, in the vault&apos;s own proportions, if the mark is then within 0.4% of where it is now. Whatever does not fit comes
            back to you.
          </p>
          {queued && (
            <p className="rival">
              In the queue: {compact(Number(formatUnits(queued.amount0, v.token0.decimals)), 4)} {v.token0.symbol} and{" "}
              {compact(Number(formatUnits(queued.amount1, v.token1.decimals)))} {v.token1.symbol}.{" "}
              <button className="link" onClick={() => send("Cancel the deposit", { ...vault, functionName: "cancel" })}>
                cancel
              </button>
            </p>
          )}
          {MINTABLE && (
            <div className="row">
              {!v.token0.native && (
                <button
                  className="ghost"
                  onClick={() =>
                    send(`Mint test ${v.token0.symbol}`, {
                      address: v.token0.address,
                      abi: mintAbi,
                      functionName: "mint",
                      args: [v.wallet.address, parseUnits("10", v.token0.decimals)],
                    })
                  }
                >
                  Mint 10 {v.token0.symbol}
                </button>
              )}
              <button
                className="ghost"
                onClick={() =>
                  send(`Mint test ${v.token1.symbol}`, {
                    address: v.token1.address,
                    abi: mintAbi,
                    functionName: "mint",
                    args: [v.wallet.address, parseUnits("20000", v.token1.decimals)],
                  })
                }
              >
                Mint 20,000 {v.token1.symbol}
              </button>
            </div>
          )}
        </div>
      ) : (
        <div className="actions">
          <dl className="figures">
            <div>
              <dt>your share</dt>
              <dd>
                {(share * 100).toFixed(2)}% <small>about {compact(share * (v.seated ? Math.min(v.worth, v.owedLine) : v.worth))} {v.token1.symbol}</small>
              </dd>
            </div>
          </dl>
          <label>
            leave with {part}%
            <input type="range" min={1} max={100} value={part} onChange={(e) => setPart(Number(e.target.value))} />
          </label>
          <button onClick={leave} disabled={v.shares === 0n}>
            Exit in kind
          </button>
          <p className="note">Exits are always open, lock or no lock, and pay a slice of every position, fee and idle balance.</p>
        </div>
      )}

      {owes && (
        <p className="rival">
          Waiting for you: {compact(Number(formatUnits(v.owed[0], v.token0.decimals)), 4)} {v.token0.symbol} and{" "}
          {compact(Number(formatUnits(v.owed[1], v.token1.decimals)))} {v.token1.symbol}.{" "}
          <button className="link" onClick={() => send("Collect", { ...vault, functionName: "withdraw" })}>
            collect
          </button>
        </p>
      )}
    </section>
  );
}
