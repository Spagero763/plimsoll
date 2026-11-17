"""What a manager who does nothing inherits. After a passive week the vault is moved into the
new reference range with no swap. Against a reference struck as a balanced range of the same
value it starts mismatched; against its own tokens at rest it does not.
Usage: python3 exp_inherit.py"""
import math
import os
import statistics
from multiprocessing import Pool

from book import Book
from clmath import amounts
from paths import gbm
from rules import DAY, Params, gap, strike, worst_gap

HERE = os.path.dirname(os.path.abspath(__file__))
P = Params()
DT = 300
WEEK = 7 * DAY // DT
SEEDS = range(10_000, 10_400)
CAPITAL = 1e6


def walk(book, path, pool):
    k = P.fee / (1 - P.fee)
    floor, ceil = math.sqrt(1 - P.fee), 1 / math.sqrt(1 - P.fee)
    for true in path:
        nxt = min(max(pool, true * floor), true * ceil)
        if nxt != pool:
            book.accrue(pool, nxt, k)
            pool = nxt
    return pool


def idle(book, spot):
    out = Book(book.x, book.y)
    for leg in book.legs:
        x, y = amounts(leg.liq, leg.sa, leg.sb, spot)
        out.x += x + leg.f0
        out.y += y + leg.f1
    return out


def cell(job):
    seed, sigma = job
    path = gbm(seed, 2 * WEEK, DT, sigma)
    first = strike(P, CAPITAL, path[0])
    book = Book(*amounts(first.liq, first.sa, first.sb, path[0]))
    book.move(first.lo, first.hi, path[0], P.spacing)
    pool = walk(book, path[1 : WEEK + 1], path[0])

    balanced = strike(P, book.value(pool), pool)
    book = idle(book, pool)
    book.move(balanced.lo, balanced.hi, pool, P.spacing)
    rested = book.copy()
    need = worst_gap(balanced, book) / CAPITAL
    end = walk(book, path[WEEK + 1 :], pool)
    against_balanced = -gap(balanced, book, end) / CAPITAL
    against_rest = (book.value(end) - rested.value(end)) / CAPITAL
    return need, against_balanced, against_rest


def bps(x):
    return f"{1e4 * x:.1f}"


def main():
    lines = [
        "# What a do-nothing manager inherits",
        "",
        "Two weeks. The vault sits in the reference range for the first, is moved into the new reference",
        "range with no swap at the open, and sits again. The manager does nothing and quotes nothing.",
        "Result of the second week in bps of capital, against a line struck as a balanced range of the",
        "same value, and against the vault's own tokens at rest. Seeds 10,000 to 10,399.",
        "",
        "| volatility | line | bond needed at the open, mean | largest | result of the week, mean | standard deviation | weeks behind | worst week |",
        "|---|---|---|---|---|---|---|---|",
    ]
    for sigma in (0.6, 1.0):
        with Pool() as pool:
            out = pool.map(cell, [(s, sigma) for s in SEEDS], chunksize=8)
        need = [o[0] for o in out]
        for name, i in (("balanced range", 1), ("own tokens at rest", 2)):
            xs = [o[i] for o in out]
            mean_need = 100 * statistics.fmean(need) if i == 1 else 0.0
            top_need = 100 * max(need) if i == 1 else 0.0
            lines.append(
                f"| {100 * sigma:.0f}% | {name} | {mean_need:.2f}% | {top_need:.2f}% | "
                f"{bps(statistics.fmean(xs))} | {bps(statistics.pstdev(xs))} | {100 * sum(x < 0 for x in xs) / len(xs):.0f}% | {bps(min(xs))} |"
            )
    with open(os.path.join(HERE, "results", "inherit.md"), "w") as f:
        f.write("\n".join(lines) + "\n")
    print("\n".join(lines))


if __name__ == "__main__":
    main()
