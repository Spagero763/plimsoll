import { createConfig, http, injected } from "wagmi";
import { defineChain } from "viem";

const id = Number(process.env.NEXT_PUBLIC_CHAIN_ID ?? 1301);
const rpc = process.env.NEXT_PUBLIC_RPC ?? "https://sepolia.unichain.org";

export const chain = defineChain({
  id,
  name: process.env.NEXT_PUBLIC_CHAIN_NAME ?? "Unichain Sepolia",
  nativeCurrency: { name: "Ether", symbol: "ETH", decimals: 18 },
  rpcUrls: { default: { http: [rpc] } },
  blockExplorers: {
    default: { name: "Uniscan", url: process.env.NEXT_PUBLIC_EXPLORER ?? "https://sepolia.uniscan.xyz" },
  },
  contracts: { multicall3: { address: "0xcA11bde05977b3631167028862bE2a173976CA11" } },
});

export const VAULT = (process.env.NEXT_PUBLIC_VAULT ?? "0x0000000000000000000000000000000000000000") as `0x${string}`;
/// Uniswap's own test swap router, for the trades made from the page on a test network.
export const ROUTER = (process.env.NEXT_PUBLIC_ROUTER ?? "0x9140a78c1A137c7fF1c151EC8231272aF78a99A4") as `0x${string}`;
export const POOL_MANAGER = (process.env.NEXT_PUBLIC_POOL_MANAGER ??
  "0x00B036B58a818B1BC34d502D3fE730Db729e62AC") as `0x${string}`;
/// Where Reactive Network delivers its callbacks on this chain: a close sent through it was
/// made by the keeper.
export const CALLBACK_PROXY = (process.env.NEXT_PUBLIC_CALLBACK_PROXY ?? "0x775c9B990ADe401060B78D0e98684eEf8d2466C1").toLowerCase();
/// The keeper that closes this vault when Reactive calls, and the alarm on Reactive if one is known.
export const KEEPER = (process.env.NEXT_PUBLIC_KEEPER ?? "0x0000000000000000000000000000000000000000") as `0x${string}`;
export const ALARM = (process.env.NEXT_PUBLIC_ALARM || null) as `0x${string}` | null;
/// A test token anyone can mint, on a test network.
export const MINTABLE = process.env.NEXT_PUBLIC_MINTABLE === "1";

/// Against local forks that send from any address, `?as=0x...` acts as that address with no
/// wallet: a provider that answers for the one account and passes everything else to the node
/// of whichever chain it was last moved to.
function standIn(account: string) {
  const nodes: Record<number, string> = {
    [id]: rpc,
    5318007: process.env.NEXT_PUBLIC_REACTIVE_RPC ?? "",
    11155111: process.env.NEXT_PUBLIC_SEPOLIA_RPC ?? "",
  };
  let at = id;
  let n = 0;
  const provider = {
    request: async ({ method, params }: { method: string; params?: unknown }) => {
      if (method === "eth_accounts" || method === "eth_requestAccounts") return [account];
      if (method === "eth_chainId") return `0x${at.toString(16)}`;
      if (method === "wallet_switchEthereumChain" || method === "wallet_addEthereumChain") {
        const to = Number((params as [{ chainId: string }])[0].chainId);
        if (!nodes[to]) throw new Error(`no node for chain ${to}`);
        at = to;
        return null;
      }
      if (method.startsWith("wallet_")) throw new Error(`${method} is not answered here`);
      const reply = await fetch(nodes[at], {
        method: "POST",
        headers: { "content-type": "application/json" },
        body: JSON.stringify({ jsonrpc: "2.0", id: ++n, method, params }),
      });
      const { result, error } = await reply.json();
      if (error) throw new Error(error.message);
      return result;
    },
    on: () => {},
    removeListener: () => {},
  };
  return injected({ target: { id: "fork", name: "Fork", provider: provider as never } });
}

const actor =
  process.env.NEXT_PUBLIC_FORK === "1" && typeof window !== "undefined" ? new URLSearchParams(window.location.search).get("as") : null;

export const config = createConfig({
  chains: [chain],
  connectors: [actor ? standIn(actor) : injected()],
  multiInjectedProviderDiscovery: !actor,
  transports: { [chain.id]: http(rpc) },
  ssr: true,
});
