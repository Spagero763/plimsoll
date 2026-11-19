"""Bar G1 and G3: is the seat worth taking, who can quote the most, and does the bond cover
every close once the manager has quoted a yield. Usage: python3 exp_seat.py"""
import os
import statistics
from multiprocessing import Pool

from clmath import sqrt_at, value
from paths import gbm, tape_blocks
from policies import Churn, Parked, Passive, Recentre, Static, Tilt, Wide
from rules import DAY, Params, strike
from sim import run_blocks, run_epoch

HERE = os.path.dirname(os.path.abspath(__file__))
SEEDS = range(10_000, 10_400)
DT = 300

TAPE_BOOKS = {
    "passive": (Passive, 1.0),
    "static 10%": (lambda: Static(0.10), 1.0),
    "static 5%": (lambda: Static(0.05), 1.0),
    "static 2%": (lambda: Static(0.02), 1.0),
    "static 1%": (lambda: Static(0.01), 1.0),
    "churn 2% / 100 ticks": (lambda: Churn(0.02, 100), 4.0),
}
SIZES = (None, 30_000, 100_000, 300_000, 1_000_000)
DAILY_QUOTES = (0.0, 0.0005, 0.0010, 0.0020, 0.0040, 0.0080)

WORLD_BOOKS = {
    "passive": (Passive, 1.0, True),
    "static 10%": (lambda: Static(0.10), 1.0, True),
    "static 2%": (lambda: Static(0.02), 1.0, True),
    "static 0.5%": (lambda: Static(0.005), 1.0, True),
    "recentre 2%, 3x bond": (lambda: Recentre(0.02), 3.0, True),
    "tilt": (lambda: Tilt(0.01), 1.0, True),
    "idle, rule off": (Parked, 1.0, False),
    "wide 100%, rule off": (lambda: Wide(1.0), 1.0, False),
}
WORLDS = {
    "vol 60%": dict(sigma=0.6),
    "vol 100%": dict(sigma=1.0),
    "crash": dict(sigma=0.6, gap=0.5108),
}
WEEKLY_QUOTES = (0.0, 0.0025, 0.0050, 0.0100)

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


def share_of_range(capital):
    """A passive vault of this size as a share of the liquidity that was in range."""
    p = Params()
    seen = [(s, liq) for day in days() for _, prices in day for s, liq in prices]
    others = statistics.fmean(liq for _, liq in seen)
    ref = strike(p, capital * 1e6, seen[0][0])
    return ref.liq / (ref.liq + others)


def profit(r):
    """What the manager ends the epoch with, as a fraction of capital: everything above the
    line when ahead, minus what the bond paid when behind."""
    return max(0.0, -r.gap_mark) - r.paid


def row(r):
    return profit(r), r.bond, r.paid, r.gap_mark - r.bond > 1e-12


def tape_cell(job):
    name, size, quote = job
    make, factor = TAPE_BOOKS[name]
    p = Params(epoch=DAY)
    out = []
    for day in days():
        if size is None:
            r = run_blocks(p, day, make(), bond_factor=factor, quote=quote)
        else:
            r = run_blocks(p, day, make(), capital=size * 1e6, bond_factor=factor, shared=True, quote=quote)
        out.append(row(r))
    return job, out


def week_cell(job):
    name, size = job
    make, factor = TAPE_BOOKS[name]
    week = [b for day in days() for b in day]
    if size is None:
        r = run_blocks(Params(), week, make(), bond_factor=factor)
    else:
        r = run_blocks(Params(), week, make(), capital=size * 1e6, bond_factor=factor, shared=True)
    return job, row(r)


