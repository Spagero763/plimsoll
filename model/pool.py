"""Concentrated-liquidity pool in floats: ticks, sqrt price, per-range fee growth.

Token1 is the numeraire (USDC), token0 the risky asset (ETH). price = token1 per token0.
Fee is taken from the input amount, as in Uniswap v3/v4. `skim` is the fraction of each
swap fee diverted away from LPs (protocol or hook fee).
"""
import math
from bisect import bisect_right, insort

LN = math.log(1.0001)
MIN_TICK, MAX_TICK = -300000, 300000


def sqrt_at(tick):
    return math.exp(0.5 * LN * tick)


def tick_at(sp):
    return math.floor(2.0 * math.log(sp) / LN)


def amounts(liq, lo, hi, sp):
    sa, sb = sqrt_at(lo), sqrt_at(hi)
    if sp <= sa:
        return liq * (1 / sa - 1 / sb), 0.0
    if sp >= sb:
        return 0.0, liq * (sb - sa)
    return liq * (1 / sp - 1 / sb), liq * (sp - sa)


def unit_value(lo, hi, sp, mark=None):
    """Token1 value of one unit of liquidity in [lo, hi) at pool sqrt price sp."""
    a0, a1 = amounts(1.0, lo, hi, sp)
    p = sp * sp if mark is None else mark
    return a0 * p + a1


