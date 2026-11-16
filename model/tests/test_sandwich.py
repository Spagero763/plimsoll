"""Bar G2. A manager who pushes the price, moves the vault into a tight range at the pushed
price and trades back gains on the trade and loses at least as much in what the vault now
owes. This is why a reposition needs no spot tolerance."""
import math
import os
import sys
import unittest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from book import Book, Leg
from clmath import range_around
from pool import Pool
from rules import Params, Reference, gap, worst_gap
from tests.test_unbuyable import Attacker

P = Params()
PRICE = 2500.0
PUSHES = (0.003, 0.01, 0.05)
SHARES = (0.10, 0.50, 0.90)
WIDTHS = (0.005, 0.02)


def vault_book(pool):
    book = Book()
    for (owner, lo, hi), pos in pool.pos.items():
        if owner != "vault":
            continue
        _, _, f0, f1 = pool.holdings((owner, lo, hi))
        leg = Leg(pos[0], lo, hi)
        leg.f0, leg.f1 = f0, f1
        book.legs.append(leg)
    return book


def sandwich(push, share, width):
    """Returns (manager's trading gain, rise in the vault's gap, rise in the requirement),
    all in token1 at the mark, as fractions of the vault's value."""
    pool = Pool(P.fee, P.spacing, PRICE)
    lo, hi = pool.range_around(PRICE, P.ref_width)
    mine = 1e6
    pool.modify("others", lo, hi, mine * (1 - share) / share)
    x, y = pool.modify("vault", lo, hi, mine)
    capital = x * PRICE + y
    ref = Reference(mine, lo, hi)
    mark = pool.sp
    before = vault_book(pool)
    gap_before = gap(ref, before, mark)
    need_before = worst_gap(ref, before)

    manager = Attacker(pool, mark)
    manager.to(mark * math.sqrt(1 + push))

    idle = Book(*pool.close("vault", lo, hi))
    idle.deploy(*range_around(pool.sp, width, P.spacing), pool.sp, P.spacing)
    for leg in idle.legs:
        pool.modify("vault", leg.lo, leg.hi, leg.liq)

    manager.to(mark)

    after = vault_book(pool)
    after.x, after.y = idle.x, idle.y
    return (
        -manager.cost / capital,
        (gap(ref, after, mark) - gap_before) / capital,
        (worst_gap(ref, after) - need_before) / capital,
    )


class Sandwich(unittest.TestCase):
    def test_the_push_never_pays_once_the_vault_is_counted(self):
        for push in PUSHES:
            for share in SHARES:
                for width in WIDTHS:
                    with self.subTest(push=push, share=share, width=width):
                        gain, owed, _ = sandwich(push, share, width)
                        self.assertLessEqual(gain - owed, 1e-9)

    def test_the_requirement_rises_by_at_least_what_was_taken(self):
        for push in PUSHES:
            for share in SHARES:
                gain, _, need = sandwich(push, share, 0.005)
                self.assertGreaterEqual(need, gain - 1e-9)

    def test_the_trade_alone_does_pay_which_is_why_the_vault_must_be_counted(self):
        gain, owed, _ = sandwich(0.05, 0.9, 0.005)
        self.assertGreater(gain, 0)
        self.assertGreater(owed, gain)


if __name__ == "__main__":
    print("| push | vault share of range | new half-width | trading gain, bps | vault owes more, bps | net, bps |")
    print("|---|---|---|---|---|---|")
    for push in PUSHES:
        for share in SHARES:
            for width in WIDTHS:
                gain, owed, _ = sandwich(push, share, width)
                print(f"| {push:.1%} | {share:.0%} | {width:.1%} | {1e4 * gain:.2f} | {1e4 * owed:.2f} | {1e4 * (gain - owed):.2f} |")
