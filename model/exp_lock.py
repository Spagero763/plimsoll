"""Bar H3: what it is worth to decide after seeing which way a close will be struck, by how
long before the deadline the decision has to be locked. Usage: python3 exp_lock.py"""
import math
import os
import statistics
from multiprocessing import Pool

from book import Book
from clmath import amounts, range_around
from paths import gbm
from policies import fit
from rules import DAY, Params, concentrate, gap, strike

HERE = os.path.dirname(os.path.abspath(__file__))
DT = 60
STEPS = 7 * DAY // DT
SEEDS = range(10_000, 10_400)
LOCKS = (0, 900, 1800, 3600)
BOOKS = {"passive, quote 30 bps": (None, 0.003), "static 10%": (0.10, 0.0), "static 2%": (0.02, 0.0), "static 0.5%": (0.005, 0.0)}
CAPITAL = 1e6


def error(ref, book, true, mark):
    """How much better the manager does at a close struck at the mark than at the price."""
    return (gap(ref, book, true) - gap(ref, book, mark)) / CAPITAL


def cell(seed):
    p = Params()
    k = p.fee / (1 - p.fee)
    floor, ceil = math.sqrt(1 - p.fee), 1 / math.sqrt(1 - p.fee)
    decay = (p.twap / (p.twap + 1)) ** DT
    path = gbm(seed, STEPS, DT, 0.6)
    start = path[0]
    held = strike(p, CAPITAL, start)
    vaults = {}
    for name, (width, quote) in BOOKS.items():
        ref = strike(p, CAPITAL, start, quote)
        want = (ref.lo, ref.hi) if width is None else fit(ref, *range_around(start, width, p.spacing), start, p.spacing)
        book = Book(*amounts(held.liq, held.sa, held.sb, start))
        book.rest(held.lo, held.hi, start, p.spacing, p.floor)
        vaults[name] = (ref, concentrate(p, ref, book, *want, start))
    at = {STEPS - lock // DT: lock for lock in LOCKS}
    seen = {name: {} for name in BOOKS}
    pool, smooth = start, math.log(start)
    for i in range(1, STEPS + 1):
        nxt = min(max(pool, path[i] * floor), path[i] * ceil)
        if nxt != pool:
            for _, book in vaults.values():
                book.accrue(pool, nxt, k)
            pool = nxt
        smooth += (math.log(pool) - smooth) * (1 - decay)
        if i in at:
            for name, (ref, book) in vaults.items():
                seen[name][at[i]] = error(ref, book, path[i], math.exp(smooth))
    return seen


def bps(x):
    return f"{1e4 * x:.2f}"


def main():
    with Pool() as pool:
        out = pool.map(cell, SEEDS, chunksize=8)
    lines = [
        "# The lock",
        "",
        "A close is struck at a mark that trails the price, so each close is a little better or worse for",
        "the manager than one struck at the price itself, and the opposite for whoever joins at that open.",
        "The error is zero on average. Someone who could decide to leave, bid or deposit after seeing its",
        "sign would collect the favourable half. The table is what that choice is worth per close, in bps",
        "of capital, when the decision has to be made a given time before the deadline with the error as",
        "it stood then. 60% volatility, weekly epochs, 60-second grid, seeds 10,000 to 10,399.",
        "",
        "| book | error at the close, mean | standard deviation | choosing at the deadline | locked 900 s before | 1,800 s | 3,600 s |",
        "|---|---|---|---|---|---|---|",
    ]
    worst = {lock: 0.0 for lock in LOCKS}
    for name in BOOKS:
        final = [o[name][0] for o in out]
        cells = []
        for lock in LOCKS:
            sign = [o[name][lock] for o in out]
            leave = statistics.fmean(e if s > 0 else 0.0 for e, s in zip(final, sign))
            join = statistics.fmean(-e if s < 0 else 0.0 for e, s in zip(final, sign))
            best = max(leave, join)
            worst[lock] = max(worst[lock], best)
            cells.append(bps(best))
        lines.append(f"| {name} | {bps(statistics.fmean(final))} | {bps(statistics.pstdev(final))} | " + " | ".join(cells) + " |")
    lines += ["", "Largest over the books: " + ", ".join(f"{bps(worst[lock])} at {lock:,} s" for lock in LOCKS) + "."]
    passing = [lock for lock in LOCKS[1:] if worst[lock] <= 0.5e-4]
    lines.append(f"H3. Shortest lock that keeps the choice under 0.5 bps for every book: {f'{passing[0]:,} s' if passing else 'none'}.")
    with open(os.path.join(HERE, "results", "lock.md"), "w") as f:
        f.write("\n".join(lines) + "\n")
    print("\n".join(lines))


if __name__ == "__main__":
    main()
