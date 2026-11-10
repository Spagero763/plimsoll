import math
from dataclasses import dataclass

from clmath import quadratic, range_around, sqrt_at, value

DAY = 86400
YEAR = 365 * DAY


@dataclass(frozen=True)
class Params:
    fee: float = 0.0005
    spacing: int = 10
    ref_width: float = 0.20
    epoch: int = 7 * DAY
    twap: int = 1800
    ema: bool = False
    sigma: float = 0.60
    k: float = 3.0
    reposition_horizon: int = 7 * DAY
    liquidation_horizon: int = 6 * 3600
    spot_tolerance: float = 0.003


class Reference:
    """The fee-less passive range the vault is held against for one epoch."""

    def __init__(self, liq, lo, hi):
        self.liq = liq
        self.lo = lo
        self.hi = hi
        self.sa = sqrt_at(lo)
        self.sb = sqrt_at(hi)

    def value(self, s):
        return value(self.liq, self.sa, self.sb, s)

    def quadratic(self, s):
        return quadratic(self.liq, self.sa, self.sb, s)


def strike(p, capital, mark):
    lo, hi = range_around(mark, p.ref_width, p.spacing)
    return Reference(capital / value(1.0, sqrt_at(lo), sqrt_at(hi), mark), lo, hi)


def gap(ref, book, s):
    return ref.value(s) - book.value(s)


def band(p, horizon):
    """Multiplier on sqrt price for a k-sigma move over the horizon."""
    return math.exp(0.5 * p.k * p.sigma * math.sqrt(horizon / YEAR))


def worst_gap(ref, book, mark, u):
    """Largest gap anywhere in [mark / u, mark * u], holding the book still and ignoring
    fees it has yet to earn. The gap is a quadratic in sqrt price between range edges, so
    the maximum sits on an edge, an end of the band, or a vertex."""
    lo, hi = mark / u, mark * u
    cuts = [lo, hi]
    for e in book.edges():
        if lo < e < hi:
            cuts.append(e)
    for e in (ref.sa, ref.sb):
        if lo < e < hi:
            cuts.append(e)
    cuts.sort()
    worst = max(gap(ref, book, c) for c in cuts)
    for i in range(len(cuts) - 1):
        p, q = cuts[i], cuts[i + 1]
        if q <= p:
            continue
        mid = 0.5 * (p + q)
        ra, rb, rc = ref.quadratic(mid)
        ba, bb, bc = book.quadratic(mid)
        a, b, c = ra - ba, rb - bb, rc - bc
        if a < 0:
            v = -b / (2 * a)
            if p < v < q:
                worst = max(worst, a * v * v + b * v + c)
    return worst


def reposition_ok(p, bond, ref, book, mark, spot):
    if abs(spot / mark - 1) > p.spot_tolerance:
        return False
    return bond >= worst_gap(ref, book, mark, band(p, p.reposition_horizon))


def liquidatable(p, bond, ref, book, mark):
    return bond < worst_gap(ref, book, mark, band(p, p.liquidation_horizon))


class Credit:
    """Fees the reference range would have collected, estimated from block-end prices alone.
    Only swings that reverse by more than four fee tiers are counted, so shuffling the price
    back and forth inside the no-arbitrage band adds nothing."""

    def __init__(self, p, ref, s):
        self.k = p.fee / (1 - p.fee)
        self.ref = ref
        self.threshold = 0.5 * math.log(1 + 4 * p.fee)
        self.pivot = self.extreme = s
        self.direction = 0
        self.f0 = self.f1 = 0.0

    def _count(self):
        r = self.ref
        a = min(max(self.pivot, r.sa), r.sb)
        b = min(max(self.extreme, r.sa), r.sb)
        if b > a:
            self.f1 += self.k * r.liq * (b - a)
        elif b < a:
            self.f0 += self.k * r.liq * (1 / b - 1 / a)

    def update(self, s):
        if self.direction == 0:
            if abs(math.log(s / self.pivot)) >= self.threshold:
                self.direction = 1 if s > self.pivot else -1
                self.extreme = s
        elif (s - self.extreme) * self.direction > 0:
            self.extreme = s
        elif abs(math.log(s / self.extreme)) >= self.threshold:
            self._count()
            self.pivot, self.extreme = self.extreme, s
            self.direction = -self.direction

    def value(self, s):
        return self.f0 * s * s + self.f1


def pay_fee_share(share, fees, excess):
    return share * min(fees, max(excess, 0.0))


def pay_over_credit(share, excess, credit):
    return share * max(excess - credit, 0.0)


def pay_over_hurdle(share, excess, hurdle):
    return share * max(excess - hurdle, 0.0)


def allowance(p, capital):
    return p.fee * capital


def settle(p, bond, ref, book, mark, capital):
    """Amount that moves from the bond to depositors."""
    return min(bond, max(0.0, gap(ref, book, mark) - allowance(p, capital)))
