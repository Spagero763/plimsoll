"""The vault across epochs: shares, deposits, exits, the seat and the close. This is the
reference for the contract's accounting. Every public call takes the block time and the
pool price as the caller finds it, and starts the way the hook does: by folding the price
the block opened on into the mark, then closing the epoch if its deadline has passed."""
import math
from collections import namedtuple

from book import Book
from clmath import LOG_TICK, amounts
from rules import cap, concentrate, strike, strike_from, worst_gap

DEAD = 1000.0
Bid = namedtuple("Bid", "who quote bond most")


class Refused(Exception):
    pass


def rate(p, mark, quote):
    """What a seat posts per unit of capital: the most any book could fall short of a line
    struck at this mark with this quote, whatever tokens the vault holds. The worst case is
    a vault all in token0 whose book turns to token1 the moment the price leaves the mark."""
    return cap(strike_from(p, 1.0 / (mark * mark), 0.0, mark, quote), 1.0, mark)


def ticks(a, b):
    return abs(math.log(a / b)) * 2 / LOG_TICK


class Vault:
    def __init__(self, p, now, spot):
        self.p = p
        self.book = Book()
        self.frame = strike(p, 0.0, spot)
        self.ref = None
        self.span = None
        self.base = Book()
        self.manager = None
        self.quote = 0.0
        self.bond = 0.0
        self.most = 0.0
        self.standing = None
        self.rival = None
        self.cut = {}
        self.supply = 0.0
        self.shares = {}
        self.queue = {}
        self.owed = {}
        self.deadline = now + p.epoch
        self.rested = True
        self.smooth = math.log(spot)
        self.time = now
        self.open = spot
        self.snap = None
        self.closes = []

    # the mark

    def _smooth_at(self, t, spot):
        target = math.log(spot)
        return target + (self.smooth - target) * (self.p.twap / (self.p.twap + 1)) ** (t - self.time)

    def read(self, spot):
        """The pool price as the mark reads it: no further than the liquidity the vault
        rested with, because past that the price moves for nothing."""
        if self.span is None:
            return spot
        return min(max(spot, self.span[0]), self.span[1])

    def observe(self, now, spot):
        """The first call in a block sees the price every earlier block ended on. The mark as
        it stood at a deadline is kept the first time a later block is seen."""
        if now > self.time:
            spot = self.read(spot)
            if self.snap is None and now >= self.deadline:
                self.snap = math.exp(self._smooth_at(self.deadline, spot))
            self.smooth = self._smooth_at(now, spot)
            self.time = now
            self.open = spot

    def mark(self):
        return math.exp(self.smooth)

    def locked(self):
        return self.time >= self.deadline - self.p.lock

    def settled(self):
        """The incumbent's last chance to change its quote or resign is one lock-length
        before bids close, so that a rival always has the last word."""
        return self.time >= self.deadline - 2 * self.p.lock

    # the close

    def carry(self, quote, bond, mark):
        """The most capital a bond will carry at a quote."""
        return bond / (rate(self.p, mark, quote) + self.p.margin)

    def need(self, quote, capital, mark):
        """The bond a quote has to carry for this much capital. A seat is never bonded for
        less than a vault of the least size, so an empty vault cannot be held for nothing."""
        return (rate(self.p, mark, quote) + self.p.margin) * max(capital, self.p.least)

    def seatable(self, mark):
        """A line is only struck for a vault that can rest enough on both sides of the price.
        One that has been run through to a single token waits without a seat."""
        x, y = self.book.tokens(mark)
        worth = x * mark * mark + y
        if worth <= 0:
            return True
        return strike_from(self.p, x, y, mark).liq >= self.p.both * strike(self.p, worth, mark).liq

    def _pay(self, who, x, y):
        held = self.owed.setdefault(who, [0.0, 0.0])
        held[0] += x
        held[1] += y

    def _vacate(self):
        if self.manager is not None:
            self._pay(self.manager, 0.0, self.bond)
        self.manager, self.quote, self.bond, self.most = None, 0.0, 0.0, 0.0

    def _close(self):
        """Accounting only, at the mark as of the deadline, whenever it runs. Nothing here
        touches the pool, so it cannot fail."""
        if self.time < self.deadline:
            return
        p, m = self.p, self.snap
        v = self.book.value(m)
        paid = kept = 0.0
        if self.manager is not None:
            line = self.ref.value(m)
            if line > v:
                paid = min(self.bond, line - v)
                self.bond -= paid
                self.book.y += paid
                v += paid
            elif v > line > 0:
                kept = v - line
                before = self.book.aside_value(m)
                self.book.cut(kept / v)
                for who in self.cut:
                    self.cut[who] *= before / (before + kept)
                self.cut[self.manager] = self.cut.get(self.manager, 0.0) + kept / (before + kept)
                v = line
        self.closes.append((self.deadline, m, self.manager, self.quote, paid, kept, v, self.supply))

        fit = self.seatable(m)
        floor = max(v, p.least)
        stay = fit and self.manager is not None and self.standing is not None and self.carry(self.standing, self.bond, m) >= floor
        rival = self.rival
        take = fit and rival is not None and self.carry(rival.quote, rival.bond, m) >= floor
        if take and not (stay and rival.quote < self.standing + p.step):
            self._vacate()
            self.manager, self.quote, self.bond, self.most = rival.who, rival.quote, rival.bond, rival.most
        else:
            if rival is not None:
                self._pay(rival.who, 0.0, rival.bond)
            if stay:
                self.quote = self.standing
            else:
                self._vacate()
        self.rival = None
        self.standing = self.quote if self.manager is not None else None

        v = self._join(v, m)
        held = self.book.tokens(m)
        self.frame = strike_from(p, *held, m)
        self.ref = strike_from(p, *held, m, self.quote) if self.manager is not None else None
        late = self.time - self.deadline > p.lock
        self.deadline = self.time + p.epoch if late else self.deadline + p.epoch
        self.snap = None
        self.rested = False

    def _joining(self, m):
        """The deposits whose owners accept this mark."""
        return {who: (x, y) for who, (x, y, lo, hi) in self.queue.items() if lo <= m <= hi}

    def _join(self, v, m):
        """Deposits join in the vault's own proportions, so no price decides what a deposit
        is worth against the vault. An empty vault takes the proportions of a balanced range
        at the mark. What does not fit the proportions, or the room the seat has left, goes
        back, and so does a deposit whose owner did not accept the mark."""
        joining = self._joining(m)
        for who, (x, y, _, _) in self.queue.items():
            if who not in joining:
                self._pay(who, x, y)
        self.queue = {}
        if not joining:
            return v
        hx, hy = self.book.tokens(m)
        if self.supply == 0:
            even = strike(self.p, 1.0, m)
            hx, hy = amounts(even.liq, even.sa, even.sb, m)
        base = hx * m * m + hy
        parts = {}
        for who, (x, y) in joining.items():
            part = math.inf
            if hx > 0:
                part = min(part, x / hx)
            if hy > 0:
                part = min(part, y / hy)
            parts[who] = 0.0 if part == math.inf else part
        total = sum(parts.values())
        share = 1.0
        if self.manager is not None and total > 0:
            room = min(self.most, self.carry(self.quote, self.bond, m)) / (1 + self.p.spare) - v
            share = min(1.0, max(0.0, room) / (total * base))
        if base <= 0 or total <= 0 or (self.supply == 0 and share * total * base <= DEAD):
            share = 0.0
        if self.supply == 0 and share > 0:
            minted = share * total * base
            self.supply = minted
            for who, part in parts.items():
                self.shares[who] = self.shares.get(who, 0.0) + (minted - DEAD) * part / total
        elif share > 0:
            for who, part in parts.items():
                self.shares[who] = self.shares.get(who, 0.0) + share * part * self.supply
            self.supply *= 1 + share * total
        for who, (x, y) in joining.items():
            ax, ay = share * parts[who] * hx, share * parts[who] * hy
            self.book.x += ax
            self.book.y += ay
            if x - ax > 0 or y - ay > 0:
                self._pay(who, x - ax, y - ay)
        return v + share * total * base

    def _enter(self, now, spot):
        self.observe(now, spot)
        self._close()

    # depositors

    def commit(self, who, x, y, now, spot, band):
        """Tokens wait here until the next close. The band is the range of marks the owner
        will join at: it has to hold the mark now and be narrow. Struck outside it, the
        deposit goes back untouched. A full queue gives up its smallest entry to a larger."""
        self._enter(now, spot)
        m = self.mark()
        if self.locked() or x < 0 or y < 0 or x + y <= 0:
            raise Refused("locked")
        if not band[0] <= m <= band[1] or band[1] > band[0] * (1 + self.p.band):
            raise Refused("band")
        if who not in self.queue and len(self.queue) >= self.p.queue:
            worth = lambda e: e[0] * m * m + e[1]
            least = min(self.queue, key=lambda w: worth(self.queue[w]))
            if worth(self.queue[least]) >= x * m * m + y:
                raise Refused("full")
            self._pay(least, *self.queue.pop(least)[:2])
        held = self.queue.setdefault(who, [0.0, 0.0, 0.0, 0.0])
        held[0] += x
        held[1] += y
        held[2], held[3] = band

    def cancel(self, who, now, spot):
        self._enter(now, spot)
        if self.locked() or who not in self.queue:
            raise Refused("locked")
        self._pay(who, *self.queue.pop(who)[:2])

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
        if shares <= 0 or shares > self.shares.get(who, 0.0) * (1 + 1e-12):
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
        self.book.scale(1 - take)
        self.base.scale(1 - take)
        self.frame.scale(1 - f)
        if self.ref is not None:
            self.ref.scale(1 - f)
        self.shares[who] -= shares
        self.supply -= shares
        return x, y

    # the seat

    def holds(self, who):
        return self.manager is not None and who == self.manager

    def stake(self, mark):
        """What a bid has to carry: the vault's value, or the line where the vault is above
        it, since the excess is set aside at the close. Fees paid into the vault do not
        raise it."""
        v = self.book.value(mark)
        if self.ref is not None:
            v = min(v, self.ref.value(mark))
        return max(v, self.p.least)

    def bid(self, who, quote, bond, now, spot, most=math.inf):
        self._enter(now, spot)
        if self.locked() or who == self.manager or quote < 0:
            raise Refused("bid")
        m = self.mark()
        if self.carry(quote, bond, m) < (1 + self.p.spare) * self.stake(m):
            raise Refused("bond")
        if self.rival is not None:
            if quote < self.rival.quote + self.p.step:
                raise Refused("outbid")
            self._pay(self.rival.who, 0.0, self.rival.bond)
        self.rival = Bid(who, quote, bond, most)

    def raise_bid(self, who, amount, now, spot):
        self._enter(now, spot)
        if self.locked() or self.rival is None or who != self.rival.who or amount <= 0:
            raise Refused("bid")
        self.rival = self.rival._replace(bond=self.rival.bond + amount)

    def requote(self, who, quote, now, spot):
        self._enter(now, spot)
        if self.settled() or not self.holds(who) or self.standing is None or quote < self.standing:
            raise Refused("requote")
        self.standing = quote

    def resign(self, who, now, spot):
        self._enter(now, spot)
        if self.settled() or not self.holds(who):
            raise Refused("resign")
        self.standing = None

    def add_bond(self, who, amount, now, spot):
        self._enter(now, spot)
        if self.locked() or not self.holds(who) or amount <= 0:
            raise Refused("bond")
        self.bond += amount

    def withdraw_bond(self, who, amount, now, spot):
        """Down to the requirement and never below zero, and not before the vault has rested
        in this epoch: until then the bond is what lets it rest."""
        self._enter(now, spot)
        if self.locked() or not self.holds(who) or amount <= 0 or not self.rested:
            raise Refused("bond")
        if self.bond - amount < max(0.0, worst_gap(self.ref, self.book)):
            raise Refused("requirement")
        self.bond -= amount
        self._pay(who, 0.0, amount)

    def ceiling(self):
        """The most the vault may be worth at any price after a move the manager makes: what
        it was worth as it came to rest at the open, plus the fees it has earned since."""
        top = self.base.copy()
        top.x += self.book.earned0
        top.y += self.book.earned1
        return top

    def reposition(self, who, lo, hi, now, spot, bound=(0.0, math.inf)):
        self._enter(now, spot)
        if not self.holds(who):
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
        if worst_gap(new, self.ceiling()) > 1e-9 * new.value(spot):
            raise Refused("ahead")
        if self.bond < worst_gap(self.ref, new):
            raise Refused("requirement")
        self.book = new

    def claim(self, now, spot):
        """Pays out, in kind, whatever was set aside for managers at earlier closes."""
        self._enter(now, spot)
        if not self.cut:
            raise Refused("nothing")
        out = self.book.release(spot)
        for who, part in self.cut.items():
            self._pay(who, part * out[0], part * out[1])
        self.cut = {}

    def rest(self, now, spot):
        """Once an epoch, after the close and outside the lock, anyone can put the vault to
        rest across the new reference range, provided the pool price as the mark reads it is
        close to the mark. If the pool price itself is not, it is sitting past the vault's
        liquidity, where it costs nothing to put: then nothing is placed across the whole
        range and each token rests on its own side of the mark. What was set aside is paid
        out first. A share of every position that lands becomes the floor."""
        self._enter(now, spot)
        if self.rested or self.locked():
            raise Refused("rested")
        m = self.mark()
        if ticks(self.read(spot), m) > self.p.guard:
            raise Refused("guard")
        new = self.book.copy()
        out = new.release(spot)
        new.rest(self.frame.lo, self.frame.hi, spot, self.p.spacing, self.p.floor, m, ticks(spot, m) <= self.p.guard)
        if self.manager is not None and self.bond < worst_gap(self.ref, new):
            raise Refused("requirement")
        for who, part in self.cut.items():
            self._pay(who, part * out[0], part * out[1])
        self.cut = {}
        new.earned0 = new.earned1 = 0.0
        self.book = new
        self.base = new.copy()
        self.rested = True
        self.span = self.reach(m) or self.span

    def reach(self, mark):
        """Where the mark may be read: across the positions that hold a real share of what a
        balanced vault would rest. A sliver of the scarce token stretched across the range
        does not count: the price walks across it for nothing."""
        even = strike(self.p, self.book.value(mark), mark).liq
        held = {}
        for leg in self.book.every():
            held[(leg.sa, leg.sb)] = held.get((leg.sa, leg.sb), 0.0) + leg.liq
        thick = [edge for edge, liq in held.items() if liq >= self.p.both * even]
        if not thick or even <= 0:
            return None
        return min(sa for sa, _ in thick), max(sb for _, sb in thick)

    def poke(self, now, spot):
        self._enter(now, spot)
        if not self.rested:
            try:
                self.rest(now, spot)
            except Refused:
                pass

    def requirement(self):
        return worst_gap(self.ref, self.book) if self.ref is not None else 0.0
