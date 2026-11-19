"""The vault's rules around the bond, each against the way of taking money or locking funds
that it closes. Found by four rounds of review; the notes that go with each are in BAR.md."""
import copy
import math
import os
import random
import sys
import unittest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from book import Book
from clmath import LOG_TICK, interval, range_around
from paths import START
from policies import fit
from rules import concentrate, gap, strike_from, worst_gap
from tests.vaults import CAPITAL, EARLY, K, P, QUOTE, WEEK, hold, mix, narrow, near, posted, seated, tokens, worth
from vault import DEAD, Refused, Vault, rate


def off(n):
    """A pool price n ticks from START."""
    return START * math.exp(0.5 * LOG_TICK * n)


class Opening(unittest.TestCase):
    def test_the_first_deposits_set_the_shares_and_leave_some_with_nobody(self):
        v = seated()
        self.assertAlmostEqual(v.supply, CAPITAL, delta=1e-6)
        self.assertAlmostEqual(v.shares["ann"] / v.shares["bob"], 1.5, places=9)
        self.assertAlmostEqual(v.shares["ann"] + v.shares["bob"], CAPITAL - DEAD, delta=1e-6)
        self.assertAlmostEqual(v.book.value(START), CAPITAL, delta=1e-6)
        self.assertAlmostEqual(v.ref.value(START), CAPITAL * (1 + QUOTE), delta=1e-6)

    def test_a_first_deposit_too_small_to_leave_dead_shares_is_returned(self):
        v = Vault(P, 0, START)
        x, y = tokens(0.5 * DEAD)
        v.commit("ann", x, y, 10, START, near())
        v.poke(WEEK, START)
        self.assertEqual(v.supply, 0.0)
        self.assertAlmostEqual(v.owed["ann"][1], y)

    def test_an_empty_vault_takes_both_tokens_in_balance_whoever_comes_first(self):
        v = Vault(P, 0, START)
        x, y = tokens()
        v.commit("one token", 0.0, 1e6, 10, START, near())
        v.commit("ann", x, 2 * y, 11, START, near())
        v.poke(WEEK, START)
        self.assertEqual(v.owed["one token"], [0.0, 1e6])
        self.assertEqual(v.shares.get("one token", 0.0), 0.0)
        self.assertAlmostEqual(v.shares["ann"], CAPITAL - DEAD, delta=1e-6)
        self.assertAlmostEqual(v.owed["ann"][1], y, delta=1e-6)
        self.assertTrue(v.seatable(START))

    def test_the_vault_comes_to_rest_with_a_floor_and_nothing_idle(self):
        v = seated()
        self.assertTrue(v.rested)
        self.assertLess(v.book.x * START**2 + v.book.y, 1e-6)
        self.assertEqual({(leg.lo, leg.hi) for leg in v.book.every()}, {(v.frame.lo, v.frame.hi)})
        self.assertAlmostEqual(v.book.fixed[0].liq / (v.book.fixed[0].liq + v.book.legs[0].liq), P.floor, places=12)
        self.assertLessEqual(v.requirement(), v.bond)
        self.assertEqual(v.span, (v.frame.sa, v.frame.sb))


