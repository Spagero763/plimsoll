import math
import os
import random
import sys
import unittest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from book import Book
from clmath import amounts, liquidity_for, quadratic, range_around, sqrt_at, tick_at, value
from paths import START, gbm
from policies import Passive, Recentre, Static
from rules import Params, band, gap, strike, worst_gap
from sim import run_epoch

P = Params()


def random_book(rng, spot, capital):
    ref = strike(P, capital, spot)
    book = Book(*amounts(ref.liq, ref.sa, ref.sb, spot))
    width = rng.choice((0.005, 0.01, 0.02, 0.05, 0.10, 0.30))
    centre = spot * math.exp(rng.uniform(-0.05, 0.05))
    book.move(*range_around(centre, width, P.spacing), spot, P.spacing)
    return ref, book


class Maths(unittest.TestCase):
    def test_tick_round_trip(self):
        for t in (-200000, -10, 0, 7, 199990):
            self.assertEqual(tick_at(sqrt_at(t) * (1 + 1e-12)), t)

    def test_value_is_continuous_at_edges(self):
        sa, sb = sqrt_at(1000), sqrt_at(2000)
        for edge in (sa, sb):
            self.assertAlmostEqual(value(3.0, sa, sb, edge * (1 - 1e-9)), value(3.0, sa, sb, edge * (1 + 1e-9)), places=6)

    def test_quadratic_matches_value(self):
        rng = random.Random(1)
        for _ in range(500):
            lo = rng.randrange(-500, 500) * 10
            hi = lo + rng.randrange(1, 300) * 10
            sa, sb = sqrt_at(lo), sqrt_at(hi)
            s = sqrt_at(rng.uniform(lo - 2000, hi + 2000))
            a, b, c = quadratic(2.5, sa, sb, s)
            self.assertAlmostEqual(a * s * s + b * s + c, value(2.5, sa, sb, s), places=9)

    def test_liquidity_for_spends_one_token_fully(self):
        sa, sb, s = sqrt_at(-600), sqrt_at(900), sqrt_at(100)
        liq = liquidity_for(4.0, 3.0, sa, sb, s)
        x, y = amounts(liq, sa, sb, s)
        self.assertLessEqual(x, 4.0 + 1e-12)
        self.assertLessEqual(y, 3.0 + 1e-12)
        self.assertTrue(abs(x - 4.0) < 1e-9 or abs(y - 3.0) < 1e-9)


class Books(unittest.TestCase):
    def test_move_neither_creates_nor_loses_value(self):
        rng = random.Random(2)
        for _ in range(500):
            spot = START * math.exp(rng.uniform(-0.2, 0.2))
            _, book = random_book(rng, spot, 1e6)
            new = spot * math.exp(rng.uniform(-0.05, 0.05))
            before = book.value(new)
            book.move(*range_around(new, rng.choice((0.005, 0.02, 0.1)), P.spacing), new, P.spacing)
            self.assertAlmostEqual(book.value(new), before, delta=before * 1e-9)

    def test_fees_equal_fee_rate_times_path_inside_range(self):
        book = Book()
        lo, hi = 1000, 2000
        sa, sb = sqrt_at(lo), sqrt_at(hi)
        book.x, book.y = amounts(7.0, sa, sb, sqrt_at(1500))
        book.move(lo, hi, sqrt_at(1500), 10)
        k = P.fee / (1 - P.fee)
        book.accrue(sqrt_at(1500), sqrt_at(2500), k)
        self.assertAlmostEqual(book.earned1, k * book.legs[0].liq * (sb - sqrt_at(1500)), places=9)
        book.accrue(sqrt_at(2500), sqrt_at(500), k)
        self.assertAlmostEqual(book.earned0, k * book.legs[0].liq * (1 / sa - 1 / sb), places=9)


class Margin(unittest.TestCase):
    def test_passive_book_never_owes(self):
        ref = strike(P, 1e6, START)
        book = Book(*amounts(ref.liq, ref.sa, ref.sb, START))
        book.move(ref.lo, ref.hi, START, P.spacing)
        for move in (-0.5, -0.2, -0.01, 0.0, 0.01, 0.2, 0.5):
            self.assertAlmostEqual(gap(ref, book, START * math.exp(move)), 0.0, delta=1e-3)

    def test_worst_gap_matches_a_dense_scan(self):
        rng = random.Random(4)
        for _ in range(200):
            spot = START * math.exp(rng.uniform(-0.2, 0.2))
            ref, book = random_book(rng, spot, 1e6)
            u = math.exp(rng.uniform(0.005, 0.25))
            scan = max(gap(ref, book, spot * u ** (j / 2000 - 1)) for j in range(4001))
            exact = worst_gap(ref, book, spot, u)
            self.assertGreaterEqual(exact, scan - 1e-6)
            self.assertLess(exact - scan, 1.0)

    def test_narrower_books_need_more_bond(self):
        ref = strike(P, 1e6, START)
        u = band(P, P.reposition_horizon)
        needs = []
        for width in (0.10, 0.05, 0.02, 0.01, 0.005):
            book = Book(*amounts(ref.liq, ref.sa, ref.sb, START))
            book.move(*range_around(START, width, P.spacing), START, P.spacing)
            needs.append(worst_gap(ref, book, START, u))
        self.assertEqual(needs, sorted(needs))

    def test_bond_at_least_what_settlement_takes_without_fees(self):
        for seed in range(20):
            path = gbm(seed, 2016, 300, 0.6)
            r = run_epoch(P, path, 300, Static(0.02))
            self.assertLessEqual(r.paid, r.bond + 1e-12)

    def test_recentring_is_refused_once_the_bond_is_spent(self):
        refused = sum(run_epoch(P, gbm(s, 2016, 300, 1.0), 300, Recentre(0.005)).rejected for s in range(10))
        self.assertGreater(refused, 0)

    def test_passive_epoch_pays_nothing(self):
        r = run_epoch(P, gbm(5, 2016, 300, 0.6), 300, Passive())
        self.assertEqual(r.paid, 0.0)
        self.assertFalse(r.liquidated)


if __name__ == "__main__":
    unittest.main()
