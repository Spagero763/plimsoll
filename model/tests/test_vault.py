"""Bar H5. Each way of taking money that the second review found in the vault's rules, as a
test against the rule that closes it."""
import copy
import math
import os
import random
import sys
import unittest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from clmath import LOG_TICK, amounts, interval, range_around
from paths import START
from policies import fit
from rules import MAX_SQRT, Params, strike, worst_gap
from vault import DEAD, Refused, Vault, cap_rate

P = Params()
CAPITAL = 1e6
QUOTE = 0.003
WEEK = P.epoch
K = P.fee / (1 - P.fee)


def tokens(capital, spot=START):
    ref = strike(P, capital, spot)
    return amounts(ref.liq, ref.sa, ref.sb, spot)


def bonded(quote=QUOTE, capital=CAPITAL, times=1.0):
    return times * (cap_rate(P, START, quote) + P.margin) * capital


def resting(quote=QUOTE, capital=CAPITAL):
    """What a quote has to carry for a vault of this size at rest."""
    return (quote * strike(P, 1.0, START).value(MAX_SQRT) + P.margin) * capital


def spared(quote=QUOTE, capital=CAPITAL):
    """Just enough for a bid on a resting vault to be accepted."""
    return 1.001 * (1 + P.spare) * resting(quote, capital)


def seated(quote=QUOTE, bond=None, rest=True):
    """A vault one epoch in: two depositors, a manager, the book in the reference range."""
    v = Vault(P, 0, START)
    x, y = tokens(CAPITAL)
    v.commit("ann", 0.6 * x, 0.6 * y, 10, START)
    v.commit("bob", 0.4 * x, 0.4 * y, 10, START)
    v.bid("mgr", quote, bonded(quote, times=1.5) if bond is None else bond, 20, START)
    if rest:
        v.poke(WEEK, START)
    else:
        v.observe(WEEK, START)
        v._close()
    return v


def narrow(v, width=0.02, now=WEEK + 60, spot=START):
    v.reposition("mgr", *fit(v.ref, *range_around(spot, width, P.spacing), spot, P.spacing), now, spot)


def worth(v, who, s):
    return v.shares.get(who, 0.0) / v.supply * v.book.value(s)


class Opening(unittest.TestCase):
    def test_shares_follow_value_at_the_deadline_mark(self):
        v = seated()
        self.assertAlmostEqual(v.supply, CAPITAL, delta=1e-6)
        self.assertAlmostEqual(v.shares["ann"] / v.shares["bob"], 1.5, places=9)
        self.assertAlmostEqual(v.shares["ann"] + v.shares["bob"], CAPITAL - DEAD, delta=1e-6)
        self.assertAlmostEqual(v.book.value(START), CAPITAL, delta=1e-6)
        self.assertAlmostEqual(v.ref.value(START), CAPITAL * (1 + QUOTE), delta=1e-6)

    def test_a_first_deposit_too_small_to_leave_dead_shares_is_returned(self):
        v = Vault(P, 0, START)
        v.commit("ann", 0.0, 0.5 * DEAD, 10, START)
        v.poke(WEEK, START)
        self.assertEqual(v.supply, 0.0)
        self.assertEqual(v.owed["ann"], [0.0, 0.5 * DEAD])

    def test_fees_paid_into_the_vault_cannot_make_one_share_swallow_a_deposit(self):
        v = Vault(P, 0, START)
        v.commit("first", 0.0, DEAD + 1.0, 10, START)
        v.poke(WEEK, START)
        v.book.y += 1e6
        v.commit("ann", 0.0, 1e6, WEEK + 10, START)
        v.poke(2 * WEEK, START)
        self.assertGreater(worth(v, "ann", START), 0.999 * 1e6)
        self.assertLess(worth(v, "first", START), 1100.0)

    def test_the_vault_rests_in_the_reference_range_with_nothing_idle(self):
        v = seated()
        self.assertTrue(v.rested)
        self.assertLess(v.book.x * START**2 + v.book.y, 1e-6)
        self.assertEqual({(leg.lo, leg.hi) for leg in v.book.legs}, {(v.frame.lo, v.frame.hi)})
        self.assertLessEqual(v.requirement(), v.bond)


