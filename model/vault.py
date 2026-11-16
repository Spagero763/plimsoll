"""The vault across epochs: shares, deposits, exits, the seat and the close. This is the
reference for the contract's accounting. Every public call takes the block time and the
pool price as the caller finds it, and starts the way the hook does: by folding the price
the block opened on into the mark, then closing the epoch if its deadline has passed."""
import math
from collections import namedtuple

from book import Book
from clmath import LOG_TICK, amounts
from rules import MAX_SQRT, concentrate, strike, worst_gap

DEAD = 1000.0
Bid = namedtuple("Bid", "who quote bond")


class Refused(Exception):
    pass


def cap_rate(p, mark, quote):
    """The largest bond any book can need against a line struck on its own value at this
    mark, as a fraction of that value. It is what a book held entirely in token1 needs."""
    return strike(p, 1.0, mark, quote).value(MAX_SQRT) - 1.0


class Vault:
    def __init__(self, p, now, spot):
        self.p = p
        self.book = Book()
        self.frame = strike(p, 0.0, spot)
        self.ref = None
        self.manager = None
        self.quote = 0.0
        self.bond = 0.0
        self.standing = None
        self.rival = None
        self.supply = 0.0
        self.shares = {}
        self.queue = {}
        self.owed = {}
        self.deadline = now + p.epoch
        self.moved = True
        self.smooth = math.log(spot)
        self.time = now
        self.open = spot
        self.snap = None
        self.closes = []

    # the mark

    def _smooth_at(self, t, spot):
        target = math.log(spot)
        return target + (self.smooth - target) * (self.p.twap / (self.p.twap + 1)) ** (t - self.time)

    def observe(self, now, spot):
        """The first call in a block sees the price every earlier block ended on. The mark
        as it stood at a deadline is kept the first time a later block is seen."""
        if now > self.time:
            if self.snap is None and now >= self.deadline:
                self.snap = math.exp(self._smooth_at(self.deadline, spot))
            self.smooth = self._smooth_at(now, spot)
            self.time = now
            self.open = spot

    def mark(self):
        return math.exp(self.smooth)

    def locked(self):
        return self.time >= self.deadline - self.p.lock

    # the close

    def need(self, quote, capital, mark):
        """The bond a quote has to carry for a vault of this size. A seat is never bonded
        for less than the floor, so an empty vault cannot be held for nothing."""
        return (cap_rate(self.p, mark, quote) + self.p.margin) * max(capital, self.p.floor)

    def _pay(self, who, x, y):
        held = self.owed.setdefault(who, [0.0, 0.0])
        held[0] += x
        held[1] += y

    def _close(self):
        """Accounting only, at the mark as of the deadline, whenever it runs. Nothing here
        touches the pool, so it cannot fail and cannot be timed."""
        if self.time < self.deadline:
            return
        p, m = self.p, self.snap
        v = self.book.value(m)
        paid = issued = 0.0
        if self.manager is not None:
            line = self.ref.value(m)
            if line > v:
                paid = min(self.bond, line - v)
                self.bond -= paid
                self.book.y += paid
                v += paid
            elif v > line > 0:
                issued = self.supply * (v - line) / line
                self.shares[self.manager] = self.shares.get(self.manager, 0.0) + issued
                self.supply += issued
        self.closes.append((self.deadline, m, self.manager, self.quote, paid, issued, v, self.supply))

        stay = self.manager is not None and self.standing is not None and self.bond >= self.need(self.standing, v, m)
        rival = self.rival
        take = rival is not None and rival.bond >= self.need(rival.quote, v, m)
        if take and not (stay and self.standing >= rival.quote):
            if self.manager is not None:
                self._pay(self.manager, 0.0, self.bond)
            self.manager, self.quote, self.bond = rival.who, rival.quote, rival.bond
        else:
            if rival is not None:
                self._pay(rival.who, 0.0, rival.bond)
            if stay:
                self.quote = self.standing
            else:
                if self.manager is not None:
                    self._pay(self.manager, 0.0, self.bond)
                self.manager, self.quote, self.bond = None, 0.0, 0.0
        self.rival = None
        self.standing = self.quote if self.manager is not None else None

        dx = sum(q[0] for q in self.queue.values())
        dy = sum(q[1] for q in self.queue.values())
        worth = dx * m * m + dy
        share = 1.0
        if self.manager is not None and worth > 0:
            room = self.bond / (cap_rate(p, m, self.quote) + p.margin) - v
            share = min(1.0, max(0.0, room) / worth)
        if (self.supply == 0 and share * worth <= DEAD) or (self.supply > 0 and v <= 0):
            share = 0.0
        if share > 0 and worth > 0:
            accepted = share * worth
            if self.supply == 0:
                rate = (accepted - DEAD) / accepted
                self.supply = accepted
            else:
                rate = self.supply / v
                self.supply += accepted * rate
            for who, (x, y) in self.queue.items():
                self.shares[who] = self.shares.get(who, 0.0) + share * (x * m * m + y) * rate
            self.book.x += share * dx
            self.book.y += share * dy
            v += accepted
        for who, (x, y) in self.queue.items():
            if share < 1.0:
                self._pay(who, (1 - share) * x, (1 - share) * y)
        self.queue = {}

        self.frame = strike(p, v, m)
        self.ref = strike(p, v, m, self.quote) if self.manager is not None else None
        while self.deadline <= self.time:
            self.deadline += p.epoch
        self.snap = None
        self.moved = False

    def _enter(self, now, spot):
        self.observe(now, spot)
        self._close()

    # depositors

    def commit(self, who, x, y, now, spot):
        self._enter(now, spot)
        if self.locked():
            raise Refused("locked")
        held = self.queue.setdefault(who, [0.0, 0.0])
        held[0] += x
        held[1] += y

    def cancel(self, who, now, spot):
        self._enter(now, spot)
        if self.locked():
            raise Refused("locked")
        self._pay(who, *self.queue.pop(who))

    def scale(self):
        """What an exit takes of its slice. Where the vault is above the line the excess is
        the manager's and stays. Read at the mark and at the price the block opened on,
        never at a price set inside the transaction."""
        k = 1.0
        if self.ref is not None:
            for s in (self.mark(), self.open):
                v = self.book.value(s)
                if v > 0:
                    k = min(k, self.ref.value(s) / v)
        return k

    def exit(self, who, shares, now, spot, least=(0.0, 0.0)):
        self._enter(now, spot)
        if shares > self.shares.get(who, 0.0) * (1 + 1e-12):
            raise Refused("shares")
        f = shares / self.supply
        take = f * self.scale()
        x, y = self.book.x * take, self.book.y * take
        for leg in self.book.legs:
            ax, ay = amounts(leg.liq * take, leg.sa, leg.sb, spot)
            x += ax + leg.f0 * take
            y += ay + leg.f1 * take
        if x < least[0] or y < least[1]:
            raise Refused("least")
        for leg in self.book.legs:
            leg.liq *= 1 - take
            leg.f0 *= 1 - take
            leg.f1 *= 1 - take
        self.book.x *= 1 - take
        self.book.y *= 1 - take
        self.frame.liq *= 1 - f
        if self.ref is not None:
            self.ref.liq *= 1 - f
        self.shares[who] -= shares
        self.supply -= shares
        return x, y

    # the seat

    def bid(self, who, quote, bond, now, spot):
        self._enter(now, spot)
        if self.locked() or who == self.manager or quote < 0:
            raise Refused("bid")
        m = self.mark()
        v = self.book.value(m)
        if bond < (1 + self.p.spare) * self.need(quote, v, m):
            raise Refused("bond")
        if self.rival is not None:
            held = self.rival.bond >= (1 + self.p.spare) * self.need(self.rival.quote, v, m)
            if held and quote < self.rival.quote + self.p.step:
                raise Refused("outbid")
            self._pay(self.rival.who, 0.0, self.rival.bond)
        self.rival = Bid(who, quote, bond)

    def requote(self, who, quote, now, spot):
        self._enter(now, spot)
        if self.locked() or who != self.manager or self.standing is None or quote < self.standing:
            raise Refused("requote")
        self.standing = quote

    def resign(self, who, now, spot):
        self._enter(now, spot)
        if self.locked() or who != self.manager:
            raise Refused("resign")
        self.standing = None

    def add_bond(self, who, amount, now, spot):
        self._enter(now, spot)
        if self.locked() or who != self.manager:
            raise Refused("bond")
        self.bond += amount

    def withdraw_bond(self, who, amount, now, spot):
        self._enter(now, spot)
        if self.locked() or who != self.manager:
            raise Refused("bond")
        if self.bond - amount < worst_gap(self.ref, self.book):
            raise Refused("requirement")
        self.bond -= amount
        self._pay(who, 0.0, amount)

    def reposition(self, who, lo, hi, now, spot, bound=(0.0, math.inf)):
        self._enter(now, spot)
        if who != self.manager:
            raise Refused("seat")
        if self.locked():
            raise Refused("locked")
        if not bound[0] <= spot <= bound[1]:
            raise Refused("price")
        new = concentrate(self.p, self.ref, self.book, lo, hi, spot)
        if new is None:
            raise Refused("range")
        if self.bond < worst_gap(self.ref, new):
            raise Refused("requirement")
        self.book = new
        self.moved = True

    def rest(self, now, spot):
        """Once an epoch, before the manager has moved, anyone can put the vault into the
        reference range, provided the pool price is close to the mark."""
        self._enter(now, spot)
        if self.moved:
            raise Refused("moved")
        if abs(math.log(spot / self.mark())) * 2 / LOG_TICK > self.p.guard:
            raise Refused("guard")
        new = self.book.copy()
        new.move(self.frame.lo, self.frame.hi, spot, self.p.spacing)
        if self.manager is not None and self.bond < worst_gap(self.ref, new):
            raise Refused("requirement")
        self.book = new
        self.moved = True

    def poke(self, now, spot):
        self._enter(now, spot)
        if not self.moved:
            try:
                self.rest(now, spot)
            except Refused:
                pass

    def requirement(self):
        return worst_gap(self.ref, self.book) if self.ref is not None else 0.0
