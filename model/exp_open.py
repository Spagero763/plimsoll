"""Bar H4: the bond a bid has to post. It must cover whatever book the new manager inherits,
and the vault's move into the new reference range. Usage: python3 exp_open.py"""
import math
import os
import random

from book import Book, Leg
from clmath import LOG_TICK, range_around
from paths import START
from rules import Params, strike, worst_gap
from vault import cap_rate

HERE = os.path.dirname(os.path.abspath(__file__))
CASES = 20_000
CAPITAL = 1e6
GUARDS = (10, 25, 50, 100)
MARGINS = (0.0001, 0.0002, 0.0005, 0.0010)
QUOTES = (0.0, 0.003, 0.01)
P = Params()


def inherited(rng, mark):
    """A book some earlier manager could have left, with deposits lying undeployed, scaled
    to be worth the capital at the mark."""
    book = Book()
    kind = rng.randrange(6)
    if kind == 0:
        book.x = 1.0
    elif kind == 1:
        book.y = 1.0
    else:
        for _ in range(rng.choice((1, 1, 2))):
            centre = mark * math.exp(rng.uniform(-0.25, 0.25))
            lo, hi = range_around(centre, rng.choice((0.0015, 0.005, 0.02, 0.1, 0.2)), P.spacing)
            leg = Leg(rng.uniform(0.1, 10.0), lo, hi)
            if rng.random() < 0.5:
                leg.f0, leg.f1 = rng.uniform(0, 0.002) * leg.liq / mark, rng.uniform(0, 0.002) * leg.liq * mark
            book.legs.append(leg)
        if kind >= 4:
            worth = book.value(mark)
            book.x = rng.uniform(0, 2) * worth / (mark * mark)
            book.y = rng.uniform(0, 2) * worth
    scale = CAPITAL / book.value(mark)
    book.x *= scale
    book.y *= scale
    for leg in book.legs:
        leg.liq *= scale
        leg.f0 *= scale
        leg.f1 *= scale
    return book


def main():
    rng = random.Random(404)
    as_found = 0.0
    moved = {g: [] for g in GUARDS}
    for _ in range(CASES):
        mark = START * math.exp(rng.uniform(-0.3, 0.3))
        book = inherited(rng, mark)
        quote = rng.choice(QUOTES)
        ref = strike(P, CAPITAL, mark, quote)
        rate = cap_rate(P, mark, quote)
        as_found = max(as_found, worst_gap(ref, book) / CAPITAL - rate)
        for g in GUARDS:
            spot = mark * math.exp(0.5 * LOG_TICK * rng.uniform(-g, g))
            new = book.copy()
            new.move(ref.lo, ref.hi, spot, P.spacing)
            moved[g].append(worst_gap(ref, new) / CAPITAL - rate)

    def bps(x):
        return f"{1e4 * x:.3f}"

    lines = [
        "# The bond a bid posts",
        "",
        f"{CASES:,} random inherited books, each worth the capital at the mark: one or two positions anywhere",
        "within 25% of the mark at half-widths from 0.15% to 20%, with and without owed fees and undeployed",
        "deposits, and books held entirely in one token. Quotes of 0, 30 and 100 bps. The cap is what a",
        "book held entirely in token1 needs against the new line.",
        "",
        f"Largest requirement of a book as inherited, over the cap: {bps(as_found)} bps of capital.",
        "",
        "After the vault is moved into the new reference range with the pool price off the mark by up to",
        "the guard, requirement over the cap in bps of capital:",
        "",
        "| guard, ticks | largest | 99.9th percentile | cases over the cap |",
        "|---|---|---|---|",
    ]
    for g in GUARDS:
        xs = sorted(moved[g])
        lines.append(f"| {g} | {bps(xs[-1])} | {bps(xs[int(0.999 * len(xs))])} | {sum(x > 1e-12 for x in xs):,} |")
    worst = max(moved[P.guard])
    passing = [m for m in MARGINS if worst <= m]
    lines += ["", f"H4. Smallest margin that covers every case at a guard of {P.guard} ticks: " + (f"{1e4 * passing[0]:.0f} bps." if passing else "none.")]
    with open(os.path.join(HERE, "results", "open.md"), "w") as f:
        f.write("\n".join(lines) + "\n")
    print("\n".join(lines))


if __name__ == "__main__":
    main()
