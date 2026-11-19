"""The same rules in the integer arithmetic the contract uses. Sqrt prices are Q64.96.
`up` rounds toward a larger result. Margin checks round the gap up; a payment rounds it down."""

Q96 = 1 << 96
MIN_TICK, MAX_TICK = -887272, 887272

_FACTORS = (
    0xFFF97272373D413259A46990580E213A,
    0xFFF2E50F5F656932EF12357CF3C7FDCC,
    0xFFE5CACA7E10E4E61C3624EAA0941CD0,
    0xFFCB9843D60F6159C9DB58835C926644,
    0xFF973B41FA98C081472E6896DFB254C0,
    0xFF2EA16466C96A3843EC78B326B52861,
    0xFE5DEE046A99A2A811C461F1969C3053,
    0xFCBE86C7900A88AEDCFFC83B479AA3A4,
    0xF987A7253AC413176F2B074CF7815E54,
    0xF3392B0822B70005940C7A398E4B70F3,
    0xE7159475A2C29B7443B29C7FA6E889D9,
    0xD097F3BDFD2022B8845AD8F792AA5825,
    0xA9F746462D870FDF8A65DC1F90E061E5,
    0x70D869A156D2A1B890BB3DF62BAF32F7,
    0x31BE135F97D08FD981231505542FCFA6,
    0x9AA508B5B7A84E1C677DE54F3E99BC9,
    0x5D6AF8DEDB81196699C329225EE604,
    0x2216E584F5FA1EA926041BEDFE98,
    0x48A170391F7DC42444E8FA2,
)


def sqrt_price_at_tick(tick):
    t = abs(tick)
    ratio = 0xFFFCB933BD6FAD37AA2D162D1A594001 if t & 1 else 1 << 128
    for i, f in enumerate(_FACTORS):
        if t & (2 << i):
            ratio = (ratio * f) >> 128
    if tick > 0:
        ratio = ((1 << 256) - 1) // ratio
    return (ratio >> 32) + (1 if ratio % (1 << 32) else 0)