def world_cell(job):
    world, name, quote = job
    make, factor, rule = WORLD_BOOKS[name]
    p = Params(concentrate=rule)
    out = []
    for seed in SEEDS:
        r = run_epoch(p, gbm(seed, 7 * DAY // DT, DT, **WORLDS[world]), DT, make(), bond_factor=factor, quote=quote)
        out.append(row(r))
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


def shown(be, top):
    if be is None:
        return "-"
    return bps(be) + ("+" if be == top else "")


def label(size):
    return "price taker" if size is None else f"{size:,} USDC ({100 * share_of_range(size):.0f}% of range)"


def main():
    tape_jobs = [(n, s, q) for n in TAPE_BOOKS for s in SIZES for q in DAILY_QUOTES]
    week_jobs = [(n, s) for n in TAPE_BOOKS for s in SIZES]
    world_jobs = [(w, n, q) for w in WORLDS for n in WORLD_BOOKS for q in WEEKLY_QUOTES]
    with Pool() as pool:
        tape = dict(pool.imap_unordered(tape_cell, tape_jobs, chunksize=1))
        week = dict(pool.imap_unordered(week_cell, week_jobs, chunksize=1))
        world = dict(pool.imap_unordered(world_cell, world_jobs, chunksize=1))

    ruled = [rows for (w, n, q), rows in world.items() if WORLD_BOOKS[n][2]] + list(tape.values()) + [[r] for r in week.values()]
    short = sum(x[3] for rows in ruled for x in rows)
    epochs = sum(len(rows) for rows in ruled)
    lines = [
        "# The seat",
        "",
        "The manager quotes a yield, depositors are owed the reference plus that yield at each close, and",
        "the manager keeps what is above and pays what is below. Profit is what the manager ends an epoch",
        "with, in bps of managed capital. The mark is the shipped one, smoothed over 900 seconds. Nothing",
        "is forgiven at a close. The bond column is what the book itself needs. To hold the seat a manager",
        "posts more than any book can need, 9.6% of capital at a quote of zero.",
        "",
        f"G1. Epochs short at the mark, over every run in this file under the rules as shipped: {short} of {epochs:,}.",
        "",
        "## Held-out worlds, weekly epochs, seeds 10,000 to 10,399",
        "",
        "These worlds have arbitrage flow only, which is the worst case for anyone providing liquidity.",
        "Quotes are per week. Break-even is the quote at which mean profit is zero, and a dash means the",
        "book loses money at a quote of zero. The last two rows are books the hook refuses, run with the",
        "rule switched off to show what it is there for.",
        "",
        "| world | book | bond at quote 0 | mean profit at quote 0 | at 25 bps | at 50 | at 100 | break-even quote, bps a week | weeks in profit at quote 0 | worst week at quote 0 |",
        "|---|---|---|---|---|---|---|---|---|---|",
    ]
    for w in WORLDS:
        for n in WORLD_BOOKS:
            rows0 = world[(w, n, 0.0)]
            means = [statistics.fmean(x[0] for x in world[(w, n, q)]) for q in WEEKLY_QUOTES]
            lines.append(
                f"| {w} | {n} | {100 * statistics.fmean(x[1] for x in rows0):.2f}% | "
                + " | ".join(bps(m) for m in means)
                + f" | {shown(break_even(WEEKLY_QUOTES, means), WEEKLY_QUOTES[-1])} | "
                f"{100 * sum(x[0] > 0 for x in rows0) / len(rows0):.0f}% | {bps(min(x[0] for x in rows0))} |"
            )

    lines += [
        "",
        "## Real tape, seven daily epochs",
        "",
        "One recorded week of the Unichain ETH/USDC 5 bps pool. Quotes are per day. A price taker earns",
        "on the price path as recorded, which suits a vault that is small against the pool. The sized",
        "rows share the fees that were really paid, as if the vault brought no volume of its own, which",
        "is the floor for a vault of that size.",
        "",
        "| book | vault | bond at quote 0 | week's profit at quote 0 | at 5 bps a day | at 10 | at 20 | at 40 | at 80 | break-even quote, bps a day | worst day at quote 0 |",
        "|---|---|---|---|---|---|---|---|---|---|---|",
    ]
    for n in TAPE_BOOKS:
        for s in SIZES:
            sums = [sum(x[0] for x in tape[(n, s, q)]) for q in DAILY_QUOTES]
            lines.append(
                f"| {n} | {label(s)} | {100 * max(x[1] for x in tape[(n, s, 0.0)]):.2f}% | "
                + " | ".join(bps(x) for x in sums)
                + f" | {shown(break_even(DAILY_QUOTES, [x / 7 for x in sums]), DAILY_QUOTES[-1])} | "
                f"{bps(min(x[0] for x in tape[(n, s, 0.0)]))} |"
            )

    lines += [
        "",
        "## Who can quote the most on the tape",
        "",
        "Break-even quote in bps a day, by size of vault.",
        "",
        "| vault | " + " | ".join(TAPE_BOOKS) + " | highest |",
        "|---|" + "---|" * (len(TAPE_BOOKS) + 1),
    ]
    for s in SIZES:
        be = {}
        for n in TAPE_BOOKS:
            sums = [sum(x[0] for x in tape[(n, s, q)]) for q in DAILY_QUOTES]
            be[n] = break_even(DAILY_QUOTES, [x / 7 for x in sums])
        best = max(be, key=lambda n: -1.0 if be[n] is None else be[n])
        lines.append(f"| {label(s)} | " + " | ".join(shown(be[n], DAILY_QUOTES[-1]) for n in TAPE_BOOKS) + f" | {best} |")

    lines += [
        "",
        "## The same tape as one weekly epoch",
        "",
        "One epoch is one sample. Profit at a quote of zero, which is the most that book could have",
        "quoted for the week and broken even.",
        "",
        "| vault | " + " | ".join(TAPE_BOOKS) + " |",
        "|---|" + "---|" * len(TAPE_BOOKS),
    ]
    for s in SIZES:
        lines.append(f"| {label(s)} | " + " | ".join(bps(week[(n, s)][0]) for n in TAPE_BOOKS) + " |")

    with open(os.path.join(HERE, "results", "seat.md"), "w") as f:
        f.write("\n".join(lines) + "\n")
    print("\n".join(lines))


if __name__ == "__main__":
    main()
