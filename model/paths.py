import csv
import gzip
import math
import os
import random

from rules import YEAR

START = math.sqrt(2500.0)
TAPE = os.path.join(os.path.dirname(os.path.abspath(__file__)), "data", "week1.csv.gz")
Q96 = 2.0**96


def gbm(seed, steps, dt, sigma, jump_rate=0.0, jump_size=0.0, gap=0.0):
    """Sqrt-price path. jump_rate is per week; gap is one extra move of that log size."""
    rng = random.Random(seed)
    vol = sigma * math.sqrt(dt / YEAR)
    drift = -0.5 * vol * vol
    per_step = jump_rate * dt / (7 * 86400)
    gap_at = rng.randrange(1, steps + 1) if gap else 0
    gap_sign = rng.choice((-1, 1))
    logp = 0.0
    out = [START]
    for i in range(1, steps + 1):
        logp += drift + vol * rng.gauss(0, 1)
        if per_step and rng.random() < per_step:
            logp += rng.gauss(0, jump_size)
        if i == gap_at:
            logp += gap_sign * gap
        out.append(START * math.exp(0.5 * logp))
    return out


def tape_blocks(path=None):
    """The real tape as [(block, [(sqrt price after the swap, pool liquidity in range)])],
    in raw token units."""
    out = []
    with gzip.open(path or TAPE, "rt") as f:
        for row in csv.DictReader(f):
            b = int(row["block"])
            swap = (int(row["sqrtPriceX96"]) / Q96, float(row["liquidity"]))
            if out and out[-1][0] == b:
                out[-1][1].append(swap)
            else:
                out.append((b, [swap]))
    return out


def tape_log_returns(dt):
    """Log-price returns of the real tape on a dt grid. Blocks are one second apart."""
    last = {}
    with gzip.open(TAPE, "rt") as f:
        for row in csv.DictReader(f):
            last[int(row["block"])] = int(row["sqrtPriceX96"])
    blocks = sorted(last)
    out = []
    prev = cur = 2 * math.log(last[blocks[0]] / Q96)
    edge = blocks[0] + dt
    for b in blocks:
        while b >= edge:
            out.append(cur - prev)
            prev = cur
            edge += dt
        cur = 2 * math.log(last[b] / Q96)
    return out


def bootstrap(returns, seed, steps, block):
    rng = random.Random(seed)
    logp = 0.0
    out = [START]
    while len(out) <= steps:
        i = rng.randrange(0, len(returns) - block)
        for r in returns[i : i + block]:
            logp += r
            out.append(START * math.exp(0.5 * logp))
            if len(out) > steps:
                break
    return out