def mul_div(a, b, d, up=False):
    return -(-a * b // d) if up else a * b // d


def amount0(sa, sb, liq, up):
    n = (liq << 96) * (sb - sa)
    if up:
        return -(-(-(-n // sb)) // sa)
    return n // sb // sa


def amount1(sa, sb, liq, up):
    return mul_div(liq, sb - sa, Q96, up)


def amounts(liq, sa, sb, s, up):
    if s <= sa:
        return amount0(sa, sb, liq, up), 0
    if s >= sb:
        return 0, amount1(sa, sb, liq, up)
    return amount0(s, sb, liq, up), amount1(sa, s, liq, up)


def quote(x, s, up):
    return mul_div(mul_div(x, s, Q96, up), s, Q96, up)


def value(liq, sa, sb, s, up):
    x, y = amounts(liq, sa, sb, s, up)
    return quote(x, s, up) + y


def tick_at(s):
    """Greatest tick whose sqrt price is at or below s."""
    lo, hi = -887_272, 887_272
    while hi - lo > 1:
        mid = (lo + hi) // 2
        if sqrt_price_at_tick(mid) <= s:
            lo = mid
        else:
            hi = mid
    return lo


def liquidity_for0(sa, sb, x):
    return mul_div(x, mul_div(sa, sb, Q96), sb - sa)


def liquidity_for1(sa, sb, y):
    return mul_div(y, Q96, sb - sa)


def liquidity_for(s, sa, sb, x, y):
    if s <= sa:
        return liquidity_for0(sa, sb, x)
    if s >= sb:
        return liquidity_for1(sa, sb, y)
    return min(liquidity_for0(s, sb, x), liquidity_for1(sa, s, y))


def place(x, y, lo, hi, spot, spacing, anchor=0, across=True):
    """Tokens into the tick range [lo, hi] with no swap, the way the hook places them: as
    much as both allow across the whole range, then each leftover single-sided from the edge
    of the price's tick interval to the end of the range on its own side. With an anchor the
    first is no more than the tokens would allow at that price and the leftovers keep to
    their own side of it too. Returns up to three (liquidity, lower, upper) and what could
    not be placed. Liquidity rounds down and what it costs rounds up, as the pool charges."""
    slots, x, y = place_slots(x, y, lo, hi, spot, spacing, anchor, across)
    return [leg for leg in slots if leg[0]], x, y


def place_slots(x, y, lo, hi, spot, spacing, anchor=0, across=True):
    """The same, always as three slots: across the range, token0 left over, token1 left over.
    With across unset the first slot stays empty. No two slots share a range: with the price
    outside the range a leftover would cover all of it, and is added to the first instead."""
    sa, sb = sqrt_price_at_tick(lo), sqrt_price_at_tick(hi)
    liq = liquidity_for(spot, sa, sb, x, y)
    if anchor:
        liq = min(liq, liquidity_for(anchor, sa, sb, x, y))
    if not across:
        liq = 0
    legs = [(0, 0, 0)] * 3
    x_in, y_in = x, y
    if liq:
        u0, u1 = amounts(liq, sa, sb, spot, True)
        x, y = x - u0, y - u1
        legs[0] = (liq, lo, hi)
    dn = tick_at(spot) // spacing * spacing
    up = dn + spacing
    if anchor:
        below = tick_at(anchor) // spacing * spacing
        dn, up = min(dn, below), max(up, below + spacing)
    up, dn = max(up, lo), min(dn, hi)
    if up < hi:
        su = sqrt_price_at_tick(up)
        l0 = liquidity_for0(su, sb, x)
        if l0 and up == lo:
            l0 += legs[0][0]
            x = x_in - amount0(sa, sb, l0, True)
            legs[0] = (l0, lo, hi)
        elif l0:
            x -= amount0(su, sb, l0, True)
            legs[1] = (l0, up, hi)
    if dn > lo:
        sd = sqrt_price_at_tick(dn)
        l1 = liquidity_for1(sa, sd, y)
        if l1 and dn == hi:
            l1 += legs[0][0]
            y = y_in - amount1(sa, sb, l1, True)
            legs[0] = (l1, lo, hi)
        elif l1:
            y -= amount1(sa, sd, l1, True)
            legs[2] = (l1, lo, dn)
    return legs, x, y


class Book:
    def __init__(self, legs, held0, held1):
        """legs: (liquidity, sqrt lower, sqrt upper). held: fees owed plus undeployed tokens."""
        self.legs = legs
        self.held0 = held0
        self.held1 = held1

    def value(self, s, up):
        v = quote(self.held0, s, up) + self.held1
        for liq, sa, sb in self.legs:
            v += value(liq, sa, sb, s, up)
        return v


def line(ref):
    """The side that is owed or allowed, as a book. A bare position or a list of them is a
    line with nothing held; a book is taken as it is."""
    if isinstance(ref, Book):
        return ref
    return Book(ref if isinstance(ref, list) else [ref], 0, 0)


def gap(ref, book, s, up):
    return line(ref).value(s, up) - book.value(s, not up)


def _curve(liq, sa, sb, s):
    """(coefficient on s^2 in token0 units, liquidity active at s) for one position."""
    if s < sa:
        return amount0(sa, sb, liq, False), 0
    if s > sb:
        return 0, 0
    return -((liq << 96) // sb), liq


MIN_SQRT = 4295128739
MAX_SQRT = 1461446703485210103287273052203988822378723970342


def worst_gap(ref, book, lo=MIN_SQRT, hi=MAX_SQRT - 1):
    """Largest gap at any sqrt price in [lo, hi]. The default is every price a pool can have."""
    cuts = {lo, hi}
    ref = line(ref)
    for _, sa, sb in book.legs + ref.legs:
        for e in (sa, sb):
            if lo < e < hi:
                cuts.add(e)
    cuts = sorted(cuts)
    worst = max(gap(ref, book, c, True) for c in cuts)
    for p, q in zip(cuts, cuts[1:]):
        mid = (p + q) // 2
        a, active = ref.held0 - book.held0, 0
        for leg in ref.legs:
            la, ll = _curve(*leg, mid)
            a += la
            active += ll
        for leg in book.legs:
            la, ll = _curve(*leg, mid)
            a -= la
            active -= ll
        if a < 0 and active > 0:
            v = (active << 96) // -a
            if p < v < q:
                worst = max(worst, gap(ref, book, v, True))
    return worst


def settle(bond, ref, book, mark):
    return min(bond, max(0, gap(ref, book, mark, False)))


ONE_TICK = 1 << 32


def _div(a, b):
    """Division that truncates toward zero, as the EVM does."""
    q = abs(a) // abs(b)
    return q if (a >= 0) == (b > 0) else -q


def decay(tau, dt):
    """(tau / (tau + 1)) ** dt in Q64, by squaring, rounding down at every step."""
    base = (tau << 64) // (tau + 1)
    out = 1 << 64
    while dt:
        if dt & 1:
            out = (out * base) >> 64
        base = (base * base) >> 64
        dt >>= 1
    return out


class Mark:
    """Smoothed block-end tick with 32 fractional bits. A pool tick is the floor of the log
    price, so half a tick is added back when it is folded in. The decay is per second, so
    the result does not depend on how often it is updated."""

    def __init__(self, tick, time, tau):
        self.x = tick * ONE_TICK + ONE_TICK // 2
        self.time = time
        self.tau = tau

    def peek(self, tick, now):
        dt = now - self.time
        if dt == 0:
            return self.x
        target = tick * ONE_TICK + ONE_TICK // 2
        return target + _div((self.x - target) * decay(self.tau, dt), 1 << 64)

    def update(self, tick, now):
        self.x = self.peek(tick, now)
        self.time = now


def sqrt_price_at_smoothed(x):
    whole = x >> 32
    lo = sqrt_price_at_tick(whole)
    return lo + (((sqrt_price_at_tick(whole + 1) - lo) * (x & (ONE_TICK - 1))) >> 32)
