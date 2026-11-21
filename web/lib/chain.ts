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
/// A test token anyone can mint, on a test network.
export const MINTABLE = process.env.NEXT_PUBLIC_MINTABLE === "1";

export const config = createConfig({
  chains: [chain],
  connectors: [injected()],
  transports: { [chain.id]: http(rpc) },
  ssr: true,
});