class Exits(unittest.TestCase):
    def test_an_exit_scales_the_line_so_the_requirement_never_rises(self):
        rng = random.Random(31)
        for _ in range(300):
            v = seated()
            narrow(v, rng.choice((0.005, 0.02, 0.1)))
            spot = START * math.exp(rng.uniform(-0.1, 0.1))
            v.book.accrue(START, spot, K)
            v.bond = v.requirement()
            v.exit(rng.choice(("ann", "bob")), rng.uniform(0.01, 0.39) * CAPITAL, WEEK + 120, spot)
            self.assertLessEqual(v.requirement(), v.bond * (1 + 1e-9))

    def test_without_scaling_the_line_an_exit_leaves_the_bond_short(self):
        v = seated()
        narrow(v)
        v.bond = v.requirement()
        whole = v.ref.liq
        v.exit("ann", 0.3 * CAPITAL, WEEK + 120, START)
        self.assertLessEqual(v.requirement(), v.bond)
        v.ref.liq = whole
        self.assertGreater(v.requirement(), 2 * v.bond)

    def test_below_the_line_an_exit_is_the_exact_slice_and_takes_nothing_from_the_bond(self):
        v = seated()
        bond, before = v.bond, v.book.value(START)
        x, y = v.exit("ann", 0.3 * CAPITAL, WEEK + 120, START)
        self.assertAlmostEqual(x * START**2 + y, 0.3 * before, delta=1e-6)
        self.assertEqual(v.bond, bond)

    def test_above_the_line_an_exit_leaves_the_excess_to_the_manager(self):
        v = seated()
        v.book.y += 0.02 * CAPITAL
        line, before = v.ref.value(START), v.book.value(START)
        per_share = line / v.supply
        x, y = v.exit("ann", 0.3 * CAPITAL, WEEK + 120, START)
        self.assertAlmostEqual(x * START**2 + y, 0.3 * line, delta=1e-6)
        self.assertAlmostEqual(v.ref.value(START) / v.supply, per_share, delta=1e-12)
        self.assertAlmostEqual(v.book.value(START) - v.ref.value(START), before - line, delta=1e-6)

    def test_a_price_pushed_inside_the_transaction_changes_nothing_an_exit_takes(self):
        for above in (False, True):
            v = seated()
            if above:
                v.book.y += 0.02 * CAPITAL
            v.observe(WEEK + 120, START)
            taken = []
            for push in (1.0, 1.03, 1.10, 0.90):
                w = copy.deepcopy(v)
                liq = w.book.legs[0].liq
                w.exit("ann", 0.3 * CAPITAL, WEEK + 120, START * math.sqrt(push))
                taken.append(1 - w.book.legs[0].liq / liq)
            for t in taken[1:]:
                self.assertAlmostEqual(t, taken[0], places=12)

    def test_with_the_old_reading_a_pushed_price_underpays_the_exit(self):
        v = seated()
        narrow(v, 0.02)
        v.book.legs[0].f1 += 0.012 * CAPITAL
        up = START * math.sqrt(1.06)
        v.smooth = math.log(up)
        v.observe(WEEK + 120, up)
        self.assertEqual(v.scale(), 1.0)
        v.open = START
        self.assertLess(v.scale(), 0.995)

    def test_an_exit_below_the_callers_minimum_is_refused_and_changes_nothing(self):
        v = seated()
        before = (v.supply, v.shares["ann"], v.book.legs[0].liq, v.ref.liq)
        with self.assertRaises(Refused):
            v.exit("ann", 0.3 * CAPITAL, WEEK + 120, START, least=(1e9, 0.0))
        self.assertEqual(before, (v.supply, v.shares["ann"], v.book.legs[0].liq, v.ref.liq))

    def test_a_deposit_that_leaves_at_once_gets_back_what_it_put_in(self):
        v = seated()
        x, y = tokens(0.2 * CAPITAL)
        v.commit("cat", x, y, WEEK + 60, START)
        v.poke(2 * WEEK, START)
        bond = v.bond
        ox, oy = v.exit("cat", v.shares["cat"], 2 * WEEK + 1, START)
        self.assertLessEqual(ox * START**2 + oy, (x * START**2 + y) * (1 + 1e-9))
        self.assertEqual(v.bond, bond)


