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
