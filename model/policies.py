import math

from clmath import LOG_TICK, range_around


class Passive:
    """Sits in the reference range and never moves."""

    name = "passive"

    def open(self, book, spot, p, ref):
        book.move(ref.lo, ref.hi, spot, p.spacing)

    def target(self, book, spot, p):
        return None

    def accept(self, spot):
        pass


class Static:
    def __init__(self, width):
        self.width = width
        self.name = f"static {width:.1%}"

    def open(self, book, spot, p, ref):
        book.move(*range_around(spot, self.width, p.spacing), spot, p.spacing)
        self.centre = spot

    def target(self, book, spot, p):
        return None

    def accept(self, spot):
        self.centre = spot


class Recentre(Static):
    """Moves the range back around spot once price leaves its inner half."""

    def __init__(self, width):
        super().__init__(width)
        self.name = f"recentre {width:.1%}"
        self.trigger = math.sqrt(1 + width / 2)

    def target(self, book, spot, p):
        if self.centre / self.trigger <= spot <= self.centre * self.trigger:
            return None
        return range_around(spot, self.width, p.spacing)


class Churn(Static):
    """Moves the range back around spot every time price has travelled a fixed number of ticks."""

    def __init__(self, width, ticks):
        super().__init__(width)
        self.name = f"churn {width:.1%} every {ticks} ticks"
        self.trigger = math.exp(0.5 * LOG_TICK * ticks)

    def target(self, book, spot, p):
        if self.centre / self.trigger <= spot <= self.centre * self.trigger:
            return None
        return range_around(spot, self.width, p.spacing)
