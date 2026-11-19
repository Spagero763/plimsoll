"""Random calls against the vault. Whatever order they come in, the bond covers the book,
no close is short, nothing but a refusal is raised, and every token put in is somewhere."""
import math
import os
import random
import sys
import unittest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from clmath import LOG_TICK, amounts, interval
from paths import START
from tests.vaults import CAPITAL, K, P, WEEK, tokens
from vault import Refused, Vault

WHO = ("ann", "bob", "cat", "dan")
SEATS = ("ada", "ben", "cy")


class Run:
    def __init__(self, seed, moving):
        self.rng = random.Random(seed)
        self.moving = moving
        self.spot = START
        self.t = 0
        self.v = Vault(P, 0, START)
        self.put = [0.0, 0.0]
        self.got = [0.0, 0.0]
        self.calls = self.refused = 0

    def band(self):
        m = self.v.mark()
        return m / 1.004, m * 1.004

    def call(self):
        rng, v = self.rng, self.v
        kind = rng.randrange(12)
        who = rng.choice(WHO)
        seat = rng.choice(SEATS)
        if kind <= 1:
            x, y = tokens(rng.uniform(0.01, 0.6) * CAPITAL, v.mark())
            if v.supply > 0 and rng.random() < 0.7:
                x, y = v.book.tokens(v.mark())
                part = rng.uniform(0.01, 0.5)
                x, y = part * x, part * y
            x, y = x * rng.choice((0.0, 1.0, 1.0, 2.0)), y * rng.choice((0.0, 1.0, 1.0, 2.0))
            v.commit(who, x, y, self.t, self.spot, self.band())
            self.put[0] += x
            self.put[1] += y
        elif kind == 2:
            v.cancel(who, self.t, self.spot)
        elif kind <= 4:
            x, y = v.exit(who, rng.uniform(0.05, 1.0) * v.shares.get(who, 0.0), self.t, self.spot)
            self.got[0] += x
            self.got[1] += y
        elif kind == 5:
            bond = rng.uniform(0.02, 0.4) * max(v.book.value(v.mark()), P.least)
            v.bid(seat, rng.choice((0.0, 0.001, 0.003, 0.01, 0.05)), bond, self.t, self.spot, rng.choice((math.inf, 2 * CAPITAL)))
            self.put[1] += bond
        elif kind == 6:
            amount = rng.uniform(100.0, 0.05 * CAPITAL)
            if rng.random() < 0.5:
                v.add_bond(v.manager, amount, self.t, self.spot)
            else:
                v.raise_bid(seat, amount, self.t, self.spot)
            self.put[1] += amount
        elif kind == 7:
            v.withdraw_bond(v.manager, rng.uniform(0.1, 1.0) * max(0.0, v.bond - v.requirement()), self.t, self.spot)
        elif kind == 8:
            if rng.random() < 0.5:
                v.requote(v.manager, (v.standing or 0.0) + rng.choice((0.0, 0.001)), self.t, self.spot)
            else:
                v.resign(v.manager, self.t, self.spot)
        elif kind == 9:
            dn, up = interval(self.spot, P.spacing)
            lo = max(v.frame.lo, dn - rng.randrange(0, 200) * P.spacing)
            hi = min(v.frame.hi, up + rng.randrange(0, 200) * P.spacing)
            v.reposition(v.manager, lo, hi, self.t, self.spot)
        elif kind == 10:
            v.poke(self.t, self.spot)
        else:
            v.claim(self.t, self.spot)

    def step(self):
        rng = self.rng
        self.t += rng.choice((12, 300, 3600, 3600, 40_000, 200_000))
        if self.moving:
            new = self.spot * math.exp(rng.gauss(0, 0.01) * rng.choice((0.1, 1, 1, 3)))
            self.v.observe(self.t, self.spot)
            self.v.book.accrue(self.spot, new, K)
            self.spot = new
        self.calls += 1
        try:
            self.call()
        except Refused:
            self.refused += 1

    def everything(self):
        """Both tokens, wherever they now are, with the pool at the price it has kept."""
        v, s = self.v, self.spot
        x, y = v.book.tokens(s)
        for leg in v.book.aside:
            ax, ay = amounts(leg.liq, leg.sa, leg.sb, s)
            x, y = x + ax + leg.f0, y + ay + leg.f1
        x, y = x + v.book.aside_x, y + v.book.aside_y + v.bond
        if v.rival is not None:
            y += v.rival.bond
        for entry in v.queue.values():
            x, y = x + entry[0], y + entry[1]
        for owed in v.owed.values():
            x, y = x + owed[0], y + owed[1]
        return x + self.got[0], y + self.got[1]


class Fuzz(unittest.TestCase):
    def test_the_bond_covers_the_book_and_no_close_is_short_whatever_is_called(self):
        calls = closes = 0
        for seed in range(60):
            run = Run(seed, moving=True)
            for _ in range(300):
                seen = len(run.v.closes)
                held, line = run.v.manager, run.v.ref
                run.step()
                v = run.v
                if v.manager is not None:
                    self.assertLessEqual(v.requirement(), v.bond * (1 + 1e-9) + 1e-6, (seed, run.calls))
                self.assertGreaterEqual(v.bond, 0.0)
                self.assertGreaterEqual(v.supply, 0.0)
                for close in v.closes[seen:]:
                    closes += 1
                    if held is not None and close[2] == held:
                        self.assertGreaterEqual(close[6], line.value(close[1]) * (1 - 1e-9))
            calls += run.calls - run.refused
        self.assertGreater(calls, 4000)
        self.assertGreater(closes, 300)

    def test_every_token_put_in_is_somewhere(self):
        for seed in range(60):
            run = Run(1000 + seed, moving=False)
            for _ in range(300):
                run.step()
                x, y = run.everything()
                self.assertAlmostEqual(x, run.put[0], delta=1e-6 * (1 + run.put[0]), msg=(seed, run.calls))
                self.assertAlmostEqual(y, run.put[1], delta=1e-6 * (1 + run.put[1]), msg=(seed, run.calls))


if __name__ == "__main__":
    unittest.main()
