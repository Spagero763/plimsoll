"""Writes test/vectors/replay.hex: whole-vault scenarios run through vault.py, with what the
model holds after every step. The contract is put through the same calls on a real pool and
has to land on the same numbers. Run from anywhere: python3 model/scenarios.py

Prices sit at the middle of a tick, where the contract's mark, which reads whole ticks, and
the model's, which reads the price, are the same thing."""
import math
import os

from clmath import amounts
from rules import Params, strike
from vault import Refused, Vault, rate
from vectors import word, write

P = Params()
WEEK, HOUR, DAY = P.epoch, 3600, 86400
K = P.fee / (1 - P.fee)
UNIT = 10**18
Q96 = 1 << 96
HOME = 78244
# Every tick moved down by this much turns a pool of two like tokens near 2,500 into one sized
# like ether against a dollar of six decimals: the same vault, with token1 a million million
# times coarser.
DOLLAR = -276320
PEOPLE = ["ann", "bob", "cy", "mgr", "eve"]
KINDS = dict(open=0, move=1, commit=2, cancel=3, exit=4, bid=5, raise_bid=6, requote=7, resign=8, add_bond=9,
             withdraw_bond=10, reposition=11, claim=12, poke=13, rest=14)
FOREVER = (1 << 256) - 1


def mid(tick):
    return 1.0001 ** ((tick + 0.5) / 2)


def wei(a):
    return FOREVER if a == math.inf else int(a * UNIT)


class Run:
    def __init__(self, tick, shift=0):
        self.shift = shift
        self.spot = mid(tick)
        self.v = Vault(P, 0, self.spot)
        self.rows = []
        self._row("open", 0, self.spot, None, False, a=self.one(200.0), b=self.one(P.least), c=self.one(1000.0))

    def x96(self, s):
        return int(s * 1.0001 ** (self.shift / 2) * Q96)

    def one(self, a):
        """An amount of token1, or a value, in the contract's units."""
        return FOREVER if a == math.inf else int(a * 1.0001**self.shift * UNIT)

    def _row(self, kind, t, price, who, refused, a=0, b=0, c=0, d=0, lo=0, hi=0):
        v = self.v
        m = v.mark()
        held = v.manager is not None
        fields = [
            KINDS[kind], t, self.x96(price) if price else 0, PEOPLE.index(who) if who else 0, a, b, c, d, lo, hi,
            int(refused), self.x96(m), self.one(v.supply), self.one(v.book.value(m)),
            self.one(v.ref.value(m)) if held else 0, self.one(v.bond), self.one(v.requirement()) if held else 0,
            1 + PEOPLE.index(v.manager) if held else 0, int(v.rested),
        ]
        fields += [self.one(v.shares.get(p, 0.0)) for p in PEOPLE]
        fields += [self.one(v.owed.get(p, [0.0, 0.0])[0] * m * m + v.owed.get(p, [0.0, 0.0])[1]) for p in PEOPLE]
        self.rows.append(b"".join(word(f) for f in fields))

    def move(self, t, tick):
        """The first swap of a block at t takes the pool from where it was to a new price."""
        new = mid(tick)
        self.v.observe(t, self.spot)
        self.v.book.accrue(self.spot, new, K)
        self.spot = new
        self._row("move", t, new, None, False)

    def call(self, kind, t, who, *args, last=(), expect=True, **fields):
        v = self.v
        try:
            if kind in ("poke", "rest", "claim"):
                getattr(v, kind)(t, self.spot)
            else:
                getattr(v, kind)(who, *args, t, self.spot, *last)
            refused = False
        except Refused:
            refused = True
        assert refused != expect, (kind, t, who, "refused" if refused else "accepted")
        self._row(kind, t, None, who, refused, **fields)

    def commit(self, t, who, x, y, expect=True):
        m = self.v._smooth_at(t, self.v.read(self.spot)) if t > self.v.time else self.v.smooth
        band = (math.exp(m) / 1.004, math.exp(m) * 1.004)
        self.call(
            "commit", t, who, x, y, last=(band,), expect=expect,
            a=wei(x), b=self.one(y), c=self.x96(band[0]), d=self.x96(band[1]),
        )

    def exit(self, t, who, share, expect=True):
        shares = self.v.shares.get(who, 0.0) * share
        self.call("exit", t, who, shares, expect=expect, a=self.one(shares), b=int(share == 1.0))

    def bid(self, t, who, quote, bond, most=math.inf, expect=True):
        self.call(
            "bid", t, who, quote, bond, last=(most,), expect=expect, a=wei(quote), b=self.one(bond), c=self.one(most)
        )

    def reposition(self, t, who, lo, hi, expect=True):
        self.call("reposition", t, who, lo, hi, expect=expect, lo=lo + self.shift, hi=hi + self.shift)

    def posted(self, quote, capital):
        return (rate(P, self.v.mark(), quote) + P.margin) * capital


def tokens(capital, spot):
    ref = strike(P, capital, spot)
    return amounts(ref.liq, ref.sa, ref.sb, spot)


