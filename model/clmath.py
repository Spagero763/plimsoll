import math

LOG_TICK = math.log(1.0001)


def sqrt_at(tick):
    return math.exp(0.5 * LOG_TICK * tick)


def tick_at(sqrt_price):
    return math.floor(2.0 * math.log(sqrt_price) / LOG_TICK)


def interval(sqrt_price, spacing):
    """The aligned tick interval the price sits in."""
    dn = math.floor(tick_at(sqrt_price) / spacing) * spacing
    if sqrt_at(dn) > sqrt_price:
        dn -= spacing
    elif sqrt_at(dn + spacing) <= sqrt_price:
        dn += spacing
    return dn, dn + spacing


def amounts(liq, sa, sb, s):
    if s <= sa:
        return liq * (1 / sa - 1 / sb), 0.0
    if s >= sb:
        return 0.0, liq * (sb - sa)
    return liq * (1 / s - 1 / sb), liq * (s - sa)


def value(liq, sa, sb, s):
    """Token1 value of a position if the pool sat at s."""
    x, y = amounts(liq, sa, sb, s)
    return x * s * s + y


def liquidity_for(x, y, sa, sb, s):
    if s <= sa:
        return x / (1 / sa - 1 / sb)
    if s >= sb:
        return y / (sb - sa)
    return min(x / (1 / s - 1 / sb), y / (s - sa))


def quadratic(liq, sa, sb, s):
    """value(liq, sa, sb, .) near s as a*s^2 + b*s + c. Exact on each side of sa and sb."""
    if s < sa:
        return liq * (1 / sa - 1 / sb), 0.0, 0.0
    if s > sb:
        return 0.0, 0.0, liq * (sb - sa)
    return -liq / sb, 2 * liq, -liq * sa


def range_around(s, half_width, spacing):
    lo = math.floor(tick_at(s / math.sqrt(1 + half_width)) / spacing) * spacing
    hi = math.ceil(tick_at(s * math.sqrt(1 + half_width)) / spacing) * spacing
    if hi <= lo:
        hi = lo + spacing
    return lo, hi