class Deposits(unittest.TestCase):
    def test_a_deposit_joins_in_the_vaults_own_proportions(self):
        v = seated()
        x, y = tokens(0.2 * CAPITAL)
        v.commit("cat", x, 3 * y, EARLY, START, near())
        v.poke(2 * WEEK, START)
        self.assertAlmostEqual(v.shares["cat"] / (v.supply - v.shares["cat"]), 0.2, delta=1e-9)
        self.assertAlmostEqual(v.owed["cat"][1], 2 * y, delta=y * 0.02)
        self.assertLess(v.owed["cat"][0], x * 0.02)

    def test_a_deposit_of_one_token_into_a_vault_holding_both_is_returned(self):
        v = seated()
        v.commit("cat", 0.0, 0.3 * CAPITAL, EARLY, START, near())
        supply = v.supply
        v.poke(2 * WEEK, START)
        self.assertEqual(v.supply, supply)
        self.assertEqual(v.owed["cat"], [0.0, 0.3 * CAPITAL])

    def test_a_band_has_to_hold_the_mark_and_be_narrow(self):
        v = seated()
        x, y = tokens(1000.0)
        for band in ((START * 1.001, START * 1.004), (START * 0.99, START * 0.999), (START * 0.9, START * 1.1), (0.0, math.inf)):
            with self.assertRaises(Refused):
                v.commit("cat", x, y, EARLY, START, band)
        v.commit("cat", x, y, EARLY, START, near())

    def test_a_deposit_struck_outside_its_band_goes_back_untouched(self):
        for push in (0.9, 0.97, 1.03, 1.1):
            v = seated()
            hx, hy = v.book.tokens(START)
            v.commit("cat", 0.5 * hx, 0.5 * hy, EARLY, START, near())
            hold(v, EARLY + 300, 2 * WEEK, START * math.sqrt(push))
            v.poke(2 * WEEK + 1, START * math.sqrt(push))
            self.assertEqual(v.owed["cat"], [0.5 * hx, 0.5 * hy])
            self.assertEqual(v.shares.get("cat", 0.0), 0.0)

    def test_inside_its_band_a_deposit_takes_nothing_from_the_holders_and_overpays_little(self):
        for push in (0.994, 0.998, 1.002, 1.006):
            v = seated()
            pushed = START * math.sqrt(push)
            before = (worth(v, "ann", START) + worth(v, "bob", START)) / (v.shares["ann"] + v.shares["bob"])
            hx, hy = v.book.tokens(START)
            v.commit("cat", 0.5 * hx, 0.5 * hy, EARLY, START, near())
            hold(v, EARLY + 300, 2 * WEEK, pushed)
            v.observe(2 * WEEK + 1, pushed)
            v._close()
            self.assertGreater(v.shares.get("cat", 0.0), 0.0)
            after = (worth(v, "ann", START) + worth(v, "bob", START)) / (v.shares["ann"] + v.shares["bob"])
            self.assertGreaterEqual(after, before * (1 - 1e-12))
            back = v.owed.get("cat", [0.0, 0.0])
            put_in = (0.5 * hx - back[0]) * START**2 + 0.5 * hy - back[1]
            self.assertLess(put_in / worth(v, "cat", START) - 1, 0.001)

    def test_deposits_are_taken_only_as_far_as_the_seat_carries_with_room_to_spare(self):
        v = seated(bond=posted(times=3.0))
        x, y = tokens(10 * CAPITAL)
        v.commit("flood", x, y, EARLY, START, near())
        v.commit("dan", x / 100, y / 100, EARLY + 10, START, near())
        v.poke(2 * WEEK, START)
        self.assertEqual(v.manager, "mgr")
        self.assertLessEqual(v.requirement(), v.bond)
        self.assertAlmostEqual(v.book.value(START), v.carry(v.quote, v.bond, START) / (1 + P.spare), delta=1.0)
        got = worth(v, "flood", START) + v.owed["flood"][0] * START**2 + v.owed["flood"][1]
        self.assertAlmostEqual(got, 10 * CAPITAL, delta=1.0)
        self.assertAlmostEqual(worth(v, "dan", START) / worth(v, "flood", START), 0.01, places=9)

    def test_a_vault_filled_to_its_room_still_has_its_manager_a_week_later(self):
        v = seated(bond=posted(times=3.0))
        v.commit("flood", *tokens(10 * CAPITAL), EARLY, START, near())
        v.poke(2 * WEEK, START)
        v.poke(3 * WEEK, START)
        self.assertEqual(v.manager, "mgr")

    def test_a_bid_takes_no_more_capital_than_it_said_and_is_not_unseated_by_reaching_it(self):
        v = seated(bond=posted(times=20.0))
        v.most = 1.2 * CAPITAL
        v.commit("flood", *tokens(10 * CAPITAL), EARLY, START, near())
        v.poke(2 * WEEK, START)
        self.assertAlmostEqual(v.book.value(START), 1.2 * CAPITAL / (1 + P.spare), delta=1.0)
        v.most = 0.5 * CAPITAL
        v.poke(3 * WEEK, START)
        self.assertEqual(v.manager, "mgr")

    def test_a_full_queue_gives_up_its_smallest_entry_to_a_larger_one(self):
        v = seated()
        x, y = tokens(100.0)
        for i in range(P.queue):
            v.commit(f"d{i}", x * (1 + i), y * (1 + i), EARLY, START, near())
        with self.assertRaises(Refused):
            v.commit("smaller", x / 2, y / 2, EARLY, START, near())
        v.commit("larger", 5 * x, 5 * y, EARLY, START, near())
        self.assertNotIn("d0", v.queue)
        self.assertEqual(v.owed["d0"], [x, y])
        self.assertEqual(len(v.queue), P.queue)

    def test_a_deposit_that_leaves_at_once_gets_back_what_it_put_in(self):
        v = seated()
        x, y = tokens(0.2 * CAPITAL)
        v.commit("cat", x, y, EARLY, START, near())
        v.poke(2 * WEEK, START)
        bond = v.bond
        ox, oy = v.exit("cat", v.shares["cat"], 2 * WEEK + 1, START)
        back = ox * START**2 + oy + v.owed.get("cat", [0, 0])[0] * START**2 + v.owed.get("cat", [0, 0])[1]
        self.assertLessEqual(back, (x * START**2 + y) * (1 + 1e-9))
        self.assertEqual(v.bond, bond)


