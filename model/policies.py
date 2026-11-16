import math

from clmath import LOG_TICK, interval, range_around


def fit(ref, lo, hi, spot, spacing):
    """The nearest range to [lo, hi] that the hook will take: inside the reference range,
    around the price, with a tick spacing of room on each side for the token left over."""
    if spot < ref.sa:
        return ref.lo, max(min(hi, ref.hi), ref.lo + spacing)
    if spot >= ref.sb:
        return min(max(lo, ref.lo), ref.hi - spacing), ref.hi
    dn, up = interval(spot, spacing)
    lo = max(min(lo, dn - spacing), ref.lo)
    hi = min(max(hi, up + spacing), ref.hi)
    return lo, hi


class Passive:
    """Sits in the reference range and never moves."""

    name = "passive"

    def open(self, spot, p, ref):
        return ref.lo, ref.hi

    def target(self, book, spot, p, ref):
        return None

    def accept(self, spot):
        pass


class Parked:
    """Holds the opening tokens and provides no liquidity."""

    name = "parked"

    def open(self, spot, p, ref):
        return None

    def target(self, book, spot, p, ref):
        return None

    def accept(self, spot):
        pass


class Wide:
    """A range around spot that is not fitted to the reference, for runs without the rule."""

    def __init__(self, width):
        self.width = width
        self.name = f"wide {width:.0%}"

    def open(self, spot, p, ref):
        return range_around(spot, self.width, p.spacing)

    def target(self, book, spot, p, ref):
        return None

    def accept(self, spot):
        pass


class Static:
    def __init__(self, width):
        self.width = width
        self.name = f"static {width:.1%}"

    def open(self, spot, p, ref):
        self.centre = spot
        return fit(ref, *range_around(spot, self.width, p.spacing), spot, p.spacing)

    def target(self, book, spot, p, ref):
        return None

    def accept(self, spot):
        self.centre = spot


class Recentre(Static):
    """Moves the range back around spot once price leaves its inner half."""

    def __init__(self, width):
        super().__init__(width)
        self.name = f"recentre {width:.1%}"
        self.trigger = math.sqrt(1 + width / 2)

    def target(self, book, spot, p, ref):
        if self.centre / self.trigger <= spot <= self.centre * self.trigger:
            return None
        return fit(ref, *range_around(spot, self.width, p.spacing), spot, p.spacing)


class Churn(Static):
    """Moves the range back around spot every time price has travelled a fixed number of ticks."""

    def __init__(self, width, ticks):
        super().__init__(width)
        self.name = f"churn {width:.1%} every {ticks} ticks"
        self.trigger = math.exp(0.5 * LOG_TICK * ticks)

    def target(self, book, spot, p, ref):
        if self.centre / self.trigger <= spot <= self.centre * self.trigger:
            return None
        return fit(ref, *range_around(spot, self.width, p.spacing), spot, p.spacing)


class Tilt(Static):
    """Lets a tight range convert the vault into one token, then spreads that token from the
    price to the far end of the reference range and sits. The least liquidity a manager can
    get away with providing."""

    def __init__(self, width=0.0015):
        super().__init__(width)
        self.name = "tilt"
        self.done = False

    def target(self, book, spot, p, ref):
        if self.done or not ref.sa < spot < ref.sb:
            return None
        x = sum(leg.liq * (1 / max(spot, leg.sa) - 1 / leg.sb) for leg in book.legs if spot < leg.sb)
        y = sum(leg.liq * (min(spot, leg.sb) - leg.sa) for leg in book.legs if spot > leg.sa)
        dn, up = interval(spot, p.spacing)
        if y <= 1e-9 * x * spot * spot:
            return fit(ref, dn - p.spacing, ref.hi, spot, p.spacing)
        if x * spot * spot <= 1e-9 * y:
            return fit(ref, ref.lo, up + p.spacing, spot, p.spacing)
        return None

    def accept(self, spot):
        self.done = True
