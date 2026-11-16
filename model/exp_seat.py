"""Bar G1 and G3: is the seat worth taking, and does the bond still cover every close once
the manager has quoted a yield. Usage: python3 exp_seat.py"""
import os
import statistics
from multiprocessing import Pool

from paths import gbm, tape_blocks
from policies import Churn, Passive, Recentre, Static
from rules import DAY, Params
from sim import run_blocks, run_epoch

HERE = os.path.dirname(os.path.abspath(__file__))
SEEDS = range(10_000, 10_400)
DT = 300
ALLOW = 0.0005

TAPE_BOOKS = {
    "passive": (Passive, 1.0),
    "static 5%": (lambda: Static(0.05), 1.0),
    "static 2%": (lambda: Static(0.02), 1.0),
    "static 1%": (lambda: Static(0.01), 1.0),
    "churn 2% / 100 ticks": (lambda: Churn(0.02, 100), 4.0),
    "churn 0.5% / 50 ticks": (lambda: Churn(0.005, 50), 4.0),
}
VIEWS = {"price taker": None, "shared, 100,000 USDC": 100_000, "shared, 1,000,000 USDC": 1_000_000}
DAILY_QUOTES = (0.0, 0.0005, 0.0010, 0.0020, 0.0040, 0.0080)

WORLD_BOOKS = {
    "passive": (Passive, 1.0),
    "static 10%": (lambda: Static(0.10), 1.0),
    "static 2%": (lambda: Static(0.02), 1.0),
    "static 0.5%": (lambda: Static(0.005), 1.0),
    "recentre 2%, 3x bond": (lambda: Recentre(0.02), 3.0),
    "recentre 0.5%, 3x bond": (lambda: Recentre(0.005), 3.0),
}
WORLDS = {
    "vol 60%": dict(sigma=0.6),
    "vol 100%": dict(sigma=1.0),
    "crash": dict(sigma=0.6, gap=0.5108),
}
WEEKLY_QUOTES = (0.0, 0.005, 0.010)

_days = None


def days():
    global _days
    if _days is None:
        blocks = tape_blocks()
        start = blocks[0][0]
        _days = [[] for _ in range(7)]
        for b in blocks:
            i = (b[0] - start) // DAY
            if i < 7:
                _days[i].append(b)
    return _days


def profit(r):
    """What the manager ends the epoch with, as a fraction of capital: everything above the
    line when ahead, minus what the bond paid when behind."""
    return max(0.0, -r.gap_mark) - r.paid


def tape_cell(job):
    name, view, quote = job
    make, factor = TAPE_BOOKS[name]
    capital = VIEWS[view]
    p = Params(epoch=DAY)
    out = []
    for day in days():
        if capital is None:
            r = run_blocks(p, day, make(), bond_factor=factor, quote=quote)
        else:
            r = run_blocks(p, day, make(), capital=capital * 1e6, bond_factor=factor, shared=True, quote=quote)
        out.append((profit(r), r.bond, r.paid, r.gap_mark - ALLOW - r.bond > 1e-12))
    return job, out


def world_cell(job):
    world, name, quote = job
    make, factor = WORLD_BOOKS[name]
    p = Params()
    out = []
    for seed in SEEDS:
        r = run_epoch(p, gbm(seed, 7 * DAY // DT, DT, **WORLDS[world]), DT, make(), bond_factor=factor, quote=quote)
        out.append((profit(r), r.bond, r.paid, r.gap_mark - ALLOW - r.bond > 1e-12))
    return job, out


def bps(x):
    return f"{1e4 * x:.1f}"


def break_even(quotes, means):
    """Quote at which mean profit crosses zero, by straight line between the grid points."""
    if means[0] <= 0:
        return None
    for (q0, m0), (q1, m1) in zip(zip(quotes, means), zip(quotes[1:], means[1:])):
        if m1 <= 0:
            return q0 + (q1 - q0) * m0 / (m0 - m1)
    return quotes[-1]


def main():
    tape_jobs = [(n, v, q) for n in TAPE_BOOKS for v in VIEWS for q in DAILY_QUOTES]
    world_jobs = [(w, n, q) for w in WORLDS for n in WORLD_BOOKS for q in WEEKLY_QUOTES]
    with Pool() as pool:
        tape = dict(pool.imap_unordered(tape_cell, tape_jobs, chunksize=1))
        world = dict(pool.imap_unordered(world_cell, world_jobs, chunksize=1))

    short = sum(x[3] for rows in list(tape.values()) + list(world.values()) for x in rows)
    epochs = sum(len(rows) for rows in list(tape.values()) + list(world.values()))
    lines = [
        "# The seat",
        "",
        "The manager quotes a yield, depositors are owed the reference plus that yield at each close, and",
        "the manager keeps what is above and pays what is below. Profit is what the manager ends an epoch",
        "with, in bps of managed capital.",
        "",
        f"G1. Epochs short at the mark, over every run in this file: {short} of {epochs:,}.",
        "",
        "## Real tape, seven daily epochs",
        "",
        "Quotes are per day. Break-even is the quote at which the week's profit is zero. A dash means the",
        "book loses money even at a quote of zero. The price-taker view suits a vault small against the",
        "pool; the shared views are the floor for a vault of that size.",
        "",
        "| book | view | bond at quote 0 | week's profit at quote 0 | at 5 bps a day | at 10 | at 20 | at 40 | at 80 | break-even quote, bps a day | worst day at quote 0 |",
        "|---|---|---|---|---|---|---|---|---|---|---|",
    ]
    for n in TAPE_BOOKS:
        for v in VIEWS:
            sums = [sum(x[0] for x in tape[(n, v, q)]) for q in DAILY_QUOTES]
            be = break_even(DAILY_QUOTES, [s / 7 for s in sums])
            lines.append(
                f"| {n} | {v} | {100 * max(x[1] for x in tape[(n, v, 0.0)]):.2f}% | "
                + " | ".join(bps(s) for s in sums)
                + f" | {'-' if be is None else bps(be) + ('+' if be == DAILY_QUOTES[-1] else '')} | "
                f"{bps(min(x[0] for x in tape[(n, v, 0.0)]))} |"
            )

    lines += [
        "",
        "## Held-out worlds, weekly epochs, seeds 10,000 to 10,399",
        "",
        "These worlds have arbitrage flow only, which is the worst case for anyone providing liquidity.",
        "Quotes are per week.",
        "",
        "| world | book | bond at quote 0 | mean profit at quote 0 | at 50 bps | at 100 bps | weeks in profit at quote 0 | worst week at quote 0 |",
        "|---|---|---|---|---|---|---|---|",
    ]
    for w in WORLDS:
        for n in WORLD_BOOKS:
            rows0 = world[(w, n, 0.0)]
            lines.append(
                f"| {w} | {n} | {100 * statistics.fmean(x[1] for x in rows0):.2f}% | "
                + " | ".join(bps(statistics.fmean(x[0] for x in world[(w, n, q)])) for q in WEEKLY_QUOTES)
                + f" | {100 * sum(x[0] > 0 for x in rows0) / len(rows0):.0f}% | {bps(min(x[0] for x in rows0))} |"
            )

    with open(os.path.join(HERE, "results", "seat.md"), "w") as f:
        f.write("\n".join(lines) + "\n")
    print("\n".join(lines))


if __name__ == "__main__":
    main()