class Exits(unittest.TestCase):
    def test_an_exit_scales_the_line_so_the_requirement_never_rises(self):
        rng = random.Random(31)
        for _ in range(300):
            v = seated()
            narrow(v, rng.choice((0.005, 0.02, 0.1)))
            spot = START * math.exp(rng.uniform(-0.1, 0.1))
            v.book.accrue(START, spot, K)
            v.bond = max(0.0, v.requirement())
            v.exit(rng.choice(("ann", "bob")), rng.uniform(0.01, 0.39) * CAPITAL, EARLY + 60, spot)
            self.assertLessEqual(v.requirement(), v.bond * (1 + 1e-9) + 1e-9)

    def test_below_the_line_an_exit_is_the_exact_slice_and_takes_nothing_from_the_bond(self):
        v = seated()
        bond, before = v.bond, v.book.value(START)
        x, y = v.exit("ann", 0.3 * CAPITAL, EARLY, START)
        self.assertAlmostEqual(x * START**2 + y, 0.3 * before, delta=1e-6)
        self.assertEqual(v.bond, bond)

    def test_above_the_line_an_exit_leaves_the_excess_to_the_manager(self):
        v = seated()
        v.book.y += 0.02 * CAPITAL
        line, before = v.ref.value(START), v.book.value(START)
        x, y = v.exit("ann", 0.3 * CAPITAL, EARLY, START)
        self.assertAlmostEqual(x * START**2 + y, 0.3 * line, delta=1e-6)
        self.assertAlmostEqual(v.book.value(START) - v.ref.value(START), before - line, delta=1e-6)

    def test_a_price_pushed_inside_the_transaction_changes_nothing_an_exit_takes(self):
        for above in (False, True):
            v = seated()
            if above:
                v.book.y += 0.02 * CAPITAL
            v.observe(EARLY, START)
            taken = []
            for push in (1.0, 1.03, 1.10, 0.90):
                w = copy.deepcopy(v)
                liq = w.book.legs[0].liq
                w.exit("ann", 0.3 * CAPITAL, EARLY, START * math.sqrt(push))
                taken.append(1 - w.book.legs[0].liq / liq)
            for t in taken[1:]:
                self.assertAlmostEqual(t, taken[0], places=12)

    def test_an_exit_below_the_callers_minimum_is_refused_and_changes_nothing(self):
        v = seated()
        before = (v.supply, v.shares["ann"], v.book.legs[0].liq, v.ref.liq)
        with self.assertRaises(Refused):
            v.exit("ann", 0.3 * CAPITAL, EARLY, START, least=(1e9, 0.0))
        self.assertEqual(before, (v.supply, v.shares["ann"], v.book.legs[0].liq, v.ref.liq))

    def test_a_stranger_or_a_nonsense_amount_cannot_exit(self):
        v = seated()
        for who, amount in (("stranger", 1.0), ("ann", -5.0), ("ann", 0.0), ("ann", 2 * CAPITAL)):
            with self.assertRaises(Refused):
                v.exit(who, amount, EARLY, START)


