"""Pulls one pool's swaps from a chain's log and writes them as the tape the model reads.
Usage: python3 fetch.py FIRST_BLOCK LAST_BLOCK OUT.csv.gz
The endpoint is UNICHAIN_RPC_URL if set, and a public one otherwise."""
import csv
import gzip
import json
import os
import sys
import time
import urllib.request
from concurrent.futures import ThreadPoolExecutor

RPC = os.environ.get("UNICHAIN_RPC_URL", "https://mainnet.unichain.org")
MANAGER = "0x1f98400000000000000000000000000000000004"
SWAP = "0x40e9cecb9f5f1f1c5b9c97dec2917b7ee92e57ba5563708daca94dd84ad7112f"
POOL = "0x3258f413c7a88cda2fa8709a589d221a80f6574f63df5a5b6774485d8acc39d9"
STEP = 1000
WORKERS = 4


def call(method, params, tries=8):
    body = json.dumps({"jsonrpc": "2.0", "id": 1, "method": method, "params": params}).encode()
    for attempt in range(tries):
        try:
            request = urllib.request.Request(RPC, body, {"Content-Type": "application/json", "User-Agent": "tape"})
            with urllib.request.urlopen(request, timeout=60) as reply:
                out = json.load(reply)
            if "result" in out:
                return out["result"]
            raise RuntimeError(out.get("error"))
        except Exception as problem:
            if attempt == tries - 1:
                raise
            time.sleep(2 + 3 * attempt)
            last = problem
    raise last


def signed(word, bits):
    n = int(word, 16) & ((1 << bits) - 1)
    return n - (1 << bits) if n >> (bits - 1) else n


def chunk(span):
    start, end = span
    logs = call("eth_getLogs", [{"address": MANAGER, "topics": [SWAP, POOL], "fromBlock": hex(start), "toBlock": hex(end)}])
    out = []
    for log in logs:
        data = log["data"][2:]
        words = [data[i : i + 64] for i in range(0, len(data), 64)]
        out.append(
            (
                int(log["blockNumber"], 16),
                int(log["transactionIndex"], 16),
                int(log["logIndex"], 16),
                "0x" + log["topics"][2][26:],
                signed(words[0], 128),
                signed(words[1], 128),
                int(words[2], 16),
                int(words[3], 16),
                signed(words[4], 24),
                int(words[5], 16),
            )
        )
    return out


def rows(first, last):
    spans = [(start, min(start + STEP - 1, last)) for start in range(first, last + 1, STEP)]
    with ThreadPoolExecutor(WORKERS) as pool:
        for done, part in enumerate(pool.map(chunk, spans), 1):
            yield from part
            if done % 50 == 0 or done == len(spans):
                print(f"{done:,} of {len(spans):,} requests", file=sys.stderr, flush=True)


def main():
    first, last, out = int(sys.argv[1]), int(sys.argv[2]), sys.argv[3]
    count = 0
    with gzip.open(out, "wt", newline="") as f:
        w = csv.writer(f)
        w.writerow(["block", "txIndex", "logIndex", "sender", "amount0", "amount1", "sqrtPriceX96", "liquidity", "tick", "fee"])
        for row in sorted(rows(first, last)):
            w.writerow(row)
            count += 1
    print(f"{count:,} swaps -> {out}")


if __name__ == "__main__":
    main()
