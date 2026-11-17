"""Bar H7: how far below the line, at the true price, a close struck at the mark can leave
the vault, by how tight the book is and how late it was last moved. Usage: python3 exp_level.py"""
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
CAPITAL = 1e6
WIDTHS = {"passive": None, "5%": 0.05, "1%": 0.01, "narrowest": 0.0}  # each with the floor left in place
MOVED = (7200, 3600, 900, 60)


def cell(seed):
    p = Params()
    k = p.fee / (1 - p.fee)
    floor, ceil = math.sqrt(1 - p.fee), 1 / math.sqrt(1 - p.fee)
    decay = (p.twap / (p.twap + 1)) ** DT
    path = gbm(seed, STEPS, DT, 0.6)
    start = path[0]
    ref = strike(p, CAPITAL, start)
    resting = Book(*amounts(ref.liq, ref.sa, ref.sb, start))
    resting.rest(ref.lo, ref.hi, start, p.spacing, p.floor)
    at = {STEPS - late // DT: late for late in MOVED}
    live = {}
    pool, smooth = start, math.log(start)
    for i in range(1, STEPS + 1):
        nxt = min(max(pool, path[i] * floor), path[i] * ceil)
        if nxt != pool:
            resting.accrue(pool, nxt, k)
            for book in live.values():
                book.accrue(pool, nxt, k)
            pool = nxt
        smooth += (math.log(pool) - smooth) * (1 - decay)
        if i in at:
            for name, width in WIDTHS.items():
                if width is None:
                    continue
                want = fit(ref, *range_around(pool, width, p.spacing), pool, p.spacing)
                live[(name, at[i])] = concentrate(p, ref, resting, *want, pool)
    mark, true = math.exp(smooth), path[STEPS]
    out = {("passive", late): (gap(ref, resting, true) - gap(ref, resting, mark)) / CAPITAL for late in MOVED}
    for key, book in live.items():
        out[key] = (gap(ref, book, true) - gap(ref, book, mark)) / CAPITAL
    return out


def main():
    with Pool() as pool:
        out = pool.map(cell, SEEDS, chunksize=8)
    lines = [
        "# The level at a close",
        "",
        "A close is struck at the mark. This is how far below the line the vault then sits at the true",
        "price, in bps of capital, mean and standard error. The vault rests in the reference range all week",
        "and is moved once into the book shown, the given time before the deadline. 60% volatility, weekly",
        "epochs, 60-second grid, seeds 10,000 to 10,399.",
        "",
        "| book | moved 7,200 s before | 3,600 s | 900 s | 60 s |",
        "|---|---|---|---|---|",
    ]
    means = {}
    for name in WIDTHS:
        cells = []
        for late in MOVED:
            xs = [o[(name, late)] for o in out]
            means[(name, late)] = statistics.fmean(xs)
            cells.append(f"{1e4 * means[(name, late)]:.2f} +- {1e4 * statistics.stdev(xs) / math.sqrt(len(xs)):.2f}")
        lines.append(f"| {name} | " + " | ".join(cells) + " |")
    inside = max(max(means[(n, 900)], means[(n, 60)]) - min(means[(n, 7200)], means[(n, 3600)]) for n in WIDTHS)
    lines += [
        "",
        f"H7. Largest amount by which a move inside the lock worsens the level against the same book moved before it: {1e4 * inside:.2f} bps. "
        + ("The book is frozen inside the lock." if inside > 2e-4 else "No freeze is needed."),
    ]
    with open(os.path.join(HERE, "results", "level.md"), "w") as f:
        f.write("\n".join(lines) + "\n")
    print("\n".join(lines))


if __name__ == "__main__":
    main()