class Bond(unittest.TestCase):
    def test_a_bond_cannot_be_withdrawn_below_the_requirement(self):
        v = seated()
        narrow(v)
        spare = v.bond - v.requirement()
        self.assertGreater(spare, 0)
        with self.assertRaises(Refused):
            v.withdraw_bond("mgr", spare * 1.001, EARLY + 60, START)
        v.withdraw_bond("mgr", spare * 0.999, EARLY + 60, START)
        self.assertGreaterEqual(v.bond, v.requirement())

    def test_a_bond_cannot_be_withdrawn_below_zero_when_the_vault_is_ahead_everywhere(self):
        v = seated(quote=0.0)
        v.book.y += 0.02 * CAPITAL
        self.assertLess(v.requirement(), 0)
        with self.assertRaises(Refused):
            v.withdraw_bond("mgr", v.bond + 1.0, EARLY, START)
        v.withdraw_bond("mgr", v.bond, EARLY, START)
        self.assertEqual(v.bond, 0.0)

    def test_no_bond_leaves_before_the_vault_has_rested(self):
        v = seated(rest=False)
        with self.assertRaises(Refused):
            v.withdraw_bond("mgr", 1.0, WEEK + 1, START)
        v.rest(WEEK + 1, START)
        v.withdraw_bond("mgr", 1.0, WEEK + 2, START)

    def test_nothing_is_forgiven_at_a_close(self):
        v = seated()
        bond = v.bond
        v.poke(2 * WEEK, START)
        _, _, _, _, paid, kept, value, _ = v.closes[-1]
        self.assertAlmostEqual(paid, QUOTE * CAPITAL, delta=1e-6)
        self.assertEqual(kept, 0.0)
        self.assertAlmostEqual(v.bond, bond - paid, delta=1e-9)
        self.assertAlmostEqual(value, CAPITAL * (1 + QUOTE), delta=1e-6)

    def test_above_the_line_the_excess_is_set_aside_and_paid_when_the_vault_next_rests(self):
        v = seated()
        v.book.y += 0.02 * CAPITAL
        v.observe(2 * WEEK, START)
        v._close()
        kept = v.closes[-1][5]
        self.assertGreater(kept, 0.015 * CAPITAL)
        self.assertAlmostEqual(v.book.value(START), v.closes[-1][6], delta=1e-6)
        self.assertAlmostEqual(v.book.aside_value(START), kept, delta=1e-6)
        self.assertNotIn("mgr", v.owed)
        v.rest(2 * WEEK + 1, START)
        self.assertAlmostEqual(v.owed["mgr"][0] * START**2 + v.owed["mgr"][1], kept, delta=1e-6)
        self.assertEqual(v.book.aside, [])
        self.assertLessEqual(v.requirement(), v.bond)

    def test_what_was_set_aside_can_be_claimed_without_waiting_for_a_rest(self):
        v = seated()
        v.book.y += 0.02 * CAPITAL
        v.observe(2 * WEEK, START)
        v._close()
        kept = v.closes[-1][5]
        v.claim(2 * WEEK + 1, off(400))
        got = v.owed["mgr"][0] * START**2 + v.owed["mgr"][1]
        self.assertGreaterEqual(got, kept * (1 - 1e-9))
        self.assertLess(got, kept * 1.005)
        self.assertFalse(v.rested)
        with self.assertRaises(Refused):
            v.claim(2 * WEEK + 2, START)


