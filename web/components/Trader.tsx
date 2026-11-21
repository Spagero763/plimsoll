"use client";

import { erc20Abi } from "viem";
import { ROUTER } from "@/lib/chain";
import { compact, toX96 } from "@/lib/math";
import { useTx } from "@/lib/tx";
import type { Vault } from "@/lib/vault";

type Ready = Extract<Vault, { ready: true }>;
const FOREVER = 2n ** 256n - 1n;

const routerAbi = [
  {
    type: "function",
    name: "swap",
    stateMutability: "payable",
    inputs: [
      {
        name: "key",
        type: "tuple",
        components: [
          { name: "currency0", type: "address" },
          { name: "currency1", type: "address" },
          { name: "fee", type: "uint24" },
          { name: "tickSpacing", type: "int24" },
          { name: "hooks", type: "address" },
        ],
      },
      {
        name: "params",
        type: "tuple",
        components: [
          { name: "zeroForOne", type: "bool" },
          { name: "amountSpecified", type: "int256" },
          { name: "sqrtPriceLimitX96", type: "uint160" },
        ],
      },
      {
        name: "testSettings",
        type: "tuple",
        components: [
          { name: "takeClaims", type: "bool" },
          { name: "settleUsingBurn", type: "bool" },
        ],
      },
      { name: "hookData", type: "bytes" },
    ],
    outputs: [{ type: "int256" }],
  },
] as const;

/// Somebody trading against the pool: the price moves, and the fee on every trade is the vault's.
export function Trader({ v }: { v: Ready }) {
  const { send } = useTx();

  const push = async (percent: number) => {
    const down = percent < 0;
    const token = down ? v.token0 : v.token1;
    const allowed = down ? v.wallet.router0 : v.wallet.router1;
    if (!token.native && allowed < 2n ** 128n) {
      const ok = await send(`Allow ${token.symbol} to be traded`, {
        address: token.address,
        abi: erc20Abi,
        functionName: "approve",
        args: [ROUTER, FOREVER],
      });
      if (!ok) return;
    }
    const target = v.poolSqrt * Math.sqrt(1 + percent / 100);
    await send(`Trade the price ${down ? "down" : "up"} ${Math.abs(percent)}%`, {
      address: ROUTER,
      abi: routerAbi,
      functionName: "swap",
      args: [v.key, { zeroForOne: down, amountSpecified: -(10n ** 30n), sqrtPriceLimitX96: toX96(target) }, { takeClaims: false, settleUsingBurn: false }, "0x"],
      value: down && v.token0.native ? v.wallet.balance0 / 2n : 0n,
    });
  };

  const away = v.markPrice > 0 ? (v.poolPrice / v.markPrice - 1) * 100 : 0;

  return (
    <section className="card trader">
      <header>
        <span className="eyebrow">a trader</span>
        <h3>
          {compact(v.poolPrice)} <small>{v.token1.symbol}</small>
        </h3>
      </header>
      <div className="row">
        {[-2, -0.5, 0.5, 2].map((p) => (
          <button key={p} className="ghost" onClick={() => push(p)}>
            {p > 0 ? "+" : ""}
            {p}%
          </button>
        ))}
      </div>
      <p className="note">
        Trade against the pool to move its price. Every trade pays the vault a fee of 0.05%. The mark follows a little behind
        {Math.abs(away) > 0.02 ? `: the pool is ${away > 0 ? "+" : ""}${away.toFixed(2)}% from it right now.` : "."}
      </p>
    </section>
  );
}
