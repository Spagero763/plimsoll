"""The manager may only concentrate. Without that rule the seat goes to whoever provides no
liquidity: holding the opening tokens beats a fee-less range at every price, so it needs no
bond and never ends an epoch behind. The first class keeps that result reproducible with the
rule switched off. The second is the rule."""
import math
import os
import random
import statistics
import sys
import unittest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import clmath
from book import Book
from clmath import amounts, range_around
from paths import START, gbm
from policies import Parked, Passive, Static, Wide, fit
from rules import Params, admissible, concentrate, gap, strike, worst_gap
from sim import Refused, Vault, run_epoch

P = Params()
OFF = Params(concentrate=False)
CAPITAL = 1e6
STEPS, DT = 2016, 300


def opening(spot=START):
    ref = strike(P, CAPITAL, spot)
    return ref, Book(*amounts(ref.liq, ref.sa, ref.sb, spot))


def interval(spot):
    return clmath.interval(spot, P.spacing)


def scan(ref, book, spot):
    return min(gap(ref, book, spot * math.exp(j / 400 - 3)) for j in range(2401))


class WithoutTheRule(unittest.TestCase):
    def test_an_idle_manager_posts_no_bond_and_never_ends_behind(self):
        idle = [run_epoch(OFF, gbm(seed, STEPS, DT, 0.6), DT, Parked()) for seed in range(40)]
        sitting = [run_epoch(OFF, gbm(seed, STEPS, DT, 0.6), DT, Passive()) for seed in range(40)]
        for r in idle:
            self.assertLess(r.bond, 1e-12)
            self.assertLessEqual(r.gap_mark, 1e-12)
            self.assertEqual(r.fees, 0.0)
        ahead = statistics.fmean(-r.gap_mark for r in idle)
        earned = statistics.fmean(-r.gap_mark for r in sitting)
        self.assertGreater(ahead, 2 * earned)

    def test_a_book_wider_than_the_reference_posts_no_bond_either(self):
        v = Vault(OFF, Wide(1.0), START, START, CAPITAL, 1.0)
        self.assertLess(v.bond, 1e-6 * CAPITAL)
        self.assertLess(scan(v.ref, v.book, START), 1e-6 * CAPITAL)

    def test_half_idle_is_ahead_on_one_side_and_level_on_the_other(self):
        ref, book = opening()
        dn, up = interval(START)
        book.move(ref.lo, up, START, P.spacing)
        self.assertGreater(book.x * START**2, 0.4 * CAPITAL)
        self.assertLess(worst_gap(ref, book), 1e-3 * CAPITAL)
        self.assertLess(gap(ref, book, START * 1.05), -1e-3 * CAPITAL)