class Seat(unittest.TestCase):
    def test_a_bid_is_tested_on_what_it_posts_and_nothing_about_the_book(self):
        v = seated()
        with self.assertRaises(Refused):
            v.bid("thin", 0.004, posted(0.004, times=1.05), EARLY, START)
        calm = copy.deepcopy(v)
        narrow(v, 0.005)
        for w in (calm, v):
            w.bid("rival", 0.004, posted(0.004, times=1.15), EARLY + 60, START)
            w.poke(2 * WEEK, START)
            self.assertEqual(w.manager, "rival")
            self.assertLessEqual(w.requirement(), w.bond)

    def test_what_a_seat_posts_covers_any_book_of_that_value(self):
        self.assertAlmostEqual(rate(P, START, 0.0), math.sqrt(1 + P.ref_width) - 1, delta=1e-3)
        rng = random.Random(61)
        for _ in range(300):
            held = mix(rng.random())
            line = strike_from(P, *held, START, QUOTE)
            book = Book(*held)
            book.rest(line.lo, line.hi, START, P.spacing, 0.0)
            dn, up = interval(START, P.spacing)
            tight = concentrate(P, line, book, dn - P.spacing * rng.randrange(1, 40), up + P.spacing * rng.randrange(1, 40), START)
            for b in (book, tight, Book(*held), Book(0.0, CAPITAL), Book(CAPITAL / START**2, 0.0)):
                if b is not None:
                    self.assertLessEqual(worst_gap(line, b), posted(QUOTE) * (1 + 1e-9))

    def test_a_standing_bid_is_displaced_only_by_a_higher_quote(self):
        v = seated()
        v.bid("first", 0.01, posted(0.01, times=1.15), EARLY, START)
        for quote in (0.0, 0.005, 0.01):
            with self.assertRaises(Refused):
                v.bid("low", quote, posted(quote, times=5), EARLY + 60, START)
        v.bid("high", 0.0101, posted(0.0101, times=1.6), EARLY + 120, START)
        self.assertEqual(v.owed["first"][1], posted(0.01, times=1.15))

    def test_fees_washed_into_the_vault_raise_nothing_a_rival_must_carry(self):
        before, during = seated(), seated()
        before.book.y += 0.5 * CAPITAL
        before.bid("rival", 0.01, posted(0.01, times=1.15), EARLY, START)
        during.bid("rival", 0.01, posted(0.01, times=1.15), EARLY, START)
        during.book.y += 0.5 * CAPITAL
        for v in (before, during):
            v.poke(2 * WEEK, START)
            self.assertEqual(v.manager, "rival")
            self.assertAlmostEqual(v.closes[-1][6], CAPITAL * (1 + QUOTE), delta=1e-6)

    def test_a_rival_can_add_to_its_bond(self):
        v = seated()
        v.bid("rival", 0.01, posted(0.01, times=1.15), EARLY, START)
        v.raise_bid("rival", 5000.0, EARLY + 60, START)
        self.assertAlmostEqual(v.rival.bond, posted(0.01, times=1.15) + 5000.0)
        with self.assertRaises(Refused):
            v.raise_bid("someone else", 1.0, EARLY + 60, START)

    def test_the_incumbent_has_to_show_its_quote_before_bids_close(self):
        v = seated(bond=posted(0.02, times=1.5))
        between = 2 * WEEK - 2 * P.lock + 60
        with self.assertRaises(Refused):
            v.requote("mgr", 0.02, between, START)
        with self.assertRaises(Refused):
            v.resign("mgr", between, START)
        v.bid("rival", 0.004, posted(0.004, times=1.15), between, START)
        v.poke(2 * WEEK, START)
        self.assertEqual(v.manager, "rival")

    def test_a_rival_has_to_beat_the_incumbent_by_a_step(self):
        v = seated()
        v.bid("rival", QUOTE + 1e-9, posted(times=1.15), EARLY, START)
        v.poke(2 * WEEK, START)
        self.assertEqual(v.manager, "mgr")

    def test_the_incumbent_keeps_the_seat_by_matching_in_time(self):
        v = seated(bond=posted(0.01, times=1.5))
        v.bid("rival", 0.005, posted(0.005, times=1.15), EARLY, START)
        v.requote("mgr", 0.005, EARLY + 60, START)
        with self.assertRaises(Refused):
            v.requote("mgr", 0.004, EARLY + 120, START)
        v.poke(2 * WEEK, START)
        self.assertEqual((v.manager, v.quote), ("mgr", 0.005))
        self.assertEqual(v.owed["rival"][1], posted(0.005, times=1.15))

    def test_a_manager_who_resigns_leaves_the_vault_without_a_line(self):
        v = seated()
        v.resign("mgr", EARLY, START)
        v.poke(2 * WEEK, START)
        self.assertIsNone(v.manager)
        self.assertIsNone(v.ref)
        self.assertEqual(v.scale(), 1.0)
        x, y = v.exit("ann", v.shares["ann"], 2 * WEEK + 5, START)
        self.assertAlmostEqual(x * START**2 + y, 0.6 * (CAPITAL - DEAD) * (1 + QUOTE), delta=1.0)

    def test_an_empty_vault_cannot_be_held_for_nothing(self):
        v = Vault(P, 0, START)
        with self.assertRaises(Refused):
            v.bid("squat", 50.0, 1.0, 10, START)
        need = (1 + P.spare) * posted(QUOTE, P.least)
        with self.assertRaises(Refused):
            v.bid("mgr", QUOTE, 0.99 * need, 10, START)
        v.bid("mgr", QUOTE, 1.01 * need, 10, START)

    def test_a_vault_run_through_to_one_token_has_no_seat(self):
        for held in (mix(0.0), mix(1.0), mix(0.02), mix(0.98)):
            v = seated(held=held)
            self.assertIsNone(v.manager)
            self.assertIsNone(v.ref)
            self.assertAlmostEqual(v.owed["mgr"][1], posted(QUOTE, times=1.5))
        for held in (mix(0.1), mix(0.5), mix(0.9)):
            self.assertEqual(seated(held=held).manager, "mgr")


