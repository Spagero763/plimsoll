"use client";

import { createContext, useCallback, useContext, useState, type ReactNode } from "react";
import { BaseError, ContractFunctionRevertedError } from "viem";
import { usePublicClient, useWalletClient } from "wagmi";

const REASONS: Record<string, string> = {
  Locked: "Inside the lock. Nothing changes but exits until the close.",
  BandRefused: "The band has to hold the mark and be no wider than 1%.",
  WrongValue: "The ether sent does not match the amount.",
  QueueFull: "The queue is full and this deposit is smaller than every one in it.",
  NothingQueued: "Nothing of yours is in the queue.",
  NotEnoughShares: "You do not hold that many shares.",
  BelowMinimum: "The exit would pay less than the minimum you set.",
  AlreadyRested: "The vault has already come to rest in this epoch.",
  NotRested: "The vault has to come to rest first.",
  PriceOffMark: "The pool price is too far from the mark to rest yet.",
  NotSeated: "Only the holder of the seat can do that.",
  BidRefused: "That bid is not allowed.",
  Outbid: "A standing bid needs a quote at least a basis point higher to displace it.",
  BondShort: "The bond does not cover that.",
  TooLate: "Too close to the deadline for the incumbent to change its mind.",
  PriceOutOfBounds: "The pool price moved outside your bounds.",
  RangeRefused: "The range has to sit inside the reference range and around the price.",
  IdleRefused: "That range would leave a token idle.",
  Ahead: "That move would leave the vault worth more somewhere than it was at rest. A manager may only concentrate.",
  NothingAside: "Nothing is set aside. What a manager earns is paid out when the vault comes to rest.",
  TransferFailed: "A token transfer failed. Check the allowance and balance.",
};

function explain(error: unknown): string {
  if (error instanceof BaseError) {
    const revert = error.walk((e) => e instanceof ContractFunctionRevertedError);
    if (revert instanceof ContractFunctionRevertedError) {
      const name = revert.data?.errorName ?? "";
      return REASONS[name] ?? name ?? revert.shortMessage;
    }
    return error.shortMessage;
  }
  if (error instanceof Error && error.message) return error.message.split("\n")[0].slice(0, 160);
  return "Something went wrong.";
}

type State = { status: "idle" | "pending" | "done" | "failed"; label?: string; note?: string; hash?: `0x${string}` };
// eslint-disable-next-line @typescript-eslint/no-explicit-any
type Send = (label: string, request: any) => Promise<boolean>;
type Run = (label: string, job: () => Promise<void>) => Promise<boolean>;

const Context = createContext<{ state: State; send: Send; run: Run; clear: () => void }>({
  state: { status: "idle" },
  send: async () => false,
  run: async () => false,
  clear: () => {},
});

/// One transaction at a time: simulated first, so a refusal is explained before anything is signed.
export function TxProvider({ children, after }: { children: ReactNode; after?: () => void }) {
  const client = usePublicClient();
  const { data: wallet } = useWalletClient();
  const [state, setState] = useState<State>({ status: "idle" });

  const send = useCallback<Send>(
    async (label, request) => {
      if (!wallet || !client) {
        setState({ status: "failed", label, note: "Connect a wallet first." });
        return false;
      }
      try {
        setState({ status: "pending", label });
        const { request: checked } = await client.simulateContract({ ...request, account: wallet.account });
        // a third over the estimate: the first call of a block does a little more than the rest
        const gas = await client.estimateContractGas({ ...request, account: wallet.account });
        const hash = await wallet.writeContract({ ...checked, gas: (gas * 4n) / 3n });
        const receipt = await client.waitForTransactionReceipt({ hash });
        if (receipt.status !== "success") {
          setState({ status: "failed", label, hash, note: "The chain refused it after it was sent. Nothing changed." });
          return false;
        }
        setState({ status: "done", label, hash });
        after?.();
        return true;
      } catch (error) {
        setState({ status: "failed", label, note: explain(error) });
        return false;
      }
    },
    [client, wallet, after],
  );

  // anything that is more than one call on the vault's chain, reported the same way
  const run = useCallback<Run>(
    async (label, job) => {
      try {
        setState({ status: "pending", label });
        await job();
        setState({ status: "done", label });
        after?.();
        return true;
      } catch (error) {
        setState({ status: "failed", label, note: explain(error) });
        return false;
      }
    },
    [after],
  );

  return <Context.Provider value={{ state, send, run, clear: () => setState({ status: "idle" }) }}>{children}</Context.Provider>;
}

export const useTx = () => useContext(Context);