class TheRule(unittest.TestCase):
    def test_holding_the_opening_tokens_is_refused(self):
        with self.assertRaises(Refused):
            Vault(P, Parked(), START, START, CAPITAL, 1.0)

    def test_nothing_wider_than_the_reference(self):
        ref, book = opening()
        for lo, hi in ((ref.lo - P.spacing, ref.hi), (ref.lo, ref.hi + P.spacing), range_around(START, 1.0, P.spacing)):
            self.assertIsNone(concentrate(P, ref, book, lo, hi, START))
        self.assertIsNotNone(concentrate(P, ref, book, ref.lo, ref.hi, START))

    def test_the_range_has_to_be_around_the_price(self):
        ref, book = opening()
        dn, up = interval(START)
        self.assertIsNone(concentrate(P, ref, book, up + P.spacing, ref.hi, START))
        self.assertIsNone(concentrate(P, ref, book, ref.lo, dn - P.spacing, START))
        self.assertIsNone(concentrate(P, ref, book, dn + 3, up + 3 * P.spacing, START))

    def test_a_range_with_no_room_for_the_token_left_over_is_refused(self):
        ref, book = opening()
        dn, up = interval(START)
        self.assertIsNone(concentrate(P, ref, book, ref.lo, up, START))
        self.assertIsNone(concentrate(P, ref, book, dn, ref.hi, START))
        self.assertIsNotNone(concentrate(P, ref, book, ref.lo, up + P.spacing, START))
        self.assertIsNotNone(concentrate(P, ref, book, dn - P.spacing, ref.hi, START))

    def test_with_the_price_outside_the_reference_the_range_starts_at_the_near_end(self):
        ref, book = opening()
        book = concentrate(P, ref, book, ref.lo, ref.hi, START)
        below, above = ref.sa * 0.97, ref.sb * 1.03
        self.assertIsNone(concentrate(P, ref, book, ref.lo + P.spacing, ref.hi, below))
        self.assertIsNone(concentrate(P, ref, book, ref.hi - 5 * P.spacing, ref.hi, below))
        self.assertIsNotNone(concentrate(P, ref, book, ref.lo, ref.lo + 5 * P.spacing, below))
        self.assertIsNone(concentrate(P, ref, book, ref.lo, ref.hi - P.spacing, above))
        self.assertIsNotNone(concentrate(P, ref, book, ref.hi - 5 * P.spacing, ref.hi, above))

    def test_at_the_open_no_accepted_book_is_ahead_of_the_line_at_any_price(self):
        rng = random.Random(21)
        accepted = 0
        for _ in range(400):
            spot = START * math.exp(rng.uniform(-0.3, 0.3))
            ref, held = opening(spot)
            dn, up = interval(spot)
            lo = dn - rng.randrange(0, 200) * P.spacing
            hi = up + rng.randrange(0, 200) * P.spacing
            book = concentrate(P, ref, held, lo, hi, spot)
            if book is None:
                continue
            accepted += 1
            self.assertGreater(scan(ref, book, spot), -1e-9 * CAPITAL)
            self.assertGreaterEqual(worst_gap(ref, book), -1e-9 * CAPITAL)
        self.assertGreater(accepted, 200)

    def test_the_reference_range_is_the_only_book_that_needs_no_bond(self):
        ref, held = opening()
        self.assertLess(worst_gap(ref, concentrate(P, ref, held, ref.lo, ref.hi, START)), 1e-6 * CAPITAL)
        for width in (0.15, 0.10, 0.02, 0.005):
            book = concentrate(P, ref, held, *fit(ref, *range_around(START, width, P.spacing), START, P.spacing), START)
            self.assertGreater(worst_gap(ref, book), 1e-3 * CAPITAL)

    def test_nothing_is_left_undeployed_after_an_accepted_move(self):
        rng = random.Random(22)
        k = P.fee / (1 - P.fee)
        accepted = 0
        for _ in range(600):
            ref, held = opening()
            book = concentrate(P, ref, held, *fit(ref, *range_around(START, rng.choice((0.003, 0.02, 0.1)), P.spacing), START, P.spacing), START)
            spot = START * math.exp(rng.uniform(-0.12, 0.12))
            book.accrue(START, spot, k)
            dn, up = interval(spot)
            lo = max(ref.lo, dn - rng.randrange(0, 60) * P.spacing)
            hi = min(ref.hi, up + rng.randrange(0, 60) * P.spacing)
            new = concentrate(P, ref, book, lo, hi, spot)
            if new is None:
                continue
            accepted += 1
            self.assertLess(new.x * spot * spot + new.y, 1e-9 * CAPITAL)
            self.assertAlmostEqual(new.value(spot), book.value(spot), delta=1e-6)
        self.assertGreater(accepted, 300)

    def test_a_fitted_range_is_always_accepted(self):
        rng = random.Random(23)
        k = P.fee / (1 - P.fee)
        for _ in range(600):
            ref, held = opening()
            book = concentrate(P, ref, held, *fit(ref, *range_around(START, rng.choice((0.003, 0.02, 0.1)), P.spacing), START, P.spacing), START)
            spot = START * math.exp(rng.uniform(-0.3, 0.3))
            book.accrue(START, spot, k)
            want = fit(ref, *range_around(spot, rng.choice((0.001, 0.01, 0.05, 0.5)), P.spacing), spot, P.spacing)
            self.assertTrue(admissible(P, ref, *want, spot))
            self.assertIsNotNone(concentrate(P, ref, book, *want, spot), (want, ref.lo, ref.hi))

    def test_the_leftover_is_placed_whatever_the_size_of_the_vault(self):
        for capital in (1e6, 3e10, 1e12):
            for i in range(300):
                spot = START * math.exp(0.0007 * i)
                ref = strike(P, capital, spot)
                held = Book(*amounts(ref.liq, ref.sa, ref.sb, spot))
                want = fit(ref, *range_around(spot, 0.02, P.spacing), spot, P.spacing)
                book = concentrate(P, ref, held, *want, spot)
                self.assertIsNotNone(book)
                self.assertLess(book.x * spot * spot + book.y, 1e-9 * capital)

    def test_static_books_run_as_before(self):
        for width in (0.005, 0.05):
            r = run_epoch(P, gbm(3, STEPS, DT, 0.6), DT, Static(width))
            self.assertGreater(r.bond, 0.02)
            self.assertLessEqual(r.gap_mark, r.bond + 1e-12)


if __name__ == "__main__":
    unittest.main()
