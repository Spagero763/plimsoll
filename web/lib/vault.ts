"use client";

import { useMemo } from "react";
import { encodeAbiParameters, erc20Abi, keccak256, zeroAddress } from "viem";
import { useAccount, useBalance, useBlock, useReadContracts } from "wagmi";
import { vaultAbi } from "./abi";
import { POOL_MANAGER, ROUTER, VAULT } from "./chain";
import { fromX96, sqrtAt, toX96, worth, type Position } from "./math";

const vault = { address: VAULT, abi: vaultAbi } as const;
const POINTS = 49;
const extsloadAbi = [
  { type: "function", name: "extsload", stateMutability: "view", inputs: [{ type: "bytes32" }], outputs: [{ type: "bytes32" }] },
] as const;

export type Token = { address: `0x${string}`; symbol: string; decimals: number; native: boolean };

export type Vault = ReturnType<typeof useVault>;

/// Everything the page shows, read from the vault in two batches and refreshed every few seconds.
export function useVault() {
  const { address } = useAccount();
  const who = address ?? zeroAddress;
  const block = useBlock({ watch: true });

  const base = useReadContracts({
    allowFailure: false,
    query: { refetchInterval: 4000 },
    contracts: [
      { ...vault, functionName: "mark" },
      { ...vault, functionName: "deadline" },
      { ...vault, functionName: "locked" },
      { ...vault, functionName: "rested" },
      { ...vault, functionName: "frame" },
      { ...vault, functionName: "seat" },
      { ...vault, functionName: "rival" },
      { ...vault, functionName: "requirement" },
      { ...vault, functionName: "idle" },
      { ...vault, functionName: "totalShares" },
      { ...vault, functionName: "terms" },
      { ...vault, functionName: "poolKey" },
      { ...vault, functionName: "queue" },
      { ...vault, functionName: "sharesOf", args: [who] },
      { ...vault, functionName: "owed", args: [who] },
      { ...vault, functionName: "openPrice" },
      { ...vault, functionName: "line", args: [0n] },
      { ...vault, functionName: "line", args: [1n] },
      { ...vault, functionName: "line", args: [2n] },
      { ...vault, functionName: "position", args: [0n, true] },
      { ...vault, functionName: "position", args: [1n, true] },
      { ...vault, functionName: "position", args: [2n, true] },
      { ...vault, functionName: "position", args: [0n, false] },
      { ...vault, functionName: "position", args: [1n, false] },
      { ...vault, functionName: "position", args: [2n, false] },
      { ...vault, functionName: "span" },
      { ...vault, functionName: "poolId" },
    ],
  });

  const d = base.data;
  const key = d?.[11];
  const tokens = useReadContracts({
    allowFailure: true,
    query: { enabled: !!key, staleTime: Infinity },
    contracts: key
      ? [
          { address: key.currency0, abi: erc20Abi, functionName: "symbol" },
          { address: key.currency0, abi: erc20Abi, functionName: "decimals" },
          { address: key.currency1, abi: erc20Abi, functionName: "symbol" },
          { address: key.currency1, abi: erc20Abi, functionName: "decimals" },
        ]
      : [],
  });

  // the pool's own price sits in the pool manager's storage, under the pool's id
  const slot = d ? keccak256(encodeAbiParameters([{ type: "bytes32" }, { type: "uint256" }], [d[26], 6n])) : undefined;
  const pool = useReadContracts({
    allowFailure: false,
    query: { enabled: !!slot, refetchInterval: 4000 },
    contracts: slot ? [{ address: POOL_MANAGER, abi: extsloadAbi, functionName: "extsload", args: [slot] }] : [],
  });

  const frame = d?.[4];
  const mark = d ? fromX96(d[0]) : 0;
  const grid = useMemo(() => {
    if (!frame || frame[0] === frame[1]) {
      if (!mark) return [];
      return Array.from({ length: POINTS }, (_, i) => mark * Math.exp(-0.11 + (0.22 * i) / (POINTS - 1)));
    }
    const lo = frame[0] - 400;
    const hi = frame[1] + 400;
    return Array.from({ length: POINTS }, (_, i) => sqrtAt(lo + ((hi - lo) * i) / (POINTS - 1)));
  }, [frame, mark]);

  const curve = useReadContracts({
    allowFailure: false,
    query: { enabled: grid.length > 0, refetchInterval: 6000 },
    contracts: grid.map((sqrt) => ({ ...vault, functionName: "tokensAt" as const, args: [toX96(sqrt)] as const })),
  });

  const native = useBalance({ address, query: { refetchInterval: 6000 } });
  const wallet = useReadContracts({
    allowFailure: true,
    query: { enabled: !!key && !!address, refetchInterval: 6000 },
    contracts:
      key && address
        ? [
            { address: key.currency0, abi: erc20Abi, functionName: "balanceOf", args: [address] },
            { address: key.currency1, abi: erc20Abi, functionName: "balanceOf", args: [address] },
            { address: key.currency1, abi: erc20Abi, functionName: "allowance", args: [address, VAULT] },
            { address: key.currency0, abi: erc20Abi, functionName: "allowance", args: [address, VAULT] },
            { address: key.currency0, abi: erc20Abi, functionName: "allowance", args: [address, ROUTER] },
            { address: key.currency1, abi: erc20Abi, functionName: "allowance", args: [address, ROUTER] },
          ]
        : [],
  });

  return useMemo(() => {
    if (!d || !key) return { ready: false as const, error: base.error };
    const nativeToken = key.currency0 === zeroAddress;
    const token0: Token = {
      address: key.currency0,
      symbol: nativeToken ? "ETH" : ((tokens.data?.[0]?.result as string) ?? "T0"),
      decimals: nativeToken ? 18 : Number(tokens.data?.[1]?.result ?? 18),
      native: nativeToken,
    };
    const token1: Token = {
      address: key.currency1,
      symbol: (tokens.data?.[2]?.result as string) ?? "T1",
      decimals: Number(tokens.data?.[3]?.result ?? 18),
      native: false,
    };
    const unit1 = 10 ** token1.decimals;
    const scale = 10 ** (token0.decimals - token1.decimals);
    const line: Position[] = [d[16], d[17], d[18]].map((s) => ({ ...s }));
    const floor: Position[] = [d[19], d[20], d[21]].map((s) => ({ ...s }));
    const legs: Position[] = [d[22], d[23], d[24]].map((s) => ({ ...s }));
    const seat = d[5];
    const seated = seat.holder !== zeroAddress;
    const now = Number(block.data?.timestamp ?? BigInt(Math.floor(Date.now() / 1000)));

    const points = grid.map((sqrt, i) => {
      const held = curve.data?.[i];
      const book = held ? Number(held[0]) * sqrt * sqrt + Number(held[1]) : 0;
      return { sqrt, price: sqrt * sqrt * scale, book: book / unit1, line: seated ? worth(line, sqrt) / unit1 : 0 };
    });
    const at = (sqrt: number) => {
      if (points.length === 0) return { book: 0, line: 0 };
      let best = points[0];
      for (const p of points) if (Math.abs(p.sqrt - sqrt) < Math.abs(best.sqrt - sqrt)) best = p;
      return best;
    };
    const here = at(mark);
    const word = pool.data?.[0];
    const poolSqrt = word ? fromX96(BigInt(word) & ((1n << 160n) - 1n)) : mark;
    const queuedWorth = d[12].reduce(
      (sum, c) => sum + (Number(c.amount0) * mark * mark + Number(c.amount1)) / unit1,
      0,
    );

    return {
      ready: true as const,
      now,
      token0,
      token1,
      unit0: 10 ** token0.decimals,
      unit1,
      scale,
      mark,
      markPrice: mark * mark * scale,
      openPrice: fromX96(d[15]) ** 2 * scale,
      key,
      poolSqrt,
      poolPrice: poolSqrt * poolSqrt * scale,
      queuedWorth,
      deadline: Number(d[1]),
      // past the deadline the close runs on the way into the next call, and the lock goes with it
      locked: d[2] && now < Number(d[1]),
      rested: d[3],
      frame: { lower: d[4][0], upper: d[4][1] },
      span: { set: d[25][0], lower: d[25][1], upper: d[25][2] },
      seat,
      seated,
      rival: d[6],
      requirement: Number(d[7]) / unit1,
      bond: Number(seat.bond) / unit1,
      idle: d[8],
      totalShares: d[9],
      terms: { tau: d[10][0], epoch: d[10][1], lock: d[10][2], least: d[10][3], dead: d[10][4] },
      queue: d[12],
      shares: d[13],
      owed: d[14],
      line,
      floor,
      legs,
      points,
      worth: here.book,
      owedLine: here.line,
      wallet: {
        address,
        balance0: token0.native ? (native.data?.value ?? 0n) : ((wallet.data?.[0]?.result as bigint) ?? 0n),
        balance1: (wallet.data?.[1]?.result as bigint) ?? 0n,
        allowance1: (wallet.data?.[2]?.result as bigint) ?? 0n,
        allowance0: token0.native ? 2n ** 255n : ((wallet.data?.[3]?.result as bigint) ?? 0n),
        router0: token0.native ? 2n ** 255n : ((wallet.data?.[4]?.result as bigint) ?? 0n),
        router1: (wallet.data?.[5]?.result as bigint) ?? 0n,
      },
      refresh: () => {
        base.refetch();
        pool.refetch();
        curve.refetch();
        wallet.refetch();
        native.refetch();
      },
    };
  }, [d, key, tokens.data, curve.data, pool.data, grid, wallet.data, native.data, block.data, address, base, curve, pool, wallet, native, mark]);
}
