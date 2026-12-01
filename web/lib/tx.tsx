"use client";

import { createContext, useCallback, useContext, useRef, useState, type ReactNode } from "react";
import { BaseError, ContractFunctionRevertedError } from "viem";
import { useAccount, useConfig, usePublicClient, useSwitchChain, useWalletClient } from "wagmi";
import { getWalletClient } from "wagmi/actions";
import { chain } from "./chain";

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
  const { data: ready } = useWalletClient();
  const { isConnected } = useAccount();
  const { switchChainAsync } = useSwitchChain();
  const config = useConfig();
  const [state, setState] = useState<State>({ status: "idle" });
  const last = useRef({ at: 0, block: 0n });

  const send = useCallback<Send>(
    async (label, request) => {
      if (!client || (!ready && !isConnected)) {
        setState({ status: "failed", label, note: "Connect a wallet first." });
        return false;
      }
      try {
        setState({ status: "pending", label });
        let wallet = ready;
        if (!wallet) {
          // the wallet was left on another network
          await switchChainAsync({ chainId: chain.id });
          wallet = await getWalletClient(config, { chainId: chain.id });
        }
        // straight after our own call a node can still answer from the block before it,
        // so the check is made at the block that call landed in, and asked again until a node has it
        let checked;
        let gas = 0n;
        for (let tries = 0; ; tries++) {
          const fresh = Date.now() - last.current.at < 15_000;
          const at = fresh ? { blockNumber: last.current.block } : {};
          try {
            ({ request: checked } = await client.simulateContract({ ...request, ...at, account: wallet.account }));
            gas = await client.estimateContractGas({ ...request, ...at, account: wallet.account });
            break;
          } catch (error) {
            const refused = error instanceof BaseError && error.walk((e) => e instanceof ContractFunctionRevertedError) !== null;
            if (!fresh || tries >= 8 || (refused && tries >= 2)) throw error;
            await new Promise((r) => setTimeout(r, 1200));
          }
        }
        // a third over the estimate: the first call of a block does a little more than the rest
        const hash = await wallet.writeContract({ ...checked, gas: (gas * 4n) / 3n });
        const receipt = await client.waitForTransactionReceipt({ hash });
        if (receipt.status !== "success") {
          setState({ status: "failed", label, hash, note: "The chain refused it after it was sent. Nothing changed." });
          return false;
        }
        last.current = { at: Date.now(), block: receipt.blockNumber };
        setState({ status: "done", label, hash });
        after?.();
        return true;
      } catch (error) {
        setState({ status: "failed", label, note: explain(error) });
        return false;
      }
    },
    [client, ready, isConnected, switchChainAsync, config, after],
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
