import { createPublicClient, defineChain, http, type Chain, type EIP1193Provider } from "viem";
import { sepolia as ethereumSepolia } from "viem/chains";

/// Reactive's test network, where the alarm that calls the keeper lives.
export const reactive = defineChain({
  id: 5318007,
  name: "Reactive Lasna",
  nativeCurrency: { name: "Lasna React", symbol: "lREACT", decimals: 18 },
  rpcUrls: { default: { http: [process.env.NEXT_PUBLIC_REACTIVE_RPC ?? "https://lasna-rpc.rnk.dev/"] } },
  blockExplorers: { default: { name: "Reactscan", url: "https://lasna.reactscan.net" } },
});

/// Where test REACT is bought: ether sent here on Sepolia comes back on Lasna, a hundred to one.
export const sepolia = defineChain({
  ...ethereumSepolia,
  rpcUrls: { default: { http: [process.env.NEXT_PUBLIC_SEPOLIA_RPC ?? "https://ethereum-sepolia-rpc.publicnode.com"] } },
});
export const FAUCET = "0x9b9BB25f1A81078C544C829c5EB7822d747Cf434" as const;

export const SYSTEM = "0x8888888888888888888888888888888888888888" as const;
/// Reactive's timer that fires every hundred of its blocks, a little under a minute and a half.
export const EVERY_HUNDRED_BLOCKS = 0xb49937fb8970e19fd46d48f7e3fb00d659deac0347f79cd7cb542f0fc1503c70n;
/// What the alarm has been seen to spend, in test REACT an hour.
export const BURN = 0.5;

export const systemAbi = [
  { type: "function", name: "debt", stateMutability: "view", inputs: [{ name: "who", type: "address" }], outputs: [{ type: "uint256" }] },
] as const;
export const faucetAbi = [
  { type: "function", name: "request", stateMutability: "payable", inputs: [{ name: "receiver", type: "address" }], outputs: [] },
] as const;

export const onReactive = createPublicClient({ chain: reactive, transport: http() });
export const onSepolia = createPublicClient({ chain: sepolia, transport: http() });

/// Moves the wallet to a chain, offering to add it where the wallet has never heard of it.
export async function move(provider: EIP1193Provider, to: Chain) {
  const chainId = `0x${to.id.toString(16)}` as const;
  try {
    await provider.request({ method: "wallet_switchEthereumChain", params: [{ chainId }] });
  } catch (error) {
    const code = (error as { code?: number }).code;
    if (code === 4001) throw error;
    await provider.request({
      method: "wallet_addEthereumChain",
      params: [
        {
          chainId,
          chainName: to.name,
          nativeCurrency: to.nativeCurrency,
          rpcUrls: [...to.rpcUrls.default.http],
          blockExplorerUrls: to.blockExplorers ? [to.blockExplorers.default.url] : undefined,
        },
      ],
    });
  }
}
