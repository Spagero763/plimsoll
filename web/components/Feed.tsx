"use client";

import { useQuery } from "@tanstack/react-query";
import { AnimatePresence, motion } from "framer-motion";
import { formatUnits, parseEventLogs } from "viem";
import { usePublicClient } from "wagmi";
import { vaultAbi } from "@/lib/abi";
import { CALLBACK_PROXY, chain, VAULT } from "@/lib/chain";
import { compact, fromX96, sqrtAt } from "@/lib/math";
import type { Vault } from "@/lib/vault";

type Ready = Extract<Vault, { ready: true }>;
const short = (a: string) => `${a.slice(0, 6)}…${a.slice(-4)}`;
const CHUNK = 900n;
// who each close was sent to, by transaction
const sentTo = new Map<string, string>();

/// What has happened to the vault lately, in words.
export function Feed({ v }: { v: Ready }) {
  const client = usePublicClient();
  const amount0 = (n: bigint) => `${compact(Number(formatUnits(n, v.token0.decimals)), 3)} ${v.token0.symbol}`;
  const amount1 = (n: bigint) => `${compact(Number(formatUnits(n, v.token1.decimals)))} ${v.token1.symbol}`;
  const price = (tick: number) => compact(sqrtAt(tick) ** 2 * v.scale);
  const cent = 10n ** BigInt(v.token1.decimals) / 100n;

  const { data } = useQuery({
    queryKey: ["feed", VAULT],
    refetchInterval: 6000,
    enabled: !!client,
    queryFn: async () => {
      const head = await client!.getBlockNumber();
      const ranges = [0n, 1n, 2n].map((i) => ({ toBlock: head - i * CHUNK, fromBlock: head - (i + 1n) * CHUNK + 1n }));
      const chunks = await Promise.all(ranges.map((r) => client!.getLogs({ address: VAULT, ...r })));
      const logs = parseEventLogs({ abi: vaultAbi, logs: chunks.flat() })
        .sort((a, b) => Number(b.blockNumber - a.blockNumber) || b.logIndex - a.logIndex)
        .slice(0, 14);
      await Promise.all(
        logs
          .filter((log) => log.eventName === "Closed" && !sentTo.has(log.transactionHash))
          .map(async (log) => {
            const sent = await client!.getTransaction({ hash: log.transactionHash }).catch(() => null);
            if (sent) sentTo.set(log.transactionHash, (sent.to ?? "").toLowerCase());
          }),
      );
      return logs;
    },
  });

  const say = (log: NonNullable<typeof data>[number]): string | null => {
    switch (log.eventName) {
      case "Committed":
        return `${short(log.args.who)} queued a deposit of ${amount0(log.args.amount0)} and ${amount1(log.args.amount1)}`;
      case "Joined":
        return `${short(log.args.who)} joined the vault with ${amount0(log.args.amount0)} and ${amount1(log.args.amount1)}`;
      case "Closed":
        return `${sentTo.get(log.transactionHash) === CALLBACK_PROXY ? "Reactive Network's keeper closed the epoch" : "The epoch closed"}, at a mark of ${compact(fromX96(log.args.mark) ** 2 * v.scale)}`;
      case "Rested":
        return "The vault came to rest across its reference range";
      case "Exited":
        return `${short(log.args.who)} left with ${amount0(log.args.amount0)} and ${amount1(log.args.amount1)}`;
      case "Settled":
        if (log.args.paid < cent && log.args.kept < cent) return "The vault ended level with its line";
        return log.args.paid > 0n
          ? `The bond paid depositors ${amount1(log.args.paid)}`
          : `The vault ended ${amount1(log.args.kept)} over its line: set aside for the manager`;
      case "Seated":
        return `${short(log.args.manager)} took the seat, owing ${(Number(log.args.quote) / 1e16).toFixed(2)}% an epoch`;
      case "Vacated":
        return `${short(log.args.manager)} left the seat`;
      case "BidPlaced":
        return `${short(log.args.who)} bid ${(Number(log.args.quote) / 1e16).toFixed(2)}% with a bond of ${amount1(log.args.bond)}`;
      case "Requoted":
        return `The manager raised its quote to ${(Number(log.args.quote) / 1e16).toFixed(2)}%`;
      case "Resigned":
        return "The manager resigned and leaves at the close";
      case "BondChanged":
        return `The bond is now ${amount1(log.args.bond)}`;
      case "Repositioned":
        return `The manager moved the book to between ${price(log.args.lower)} and ${price(log.args.upper)}`;
      default:
        return null;
    }
  };

  const rows = (data ?? []).map((log) => ({ key: `${log.transactionHash}-${log.logIndex}`, hash: log.transactionHash, text: say(log) })).filter((r) => r.text);

  return (
    <section className="card feed">
      <header>
        <span className="eyebrow">what just happened</span>
      </header>
      {rows.length === 0 ? (
        <p className="note">Nothing in the last three quarters of an hour.</p>
      ) : (
        <ul>
          <AnimatePresence initial={false}>
            {rows.map((r) => (
              <motion.li key={r.key} layout initial={{ opacity: 0, x: -12 }} animate={{ opacity: 1, x: 0 }} transition={{ duration: 0.35 }}>
                <span>{r.text}</span>
                <a href={`${chain.blockExplorers?.default.url}/tx/${r.hash}`} target="_blank" rel="noreferrer">
                  view
                </a>
              </motion.li>
            ))}
          </AnimatePresence>
        </ul>
      )}
    </section>
  );
}
