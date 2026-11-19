import fixed

CAPITAL = 10**12
CENTRE = -198_400


def integer_case(rng):
    """A reference and a two-leg book worth about CAPITAL of token1 near tick CENTRE.
    Returns (mark, reference, legs, held0, held1) with each position as (liquidity, lower tick,
    upper tick, sqrt lower, sqrt upper)."""
    mark_tick = CENTRE + rng.randrange(-3000, 3000)
    mark = fixed.sqrt_price_at_tick(mark_tick) + rng.randrange(0, 1 << 60)

    def position(share):
        lo = (mark_tick + rng.randrange(-4000, 100)) // 10 * 10
        hi = lo + rng.randrange(1, 500) * 10
        sa, sb = fixed.sqrt_price_at_tick(lo), fixed.sqrt_price_at_tick(hi)
        unit = fixed.value(1 << 64, sa, sb, mark, False)
        return (int(share * CAPITAL) << 64) // max(unit, 1), lo, hi, sa, sb

    ref = position(1.0)
    legs = [position(rng.uniform(0.1, 0.6)) for _ in range(2)]
    return mark, ref, legs, rng.randrange(0, 10**17), rng.randrange(0, 10**11)


def line_extras(rng, mark, liquidity):
    """What turns the reference of a case into a line or a ceiling: a second, one-sided
    position next to the mark in half the cases, and tokens held in a quarter of them."""
    tick = 0
    lo, hi = -887_270, 887_270
    while hi - lo > 1:
        mid = (lo + hi) // 2
        if fixed.sqrt_price_at_tick(mid) <= mark:
            lo = mid
        else:
            hi = mid
    tick = lo // 10 * 10
    if rng.random() < 0.5:
        wall = (0, tick + 10, tick + 20)
    elif rng.random() < 0.5:
        wall = (rng.randrange(1, max(2, liquidity)), tick + 10, tick + 10 + rng.randrange(1, 300) * 10)
    else:
        wall = (rng.randrange(1, max(2, liquidity)), tick - rng.randrange(1, 300) * 10, tick)
    held = (rng.randrange(0, 10**16), rng.randrange(0, 10**10)) if rng.random() < 0.25 else (0, 0)
    return (wall[0], fixed.sqrt_price_at_tick(wall[1]), fixed.sqrt_price_at_tick(wall[2])), held
