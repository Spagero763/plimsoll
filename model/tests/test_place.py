"""The integer placement the contract mirrors, against the float model's."""
import math
import os
import random
import sys
import unittest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import fixed
from book import Book
from clmath import sqrt_at

SPACING = 10
CENTRE = -198_400


def case(rng):
    tick = CENTRE + rng.randrange(-3000, 3000)
    spot = fixed.sqrt_price_at_tick(tick) + rng.randrange(0, 1 << 58)
    lo = (tick - rng.randrange(-300, 2500)) // SPACING * SPACING
    hi = lo + rng.randrange(1, 400) * SPACING
    worth = 10 ** rng.randrange(6, 15)
    share = rng.choice((0.0, 1.0, rng.random(), rng.random()))
    price = (spot / fixed.Q96) ** 2
    x, y = int(share * worth / price), int((1 - share) * worth)
    anchor = 0
    if rng.random() < 0.5:
        anchor = fixed.sqrt_price_at_tick(tick + rng.randrange(-60, 60)) + rng.randrange(0, 1 << 58)
    return x, y, lo, hi, spot, anchor


class Place(unittest.TestCase):
    def test_it_never_places_more_than_it_was_given(self):
        rng = random.Random(81)
        for _ in range(20_000):
            x, y, lo, hi, spot, anchor = case(rng)
            legs, left0, left1 = fixed.place(x, y, lo, hi, spot, SPACING, anchor)
            self.assertGreaterEqual(left0, 0)
            self.assertGreaterEqual(left1, 0)
            used0 = used1 = 0
            for liq, a, b in legs:
                self.assertLess(a, b)
                self.assertGreaterEqual(a, lo)
                self.assertLessEqual(b, hi)
                u0, u1 = fixed.amounts(liq, fixed.sqrt_price_at_tick(a), fixed.sqrt_price_at_tick(b), spot, True)
                used0, used1 = used0 + u0, used1 + u1
            self.assertEqual(used0 + left0, x)
            self.assertEqual(used1 + left1, y)

    def test_it_matches_the_float_model(self):
        rng = random.Random(82)
        for _ in range(5_000):
            x, y, lo, hi, spot, anchor = case(rng)
            legs, left0, left1 = fixed.place(x, y, lo, hi, spot, SPACING, anchor)
            s = spot / fixed.Q96
            book = Book(float(x), float(y))
            book.deploy(lo, hi, s, SPACING, anchor / fixed.Q96 if anchor else None)
            worth = x * s * s + y
            if worth < 1e9:
                continue
            for probe in (0.7, 0.95, 1.0, 1.05, 1.4):
                at = s * math.sqrt(probe)
                got = left0 * at * at + left1
                for liq, a, b in legs:
                    sa, sb = sqrt_at(a), sqrt_at(b)
                    q = min(max(at, sa), sb)
                    got += liq * (1 / q - 1 / sb) * at * at + liq * (q - sa)
                self.assertAlmostEqual(got, book.value(at), delta=1e-6 * worth + 1e-3 * (worth if _on_an_edge(spot, anchor) else 0))

    def test_what_is_left_over_is_dust_when_there_is_room_for_it(self):
        rng = random.Random(83)
        for _ in range(5_000):
            x, y, lo, hi, spot, _ = case(rng)
            tick = fixed.tick_at(spot) // SPACING * SPACING
            if not lo <= tick - SPACING or not tick + 2 * SPACING <= hi:
                continue
            legs, left0, left1 = fixed.place(x, y, lo, hi, spot, SPACING)
            s = spot / fixed.Q96
            self.assertLessEqual(left0 * s * s + left1, 1e-6 * (x * s * s + y) + 4 * (1 + s * s))


def _on_an_edge(spot, anchor):
    """A price within a hair of a tick boundary can fall either side of it in floats."""
    for s in (spot, anchor):
        if s:
            t = fixed.tick_at(s)
            if s - fixed.sqrt_price_at_tick(t) < (1 << 40) or fixed.sqrt_price_at_tick(t + 1) - s < (1 << 40):
                return True
    return False


if __name__ == "__main__":
    unittest.main()
