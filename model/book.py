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


class Book:
    """What the vault holds: positions, fees owed on them, and undeployed tokens."""

    def __init__(self, x=0.0, y=0.0):
        self.legs = []
        self.fixed = []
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
        for source, target in ((self.fixed, b.fixed), (self.legs, b.legs)):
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
            mine = sum(leg.liq for leg in self.every() if leg.sa <= mid <= leg.sb)
            share = others / (others + mine) if mine else 1.0
        for leg in self.every():
            a = min(max(s0, leg.sa), leg.sb)
            b = min(max(s1, leg.sa), leg.sb)
            if b > a:
                f = share * k * leg.liq * (b - a)
                leg.f1 += f
                self.earned1 += f
            elif b < a:
                f = share * k * leg.liq * (1 / b - 1 / a)
                leg.f0 += f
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

    def deploy(self, lo, hi, spot, spacing, anchor=None):
        """Place undeployed tokens in [lo, hi] with no swap. Whatever one token is left over
        goes single-sided on its own side of spot, inside the same range. With an anchor the
        one-sided position also keeps to its own side of that price, so a vault coming to
        rest lands where its line was struck and not where the pool price happens to sit."""
        sa, sb = sqrt_at(lo), sqrt_at(hi)
        dust = DUST * (self.x * spot * spot + self.y)
        liq = liquidity_for(self.x, self.y, sa, sb, spot)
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
            self.legs.append(Leg(self.x / (1 / sqrt_at(up) - 1 / sb), up, hi))
            self.x = 0.0
        if self.y > dust and dn > lo:
            self.legs.append(Leg(self.y / (sqrt_at(dn) - sa), lo, dn))
            self.y = 0.0

    def move(self, lo, hi, spot, spacing):
        self.withdraw(spot)
        self.deploy(lo, hi, spot, spacing)

    def rest(self, lo, hi, spot, spacing, share, anchor=None):
        """Everything, the old floor included, into [lo, hi] with no swap. The given share of
        each position that lands becomes the new floor, which the manager cannot move."""
        self.legs = self.fixed + self.legs
        self.fixed = []
        self.withdraw(spot)
        self.deploy(lo, hi, spot, spacing, anchor)
        if share > 0:
            for leg in self.legs:
                self.fixed.append(Leg(share * leg.liq, leg.lo, leg.hi))
                leg.liq *= 1 - share
