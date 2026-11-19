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
/// A test token anyone can mint, on a test network.
export const MINTABLE = process.env.NEXT_PUBLIC_MINTABLE === "1";

export const config = createConfig({
  chains: [chain],
  connectors: [injected()],
  transports: { [chain.id]: http(rpc) },
  ssr: true,
});