class Moves(unittest.TestCase):
    def test_only_the_manager_moves_the_book_and_only_after_the_vault_has_rested(self):
        v = seated(rest=False)
        want = fit(v.ref, *range_around(START, 0.02, P.spacing), START, P.spacing)
        with self.assertRaises(Refused):
            v.reposition("mgr", *want, WEEK + 1, START)
        v.rest(WEEK + 1, START)
        with self.assertRaises(Refused):
            v.reposition("ann", *want, WEEK + 2, START)
        v.reposition("mgr", *want, WEEK + 2, START)

    def test_a_range_that_is_no_range_is_refused(self):
        v = seated()
        dn, _ = interval(START, P.spacing)
        for lo, hi in ((dn, dn), (dn + P.spacing, dn), (v.frame.lo - P.spacing, v.frame.hi)):
            with self.assertRaises(Refused):
                v.reposition("mgr", lo, hi, EARLY, START)

    def test_a_reposition_outside_the_callers_price_bound_is_refused(self):
        v = seated()
        pushed = START * math.sqrt(1.01)
        want = fit(v.ref, *range_around(pushed, 0.005, P.spacing), pushed, P.spacing)
        with self.assertRaises(Refused):
            v.reposition("mgr", *want, EARLY, pushed, bound=(START * 0.999, START * 1.001))

    def test_a_move_the_bond_does_not_cover_is_refused(self):
        v = seated()
        v.withdraw_bond("mgr", v.bond - 0.01 * CAPITAL, EARLY, START)
        with self.assertRaises(Refused):
            narrow(v, 0.005, EARLY + 60)

    def test_spreading_wider_than_the_line_once_the_price_is_in_its_one_sided_position_is_refused(self):
        for share, move in ((0.9, 1.10), (0.8, 1.10), (0.2, 0.90), (0.1, 0.90)):
            v = seated(quote=0.0, held=mix(share))
            there = START * math.sqrt(move)
            wide = concentrate(P, v.ref, v.book, v.frame.lo, v.frame.hi, there)
            self.assertIsNotNone(wide)
            self.assertLess(worst_gap(v.ref, wide), 1e-6 * CAPITAL)
            self.assertLess(gap(v.ref, wide, START), -0.002 * CAPITAL)
            with self.assertRaises(Refused) as refused:
                v.reposition("mgr", v.frame.lo, v.frame.hi, EARLY, there)
            self.assertEqual(str(refused.exception), "ahead")

    def test_no_run_of_accepted_moves_gets_ahead_of_the_line_except_by_fees(self):
        rng = random.Random(62)
        moves = 0
        for _ in range(300):
            v = seated(quote=0.0, held=mix(rng.choice((0.1, 0.2, 0.5, 0.8, 0.9))), bond=0.2 * CAPITAL)
            spot, t = START, EARLY
            for _ in range(6):
                new = spot * math.exp(rng.uniform(-0.04, 0.04))
                if rng.random() < 0.5:
                    v.book.accrue(spot, new, K)
                spot, t = new, t + 600
                dn, up = interval(spot, P.spacing)
                lo = max(v.frame.lo, dn - rng.randrange(1, 250) * P.spacing)
                hi = min(v.frame.hi, up + rng.randrange(1, 250) * P.spacing)
                try:
                    v.reposition("mgr", lo, hi, t, spot)
                    moves += 1
                except Refused:
                    pass
                for j in range(-20, 21):
                    s = START * math.exp(j / 40)
                    earned = v.book.earned0 * s * s + v.book.earned1
                    self.assertLessEqual(-gap(v.ref, v.book, s), earned + 1e-6 * CAPITAL)
        self.assertGreater(moves, 300)

    def test_a_tighter_book_is_always_allowed(self):
        v = seated()
        for width in (0.1, 0.03, 0.01, 0.003):
            narrow(v, width, EARLY + int(1000 * width))


