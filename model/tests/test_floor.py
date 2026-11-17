"""The line is the vault's own tokens at rest, a share of what rests is a floor the manager
cannot move, and the mark is read no further than that resting liquidity. Where a pool has
no liquidity its price moves for nothing, so nothing here may depend on a price out there."""
import math
import os
import random
import sys
import unittest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from book import Book, Leg
from clmath import LOG_TICK, amounts, interval, range_around
from paths import START
from policies import fit
from rules import MAX_SQRT, Params, cap, concentrate, gap, strike, strike_from, worst_gap
from vault import Refused, Vault

P = Params()
CAPITAL = 1e6
QUOTE = 0.003
WEEK = P.epoch
K = P.fee / (1 - P.fee)


def balanced(capital=CAPITAL, spot=START):
    ref = strike(P, capital, spot)
    return amounts(ref.liq, ref.sa, ref.sb, spot)


def mix(share, capital=CAPITAL, spot=START):
    """Tokens worth the capital with the given share of the value in token0."""
    return share * capital / spot**2, (1 - share) * capital


def seated(x, y, quote=QUOTE, bond=0.2 * CAPITAL):
    v = Vault(P, 0, START)
    v.commit("ann", x, y, 10, START)
    v.bid("mgr", quote, bond, 20, START)
    v.poke(WEEK, START)
    return v


def scan(ref, book, spot):
    return min(gap(ref, book, spot * math.exp(j / 400 - 3)) for j in range(2401))


def hold(v, start, end, spot, step=300):
    for t in range(start, end + 1, step):
        v.observe(t, spot)


class Line(unittest.TestCase):
    def test_tokens_at_rest_need_nothing_against_their_own_line(self):
        for share in (0.0, 0.1, 0.25, 0.5, 0.8, 1.0):
            x, y = mix(share)
            line = strike_from(P, x, y, START)
            rested = Book(x, y)
            rested.rest(line.lo, line.hi, START, P.spacing, P.floor)
            self.assertAlmostEqual(line.value(START), CAPITAL, delta=1e-6)
            self.assertLess(abs(scan(line, rested, START)), 1e-6)
            self.assertLess(worst_gap(line, rested), 1e-6)

    def test_a_balanced_line_charges_a_resting_vault_for_tokens_it_cannot_change(self):
        x, y = mix(0.25)
        rested = Book(x, y)
        ideal = strike(P, CAPITAL, START)
        rested.rest(ideal.lo, ideal.hi, START, P.spacing, P.floor)
        self.assertGreater(worst_gap(ideal, rested), 0.01 * CAPITAL)
        self.assertLess(worst_gap(strike_from(P, x, y, START), rested), 1e-6)

    def test_a_manager_who_does_nothing_owes_only_the_quote_at_every_price(self):
        for share in (0.05, 0.3, 0.5, 0.9):
            v = seated(*mix(share))
            self.assertTrue(v.rested)
            top = v.ref.value(MAX_SQRT)
            self.assertAlmostEqual(v.requirement(), QUOTE / (1 + QUOTE) * top, delta=1e-6 * CAPITAL)
            for move in (-0.4, -0.1, 0.0, 0.1, 0.4):
                s = START * math.exp(move)
                owed = gap(v.ref, v.book, s)
                self.assertAlmostEqual(owed, QUOTE * v.book.value(s), delta=1e-6 * CAPITAL)

    def test_no_accepted_book_is_ahead_of_the_line_whatever_the_tokens(self):
        rng = random.Random(41)
        accepted = 0
        for _ in range(500):
            spot = START * math.exp(rng.uniform(-0.3, 0.3))
            x, y = mix(rng.choice((0.0, 0.03, 0.2, 0.5, 0.8, 0.97, 1.0)), spot=spot)
            line = strike_from(P, x, y, spot)
            rested = Book(x, y)
            rested.rest(line.lo, line.hi, spot, P.spacing, P.floor)
            dn, up = interval(spot, P.spacing)
            lo = max(line.lo, dn - rng.randrange(1, 200) * P.spacing)
            hi = min(line.hi, up + rng.randrange(1, 200) * P.spacing)
            book = concentrate(P, line, rested, lo, hi, spot)
            if book is None:
                continue
            accepted += 1
            self.assertGreater(scan(line, book, spot), -1e-9 * CAPITAL)
            self.assertAlmostEqual(book.value(spot), CAPITAL, delta=1e-6)
        self.assertGreater(accepted, 300)

    def test_no_book_worth_the_same_can_need_more_than_the_cap(self):
        rng = random.Random(42)
        tight = 0.0
        for _ in range(2000):
            mark = START * math.exp(rng.uniform(-0.3, 0.3))
            quote = rng.choice((0.0, 0.003, 0.02))
            line = strike_from(P, *mix(rng.random() if rng.random() < 0.8 else rng.choice((0.0, 1.0)), spot=mark), mark, quote)
            book = Book()
            kind = rng.randrange(5)
            if kind == 0:
                book.x = 1.0
            elif kind == 1:
                book.y = 1.0
            else:
                for _ in range(rng.choice((1, 2, 3))):
                    centre = mark * math.exp(rng.uniform(-0.25, 0.25))
                    book.legs.append(Leg(rng.uniform(0.1, 10), *range_around(centre, rng.choice((0.0015, 0.01, 0.1, 0.2)), P.spacing)))
                if kind == 4:
                    book.x, book.y = rng.random() * book.value(mark) / mark**2, rng.random() * book.value(mark)
            k = CAPITAL / book.value(mark)
            book.x, book.y = book.x * k, book.y * k
            for leg in book.legs:
                leg.liq *= k
            most = cap(line, CAPITAL, mark)
            need = worst_gap(line, book)
            self.assertLessEqual(need, most * (1 + 1e-9) + 1e-6)
            tight = max(tight, need / most)
        self.assertGreater(tight, 0.97)

    def test_the_cap_is_set_by_the_token_the_vault_holds_most_of(self):
        caps = {share: cap(strike_from(P, *mix(share), START), CAPITAL, START) / CAPITAL for share in (0.0, 0.5, 1.0)}
        self.assertAlmostEqual(caps[0.5], (math.sqrt(1 + P.ref_width) - 1) / 2, delta=3e-4)
        self.assertGreater(caps[1.0], caps[0.0])
        self.assertGreater(caps[0.0], caps[0.5])
        self.assertLess(caps[1.0], math.sqrt(1 + P.ref_width) - 1 + 1e-3)