def lifecycle(shift=0):
    """Four epochs: a seat won, held, defended, resigned and lost, with deposits, exits,
    moves and fees along the way, and a handful of calls the vault has to refuse."""
    r = Run(HOME, shift)
    v = r.v
    x, y = tokens(1e6, r.spot)

    r.commit(100, "ann", 0.6 * x, 0.6 * y)
    r.commit(200, "bob", 0.4 * x, 0.4 * y)
    r.bid(250, "eve", 0.003, 0.5 * r.posted(0.003, 1.1 * P.least), expect=False)
    r.bid(300, "mgr", 0.003, 1.5 * r.posted(0.003, 1e6))
    r.commit(WEEK - 600, "cy", 0.1 * x, 0.1 * y, expect=False)
    r.call("poke", WEEK, None)

    t = WEEK
    r.reposition(t + 300, "ann", HOME // 10 * 10 - 200, HOME // 10 * 10 + 200, expect=False)
    r.reposition(t + 600, "mgr", HOME // 10 * 10 - 200, HOME // 10 * 10 + 200)
    r.move(t + DAY, HOME + 60)
    r.move(t + DAY + 12 * HOUR, HOME - 110)
    r.commit(t + 2 * DAY, "cy", 0.1 * x, 0.02 * y)
    r.move(t + 2 * DAY + 12 * HOUR, HOME + 20)
    r.exit(t + 3 * DAY, "ann", 0.3)
    r.exit(t + 3 * DAY + 60, "ann", 1.5, expect=False)
    spare = v.bond - v.requirement()
    r.call("withdraw_bond", t + 3 * DAY + 12 * HOUR, "mgr", 2 * spare, expect=False, a=r.one(2 * spare))
    r.call("withdraw_bond", t + 3 * DAY + 13 * HOUR, "mgr", 0.2 * spare, a=r.one(0.2 * spare))
    r.move(t + 4 * DAY, HOME + 95)
    at = (HOME + 95) // 10 * 10
    r.reposition(t + 4 * DAY + 600, "mgr", at - 150, at + 160)
    r.bid(t + 5 * DAY, "eve", 0.004, 1.3 * r.posted(0.004, 1.1 * v.stake(v.mark())))
    r.call("requote", t + 5 * DAY + 12 * HOUR, "mgr", 0.0045, a=wei(0.0045))
    r.commit(t + 5 * DAY + 13 * HOUR, "cy", 0.05 * x, 0.05 * y)
    r.move(t + WEEK - 5 * HOUR, HOME + 30)
    r.call("requote", t + WEEK - 2 * HOUR, "mgr", 0.006, expect=False, a=wei(0.006))
    r.call("poke", t + WEEK, None)

    t = 2 * WEEK
    assert v.manager == "mgr" and v.rested and v.shares.get("cy", 0) > 0
    r.exit(t + HOUR, "bob", 0.5)
    at = (HOME + 30) // 10 * 10
    r.reposition(t + 2 * HOUR, "mgr", at - 300, at + 310)
    r.move(t + DAY, HOME + 280)
    r.move(t + 2 * DAY, HOME - 100)
    r.move(t + 3 * DAY, HOME + 10)
    r.bid(t + 3 * DAY + 12 * HOUR, "eve", 0.006, 1.4 * r.posted(0.006, 1.1 * v.stake(v.mark())))
    r.call("resign", t + 4 * DAY, "mgr")
    r.call("add_bond", t + 4 * DAY + 60, "mgr", 500.0, a=r.one(500.0))
    r.call("poke", t + WEEK, None)

    t = 3 * WEEK
    assert v.manager == "eve" and v.rested
    r.exit(t + HOUR, "cy", 1.0)
    at = (HOME + 10) // 10 * 10
    r.reposition(t + 2 * HOUR, "eve", at - 100, at + 110)
    r.move(t + DAY, HOME - 400)
    r.exit(t + 2 * DAY, "ann", 0.5)
    r.call("poke", t + WEEK, None)

    t = 4 * WEEK
    r.exit(t + HOUR, "ann", 1.0)
    r.exit(t + 2 * HOUR, "bob", 1.0)
    return r


def above(shift=0):
    """A manager at a zero quote whose vault ends above its line: the excess is set aside at
    the close, claimed before the vault can rest, and the seat is kept."""
    r = Run(HOME - 3000, shift)
    v = r.v
    home = HOME - 3000
    x, y = tokens(2e5, r.spot)
    r.commit(100, "ann", x, y)
    r.bid(300, "mgr", 0.0, 1.5 * r.posted(0.0, 2e5))
    r.call("poke", WEEK, None)

    t = WEEK
    for i, to in enumerate((home + 700, home - 600, home + 500, home - 300, home + 40)):
        r.move(t + (i + 1) * DAY, to)
    r.move(2 * WEEK - 30, home + 400)
    r.call("poke", 2 * WEEK, None)
    assert not v.rested and v.cut, "expected something set aside and no rest"
    r.call("rest", 2 * WEEK + 60, None, expect=False)
    r.call("claim", 2 * WEEK + 120, None)
    r.call("claim", 2 * WEEK + 180, None, expect=False)
    r.call("rest", 2 * WEEK + 6 * HOUR, None)
    r.exit(2 * WEEK + 7 * HOUR, "ann", 0.4)
    r.call("poke", 3 * WEEK, None)
    return r


def main():
    runs = [lifecycle(), above(), lifecycle(DOLLAR), above(DOLLAR)]
    body = b"".join(row for r in runs for row in r.rows)
    write("replay.hex", sum(len(r.rows) for r in runs), body)


if __name__ == "__main__":
    main()
