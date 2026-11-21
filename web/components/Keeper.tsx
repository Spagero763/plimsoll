"use client";

import { useEffect, useState } from "react";
import { useQuery } from "@tanstack/react-query";
import { createWalletClient, custom, formatEther, parseEther, type Account, type Chain, type EIP1193Provider, type Transport, type WalletClient } from "viem";
import { useAccount } from "wagmi";
import { alarmAbi, alarmCode } from "@/lib/alarm";
import { ALARM, chain, KEEPER, VAULT } from "@/lib/chain";
import { compact } from "@/lib/math";
import { BURN, EVERY_HUNDRED_BLOCKS, FAUCET, faucetAbi, move, onReactive, onSepolia, reactive, sepolia, SYSTEM, systemAbi } from "@/lib/reactive";
import { useTx } from "@/lib/tx";

const KEY = `plimsoll.alarm.${VAULT.toLowerCase()}`;
const minutes = (react: number) => Math.round((react / BURN) * 60);
type Signer = WalletClient<Transport, Chain, Account>;

/// The alarm on Reactive that has the keeper close each epoch: whether it is running, what it
/// has left to run on, and starting or refuelling it from the wallet.
export function Keeper() {
  const { address, connector } = useAccount();
  const { run } = useTx();
  const [alarm, setAlarm] = useState<`0x${string}` | null>(ALARM);
  const [fuel, setFuel] = useState("0.75");

  useEffect(() => {
    try {
      const kept = window.localStorage.getItem(KEY);
      if (kept) setAlarm(kept as `0x${string}`);
    } catch {}
  }, []);

  const { data, refetch } = useQuery({
    queryKey: ["keeper", alarm, address],
    refetchInterval: 15000,
    queryFn: async () => {
      const [left, owes, mine, ether] = await Promise.all([
        alarm ? onReactive.getBalance({ address: alarm }) : 0n,
        alarm ? onReactive.readContract({ address: SYSTEM, abi: systemAbi, functionName: "debt", args: [alarm] }) : 0n,
        address ? onReactive.getBalance({ address }) : 0n,
        address ? onSepolia.getBalance({ address }).catch(() => 0n) : 0n,
      ]);
      return { left: Number(formatEther(left)), owes, mine: Number(formatEther(mine)), ether: Number(formatEther(ether)) };
    },
  });

  // on another chain for as long as the job takes, then back to the vault's
  const away = async (to: Chain, job: (wallet: Signer) => Promise<void>) => {
    if (!connector || !address) throw new Error("Connect a wallet first.");
    const provider = (await connector.getProvider()) as EIP1193Provider;
    await move(provider, to);
    try {
      await job(createWalletClient({ account: address, chain: to, transport: custom(provider) }));
    } finally {
      await move(provider, chain).catch(() => {});
      refetch();
    }
  };

  const start = () =>
    run("Start the keeper on Reactive", () =>
      away(reactive, async (wallet) => {
        const hash = await wallet.deployContract({
          abi: alarmAbi,
          bytecode: alarmCode,
          args: [BigInt(chain.id), VAULT, KEEPER, EVERY_HUNDRED_BLOCKS],
          value: parseEther(fuel || "0"),
        });
        const receipt = await onReactive.waitForTransactionReceipt({ hash });
        if (receipt.status !== "success" || !receipt.contractAddress) throw new Error("Reactive refused it. Nothing was started.");
        setAlarm(receipt.contractAddress);
        try {
          window.localStorage.setItem(KEY, receipt.contractAddress);
        } catch {}
      }),
    );

  const refuel = () =>
    run("Refuel the keeper", () =>
      away(reactive, async (wallet) => {
        const sent = await wallet.sendTransaction({ to: alarm!, value: parseEther(fuel || "0") });
        await onReactive.waitForTransactionReceipt({ hash: sent });
        const owes = await onReactive.readContract({ address: SYSTEM, abi: systemAbi, functionName: "debt", args: [alarm!] });
        if (owes > 0n) {
          const settled = await wallet.writeContract({ address: alarm!, abi: alarmAbi, functionName: "settle" });
          await onReactive.waitForTransactionReceipt({ hash: settled });
        }
      }),
    );

  const buy = () =>
    run("Buy 1 test REACT", () =>
      away(sepolia, async (wallet) => {
        const hash = await wallet.writeContract({ address: FAUCET, abi: faucetAbi, functionName: "request", args: [wallet.account.address], value: parseEther("0.01") });
        await onSepolia.waitForTransactionReceipt({ hash });
      }),
    );

  const left = data?.left ?? 0;
  const stopped = !!alarm && !!data && (data.owes > 0n || left < 0.02);
  const state = !alarm ? "not started" : !data ? "…" : stopped ? "stopped" : "running";
  const wanted = Number(fuel) || 0;
  const short = !!data && !!address && data.mine < wanted + 0.15;

  return (
    <section className="card keeper">
      <header>
        <span className="eyebrow">the keeper</span>
        <h3 className={stopped ? "short" : ""}>{state}</h3>
      </header>
      <p className="note">
        A contract on Reactive Network watches a timer and has the keeper close each epoch, so nobody has to be here at the deadline.
        {alarm && data && !stopped ? ` It has ${compact(left, 2)} test REACT left, about ${minutes(left)} minutes.` : ""}
        {stopped ? " It has run out of test REACT and waits to be refuelled." : ""}
        {!alarm ? " It runs on test REACT, about half a token an hour." : ""}
      </p>
      {alarm && (
        <p className="note">
          <a href={`${reactive.blockExplorers.default.url}/address/${alarm}`} target="_blank" rel="noreferrer">
            {alarm.slice(0, 8)}…{alarm.slice(-6)} on Reactive
          </a>
        </p>
      )}
      {address && (
        <div className="actions">
          <label>
            test REACT to give it <small>you have {compact(data?.mine ?? 0, 2)}</small>
            <input value={fuel} onChange={(e) => setFuel(e.target.value)} inputMode="decimal" />
          </label>
          <button className={alarm && !stopped ? "ghost" : ""} onClick={alarm ? refuel : start} disabled={short || wanted <= 0}>
            {alarm ? "Refuel" : "Start the keeper"}
          </button>
          {short && <p className="hold">Your wallet holds {compact(data!.mine, 2)} test REACT. It needs the amount above and a little for the network fee.</p>}
          <button className="ghost" onClick={buy} disabled={(data?.ether ?? 0) < 0.011}>
            Buy 1 test REACT for 0.01 Sepolia ETH
          </button>
          <p className="note">
            Your wallet will ask to change network for a moment and then come back. Bought test REACT arrives a minute or two later.
            {(data?.ether ?? 0) < 0.011 ? " This wallet has no Sepolia ETH to buy with." : ""}
          </p>
        </div>
      )}
    </section>
  );
}