class Floor(unittest.TestCase):
    def test_a_share_of_every_resting_position_is_fixed(self):
        v = seated(*mix(0.3))
        rested = v.book.fixed + v.book.legs
        self.assertEqual(len(v.book.fixed), 2)
        for fixed in v.book.fixed:
            free = next(leg for leg in v.book.legs if (leg.lo, leg.hi) == (fixed.lo, fixed.hi))
            self.assertAlmostEqual(fixed.liq / (fixed.liq + free.liq), P.floor, places=12)
        self.assertEqual(len(rested), 4)

    def test_the_manager_moves_everything_but_the_floor(self):
        v = seated(*balanced())
        before = [(leg.liq, leg.lo, leg.hi) for leg in v.book.fixed]
        want = fit(v.ref, *range_around(START, 0.01, P.spacing), START, P.spacing)
        v.reposition("mgr", *want, WEEK + 60, START)
        self.assertEqual(before, [(leg.liq, leg.lo, leg.hi) for leg in v.book.fixed])
        self.assertTrue(all(leg.lo >= want[0] and leg.hi <= want[1] for leg in v.book.legs))
        self.assertLess(v.book.x * START**2 + v.book.y, 1e-6)

    def test_the_manager_cannot_move_before_the_vault_has_rested(self):
        v = Vault(P, 0, START)
        v.commit("ann", *balanced(), 10, START)
        v.bid("mgr", QUOTE, 0.2 * CAPITAL, 20, START)
        v.observe(WEEK, START)
        v._close()
        with self.assertRaises(Refused):
            v.reposition("mgr", v.frame.lo, v.frame.hi, WEEK + 1, START)
        v.rest(WEEK + 1, START)
        v.reposition("mgr", *fit(v.ref, *range_around(START, 0.01, P.spacing), START, P.spacing), WEEK + 2, START)

    def test_an_exit_takes_its_slice_of_the_floor_too(self):
        v = seated(*balanced())
        before = [leg.liq for leg in v.book.fixed]
        leaving = 0.25 * v.shares["ann"]
        slice_ = leaving / v.supply
        v.exit("ann", leaving, WEEK + 60, START)
        for old, leg in zip(before, v.book.fixed):
            self.assertAlmostEqual(leg.liq / old, 1 - slice_, places=12)
        self.assertLessEqual(v.requirement(), v.bond)

    def test_the_floor_is_struck_again_at_every_open(self):
        v = seated(*balanced(), quote=0.0)
        first = (v.frame.lo, v.frame.hi)
        up = START * math.sqrt(1.08)
        v.book.accrue(START, up, K)
        hold(v, WEEK + 300, 2 * WEEK - 300, up)
        v.poke(2 * WEEK, up)
        self.assertTrue(v.rested)
        self.assertNotEqual((v.frame.lo, v.frame.hi), first)
        self.assertEqual(len(v.book.fixed), 2)
        self.assertEqual(v.book.fixed[0].lo, v.frame.lo)
        self.assertEqual(v.book.fixed[0].hi, v.frame.hi)
        for fixed in v.book.fixed:
            free = next(leg for leg in v.book.legs if (leg.lo, leg.hi) == (fixed.lo, fixed.hi))
            self.assertAlmostEqual(fixed.liq / (fixed.liq + free.liq), P.floor, places=12)
        self.assertLess(v.requirement(), 1e-6 * CAPITAL)