class Lock(unittest.TestCase):
    def test_nothing_changes_inside_the_lock_but_exits(self):
        v = seated(bond=posted(0.02, times=1.5))
        late = 2 * WEEK - P.lock + 1
        x, y = tokens(1000.0)
        v.commit("dan", x, y, EARLY, START, near())
        for call in (
            lambda: v.bid("rival", 0.02, posted(0.02, times=1.2), late, START),
            lambda: v.requote("mgr", 0.02, late, START),
            lambda: v.resign("mgr", late, START),
            lambda: v.add_bond("mgr", 1.0, late, START),
            lambda: v.withdraw_bond("mgr", 1.0, late, START),
            lambda: v.commit("eve", x, y, late, START, near()),
            lambda: v.cancel("dan", late, START),
            lambda: narrow(v, 0.05, late, START),
        ):
            with self.assertRaises(Refused):
                call()
        v.exit("ann", 1000.0, late, START)

    def test_a_vault_that_has_not_rested_by_the_lock_does_not_rest_inside_it(self):
        v = seated(rest=False)
        with self.assertRaises(Refused):
            v.rest(2 * WEEK - P.lock + 1, START)
        self.assertFalse(v.rested)


class Close(unittest.TestCase):
    def drift(self, v, start, end, frm, to, step=600):
        n = (end - start) // step
        for i in range(n + 1):
            v.observe(start + i * step, frm * (to / frm) ** (i / n))

    def test_a_close_is_struck_at_the_deadline_mark_whenever_it_runs(self):
        base = seated()
        narrow(base, 0.02)
        at, back = START * math.sqrt(1.03), START * math.sqrt(0.97)
        self.drift(base, WEEK + 600, 2 * WEEK - 600, START, at)
        prompt, late = copy.deepcopy(base), copy.deepcopy(base)
        prompt.poke(2 * WEEK, at)
        self.drift(late, 2 * WEEK, 2 * WEEK + 1800, at, back)
        late.poke(2 * WEEK + 1801, back)
        self.assertEqual(prompt.closes[-1], late.closes[-1])
        self.assertGreater(prompt.closes[-1][4], 0)
        self.assertEqual((prompt.ref.liq, prompt.ref.lo, prompt.ref.hi), (late.ref.liq, late.ref.lo, late.ref.hi))
        self.assertEqual(prompt.deadline, late.deadline)

    def test_after_a_close_run_late_the_next_epoch_is_a_whole_one(self):
        v = seated()
        closes = len(v.closes)
        v.poke(int(3.5 * WEEK), START)
        self.assertEqual(len(v.closes), closes + 1)
        self.assertEqual(v.closes[-1][0], 2 * WEEK)
        self.assertEqual(v.deadline, int(3.5 * WEEK) + WEEK)

    def test_the_bond_covers_the_book_after_every_close(self):
        rng = random.Random(33)
        for _ in range(200):
            quote = rng.choice((0.0, 0.003, 0.01))
            v = seated(quote=quote, bond=posted(quote, times=1.6))
            narrow(v, rng.choice((0.003, 0.02, 0.1)))
            spot = START * math.exp(rng.uniform(-0.08, 0.08))
            v.book.accrue(START, spot, K)
            x, y = v.book.tokens(START)
            v.commit("cat", 0.1 * x * rng.random(), 0.1 * y * rng.random(), EARLY + 30, START, near())
            for t in range(WEEK + 600, 2 * WEEK, 3600):
                v.observe(t, spot)
            v.poke(2 * WEEK, spot)
            if v.manager is not None:
                self.assertLessEqual(v.requirement(), v.bond * (1 + 1e-9))


