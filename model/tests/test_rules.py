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
from rules import Params, gap, strike, worst_gap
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
            u = math.exp(rng.uniform(0.005, 0.6))
            scan = max(gap(ref, book, spot * u ** (j / 2000 - 1)) for j in range(4001))
            exact = worst_gap(ref, book, spot / u, spot * u)
            self.assertGreaterEqual(exact, scan - 1e-6)
            self.assertLess(exact - scan, 1.0)

    def test_no_price_anywhere_beats_the_requirement(self):
        rng = random.Random(5)
        for _ in range(200):
            spot = START * math.exp(rng.uniform(-0.2, 0.2))
            ref, book = random_book(rng, spot, 1e6)
            need = worst_gap(ref, book)
            for _ in range(200):
                s = spot * math.exp(rng.uniform(-12, 12))
                self.assertLessEqual(gap(ref, book, s), need + 1e-6)

    def test_narrower_books_need_more_bond(self):
        ref = strike(P, 1e6, START)
        needs = []
        for width in (0.10, 0.05, 0.02, 0.01, 0.005):
            book = Book(*amounts(ref.liq, ref.sa, ref.sb, START))
            book.move(*range_around(START, width, P.spacing), START, P.spacing)
            needs.append(worst_gap(ref, book))
        self.assertEqual(needs, sorted(needs))

    def test_requirement_is_capped_whatever_the_book(self):
        ref = strike(P, 1e6, START)
        x, y = amounts(ref.liq, ref.sa, ref.sb, START)
        worst = 0.0
        for width in (0.0005, 0.002, 0.01, 0.1, 0.19):
            for shift in (-0.15, -0.03, 0.0, 0.03, 0.15):
                book = Book(x, y)
                book.move(*range_around(START * math.exp(shift), width, P.spacing), START, P.spacing)
                worst = max(worst, worst_gap(ref, book))
        for book in (Book(x + y / START**2, 0.0), Book(0.0, y + x * START**2)):
            worst = max(worst, worst_gap(ref, book))
        self.assertLess(worst, 0.05 * 1e6)
        self.assertGreater(worst, 0.04 * 1e6)

    def test_a_book_at_least_as_wide_as_the_reference_needs_nothing(self):
        ref = strike(P, 1e6, START)
        for width in (0.2, 0.35, 1.0):
            book = Book(*amounts(ref.liq, ref.sa, ref.sb, START))
            lo, hi = range_around(START, width, P.spacing)
            book.move(min(lo, ref.lo), max(hi, ref.hi), START, P.spacing)
            self.assertLess(worst_gap(ref, book), 1.0)

    def test_the_bond_covers_every_settlement(self):
        worlds = (dict(sigma=0.6), dict(sigma=1.5), dict(sigma=0.6, jump_rate=5.0, jump_size=0.08, gap=0.4))
        for world in worlds:
            for seed in range(12):
                for policy in (Static(0.005), Static(0.05), Recentre(0.01), Recentre(0.002)):
                    for factor in (1.0, 2.5):
                        r = run_epoch(P, gbm(seed, 2016, 300, **world), 300, policy, bond_factor=factor)
                        self.assertLessEqual(r.gap_mark, r.bond + 1e-9)
                        self.assertAlmostEqual(r.paid, max(0.0, r.gap_mark - P.fee), delta=1e-12)

    def test_recentring_is_refused_once_the_bond_is_spent(self):
        refused = sum(run_epoch(P, gbm(s, 2016, 300, 1.0), 300, Recentre(0.005)).rejected for s in range(10))
        self.assertGreater(refused, 0)

    def test_a_quote_comes_out_of_the_manager_one_for_one(self):
        path = gbm(7, 2016, 300, 0.6)
        base = run_epoch(P, path, 300, Passive())
        for quote in (0.0005, 0.002, 0.01):
            r = run_epoch(P, path, 300, Passive(), quote=quote)
            self.assertAlmostEqual(r.bond, quote, delta=quote * 0.06)
            self.assertAlmostEqual(r.gap_mark - base.gap_mark, quote * (1 + base.gap_mark - base.fees), delta=quote * 0.06)
            self.assertLessEqual(r.gap_mark, r.bond + 1e-12)

    def test_the_vault_opens_with_the_capital_it_was_given_whatever_the_quote(self):
        from sim import Vault

        for quote in (0.0, 0.003, 0.02):
            v = Vault(P, Passive(), START, START, 1e6, 1.0, quote)
            self.assertAlmostEqual(v.book.value(START), 1e6, delta=1e-3)
            self.assertAlmostEqual(v.ref.value(START), 1e6 * (1 + quote), delta=1e-3)

    def test_passive_epoch_pays_nothing(self):
        r = run_epoch(P, gbm(5, 2016, 300, 0.6), 300, Passive())
        self.assertEqual(r.paid, 0.0)
        self.assertEqual(r.bond, 0.0)


if __name__ == "__main__":
    unittest.main()