class Rest(unittest.TestCase):
    def tight(self, width=0.005):
        v = seated(*balanced())
        v.reposition("mgr", *fit(v.ref, *range_around(START, width, P.spacing), START, P.spacing), WEEK + 60, START)
        return v

    def at_rest(self, v):
        return QUOTE / (1 + QUOTE) * v.ref.value(MAX_SQRT)

    def test_inside_the_lock_anyone_can_bring_the_vault_back_to_rest(self):
        v = self.tight()
        self.assertGreater(v.requirement(), 0.03 * CAPITAL)
        with self.assertRaises(Refused):
            v.rest(2 * WEEK - P.lock - 60, START)
        v.rest(2 * WEEK - P.lock + 60, START)
        self.assertEqual({(leg.lo, leg.hi) for leg in v.book.every()}, {(v.frame.lo, v.frame.hi)})
        self.assertAlmostEqual(v.requirement(), self.at_rest(v), delta=1e-6 * CAPITAL)
        with self.assertRaises(Refused):
            v.rest(2 * WEEK - P.lock + 120, START)

    def test_a_vault_at_rest_through_the_close_lands_on_its_new_line(self):
        rng = random.Random(51)
        worst = 0.0
        for _ in range(60):
            v = self.tight(rng.choice((0.003, 0.02)))
            end = START * math.exp(rng.uniform(-0.06, 0.06))
            v.book.accrue(START, end, K)
            hold(v, WEEK + 300, 2 * WEEK - P.lock, end)
            v.rest(2 * WEEK - P.lock + 60, end)
            hold(v, 2 * WEEK - P.lock + 300, 2 * WEEK, end)
            v.observe(2 * WEEK + 1, end)
            v._close()
            off = end * math.exp(0.5 * LOG_TICK * rng.uniform(-0.9, 0.9) * P.guard)
            v.rest(2 * WEEK + 2, off)
            worst = max(worst, (v.requirement() - self.at_rest(v)) / CAPITAL)
        self.assertLess(worst, P.margin)

    def test_a_tight_book_carried_across_the_close_can_need_far_more_to_rest(self):
        v = self.tight(0.003)
        hold(v, WEEK + 300, 2 * WEEK, START)
        v.observe(2 * WEEK + 1, START)
        v._close()
        off = START * math.exp(0.5 * LOG_TICK * 0.9 * P.guard)
        new = v.book.copy()
        new.rest(v.frame.lo, v.frame.hi, off, P.spacing, P.floor)
        self.assertGreater(worst_gap(v.ref, new), self.at_rest(v) + 0.01 * CAPITAL)


class Reach(unittest.TestCase):
    def test_with_both_tokens_at_rest_the_mark_is_read_across_the_reference_range(self):
        v = seated(*balanced())
        self.assertEqual(v.span, (v.frame.sa, v.frame.sb))

    def test_a_price_past_the_reference_range_reads_as_its_end(self):
        v = seated(*balanced())
        hold(v, WEEK + 300, WEEK + 4 * 3600, 3 * START)
        self.assertLessEqual(v.mark(), v.frame.sb)
        self.assertAlmostEqual(v.mark(), v.frame.sb, delta=1e-4 * START)
        hold(v, WEEK + 4 * 3600 + 300, WEEK + 8 * 3600, START / 3)
        self.assertGreaterEqual(v.mark(), v.frame.sa)

    def test_a_vault_in_one_token_reads_the_mark_only_across_its_own_position(self):
        v = seated(*mix(0.0))
        wall = v.book.fixed[0]
        self.assertEqual(len(v.book.fixed), 1)
        self.assertEqual(v.span, (wall.sa, wall.sb))
        self.assertLess(wall.sb, START * 1.0006)

    def test_a_price_parked_where_the_vault_has_nothing_moves_no_settlement(self):
        honest, pushed = seated(*mix(0.0)), seated(*mix(0.0))
        hold(honest, WEEK + 300, 2 * WEEK - 300, START)
        hold(pushed, WEEK + 300, 2 * WEEK - 300, START * math.sqrt(1.19))
        honest.poke(2 * WEEK, START)
        pushed.poke(2 * WEEK, START * math.sqrt(1.19))
        a, b = honest.closes[-1], pushed.closes[-1]
        self.assertAlmostEqual(a[4], b[4], delta=1e-6)
        self.assertAlmostEqual(a[4], QUOTE * CAPITAL, delta=1e-6)
        self.assertAlmostEqual(a[6], b[6], delta=1e-6)

    def test_without_the_limit_the_same_parked_price_would_strike_the_next_line_far_away(self):
        v = seated(*mix(0.0))
        v.span = None
        hold(v, WEEK + 300, 2 * WEEK - 300, START * math.sqrt(1.19))
        v.poke(2 * WEEK, START * math.sqrt(1.19))
        self.assertGreater(v.closes[-1][1], START * 1.08)

    def test_a_vault_all_in_the_volatile_token_is_settled_no_lower_than_its_position(self):
        v = seated(*mix(1.0))
        wall = v.book.fixed[0]
        self.assertEqual(v.span, (wall.sa, wall.sb))
        hold(v, WEEK + 300, 2 * WEEK - 300, START * 0.8)
        v.poke(2 * WEEK, START * 0.8)
        self.assertGreaterEqual(v.closes[-1][1], wall.sa * (1 - 1e-12))
        self.assertGreater(v.closes[-1][4], 0.99 * QUOTE * CAPITAL)


if __name__ == "__main__":
    unittest.main()