class Rest(unittest.TestCase):
    def one_sided(self):
        """A vault all in token1 with a little token0 owed in fees, closed and not yet rested."""
        v = seated(held=mix(0.0))
        v.book.fixed[0].f0 += 150.0 / START**2
        v.observe(2 * WEEK, START)
        v._close()
        return v

    def test_past_the_guard_nothing_is_placed_across_the_range_and_the_vault_loses_nothing(self):
        v = self.one_sided()
        before = v.book.value(START)
        v.rest(2 * WEEK + 1, v.frame.sb * 0.999)
        self.assertGreaterEqual(v.book.value(START), before * (1 - 1e-6))
        self.assertNotIn((v.frame.lo, v.frame.hi), {(leg.lo, leg.hi) for leg in v.book.every()})

    def test_placed_at_the_pool_price_the_same_rest_would_have_lost_the_vault_several_percent(self):
        v = self.one_sided()
        before = v.book.value(START)
        naive = v.book.copy()
        naive.rest(v.frame.lo, v.frame.hi, v.frame.sb * 0.999, P.spacing, P.floor)
        self.assertLess(naive.value(START), 0.97 * before)

    def test_a_sliver_of_the_scarce_token_does_not_widen_where_the_mark_is_read(self):
        v = self.one_sided()
        v.rest(2 * WEEK + 1, START)
        self.assertIn((v.frame.lo, v.frame.hi), {(leg.lo, leg.hi) for leg in v.book.every()})
        self.assertLess(v.span[1], START * 1.001)
        hold(v, 2 * WEEK + 300, 2 * WEEK + 7200, v.frame.sb)
        self.assertLess(v.mark(), START * 1.001)

    def test_read_across_the_sliver_the_mark_would_walk_to_the_end_of_the_range(self):
        v = self.one_sided()
        v.rest(2 * WEEK + 1, START)
        v.span = (v.frame.sa, v.frame.sb)
        hold(v, 2 * WEEK + 300, 2 * WEEK + 7200, v.frame.sb)
        self.assertGreater(v.mark(), START * 1.08)

    def test_the_rest_runs_once_and_only_near_the_mark(self):
        v = seated(rest=False)
        self.assertFalse(v.rested)
        with self.assertRaises(Refused):
            v.rest(WEEK, off(P.guard + 3))
        v.rest(WEEK, off(P.guard - 3))
        with self.assertRaises(Refused):
            v.rest(WEEK + 1, START)

    def test_a_rest_to_one_side_inside_the_guard_leaves_the_vault_next_to_nothing_ahead(self):
        most = 0.0
        for share in (0.1, 0.2, 0.5, 0.8, 0.9):
            for n in (-P.guard + 1, P.guard - 1):
                v = seated(quote=0.0, held=mix(share), rest=False)
                v.rest(WEEK + 1, off(n))
                for j in range(-60, 61):
                    s = START * math.exp(j / 120)
                    most = max(most, -gap(v.ref, v.book, s) / CAPITAL)
        self.assertLess(most, 0.0006)

    def test_the_smallest_bond_a_bid_can_post_covers_the_rest_wherever_the_guard_allows_it(self):
        rng = random.Random(71)
        for _ in range(200):
            held = mix(rng.choice((0.1, 0.3, 0.5, 0.7, 0.9)))
            v = seated(bond=1.0001 * (1 + P.spare) * posted(), held=held, rest=False)
            v.rest(WEEK + 1, off(rng.uniform(-0.98, 0.98) * P.guard))
            self.assertLessEqual(v.requirement(), v.bond)


if __name__ == "__main__":
    unittest.main()
