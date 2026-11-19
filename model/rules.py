import math
from dataclasses import dataclass

from clmath import LOG_TICK, quadratic, sqrt_at, tick_at, value

DAY = 86400
YEAR = 365 * DAY
MIN_SQRT = sqrt_at(-887272)
MAX_SQRT = sqrt_at(887272)


@dataclass(frozen=True)
class Params:
    fee: float = 0.0005
    spacing: int = 10
    ref_width: float = 0.20
    epoch: int = 7 * DAY
    twap: int = 900
    ema: bool = True
    concentrate: bool = True
    lock: int = 3600
    guard: int = 10
    margin: float = 0.0001
    step: float = 0.0001
    spare: float = 0.10
    least: float = 10_000.0
    floor: float = 0.10
    both: float = 0.05
    band: float = 0.01
    queue: int = 32


class Reference:
    """What the vault is held against for one epoch: tokens at rest across the reference
    range, earning nothing. One position over the whole range and, where the two tokens do
    not balance, a second holding the token left over on its own side of the mark."""

    def __init__(self, liq, lo, hi, wall=None):
        self.liq = liq
        self.lo = lo
        self.hi = hi
        self.sa = sqrt_at(lo)
        self.sb = sqrt_at(hi)
        self.wall = wall

    def legs(self):
        yield self.liq, self.sa, self.sb
        if self.wall is not None:
            liq, lo, hi = self.wall
            yield liq, sqrt_at(lo), sqrt_at(hi)

    def value(self, s):
        return sum(value(liq, sa, sb, s) for liq, sa, sb in self.legs())

    def quadratic(self, s):
        a = b = c = 0.0
        for liq, sa, sb in self.legs():
            qa, qb, qc = quadratic(liq, sa, sb, s)
            a, b, c = a + qa, b + qb, c + qc
        return a, b, c

    def edges(self):
        return [e for _, sa, sb in self.legs() for e in (sa, sb)]

    def scale(self, k):
        self.liq *= k
        if self.wall is not None:
            self.wall = (self.wall[0] * k, self.wall[1], self.wall[2])


def frame(p, mark):
    """The reference range around a mark, in whole ticks: the half-width as a number of
    ticks either side of the mark's own tick, widened to the tick spacing."""
    reach = round(math.log(1 + p.ref_width) / LOG_TICK)
    tick = tick_at(mark)
    return math.floor((tick - reach) / p.spacing) * p.spacing, math.ceil((tick + reach) / p.spacing) * p.spacing


def strike(p, capital, mark, quote=0.0):
    """The line for a vault that holds the two tokens in balance: a fee-less range worth the
    vault at the opening mark, scaled up by the yield the manager quoted."""
    lo, hi = frame(p, mark)
    return Reference((1 + quote) * capital / value(1.0, sqrt_at(lo), sqrt_at(hi), mark), lo, hi)


def strike_from(p, x, y, mark, quote=0.0):
    """The line for a vault holding these tokens: the same tokens placed across the reference
    range with no swap, earning nothing, scaled up by the quoted yield. It is worth exactly
    what the tokens are worth at the mark."""
    from book import Book

    lo, hi = frame(p, mark)
    rest = Book(x, y)
    rest.deploy(lo, hi, mark, p.spacing)
    two, wall = 0.0, None
    for leg in rest.legs:
        if (leg.lo, leg.hi) == (lo, hi):
            two = leg.liq
        else:
            wall = ((1 + quote) * leg.liq, leg.lo, leg.hi)
    return Reference((1 + quote) * two, lo, hi, wall)


def cap(ref, worth, mark):
    """The most any book worth this much at the mark can fall short of the line at any price.
    The worst such book turns into one token the moment the price leaves the mark: it is
    worth the same above the mark and falls in proportion to the price below it."""
    worst = ref.value(MAX_SQRT) - worth
    k = worth / (mark * mark)
    cuts = sorted({MIN_SQRT, mark} | {e for e in ref.edges() if MIN_SQRT < e < mark})
    for lo, hi in zip(cuts, cuts[1:]):
        for s in (lo, hi):
            worst = max(worst, ref.value(s) - k * s * s)
        a, b, c = ref.quadratic(0.5 * (lo + hi))
        a -= k
        if a < 0:
            v = -b / (2 * a)
            if lo < v < hi:
                worst = max(worst, a * v * v + b * v + c)
    return worst


def gap(ref, book, s):
    return ref.value(s) - book.value(s)


def worst_gap(ref, book, lo=MIN_SQRT, hi=MAX_SQRT):
    """Largest gap at any sqrt price in [lo, hi], holding the book still and ignoring fees it
    has yet to earn. Between range edges the gap is a quadratic in sqrt price, so the maximum
    sits on an edge, an end of the interval, or a vertex. Over every price it is finite: far
    above every range both sides are all token1 and the gap is flat, far below both are all
    token0 and it shrinks with the price."""
    cuts = [lo, hi]
    for e in book.edges() + ref.edges():
        if lo < e < hi:
            cuts.append(e)
    cuts.sort()
    worst = max(gap(ref, book, c) for c in cuts)
    for p, q in zip(cuts, cuts[1:]):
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


def admissible(p, ref, lo, hi, spot):
    """Ranges the manager may ask for: inside the reference range and around the price. With
    the price outside the reference range, the range starts at the end nearest the price."""
    if lo % p.spacing or hi % p.spacing or not ref.lo <= lo < hi <= ref.hi:
        return False
    if spot < ref.sa:
        return lo == ref.lo
    if spot >= ref.sb:
        return hi == ref.hi
    return sqrt_at(lo) <= spot < sqrt_at(hi)


def concentrate(p, ref, book, lo, hi, spot):
    """The book after a move into [lo, hi], or None where the hook refuses the move. The
    manager may only concentrate: one range, no wider than the reference, with everything
    deployed. A token stays undeployed only where the reference range has no tick left on
    its side of the price. The floor is not the manager's to move and stays where it is."""
    if p.concentrate and not admissible(p, ref, lo, hi, spot):
        return None
    new = book.copy()
    new.move(lo, hi, spot, p.spacing)
    if not p.concentrate:
        return new
    dust = 1e-9 * new.value(spot)
    if new.x * spot * spot > dust and hi < ref.hi:
        return None
    if new.y > dust and lo > ref.lo:
        return None
    return new


def reposition_ok(bond, ref, book):
    """The bond has to cover the new book at every price. The check reads liquidity and
    ranges, not spot, so a book built at a pushed price is charged for the push unwinding."""
    return bond >= worst_gap(ref, book)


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


def settle(bond, ref, book, mark):
    """Amount that moves from the bond to depositors."""
    return min(bond, max(0.0, gap(ref, book, mark)))