class Pool:
    def __init__(self, fee, spacing, price, skim=0.0):
        self.fee = fee
        self.spacing = spacing
        self.skim = skim
        self.sp = math.sqrt(price)
        self.tick = tick_at(self.sp)
        self.liq = 0.0
        self.fg0 = 0.0
        self.fg1 = 0.0
        self.ticks = {}
        self.init = []
        self.pos = {}
        self.skimmed0 = 0.0
        self.skimmed1 = 0.0
        self.segments = None

    @property
    def price(self):
        return self.sp * self.sp

    def align(self, tick, up=False):
        s = self.spacing
        t = math.ceil(tick / s) * s if up else math.floor(tick / s) * s
        return max(MIN_TICK, min(MAX_TICK, t))

    def range_around(self, price, half_width):
        """Aligned ticks for [price/(1+w), price*(1+w)]; half_width None means full range."""
        if half_width is None:
            return MIN_TICK, MAX_TICK
        lo = self.align(tick_at(math.sqrt(price / (1 + half_width))))
        hi = self.align(tick_at(math.sqrt(price * (1 + half_width))), up=True)
        if hi <= lo:
            hi = lo + self.spacing
        return lo, hi

    def fg_inside(self, lo, hi):
        tl, tu = self.ticks[lo], self.ticks[hi]
        if self.tick >= lo:
            b0, b1 = tl[2], tl[3]
        else:
            b0, b1 = self.fg0 - tl[2], self.fg1 - tl[3]
        if self.tick < hi:
            a0, a1 = tu[2], tu[3]
        else:
            a0, a1 = self.fg0 - tu[2], self.fg1 - tu[3]
        return self.fg0 - b0 - a0, self.fg1 - b1 - a1

    def _touch(self, tick, dl, upper, new):
        t = self.ticks.get(tick)
        if t is None:
            t = [0.0, 0.0, 0.0, 0.0, 0]
            if tick <= self.tick:
                t[2], t[3] = self.fg0, self.fg1
            self.ticks[tick] = t
            insort(self.init, tick)
        t[0] += dl
        t[1] += -dl if upper else dl
        t[4] += new

    def _release(self, tick):
        t = self.ticks[tick]
        t[4] -= 1
        if t[4] == 0:
            del self.ticks[tick]
            self.init.remove(tick)

    def modify(self, owner, lo, hi, dl):
        """Add (dl > 0) or remove liquidity. Returns token amounts the owner pays (negative = receives).
        Ticks stay initialised until the position is closed."""
        key = (owner, lo, hi)
        p = self.pos.get(key)
        new = 1 if p is None else 0
        self._touch(lo, dl, False, new)
        self._touch(hi, dl, True, new)
        g0, g1 = self.fg_inside(lo, hi)
        if p is None:
            p = [0.0, g0, g1, 0.0, 0.0]
            self.pos[key] = p
        p[3] += p[0] * (g0 - p[1])
        p[4] += p[0] * (g1 - p[2])
        p[1], p[2] = g0, g1
        scale = max(abs(dl), p[0], 1e-30)
        p[0] += dl
        if p[0] < 1e-12 * scale:
            p[0] = 0.0
        if lo <= self.tick < hi:
            self.liq += dl
            if self.liq < 1e-12 * scale:
                self.liq = 0.0
        return amounts(dl, lo, hi, self.sp)

    def poke(self, key):
        p = self.pos[key]
        g0, g1 = self.fg_inside(key[1], key[2])
        p[3] += p[0] * (g0 - p[1])
        p[4] += p[0] * (g1 - p[2])
        p[1], p[2] = g0, g1
        return p

    def collect(self, key):
        p = self.poke(key)
        o0, o1 = p[3], p[4]
        p[3] = p[4] = 0.0
        return o0, o1

    def close(self, owner, lo, hi):
        """Remove a whole position. Returns (token0, token1) received including fees."""
        key = (owner, lo, hi)
        liq = self.pos[key][0]
        o0, o1 = self.collect(key)
        a0, a1 = self.modify(owner, lo, hi, -liq) if liq > 0 else (0.0, 0.0)
        del self.pos[key]
        self._release(lo)
        self._release(hi)
        return o0 - a0, o1 - a1

    def holdings(self, key):
        """(principal0, principal1, fees0, fees1) of a position, without touching it."""
        p = self.pos[key]
        g0, g1 = self.fg_inside(key[1], key[2])
        a0, a1 = amounts(p[0], key[1], key[2], self.sp)
        return a0, a1, p[3] + p[0] * (g0 - p[1]), p[4] + p[0] * (g1 - p[2])

    def donate(self, amt0, amt1):
        if self.liq <= 0:
            raise ValueError("no in-range liquidity")
        self.fg0 += amt0 / self.liq
        self.fg1 += amt1 / self.liq

    def _cross(self, tick, down):
        t = self.ticks[tick]
        t[2] = self.fg0 - t[2]
        t[3] = self.fg1 - t[3]
        self.liq += -t[1] if down else t[1]
        if self.liq < 0:
            self.liq = 0.0
        self.tick = tick - 1 if down else tick

    def swap(self, zero_for_one, amount_in=math.inf, sp_limit=None):
        """Exact-input swap. Returns (amount_in_used, amount_out, fee_paid)."""
        fee = self.fee
        keep = 1.0 - self.skim
        if sp_limit is None:
            sp_limit = sqrt_at(MIN_TICK) if zero_for_one else sqrt_at(MAX_TICK)
        remaining = amount_in
        used = out = paid = 0.0
        seg = self.segments
        init = self.init
        while remaining > 0:
            if zero_for_one:
                if self.sp <= sp_limit:
                    break
                i = bisect_right(init, self.tick) - 1
                nxt = init[i] if i >= 0 else MIN_TICK
                is_init = i >= 0
                sp_nxt = sqrt_at(nxt)
                target = sp_nxt if sp_nxt > sp_limit else sp_limit
            else:
                if self.sp >= sp_limit:
                    break
                i = bisect_right(init, self.tick)
                nxt = init[i] if i < len(init) else MAX_TICK
                is_init = i < len(init)
                sp_nxt = sqrt_at(nxt)
                target = sp_nxt if sp_nxt < sp_limit else sp_limit
            liq, sp = self.liq, self.sp
            if liq <= 0:
                new_sp, reached = target, True
            else:
                if zero_for_one:
                    max_net = liq * (1 / target - 1 / sp)
                else:
                    max_net = liq * (target - sp)
                net = remaining * (1 - fee)
                if net >= max_net:
                    step, reached, new_sp = max_net, True, target
                    fee_amt = step * fee / (1 - fee)
                else:
                    step, reached = net, False
                    fee_amt = remaining - net
                    new_sp = liq * sp / (liq + step * sp) if zero_for_one else sp + step / liq
                if zero_for_one:
                    out += liq * (sp - new_sp)
                    self.fg0 += fee_amt * keep / liq
                    self.skimmed0 += fee_amt * (1 - keep)
                else:
                    out += liq * (1 / sp - 1 / new_sp)
                    self.fg1 += fee_amt * keep / liq
                    self.skimmed1 += fee_amt * (1 - keep)
                used += step + fee_amt
                paid += fee_amt
                remaining -= step + fee_amt
                if seg is not None:
                    seg.append((sp, new_sp, liq, fee_amt * keep, zero_for_one))
            self.sp = new_sp
            if reached and new_sp == sp_nxt:
                if is_init:
                    self._cross(nxt, zero_for_one)
                else:
                    self.tick = nxt - 1 if zero_for_one else nxt
                    break
            else:
                t = tick_at(new_sp)
                if zero_for_one:
                    self.tick = min(self.tick, max(t, nxt))
                else:
                    self.tick = max(self.tick, min(t, nxt - 1))
                if reached:
                    break
        return used, out, paid

    def cost_to(self, target_sp):
        """Gross input needed to move the marginal price to target_sp. No state change."""
        down = target_sp < self.sp
        sp, liq, tick = self.sp, self.liq, self.tick
        init, total, gross = self.init, 0.0, 1.0 / (1.0 - self.fee)
        while sp != target_sp:
            if down:
                i = bisect_right(init, tick) - 1
                nxt = init[i] if i >= 0 else MIN_TICK
                edge = sqrt_at(nxt)
                stop = edge if edge > target_sp else target_sp
                total += liq * (1 / stop - 1 / sp) * gross
                sp = stop
                if stop != edge or i < 0:
                    break
                liq -= self.ticks[nxt][1]
                tick = nxt - 1
            else:
                i = bisect_right(init, tick)
                nxt = init[i] if i < len(init) else MAX_TICK
                edge = sqrt_at(nxt)
                stop = edge if edge < target_sp else target_sp
                total += liq * (stop - sp) * gross
                sp = stop
                if stop != edge or i >= len(init):
                    break
                liq += self.ticks[nxt][1]
                tick = nxt
        return total

    def swap_to(self, target_sp):
        """Trade until the marginal price is target_sp. Returns (zero_for_one, in, out, fee)."""
        if target_sp < self.sp:
            return (True,) + self.swap(True, math.inf, target_sp)
        if target_sp > self.sp:
            return (False,) + self.swap(False, math.inf, target_sp)
        return False, 0.0, 0.0, 0.0
