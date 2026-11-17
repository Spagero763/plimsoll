import math
import os
import random
import sys
import unittest
from decimal import Decimal, getcontext

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import fixed
import rules
from book import Book, Leg
from cases import CAPITAL, integer_case

TOLERANCE = 1e-9 * CAPITAL


def case(rng):
    """The same random case in integer and float form."""
    mark, ref, legs, held0, held1 = integer_case(rng)
    ibook = fixed.Book([(liq, sa, sb) for liq, _, _, sa, sb in legs], held0, held1)
    iref = (ref[0], ref[3], ref[4])

    fbook = Book(float(held0), float(held1))
    for liq, lo, hi, sa, sb in legs:
        leg = Leg(float(liq), lo, hi)
        leg.sa, leg.sb = sa / fixed.Q96, sb / fixed.Q96
        fbook.legs.append(leg)
    fref = rules.Reference(float(ref[0]), ref[1], ref[2])
    fref.sa, fref.sb = ref[3] / fixed.Q96, ref[4] / fixed.Q96
    return mark, iref, ibook, fref, fbook


class TickMath(unittest.TestCase):
    def test_known_values(self):
        self.assertEqual(fixed.sqrt_price_at_tick(0), 1 << 96)
        self.assertEqual(fixed.sqrt_price_at_tick(fixed.MIN_TICK), 4295128739)
        self.assertEqual(
            fixed.sqrt_price_at_tick(fixed.MAX_TICK),
            1461446703485210103287273052203988822378723970342,
        )

    def test_every_factor_against_exact_arithmetic(self):
        getcontext().prec = 80
        base = Decimal("1.0001")
        for i in range(20):
            for tick in (1 << i, -(1 << i)):
                exact = (base**tick).sqrt() * fixed.Q96
                got = Decimal(fixed.sqrt_price_at_tick(tick))
                self.assertLess(abs(got - exact) / exact, Decimal("1e-15"))


class Agreement(unittest.TestCase):
    def test_value_gap_and_settlement_match_the_float_model(self):
        rng = random.Random(11)
        for _ in range(10_000):
            mark, iref, ibook, fref, fbook = case(rng)
            s = mark / fixed.Q96
            for up in (False, True):
                self.assertAlmostEqual(ibook.value(mark, up), fbook.value(s), delta=TOLERANCE)
                self.assertAlmostEqual(fixed.gap(iref, ibook, mark, up), rules.gap(fref, fbook, s), delta=TOLERANCE)
            bond = rng.randrange(0, CAPITAL // 5)
            paid = fixed.settle(bond, iref, ibook, mark)
            expect = min(bond, max(0.0, rules.gap(fref, fbook, s)))
            self.assertAlmostEqual(paid, expect, delta=TOLERANCE)

    def test_worst_gap_matches_the_float_model(self):
        rng = random.Random(12)
        for i in range(10_000):
            mark, iref, ibook, fref, fbook = case(rng)
            if i % 2:
                got = fixed.worst_gap(iref, ibook)
                want = rules.worst_gap(fref, fbook, fixed.MIN_SQRT / fixed.Q96, (fixed.MAX_SQRT - 1) / fixed.Q96)
            else:
                u = math.exp(rng.uniform(0.002, 0.2))
                lo, hi = int(mark / u), int(mark * u)
                got = fixed.worst_gap(iref, ibook, lo, hi)
                want = rules.worst_gap(fref, fbook, lo / fixed.Q96, hi / fixed.Q96)
            self.assertAlmostEqual(got, want, delta=TOLERANCE)

    def test_a_reference_of_two_positions_matches_the_float_model(self):
        rng = random.Random(14)
        for i in range(4_000):
            mark, iref, ibook, fref, fbook = case(rng)
            tick = int(math.floor(2 * math.log(mark / fixed.Q96) / math.log(1.0001)))
            edge = tick // 10 * 10
            if i % 2:
                lo, hi = edge + 10, edge + 10 + rng.randrange(1, 300) * 10
            else:
                lo, hi = edge - rng.randrange(1, 300) * 10, edge
            liq = rng.randrange(1, max(2, iref[0]))
            iwall = (liq, fixed.sqrt_price_at_tick(lo), fixed.sqrt_price_at_tick(hi))
            fref.wall = (float(liq), lo, hi)
            s = mark / fixed.Q96
            both = [iref, iwall]
            for up in (False, True):
                self.assertAlmostEqual(fixed.gap(both, ibook, mark, up), rules.gap(fref, fbook, s), delta=TOLERANCE)
            got = fixed.worst_gap(both, ibook)
            want = rules.worst_gap(fref, fbook, fixed.MIN_SQRT / fixed.Q96, (fixed.MAX_SQRT - 1) / fixed.Q96)
            self.assertAlmostEqual(got, want, delta=TOLERANCE)
            self.assertGreaterEqual(got, fixed.worst_gap(iref, ibook))

    def test_rounding_never_favours_the_receiver(self):
        rng = random.Random(13)
        for _ in range(2_000):
            mark, iref, ibook, _, _ = case(rng)
            self.assertLessEqual(ibook.value(mark, False), ibook.value(mark, True))
            self.assertLessEqual(fixed.gap(iref, ibook, mark, False), fixed.gap(iref, ibook, mark, True))
            self.assertLessEqual(
                fixed.settle(10**18, iref, ibook, mark), max(0, fixed.gap(iref, ibook, mark, True))
            )


if __name__ == "__main__":
    unittest.main()
