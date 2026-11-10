"""Bars T1 and C1: what the lag between the mark and the price at close does to a settlement,
by kind of mark and epoch length. Usage: python3 exp_timing.py K REPOSITION_DAYS LIQUIDATION_HOURS
"""
import os
import statistics
import sys
from multiprocessing import Pool

from paths import gbm
from policies import Passive, Static
from rules import DAY, Params
from sim import run_epoch

HERE = os.path.dirname(os.path.abspath(__file__))
DT = 60
SEEDS = range(10_000, 10_200)
MARKS = (("mean", 300), ("mean", 900), ("mean", 1800), ("smoothed", 900), ("smoothed", 1800))
WIDTHS = (0.01, 0.05, 0.10)
EPOCHS = (7, 14)


def cell(job):
    k, rep, liq, days, (kind, window), width, seed = job
    p = Params(
        k=k,
        epoch=days * DAY,
        twap=window,
        ema=kind == "smoothed",
        reposition_horizon=rep * DAY,
        liquidation_horizon=liq * 3600,
    )
    path = gbm(seed, days * DAY // DT, DT, 0.6)
    policy = Passive() if width is None else Static(width)
    r = run_epoch(p, path, DT, policy)
    return (days, (kind, window), width, seed), (r.gap_true - r.gap_mark, r.fees, r.liquidated)


def quantile(xs, q):
    xs = sorted(xs)
    return xs[min(len(xs) - 1, int(q * len(xs)))]


def main(k, rep, liq):
    jobs = [(k, rep, liq, d, w, width, s) for d in EPOCHS for w in MARKS for width in WIDTHS for s in SEEDS]
    jobs += [(k, rep, liq, d, MARKS[2], None, s) for d in EPOCHS for s in SEEDS]
    with Pool() as pool:
        out = dict(pool.imap_unordered(cell, jobs, chunksize=16))

    lines = [
        "# Settlement timing",
        "",
        "Difference between the gap at the true closing price and the gap at the mark, for static books",
        "at 60% volatility on a 60-second grid, held-out seeds 10,000 to 10,199. Positive means depositors",
        "were owed more than the mark paid. Epochs that ended in liquidation are left out.",
        "",
        "| epoch | mark | book | mean, bps | median size, bps | 95th pct size, bps | share over 5 bps | median as share of reference fees | 95th pct as share of reference fees |",
        "|---|---|---|---|---|---|---|---|---|",
    ]
    for d in EPOCHS:
        ref_fees = statistics.median(out[(d, MARKS[2], None, s)][1] for s in SEEDS)
        for w in MARKS:
            for width in WIDTHS:
                diffs = [out[(d, w, width, s)][0] for s in SEEDS if not out[(d, w, width, s)][2]]
                size = [abs(x) for x in diffs]
                lines.append(
                    f"| {d} d | {w[0]} {w[1]} s | static {width:.0%} | {1e4 * statistics.fmean(diffs):.2f} | "
                    f"{1e4 * statistics.median(size):.1f} | {1e4 * quantile(size, 0.95):.1f} | "
                    f"{100 * sum(x > 0.0005 for x in size) / len(size):.0f}% | "
                    f"{100 * statistics.median(size) / ref_fees:.0f}% | {100 * quantile(size, 0.95) / ref_fees:.0f}% |"
                )
        lines.append(f"| {d} d | | reference range fee income, median | {1e4 * ref_fees:.1f} | | | | | |")
    path = os.path.join(HERE, "results", "timing.md")
    with open(path, "w") as f:
        f.write("\n".join(lines) + "\n")
    print("\n".join(lines))


if __name__ == "__main__":
    main(float(sys.argv[1]), int(sys.argv[2]), int(sys.argv[3]))
