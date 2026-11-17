"""Bar A2: what it costs to shift the mark for a close, in the vault's own pool with no other
liquidity, by the share of the resting vault that the manager cannot move.
Usage: python3 exp_push.py"""
import math
import os
import statistics
from multiprocessing import Pool

from book import Book
from clmath import amounts
from paths import gbm, tape_blocks
from rules import DAY, Params, strike

HERE = os.path.dirname(os.path.abspath(__file__))
P = Params()
FLOORS = (0.0, 0.10, 0.20, 0.25, 0.33, 1.0)
ARRIVALS = (1, 12, 60)
MISMATCH = 0.5
PUSHES = [1e-5 * 1.12**i for i in range(90)]
HOLDS = [1, 2, 5, 10, 20, 40, 80, 160, 320, 640, 900, 1800, 3600]
SEEDS = range(10_000, 10_400)
DT = 300


def depth():
    """Virtual token1 reserves of the reference range per unit of capital, at the strike."""
    ref = strike(P, 1.0, 50.0)
    return ref.liq * 50.0


def cycle(share, push):
    """Attacker's loss, as a fraction of vault capital, from one push of the price by the
    given fraction through the floor, followed by an arbitrageur trading it back to the edge
    of the fee band. Liquidity is taken as flat near the price."""
    edge = 1 / math.sqrt(1 - P.fee)
    target = math.sqrt(1 + push)
    if target <= edge:
        return 0.0
    return share * depth() * (target - edge) * (1 / (1 - P.fee) - 1 / (target * edge))


def first(share, push):
    """Loss from the first push, which starts from the true price."""
    target = math.sqrt(1 + push)
    return share * depth() * (target - 1) * (1 / (1 - P.fee) - 1 / target)


def best(share, every):
    """Best profit over the size of the push and how long it is held, as a fraction of
    capital, with the arbitrageur arriving every given number of blocks."""
    rho = P.twap / (P.twap + 1)
    top = (0.0, 0.0, 0)
    for push in PUSHES:
        for hold in HOLDS:
            pushes = math.ceil(hold / every)
            cost = first(share, push) + (pushes - 1) * cycle(share, push)
            shift = math.log(1 + push) * (1 - rho**hold)
            profit = MISMATCH * shift - cost
            if profit > top[0]:
                top = (profit, push, hold)
    return top