class Seat(unittest.TestCase):
    def test_a_bond_cannot_be_withdrawn_below_the_requirement(self):
        v = seated()
        narrow(v)
        spare = v.bond - v.requirement()
        self.assertGreater(spare, 0)
        with self.assertRaises(Refused):
            v.withdraw_bond("mgr", spare * 1.001, WEEK + 120, START)
        v.withdraw_bond("mgr", spare * 0.999, WEEK + 120, START)
        self.assertGreaterEqual(v.bond, v.requirement())

    def test_a_reposition_outside_the_callers_price_bound_is_refused(self):
        v = seated()
        pushed = START * math.sqrt(1.01)
        want = fit(v.ref, *range_around(pushed, 0.005, P.spacing), pushed, P.spacing)
        with self.assertRaises(Refused):
            v.reposition("mgr", *want, WEEK + 60, pushed, bound=(START * 0.999, START * 1.001))
        v.reposition("mgr", *fit(v.ref, *range_around(START, 0.005, P.spacing), START, P.spacing), WEEK + 60, START, bound=(START * 0.999, START * 1.001))

    def test_only_the_manager_moves_the_book_and_only_into_an_accepted_range(self):
        v = seated()
        dn, up = interval(START, P.spacing)
        with self.assertRaises(Refused):
            v.reposition("ann", v.frame.lo, v.frame.hi, WEEK + 60, START)
        with self.assertRaises(Refused):
            v.reposition("mgr", v.frame.lo - P.spacing, v.frame.hi, WEEK + 60, START)
        with self.assertRaises(Refused):
            v.reposition("mgr", v.frame.lo, up, WEEK + 60, START)

    def test_a_manager_bonded_at_the_minimum_loses_the_seat_after_paying_the_quote(self):
        v = seated(bond=spared())
        v.poke(2 * WEEK, START)
        self.assertIsNone(v.manager)
        self.assertAlmostEqual(v.owed["mgr"][1], spared() - QUOTE * CAPITAL, delta=1e-6)
        self.assertAlmostEqual(v.book.value(START), CAPITAL * (1 + QUOTE), delta=1e-6)

    def test_a_move_the_bond_does_not_cover_is_refused(self):
        v = seated(bond=bonded(times=1.0))
        v.withdraw_bond("mgr", v.bond - 0.01 * CAPITAL, WEEK + 30, START)
        with self.assertRaises(Refused):
            narrow(v, 0.005)

    def test_nothing_is_forgiven_at_a_close(self):
        v = seated()
        bond = v.bond
        v.poke(2 * WEEK, START)
        _, _, _, _, paid, issued, value, supply = v.closes[-1]
        self.assertAlmostEqual(paid, QUOTE * CAPITAL, delta=1e-6)
        self.assertEqual(issued, 0.0)
        self.assertAlmostEqual(v.bond, bond - paid, delta=1e-9)
        self.assertAlmostEqual(value, CAPITAL * (1 + QUOTE), delta=1e-6)

    def test_above_the_line_the_manager_is_issued_exactly_the_excess(self):
        v = seated()
        v.book.y += 0.02 * CAPITAL
        line = v.ref.value(START)
        v.poke(2 * WEEK, START)
        value = v.book.value(START)
        self.assertAlmostEqual(worth(v, "ann", START) + worth(v, "bob", START) + DEAD / v.supply * value, line, delta=1e-6)
        self.assertAlmostEqual(worth(v, "mgr", START), value - line, delta=1e-6)

    def test_the_highest_bonded_quote_takes_the_seat_and_the_loser_is_released(self):
        v = seated()
        v.bid("low", QUOTE + 0.001, spared(QUOTE + 0.001), WEEK + 60, START)
        with self.assertRaises(Refused):
            v.bid("same", QUOTE + 0.001, spared(0.01), WEEK + 70, START)
        v.bid("high", QUOTE + 0.002, spared(QUOTE + 0.002), WEEK + 80, START)
        self.assertEqual(v.owed["low"][1], spared(QUOTE + 0.001))
        old = v.bond
        v.poke(2 * WEEK, START)
        self.assertEqual((v.manager, v.quote), ("high", QUOTE + 0.002))
        self.assertAlmostEqual(v.owed["mgr"][1], old - QUOTE * CAPITAL, delta=1e-6)
        self.assertLessEqual(v.requirement(), v.bond)

    def test_a_bid_without_the_bond_for_the_vault_as_it_stands_is_refused(self):
        v = seated()
        with self.assertRaises(Refused):
            v.bid("thin", 0.02, 0.99 * (1 + P.spare) * resting(0.02), WEEK + 60, START)
        with self.assertRaises(Refused):
            v.bid("absurd", 50.0, 1.0, WEEK + 60, START)
        self.assertIsNone(v.rival)
        v.bid("real", 0.02, spared(0.02), WEEK + 60, START)

    def test_a_bid_has_to_cover_the_book_the_manager_is_running(self):
        v = seated()
        narrow(v, 0.005)
        self.assertGreater(v.requirement(), 2 * spared(0.004))
        with self.assertRaises(Refused):
            v.bid("rival", 0.004, spared(0.004), WEEK + 120, START)
        v.bid("rival", 0.004, 1.001 * (1 + P.spare) * v.need(0.004, v.book, v.mark()), WEEK + 120, START)

    def test_a_rival_that_stops_covering_the_vault_can_be_displaced_at_any_quote(self):
        v = seated()
        v.bid("shield", 0.05, spared(0.05), WEEK + 60, START)
        with self.assertRaises(Refused):
            v.bid("real", 0.004, spared(0.004), WEEK + 70, START)
        v.book.y += 0.2 * CAPITAL
        v.bid("real", 0.004, spared(0.004, 1.2 * CAPITAL), WEEK + 80, START)
        self.assertEqual(v.rival.who, "real")
        self.assertEqual(v.owed["shield"][1], spared(0.05))

    def test_a_rival_no_longer_bonded_at_the_close_does_not_win(self):
        v = seated()
        v.bid("thin", 0.02, spared(0.02), WEEK + 60, START)
        v.book.y += 0.2 * CAPITAL
        v.poke(2 * WEEK, START)
        self.assertEqual(v.manager, "mgr")
        self.assertEqual(v.owed["thin"][1], spared(0.02))

    def test_an_empty_vault_cannot_be_held_for_nothing(self):
        v = Vault(P, 0, START)
        with self.assertRaises(Refused):
            v.bid("squat", 50.0, 1.0, 10, START)
        need = (1 + P.spare) * resting(QUOTE, P.least)
        with self.assertRaises(Refused):
            v.bid("mgr", QUOTE, 0.99 * need, 10, START)
        v.bid("mgr", QUOTE, 1.01 * need, 10, START)

    def test_the_incumbent_keeps_the_seat_by_matching(self):
        v = seated(bond=bonded(0.01))
        v.bid("rival", 0.005, spared(0.005), WEEK + 60, START)
        v.requote("mgr", 0.005, WEEK + 70, START)
        with self.assertRaises(Refused):
            v.requote("mgr", 0.004, WEEK + 80, START)
        v.poke(2 * WEEK, START)
        self.assertEqual((v.manager, v.quote), ("mgr", 0.005))

    def test_a_manager_who_resigns_leaves_the_vault_without_a_line(self):
        v = seated()
        v.resign("mgr", WEEK + 60, START)
        v.poke(2 * WEEK, START)
        self.assertIsNone(v.manager)
        self.assertIsNone(v.ref)
        self.assertEqual(v.scale(), 1.0)
        self.assertEqual(v.requirement(), 0.0)
        x, y = v.exit("ann", v.shares["ann"], 2 * WEEK + 5, START)
        self.assertAlmostEqual(x * START**2 + y, 0.6 * (CAPITAL - DEAD) * (1 + QUOTE), delta=1.0)


