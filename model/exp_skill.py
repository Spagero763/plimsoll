"""Bar E: how many epochs of results it takes to tell a book from a manager who picks a width
at random each epoch. Usage: python3 exp_skill.py"""
import math
import os
import random
import statistics
from multiprocessing import Pool

from paths import bootstrap, gbm, tape_blocks, tape_log_returns
from policies import Passive, Static
from rules import DAY, Params
from sim import run_blocks, run_epoch

HERE = os.path.dirname(os.path.abspath(__file__))
DT = 300
STEPS = 7 * DAY // DT
SEEDS = range(10_000, 10_400)
BOOKS = {"at rest": None, "10%": 0.10, "5%": 0.05, "2%": 0.02, "1%": 0.01, "0.5%": 0.005}
WORLDS = ("vol 60%", "tape bootstrap")
Z = 1.645 + 0.842

_returns = None


def make(width):
    return Passive() if width is None else Static(width)


def result(r):
    return max(0.0, -r.gap_mark) - r.paid


def cell(job):
    world, seed = job
    global _returns
    if world == "tape bootstrap":
        if _returns is None:
            _returns = tape_log_returns(DT)
        path = bootstrap(_returns, seed, STEPS, 72)
    else:
        path = gbm(seed, STEPS, DT, 0.6)
    p = Params()
    return job, {name: result(run_epoch(p, path, DT, make(width))) for name, width in BOOKS.items()}


def days():
    blocks = tape_blocks()
    start = blocks[0][0]
    out = [[] for _ in range(7)]
    for b in blocks:
        i = (b[0] - start) // DAY
        if i < 7:
            out[i].append(b)
    p = Params(epoch=DAY)
    return [{name: result(run_blocks(p, day, make(width))) for name, width in BOOKS.items()} for day in out]


def needed(mean, sd):
    if mean == 0:
        return "never"
    n = (Z * sd / abs(mean)) ** 2
    return f"{max(2, math.ceil(n)):,}"


def table(rows, unit):
    """rows: one dict of results per epoch. The random manager takes one book per epoch."""
    rng = random.Random(7)
    names = list(BOOKS)
    picks = [rng.choice(names) for _ in rows]
    rand = [row[pick] for row, pick in zip(rows, picks)]
    out = [
        f"| book | mean result, bps a {unit} | standard deviation | against the random manager, bps | epochs to tell them apart on the same {unit}s | on different {unit}s |",
        "|---|---|---|---|---|---|",
    ]
    for name in names:
        own = [row[name] for row in rows]
        paired = [a - b for a, b in zip(own, rand)]
        gap = statistics.fmean(paired)
        apart = math.sqrt(statistics.pvariance(own) + statistics.pvariance(rand))
        out.append(
            f"| {name} | {1e4 * statistics.fmean(own):.1f} | {1e4 * statistics.pstdev(own):.1f} | {1e4 * gap:+.1f} | "
            f"{needed(gap, statistics.pstdev(paired))} | {needed(gap, apart)} |"
        )
    out.append(f"| random | {1e4 * statistics.fmean(rand):.1f} | {1e4 * statistics.pstdev(rand):.1f} | | | |")
    return out


def main():
    jobs = [(w, s) for w in WORLDS for s in SEEDS]
    with Pool() as pool:
        out = dict(pool.imap_unordered(cell, jobs, chunksize=8))
    lines = [
        "# Telling a book from a random one",
        "",
        "The manager's result for an epoch is what it keeps above the line or pays below it, at a quote of",
        "zero. The random manager picks one of the books below at each open. The last two columns are how",
        "many epochs it takes for the difference to show at the 5% level with four chances in five, when",
        "the two are compared on the same epochs and when each is only seen on its own.",
        "",
    ]
    for world in WORLDS:
        rows = [out[(world, s)] for s in SEEDS]
        lines += [f"## {world}, weekly epochs, arbitrage flow only", "", *table(rows, "week"), ""]
    lines += [
        "## Real tape, seven daily epochs, price taker",
        "",
        "Seven days is not a sample to rest anything on. It is here because it is the only world with",
        "real order flow, where the ordering of the books is the other way round.",
        "",
        *table(days(), "day"),
    ]
    with open(os.path.join(HERE, "results", "skill.md"), "w") as f:
        f.write("\n".join(lines) + "\n")
    print("\n".join(lines))


if __name__ == "__main__":
    main()