def supply(seed_sigma):
    """Two-sided liquidity a swap-free move into the new reference range can reach after a
    passive week, as a share of the new reference liquidity."""
    seed, sigma = seed_sigma
    k = P.fee / (1 - P.fee)
    floor, ceil = math.sqrt(1 - P.fee), 1 / math.sqrt(1 - P.fee)
    path = gbm(seed, 7 * DAY // DT, DT, sigma)
    ref = strike(P, 1e6, path[0])
    book = Book(*amounts(ref.liq, ref.sa, ref.sb, path[0]))
    book.move(ref.lo, ref.hi, path[0], P.spacing)
    pool = path[0]
    for true in path[1:]:
        nxt = min(max(pool, true * floor), true * ceil)
        if nxt != pool:
            book.accrue(pool, nxt, k)
            pool = nxt
    new = strike(P, book.value(pool), pool)
    book.move(new.lo, new.hi, pool, P.spacing)
    two = max((leg.liq for leg in book.legs if leg.lo == new.lo and leg.hi == new.hi), default=0.0)
    return two / new.liq


def tape_depth():
    seen = [(s, liq) for _, prices in tape_blocks() for s, liq in prices]
    return statistics.median(liq * s for s, liq in seen) / 1e6


def bps(x):
    return f"{1e4 * x:.2f}"


def main():
    lines = [
        "# Shifting the mark",
        "",
        "The vault's own pool with no other liquidity. An attacker pushes the price at the end of a block",
        "so the next block opens on it, an arbitrageur trades it back to the edge of the fee band, and the",
        "attacker pushes again, for as long as pays, ending at a deadline. The gain is the shift in the",
        f"mark times how mismatched the book is against the line, taken at its largest ({MISMATCH} of capital per",
        "unit of price, a book held in one token). The floor is the share of a balanced vault's resting",
        "liquidity that stays in place whatever the manager does. Depth is taken as the floor alone.",
        "",
        "| floor | arbitrage every block: best profit, bps of capital | push | held, s | every 12 blocks | every 60 blocks |",
        "|---|---|---|---|---|---|",
    ]
    passing = None
    for share in FLOORS:
        if share == 0.0:
            lines.append("| none | unbounded: the price moves for nothing, so the whole requirement can be taken | any | any | unbounded | unbounded |")
            continue
        cells = [best(share, every) for every in ARRIVALS]
        if passing is None and cells[0][0] <= 5e-4:
            passing = share
        lines.append(
            f"| {100 * share:.0f}% | {bps(cells[0][0])} | {100 * cells[0][1]:.3f}% | {cells[0][2]:,} | {bps(cells[1][0])} | {bps(cells[2][0])} |"
        )
    free = MISMATCH * math.log(1 / (1 - P.fee))
    lines += [
        "",
        f"Of every figure above, {bps(free)} bps is the shift available inside the fee band, where no arbitrageur",
        "trades and the price costs nothing to rest. No floor removes it.",
        "",
        f"A2a. Smallest floor with a best profit of at most 5 bps of capital under arbitrage every block: "
        + (f"{100 * passing:.0f}%." if passing else "none."),
    ]

    d = tape_depth()
    rho = P.twap / (P.twap + 1)
    lines += [
        "",
        "## At the depth of the real tape",
        "",
        f"The recorded pool's virtual depth is {d:,.0f} USDC. Cost of holding a push across blocks against an",
        "arbitrageur every block, and the vault above which it pays for a book held in one token:",
        "",
        "| push | held, s | mark moves, bps | attacker loses, USDC | vault size above which it pays, USDC |",
        "|---|---|---|---|---|",
    ]
    edge = 1 / math.sqrt(1 - P.fee)
    for push, hold in ((0.001, 60), (0.001, 900), (0.005, 60), (0.005, 900), (0.02, 900)):
        target = math.sqrt(1 + push)
        once = d * (target - 1) * (1 / (1 - P.fee) - 1 / target)
        again = d * (target - edge) * (1 / (1 - P.fee) - 1 / (target * edge))
        loss = once + (hold - 1) * again
        shift = math.log(1 + push) * (1 - rho**hold)
        lines.append(f"| {100 * push:.1f}% | {hold:,} | {bps(shift)} | {loss:,.0f} | {loss / (MISMATCH * shift):,.0f} |")

    jobs = [(seed, sigma) for sigma in (0.6, 1.0) for seed in SEEDS]
    with Pool() as pool:
        out = pool.map(supply, jobs, chunksize=8)
    lines += [
        "",
        "## How one-sided an open is",
        "",
        "After a week at rest the vault is moved into the new reference range with no swap. Liquidity it",
        "can rest on both sides of the price, as a share of a balanced vault's. Below the floor share the",
        "mark is read only across the one-sided position. Seeds 10,000 to 10,399.",
        "",
        "| volatility | mean | 25th percentile | 5th percentile | 1st percentile | opens at or above 10% | 20% | 25% | 33% |",
        "|---|---|---|---|---|---|---|---|---|",
    ]
    for j, sigma in enumerate((0.6, 1.0)):
        xs = sorted(out[j * len(SEEDS) : (j + 1) * len(SEEDS)])
        q = lambda p: xs[int(p * len(xs))]
        reach = lambda t: f"{100 * sum(x >= t for x in xs) / len(xs):.1f}%"
        lines.append(
            f"| {100 * sigma:.0f}% | {100 * statistics.fmean(xs):.0f}% | {100 * q(0.25):.0f}% | {100 * q(0.05):.0f}% | {100 * q(0.01):.0f}% | "
            f"{reach(0.10)} | {reach(0.20)} | {reach(0.25)} | {reach(0.33)} |"
        )
    with open(os.path.join(HERE, "results", "push.md"), "w") as f:
        f.write("\n".join(lines) + "\n")
    print("\n".join(lines))


if __name__ == "__main__":
    main()