class Lock(unittest.TestCase):
    def test_nothing_about_the_next_epoch_can_change_inside_the_lock(self):
        v = seated(bond=bonded(0.01))
        late = 2 * WEEK - P.lock + 1
        x, y = tokens(1000.0)
        v.commit("dan", x, y, WEEK + 60, START)
        for call in (
            lambda: v.bid("rival", 0.02, spared(0.02), late, START),
            lambda: v.requote("mgr", 0.02, late, START),
            lambda: v.resign("mgr", late, START),
            lambda: v.add_bond("mgr", 1.0, late, START),
            lambda: v.withdraw_bond("mgr", 1.0, late, START),
            lambda: v.commit("eve", x, y, late, START),
            lambda: v.cancel("dan", late, START),
            lambda: narrow(v, 0.05, late, START),
        ):
            with self.assertRaises(Refused):
                call()
        v.exit("ann", 1000.0, late, START)

    def test_the_same_calls_are_accepted_before_the_lock(self):
        v = seated(bond=bonded(0.01))
        early = 2 * WEEK - P.lock - 1
        x, y = tokens(1000.0)
        v.commit("dan", x, y, early, START)
        v.cancel("dan", early, START)
        v.bid("rival", 0.02, spared(0.02), early, START)
        v.requote("mgr", 0.02, early, START)
        v.add_bond("mgr", 1.0, early, START)
        v.withdraw_bond("mgr", 1.0, early, START)
        narrow(v, 0.05, early, START)


