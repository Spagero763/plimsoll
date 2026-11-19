"""Bar G4: the tape result on further weeks of the same pool, fetched with fetch.py.
Usage: python3 exp_weeks.py"""
import os
import statistics
from multiprocessing import Pool

from paths import tape_blocks
from policies import Churn, Passive, Static
from rules import DAY, Params, strike
from sim import run_blocks

HERE = os.path.dirname(os.path.abspath(__file__))
WEEKS = {
    "week 1, blocks 56,660,356 to 57,265,071": "week1.csv.gz",
    "week 2, blocks 57,265,072 to 57,869,871": "week2.csv.gz",
    "week 3, blocks 57,869,872 to 58,474,671": "week3.csv.gz",
}
BOOKS = {
    "at rest": (Passive, 1.0),
    "10%": (lambda: Static(0.10), 1.0),
    "5%": (lambda: Static(0.05), 1.0),
    "2%": (lambda: Static(0.02), 1.0),
    "1%": (lambda: Static(0.01), 1.0),
    "churn 2% / 100 ticks": (lambda: Churn(0.02, 100), 4.0),
}
SIZES = (None, 30_000, 100_000, 300_000, 1_000_000)
QUOTES = (0.0, 0.0005, 0.0010, 0.0020, 0.0040, 0.0080)

_days = {}


def days(name):
    if name not in _days:
        blocks = tape_blocks(os.path.join(HERE, "data", WEEKS[name]))
        start = blocks[0][0]
        out = [[] for _ in range(7)]
        for b in blocks:
            i = (b[0] - start) // DAY
            if i < 7:
                out[i].append(b)
        _days[name] = [d for d in out if len(d) > 1]
    return _days[name]


def cell(job):
    week, book, size, quote = job
    make, factor = BOOKS[book]
    p = Params(epoch=DAY)
    total = 0.0
    for day in days(week):
        if size is None:
            r = run_blocks(p, day, make(), bond_factor=factor, quote=quote)
        else:
            r = run_blocks(p, day, make(), capital=size * 1e6, bond_factor=factor, shared=True, quote=quote)
        total += max(0.0, -r.gap_mark) - r.paid
    return job, total / len(days(week))


def break_even(means):
    if means[0] <= 0:
        return None
    for (q0, m0), (q1, m1) in zip(zip(QUOTES, means), zip(QUOTES[1:], means[1:])):
        if m1 <= 0:
            return q0 + (q1 - q0) * m0 / (m0 - m1)
    return QUOTES[-1]


def shown(be):
    if be is None:
        return "-"
    return f"{1e4 * be:.1f}" + ("+" if be == QUOTES[-1] else "")


def facts(week):
    seen = [(s, liq) for day in days(week) for _, prices in day for s, liq in prices]
    first, last = seen[0][0] ** 2 * 1e12, seen[-1][0] ** 2 * 1e12
    low, high = min(s for s, _ in seen) ** 2 * 1e12, max(s for s, _ in seen) ** 2 * 1e12
    return len(seen), first, last, low, high, statistics.fmean(liq for _, liq in seen)


def main():
    jobs = [(w, b, s, q) for w in WEEKS for b in BOOKS for s in SIZES for q in QUOTES]
    with Pool() as pool:
        out = dict(pool.imap_unordered(cell, jobs, chunksize=4))
    lines = [
        "# Further weeks of the same pool",
        "",
        "The ETH/USDC 0.05% pool with no hook on Unichain, one week of its swaps at a time, seven daily",
        "epochs each. Break-even quote in bps a day: the most a manager running that book could have",
        "quoted and not lost money over the week. A dash means it lost at a quote of zero. A price taker",
        "earns on the price path as recorded. The sized rows share the fees that were really paid.",
        "",
    ]
    held = 0
    for week in WEEKS:
        swaps, first, last, low, high, depth = facts(week)
        p = Params()
        lines += [
            f"## {week}",
            "",
            f"{swaps:,} swaps. Price {first:,.0f} to {last:,.0f}, low {low:,.0f}, high {high:,.0f}.",
            "",
            "| vault | " + " | ".join(BOOKS) + " | highest |",
            "|---|" + "---|" * (len(BOOKS) + 1),
        ]
        seen0 = days(week)[0][0][1][0][0]
        for size in SIZES:
            be = {b: break_even([out[(week, b, size, q)] for q in QUOTES]) for b in BOOKS}
            best = max(be, key=lambda b: -1.0 if be[b] is None else be[b])
            if size is None:
                label = "price taker"
                held += best != "at rest"
            else:
                ref = strike(p, size * 1e6, seen0)
                label = f"{size:,} USDC ({100 * ref.liq / (ref.liq + depth):.0f}% of range)"
            lines.append(f"| {label} | " + " | ".join(shown(be[b]) for b in BOOKS) + f" | {best} |")
        lines.append("")
    lines.append(f"G4. As a price taker, a book other than resting quotes the most in {held} of {len(WEEKS)} weeks, the two further ones included: " + ("pass." if held == len(WEEKS) else "fail."))
    with open(os.path.join(HERE, "results", "weeks.md"), "w") as f:
        f.write("\n".join(lines) + "\n")
    print("\n".join(lines))


if __name__ == "__main__":
    main()
