"""Bar H4: the bond a seat has to carry at an open. It must cover the book the manager
inherits and the vault's move to rest. Usage: python3 exp_open.py"""
import math
import os
import random

from book import Book, Leg
from clmath import LOG_TICK, range_around
from paths import START
from rules import MAX_SQRT, Params, cap, strike_from, worst_gap

HERE = os.path.dirname(os.path.abspath(__file__))
CASES = 20_000
CAPITAL = 1e6
GUARDS = (10, 25, 50)
MARGINS = (0.0001, 0.0002, 0.0005, 0.0010, 0.0025, 0.0050)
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


def rested(rng, mark):
    """A vault that was at rest through the close: the tokens of some mix, placed across an
    earlier reference range, then walked to the mark, with fees owed and deposits waiting."""
    old = mark * math.exp(rng.uniform(-0.12, 0.12))
    share = rng.choice((0.0, 0.1, 0.3, 0.5, 0.5, 0.7, 0.9, 1.0))
    book = Book(share * CAPITAL / old**2, (1 - share) * CAPITAL)
    frame = strike_from(P, book.x, book.y, old)
    book.rest(frame.lo, frame.hi, old, P.spacing, P.floor)
    book.accrue(old, mark, P.fee / (1 - P.fee))
    if rng.random() < 0.4:
        worth = book.value(mark)
        book.x += rng.uniform(0, 0.3) * worth / (mark * mark)
        book.y += rng.uniform(0, 0.3) * worth
    scale = CAPITAL / book.value(mark)
    book.x *= scale
    book.y *= scale
    for leg in book.every():
        leg.liq *= scale
        leg.f0 *= scale
        leg.f1 *= scale
    return book


def run(make, seed):
    rng = random.Random(seed)
    over_cap = 0.0
    needs = []
    moved = {g: [] for g in GUARDS}
    for _ in range(CASES):
        mark = START * math.exp(rng.uniform(-0.3, 0.3))
        book = make(rng, mark)
        quote = rng.choice(QUOTES)
        line = strike_from(P, *book.tokens(mark), mark, quote)
        as_found = worst_gap(line, book)
        at_rest = quote / (1 + quote) * line.value(MAX_SQRT)
        over_cap = max(over_cap, (as_found - cap(line, CAPITAL, mark)) / CAPITAL)
        needs.append(max(as_found, at_rest) / CAPITAL)
        for g in GUARDS:
            spot = mark * math.exp(0.5 * LOG_TICK * rng.uniform(-g, g))
            new = book.copy()
            new.rest(line.lo, line.hi, spot, P.spacing, P.floor, mark)
            moved[g].append((worst_gap(line, new) - at_rest) / CAPITAL)
    needs.sort()
    return over_cap, needs, {g: sorted(xs) for g, xs in moved.items()}


def bps(x):
    return f"{1e4 * x:.2f}"


def table(moved):
    out = ["| guard, ticks | largest | 99.9th percentile | median | cases over 1% of capital |", "|---|---|---|---|---|"]
    for g in GUARDS:
        xs = moved[g]
        out.append(f"| {g} | {bps(xs[-1])} | {bps(xs[int(0.999 * len(xs))])} | {bps(xs[len(xs) // 2])} | {sum(x > 0.01 for x in xs):,} |")
    return out


def main():
    calm_cap, calm_needs, calm = run(rested, 404)
    wild_cap, wild_needs, wild = run(inherited, 405)
    lines = [
        "# The bond a seat carries at an open",
        "",
        "The line is the vault's own tokens at rest, struck at the mark. To take or keep the seat a bond",
        "has to cover the book as it stands and the same tokens at rest, which need the quote on the top",
        "of the line. The move to rest then runs with the pool price off the mark by up to the guard, so",
        "the vault does not land exactly on the line. The margin is there to cover the difference.",
        f"{CASES:,} cases of each kind, quotes of 0, 30 and 100 bps.",
        "",
        "## Vaults that were at rest through the close",
        "",
        "Any mix of the two tokens, at rest in a reference range struck up to 12% away, with fees owed and",
        "deposits waiting.",
        "",
        f"Bond to take the seat: median {100 * calm_needs[len(calm_needs) // 2]:.2f}% of capital, 95th percentile {100 * calm_needs[int(0.95 * len(calm_needs))]:.2f}%, largest {100 * calm_needs[-1]:.2f}%.",
        "Requirement after the move to rest, over what the tokens need at rest, in bps of capital:",
        "",
        *table(calm),
        "",
        "## Books carried across the close as a manager left them",
        "",
        "One or two positions anywhere within 25% of the mark at half-widths from 0.15% to 20%, books held",
        "in one token, with and without fees and deposits.",
        "",
        f"Bond to take the seat: median {100 * wild_needs[len(wild_needs) // 2]:.2f}% of capital, 95th percentile {100 * wild_needs[int(0.95 * len(wild_needs))]:.2f}%, largest {100 * wild_needs[-1]:.2f}%.",
        f"Largest requirement of a book as found, over the cap for its tokens: {bps(max(calm_cap, wild_cap))} bps of capital.",
        "Requirement after the move to rest, over what the tokens need at rest, in bps of capital:",
        "",
        *table(wild),
        "",
    ]
    verdict = None
    for g in (50, 25):
        passing = [m for m in MARGINS if calm[g][-1] <= m]
        if passing:
            verdict = f"guard {g} ticks, margin {1e4 * passing[0]:.0f} bps"
            break
    first = [m for m in MARGINS[:4] if calm[50][-1] <= m]
    lines.append("H4 as first written, margins of 1 to 10 bps at a guard of 50 ticks: " + (f"{1e4 * first[0]:.0f} bps passes." if first else "none passes."))
    lines.append("I3. Shipped: " + (verdict or "nothing passes") + ".")
    with open(os.path.join(HERE, "results", "open.md"), "w") as f:
        f.write("\n".join(lines) + "\n")
    print("\n".join(lines))


if __name__ == "__main__":
    main()
