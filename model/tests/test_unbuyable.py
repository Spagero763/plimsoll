"""Bar A1. Nothing done and undone inside one transaction moves a settlement, except real
fees paid into the vault's own position, and those cost the payer at least what they move."""
import copy
import math
import os
import sys
import unittest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from book import Book, Leg
from pool import Pool
from rules import Params, Reference, settle

P = Params()
PRICE = 2500.0
CAPITAL = 1_000_000.0
BOND = 0.05 * CAPITAL


def world():
    pool = Pool(P.fee, P.spacing, PRICE)
    pool.modify("wide", *pool.range_around(PRICE, 0.05), 4e6)
    pool.modify("tail", *pool.range_around(PRICE, 1.0), 2e4)
    lo, hi = pool.range_around(PRICE, 0.01)
    x, y = pool.modify("vault", lo, hi, 3e6)
    held = x * PRICE + y
    rlo, rhi = pool.range_around(PRICE, P.ref_width)
    ref = Reference(1.0, rlo, rhi)
    ref.liq = 1.02 * held / ref.value(pool.sp)
    return pool, ref, held, ("vault", lo, hi)


def paid(pool, ref, capital, key, mark):
    liq = pool.pos[key][0]
    _, _, f0, f1 = pool.holdings(key)
    book = Book()
    leg = Leg(liq, key[1], key[2])
    leg.f0, leg.f1 = f0, f1
    book.legs.append(leg)
    return settle(P, BOND, ref, book, mark, capital)


class Attacker:
    """Books every token the attacker pays or receives, priced at the mark."""

    def __init__(self, pool, mark):
        self.pool = pool
        self.price = mark * mark
        self.cost = 0.0

    def to(self, target):
        zero_for_one, used, out, _ = self.pool.swap_to(target)
        if zero_for_one:
            self.cost += used * self.price - out
        else:
            self.cost += used - out * self.price

    def wash(self, a, b, loops):
        for _ in range(loops):
            self.to(b)
            self.to(a)

    def add(self, lo, hi, liq):
        x, y = self.pool.modify("attacker", lo, hi, liq)
        self.cost += x * self.price + y

    def remove(self, lo, hi):
        x, y = self.pool.close("attacker", lo, hi)
        self.cost -= x * self.price + y

    def donate(self, amt0, amt1):
        self.pool.donate(amt0, amt1)
        self.cost += amt0 * self.price + amt1


def wash_in_vault_range(a, start):
    a.wash(start, start * 1.002, 25)


def wash_in_thin_zone(a, start):
    a.to(start * math.sqrt(1.08))
    a.wash(start * math.sqrt(1.08), start * math.sqrt(1.09), 50)
    a.to(start)


def wash_with_own_liquidity_in_thin_zone(a, start):
    lo, hi = a.pool.range_around(PRICE * 1.085, 0.004)
    a.add(lo, hi, 5e7)
    wash_in_thin_zone(a, start)
    a.remove(lo, hi)


def just_in_time(a, start):
    lo, hi = a.pool.range_around(PRICE, 0.003)
    a.add(lo, hi, 5e7)
    a.wash(start, start * 1.001, 25)
    a.remove(lo, hi)


def liquidity_only(a, start):
    for width in (0.002, 0.03, 0.5):
        lo, hi = a.pool.range_around(PRICE * 1.01, width)
        a.add(lo, hi, 1e7)
        a.remove(lo, hi)


def donation(a, start):
    a.donate(0.5, 1500.0)


ATTACKS = (
    wash_in_vault_range,
    wash_in_thin_zone,
    wash_with_own_liquidity_in_thin_zone,
    just_in_time,
    liquidity_only,
    donation,
)


class Unbuyable(unittest.TestCase):
    def test_no_attack_raises_a_settlement_or_lowers_it_for_less_than_it_costs(self):
        base, ref, held, key = world()
        mark = base.sp
        before = paid(base, ref, held, key, mark)
        self.assertGreater(before, 0)
        for attack in ATTACKS:
            with self.subTest(attack.__name__):
                pool = copy.deepcopy(base)
                a = Attacker(pool, mark)
                attack(a, mark)
                self.assertAlmostEqual(pool.sp / mark, 1.0, delta=1e-12)
                after = paid(pool, ref, held, key, mark)
                self.assertLessEqual(after, before + 1e-6)
                self.assertGreaterEqual(a.cost, (before - after) - 1e-6)

    def test_liquidity_changes_alone_move_nothing(self):
        base, ref, held, key = world()
        mark = base.sp
        pool = copy.deepcopy(base)
        liquidity_only(Attacker(pool, mark), mark)
        self.assertAlmostEqual(paid(pool, ref, held, key, mark), paid(base, ref, held, key, mark), delta=1e-6)

    def test_thin_zone_wash_moves_fee_growth_but_not_the_settlement(self):
        base, ref, held, key = world()
        mark = base.sp
        rlo, rhi = ref.lo, ref.hi
        base.modify("witness", rlo, rhi, 1.0)
        pool = copy.deepcopy(base)
        a = Attacker(pool, mark)
        a.to(mark * math.sqrt(1.08))
        vault_fees_after_walk = pool.holdings(key)[2:]
        a.wash(mark * math.sqrt(1.08), mark * math.sqrt(1.09), 50)
        for got, want in zip(pool.holdings(key)[2:], vault_fees_after_walk):
            self.assertAlmostEqual(got, want, delta=1e-9)
        grown = sum(pool.fg_inside(rlo, rhi)) - sum(base.fg_inside(rlo, rhi))
        self.assertGreater(grown, 0)


if __name__ == "__main__":
    unittest.main()
