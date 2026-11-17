"""The vault across epochs: shares, deposits, exits, the seat and the close. This is the
reference for the contract's accounting. Every public call takes the block time and the
pool price as the caller finds it, and starts the way the hook does: by folding the price
the block opened on into the mark, then closing the epoch if its deadline has passed."""
import math
from collections import namedtuple

from book import Book
from clmath import LOG_TICK, amounts
from rules import MAX_SQRT, cap, concentrate, strike, strike_from, worst_gap

DEAD = 1000.0
Bid = namedtuple("Bid", "who quote bond")


class Refused(Exception):
    pass


def cap_rate(p, mark, quote):
    """The cap for a vault holding the two tokens in balance, as a fraction of its value."""
    return cap(strike(p, 1.0, mark, quote), 1.0, mark)


class Vault:
    def __init__(self, p, now, spot):
        self.p = p
        self.book = Book()
        self.frame = strike(p, 0.0, spot)
        self.ref = None
        self.span = None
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
        self.rested = True
        self.calmed = False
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
        """The first call in a block sees the price every earlier block ended on. It is read
        no further than the liquidity the hook itself keeps in place, because past that the
        price moves for nothing. The mark as it stood at a deadline is kept the first time a
        later block is seen."""
        if now > self.time:
            if self.span is not None:
                spot = min(max(spot, self.span[0]), self.span[1])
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

    def need(self, quote, book, mark):
        """The bond a quote has to carry to take or keep the seat of this book: enough for
        the book as it stands against the line its own tokens would strike, and enough for
        the same tokens once they are at rest, plus the margin. A seat is never bonded for
        less than a vault of the least size would need at rest."""
        worth = book.value(mark)
        resting = (quote * strike(self.p, 1.0, mark).value(MAX_SQRT) + self.p.margin) * self.p.least
        if worth <= 0:
            return resting
        line = strike_from(self.p, *book.tokens(mark), mark, quote)
        at_rest = quote / (1 + quote) * line.value(MAX_SQRT)
        return max(max(worst_gap(line, book), at_rest) + self.p.margin * worth, resting)

    def _pay(self, who, x, y):
        held = self.owed.setdefault(who, [0.0, 0.0])
        held[0] += x
        held[1] += y

    def _vacate(self):
        if self.manager is not None:
            self._pay(self.manager, 0.0, self.bond)
        self.manager, self.quote, self.bond = None, 0.0, 0.0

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

        stay = self.manager is not None and self.standing is not None and self.bond >= self.need(self.standing, self.book, m)
        rival = self.rival
        take = rival is not None and rival.bond >= self.need(rival.quote, self.book, m)
        if take and not (stay and self.standing >= rival.quote):
            self._vacate()
            self.manager, self.quote, self.bond = rival.who, rival.quote, rival.bond
        else:
            if rival is not None:
                self._pay(rival.who, 0.0, rival.bond)
            if stay:
                self.quote = self.standing
            else:
                self._vacate()
        self.rival = None

        dx = sum(q[0] for q in self.queue.values())
        dy = sum(q[1] for q in self.queue.values())
        worth = dx * m * m + dy
        share = 1.0
        if self.manager is not None and worth > 0:

            def fits(f):
                trial = self.book.copy()
                trial.x += f * dx
                trial.y += f * dy
                return self.bond >= self.need(self.quote, trial, m)

            if not fits(1.0):
                share, over = 0.0, 1.0
                for _ in range(40):
                    mid = 0.5 * (share + over)
                    if fits(mid):
                        share = mid
                    else:
                        over = mid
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

        held = self.book.tokens(m)
        self.standing = self.quote if self.manager is not None else None
        self.frame = strike_from(p, *held, m)
        self.ref = strike_from(p, *held, m, self.quote) if self.manager is not None else None
        while self.deadline <= self.time:
            self.deadline += p.epoch
        self.snap = None
        self.rested = False
        self.calmed = False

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
        for leg in self.book.every():
            ax, ay = amounts(leg.liq * take, leg.sa, leg.sb, spot)
            x += ax + leg.f0 * take
            y += ay + leg.f1 * take
        if x < least[0] or y < least[1]:
            raise Refused("least")
        for leg in self.book.every():
            leg.liq *= 1 - take
            leg.f0 *= 1 - take
            leg.f1 *= 1 - take
        self.book.x *= 1 - take
        self.book.y *= 1 - take
        self.frame.scale(1 - f)
        if self.ref is not None:
            self.ref.scale(1 - f)
        self.shares[who] -= shares
        self.supply -= shares
        return x, y

    # the seat

    def bid(self, who, quote, bond, now, spot):
        self._enter(now, spot)
        if self.locked() or who == self.manager or quote < 0:
            raise Refused("bid")
        m = self.mark()
        if bond < (1 + self.p.spare) * self.need(quote, self.book, m):
            raise Refused("bond")
        if self.rival is not None:
            covered = self.rival.bond >= (1 + self.p.spare) * self.need(self.rival.quote, self.book, m)
            if covered and quote < self.rival.quote + self.p.step:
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
        if not self.rested:
            raise Refused("rest")
        if not bound[0] <= spot <= bound[1]:
            raise Refused("price")
        new = concentrate(self.p, self.ref, self.book, lo, hi, spot)
        if new is None:
            raise Refused("range")
        if self.bond < worst_gap(self.ref, new):
            raise Refused("requirement")
        self.book = new

    def rest(self, now, spot):
        """Twice an epoch anyone can put the vault to rest across the reference range,
        provided the pool price, read no further than the resting liquidity, is close to the
        mark: once after a close, into the new range, and once inside the lock, back from
        wherever the manager had it. A share of every position that lands becomes the floor.
        The manager cannot move the book in a new epoch before the first has run."""
        self._enter(now, spot)
        late = self.locked()
        if self.calmed if late else self.rested:
            raise Refused("rested")
        m = self.mark()
        seen = spot if self.span is None else min(max(spot, self.span[0]), self.span[1])
        if abs(math.log(seen / m)) * 2 / LOG_TICK > self.p.guard:
            raise Refused("guard")
        new = self.book.copy()
        new.rest(self.frame.lo, self.frame.hi, spot, self.p.spacing, self.p.floor, m)
        if self.manager is not None and self.bond < worst_gap(self.ref, new):
            raise Refused("requirement")
        self.book = new
        self.rested = True
        self.calmed = late
        self.span = self.reach(m)

    def reach(self, mark):
        """Where the mark may be read: across the whole reference range while enough rests on
        both sides of the price, and otherwise only across the one-sided position. Past the
        liquidity that rests, the price moves for nothing and neither the line nor any book
        the manager can hold depends on it."""
        lo, hi = self.frame.lo, self.frame.hi
        across = sum(leg.liq for leg in self.book.every() if (leg.lo, leg.hi) == (lo, hi))
        if across >= self.p.floor * strike(self.p, self.book.value(mark), mark).liq:
            return self.frame.sa, self.frame.sb
        sided = [leg for leg in self.book.every() if (leg.lo, leg.hi) != (lo, hi)]
        if not sided:
            return self.span
        return min(leg.sa for leg in sided), max(leg.sb for leg in sided)

    def poke(self, now, spot):
        self._enter(now, spot)
        if not self.rested or (self.locked() and not self.calmed):
            try:
                self.rest(now, spot)
            except Refused:
                pass

    def requirement(self):
        return worst_gap(self.ref, self.book) if self.ref is not None else 0.0
