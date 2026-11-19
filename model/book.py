from clmath import amounts, interval, liquidity_for, quadratic, sqrt_at, value

DUST = 1e-12


class Leg:
    __slots__ = ("liq", "lo", "hi", "sa", "sb", "f0", "f1")

    def __init__(self, liq, lo, hi):
        self.liq = liq
        self.lo = lo
        self.hi = hi
        self.sa = sqrt_at(lo)
        self.sb = sqrt_at(hi)
        self.f0 = 0.0
        self.f1 = 0.0

    def part(self, share):
        """A share of this position and of the fees owed on it, split off."""
        out = Leg(share * self.liq, self.lo, self.hi)
        out.f0, out.f1 = share * self.f0, share * self.f1
        self.liq -= out.liq
        self.f0 -= out.f0
        self.f1 -= out.f1
        return out


class Book:
    """What the vault holds: the floor, the positions the manager placed, fees owed on them,
    and undeployed tokens. Whatever has been set aside for an outgoing manager sits in the
    same pool but is no longer the vault's and is counted in nothing."""

    def __init__(self, x=0.0, y=0.0):
        self.legs = []
        self.fixed = []
        self.aside = []
        self.aside_x = 0.0
        self.aside_y = 0.0
        self.x = x
        self.y = y
        self.earned0 = 0.0
        self.earned1 = 0.0

    def every(self):
        """The floor and the positions the manager placed."""
        return self.fixed + self.legs

    def copy(self):
        b = Book(self.x, self.y)
        b.earned0, b.earned1 = self.earned0, self.earned1
        b.aside_x, b.aside_y = self.aside_x, self.aside_y
        for source, target in ((self.fixed, b.fixed), (self.legs, b.legs), (self.aside, b.aside)):
            for leg in source:
                c = Leg(leg.liq, leg.lo, leg.hi)
                c.f0, c.f1 = leg.f0, leg.f1
                target.append(c)
        return b

    def accrue(self, s0, s1, k, others=None):
        """Fees for a pool move s0 -> s1. k = fee / (1 - fee). With others unset the vault is a
        price taker: the move happens as recorded and every unit of its liquidity earns on it.
        With others set to the liquidity that was really in range, the fees that were really
        paid are shared instead, as if the vault's presence had brought no extra volume."""
        share = 1.0
        if others is not None:
            mid = 0.5 * (s0 + s1)
            mine = sum(leg.liq for leg in self.every() + self.aside if leg.sa <= mid <= leg.sb)
            share = others / (others + mine) if mine else 1.0
        for leg in self.every() + self.aside:
            a = min(max(s0, leg.sa), leg.sb)
            b = min(max(s1, leg.sa), leg.sb)
            mine = leg not in self.aside
            if b > a:
                f = share * k * leg.liq * (b - a)
                leg.f1 += f
                if mine:
                    self.earned1 += f
            elif b < a:
                f = share * k * leg.liq * (1 / b - 1 / a)
                leg.f0 += f
                if mine:
                    self.earned0 += f

    def value(self, s):
        v = self.x * s * s + self.y
        for leg in self.every():
            v += value(leg.liq, leg.sa, leg.sb, s) + leg.f0 * s * s + leg.f1
        return v

    def tokens(self, s):
        """Both balances if every position were closed with the pool at s."""
        x, y = self.x, self.y
        for leg in self.every():
            ax, ay = amounts(leg.liq, leg.sa, leg.sb, s)
            x += ax + leg.f0
            y += ay + leg.f1
        return x, y

    def fees(self, s):
        return self.earned0 * s * s + self.earned1

    def quadratic(self, s):
        a, b, c = self.x, 0.0, self.y
        for leg in self.every():
            qa, qb, qc = quadratic(leg.liq, leg.sa, leg.sb, s)
            a += qa + leg.f0
            b += qb
            c += qc + leg.f1
        return a, b, c

    def edges(self):
        out = []
        for leg in self.every():
            out.append(leg.sa)
            out.append(leg.sb)
        return out

    def withdraw(self, spot):
        for leg in self.legs:
            x, y = amounts(leg.liq, leg.sa, leg.sb, spot)
            self.x += x + leg.f0
            self.y += y + leg.f1
        self.legs = []

    def deploy(self, lo, hi, spot, spacing, anchor=None, across=True):
        """Place undeployed tokens in [lo, hi] with no swap. Whatever is left over goes
        single-sided on its own side of spot, inside the same range. With an anchor, which is
        the mark, the vault lands where its line was struck and not where the pool price
        happens to sit: the position across the whole range is no larger than the tokens
        would allow at the anchor, and each leftover keeps to its own side of both prices.
        With across unset nothing is placed over the whole range at all."""
        sa, sb = sqrt_at(lo), sqrt_at(hi)
        dust = DUST * (self.x * spot * spot + self.y)
        liq = liquidity_for(self.x, self.y, sa, sb, spot)
        if anchor is not None:
            liq = min(liq, liquidity_for(self.x, self.y, sa, sb, anchor))
        if not across:
            liq = 0.0
        if liq > 0:
            x, y = amounts(liq, sa, sb, spot)
            self.x = max(self.x - x, 0.0)
            self.y = max(self.y - y, 0.0)
            self.legs.append(Leg(liq, lo, hi))
        dn, up = interval(spot, spacing)
        if anchor is not None:
            below, above = interval(anchor, spacing)
            dn, up = min(dn, below), max(up, above)
        up, dn = max(up, lo), min(dn, hi)
        if self.x * spot * spot > dust and up < hi:
            self._add(self.x / (1 / sqrt_at(up) - 1 / sb), up, hi)
            self.x = 0.0
        if self.y > dust and dn > lo:
            self._add(self.y / (sqrt_at(dn) - sa), lo, dn)
            self.y = 0.0

    def _add(self, liq, lo, hi):
        """One position a range: with the price outside the range a leftover covers all of
        it, and joins what is already there."""
        for leg in self.legs:
            if (leg.lo, leg.hi) == (lo, hi) and leg.f0 == 0.0 and leg.f1 == 0.0:
                leg.liq += liq
                return
        self.legs.append(Leg(liq, lo, hi))

    def move(self, lo, hi, spot, spacing):
        self.withdraw(spot)
        self.deploy(lo, hi, spot, spacing)

    def rest(self, lo, hi, spot, spacing, share, anchor=None, across=True):
        """Everything, the old floor included, into [lo, hi] with no swap. The given share of
        each position that lands becomes the new floor, which the manager cannot move."""
        self.legs = self.fixed + self.legs
        self.fixed = []
        self.withdraw(spot)
        self.deploy(lo, hi, spot, spacing, anchor, across)
        if share > 0:
            self.fixed = [leg.part(share) for leg in self.legs]

    def cut(self, share):
        """Set a share of everything aside. It stays where it is until it is paid out."""
        for leg in self.every():
            self.aside.append(leg.part(share))
        self.aside_x += share * self.x
        self.aside_y += share * self.y
        self.x *= 1 - share
        self.y *= 1 - share

    def release(self, spot):
        """Close what was set aside and hand back the tokens."""
        x, y = self.aside_x, self.aside_y
        for leg in self.aside:
            ax, ay = amounts(leg.liq, leg.sa, leg.sb, spot)
            x += ax + leg.f0
            y += ay + leg.f1
        self.aside, self.aside_x, self.aside_y = [], 0.0, 0.0
        return x, y

    def aside_value(self, s):
        v = self.aside_x * s * s + self.aside_y
        for leg in self.aside:
            v += value(leg.liq, leg.sa, leg.sb, s) + leg.f0 * s * s + leg.f1
        return v

    def scale(self, k):
        for leg in self.every():
            leg.liq *= k
            leg.f0 *= k
            leg.f1 *= k
        self.x *= k
        self.y *= k
        self.earned0 *= k
        self.earned1 *= k