class Close(unittest.TestCase):
    def drift(self, v, start, end, frm, to, step=600):
        """Blocks from start to end. The first opens on the old price, then the pool walks."""
        n = (end - start) // step
        for i in range(n + 1):
            v.observe(start + i * step, frm * (to / frm) ** (i / n))

    def test_a_close_is_the_same_whenever_it_runs(self):
        base = seated()
        narrow(base, 0.02)
        at, back = START * math.sqrt(1.03), START * math.sqrt(0.97)
        self.drift(base, WEEK + 600, 2 * WEEK - 600, START, at)
        prompt, late = copy.deepcopy(base), copy.deepcopy(base)
        prompt.poke(2 * WEEK, at)
        self.drift(late, 2 * WEEK, 2 * WEEK + 7200, at, back)
        late.poke(2 * WEEK + 7200 + 1, back)
        self.assertEqual(prompt.closes[-1], late.closes[-1])
        self.assertGreater(prompt.closes[-1][4], 0)
        for a, b in ((prompt.ref, late.ref), (prompt.frame, late.frame)):
            self.assertEqual((a.liq, a.lo, a.hi), (b.liq, b.lo, b.hi))
        self.assertEqual(prompt.deadline, late.deadline)

    def test_the_mark_at_the_deadline_ignores_what_the_price_did_afterwards(self):
        base = seated()
        self.drift(base, WEEK + 600, 2 * WEEK - 600, START, START * math.sqrt(1.03))
        v = copy.deepcopy(base)
        v.observe(2 * WEEK + 3, START * math.sqrt(1.03))
        snap = v.snap
        self.drift(v, 2 * WEEK + 600, 2 * WEEK + 7200, START * math.sqrt(1.03), START * math.sqrt(0.9))
        self.assertEqual(v.snap, snap)
        self.assertLess(v.mark(), 0.99 * snap)

    def test_the_old_manager_cannot_move_the_book_between_the_deadline_and_the_close(self):
        base = seated()
        narrow(base, 0.02)
        base.resign("mgr", WEEK + 120, START)
        a, b = copy.deepcopy(base), copy.deepcopy(base)
        a.poke(2 * WEEK, START)
        with self.assertRaises(Refused):
            narrow(b, 0.005, 2 * WEEK + 30, START)
        self.assertEqual(a.closes[-1], b.closes[-1])

    def test_a_deadline_nobody_closed_is_closed_once_at_its_own_mark(self):
        v = seated()
        v.poke(int(3.5 * WEEK), START)
        self.assertEqual(len(v.closes), 2)
        self.assertEqual(v.closes[-1][0], 2 * WEEK)
        self.assertEqual(v.deadline, 4 * WEEK)

    def test_a_flood_of_deposits_cannot_unseat_a_bonded_manager(self):
        v = seated(bond=3 * resting())
        x, y = tokens(10 * CAPITAL)
        v.commit("flood", x, y, WEEK + 60, START)
        v.commit("dan", x / 100, y / 100, WEEK + 70, START)
        v.poke(2 * WEEK, START)
        self.assertEqual(v.manager, "mgr")
        self.assertLessEqual(v.requirement(), v.bond)
        self.assertLessEqual(v.need(v.quote, v.book, START), v.bond * (1 + 1e-9))
        taken = v.book.value(START) - CAPITAL * (1 + QUOTE)
        self.assertGreater(taken, 0.5 * CAPITAL)
        self.assertLess(taken, 2 * CAPITAL)
        got = worth(v, "flood", START) + v.owed["flood"][0] * START**2 + v.owed["flood"][1]
        self.assertAlmostEqual(got, 10 * CAPITAL, delta=1.0)
        self.assertAlmostEqual(worth(v, "dan", START) / worth(v, "flood", START), 0.01, places=9)

    def test_deposits_the_bond_covers_are_taken_whole(self):
        v = seated(bond=0.2 * CAPITAL)
        x, y = tokens(10 * CAPITAL)
        v.commit("big", x, y, WEEK + 60, START)
        v.poke(2 * WEEK, START)
        self.assertNotIn("big", v.owed)
        self.assertAlmostEqual(worth(v, "big", START), 10 * CAPITAL, delta=1.0)
        self.assertLessEqual(v.requirement(), v.bond)

    def test_the_rest_runs_once_and_only_near_the_mark(self):
        v = seated(rest=False)
        self.assertFalse(v.rested)
        with self.assertRaises(Refused):
            v.rest(WEEK, START * math.exp(0.5 * LOG_TICK * (P.guard + 5)))
        v.rest(WEEK, START * math.exp(0.5 * LOG_TICK * (P.guard - 5)))
        with self.assertRaises(Refused):
            v.rest(WEEK + 1, START)

    def test_the_bond_covers_the_book_after_every_close(self):
        rng = random.Random(33)
        for _ in range(200):
            quote = rng.choice((0.0, 0.003, 0.01))
            v = seated(quote=quote, bond=bonded(quote, times=1.3))
            narrow(v, rng.choice((0.003, 0.02, 0.1)))
            spot = START * math.exp(rng.uniform(-0.08, 0.08))
            v.book.accrue(START, spot, K)
            x, y = tokens(rng.uniform(0, 0.2) * CAPITAL, spot)
            v.commit("cat", x * rng.random(), y * rng.random(), WEEK + 90, START)
            for t in range(WEEK + 600, 2 * WEEK, 3600):
                v.observe(t, spot)
            v.poke(2 * WEEK, spot)
            if v.manager is not None:
                self.assertLessEqual(v.requirement(), v.bond * (1 + 1e-9))
                self.assertLessEqual(v.ref.value(v.closes[-1][1]) / (1 + v.quote), v.book.value(v.closes[-1][1]) * (1 + 1e-9))


if __name__ == "__main__":
    unittest.main()
