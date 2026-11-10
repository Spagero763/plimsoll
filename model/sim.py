import math
from bisect import bisect_right
from collections import deque, namedtuple

from book import Book
from clmath import amounts
from rules import Credit, band, gap, settle, strike, worst_gap

Result = namedtuple(
    "Result",
    "bond gap_mark gap_true paid residual fees credit moves rejected liquidated steps",
)


class Vault:
    """One epoch of a managed vault: reference, book, bond, and the two checks the hook runs."""

    def __init__(self, p, policy, spot, mark, capital, bond_factor):
        self.p = p
        self.policy = policy
        self.capital = capital
        self.ref = strike(p, capital, mark)
        self.book = Book(*amounts(self.ref.liq, self.ref.sa, self.ref.sb, spot))
        policy.open(self.book, spot, p, self.ref)
        self.u_rep = band(p, p.reposition_horizon)
        self.u_liq = band(p, p.liquidation_horizon)
        self.bond = bond_factor * worst_gap(self.ref, self.book, mark, self.u_rep)
        self.credit = Credit(p, self.ref, spot)
        self.moves = self.rejected = 0
        self.liquidated = False

    def step(self, spot, mark, trade_at=None):
        """Keeper first, then the manager. False once the vault has been liquidated."""
        if self.bond < worst_gap(self.ref, self.book, mark, self.u_liq):
            self.liquidated = True
            return False
        want = self.policy.target(self.book, spot, self.p)
        if want:
            at = trade_at or spot
            trial = self.book.copy()
            trial.move(*want, at, self.p.spacing)
            near = abs(at / mark - 1) <= self.p.spot_tolerance
            if near and self.bond >= worst_gap(self.ref, trial, mark, self.u_rep):
                self.book = trial
                self.policy.accept(spot)
                self.moves += 1
            else:
                self.rejected += 1
        return True

    def close(self, mark, true, steps):
        c = self.capital
        paid = settle(self.p, self.bond, self.ref, self.book, mark, c)
        gap_true = gap(self.ref, self.book, true)
        return Result(
            self.bond / c,
            gap(self.ref, self.book, mark) / c,
            gap_true / c,
            paid / c,
            max(0.0, gap_true - paid) / c,
            self.book.fees(true) / c,
            self.credit.value(mark) / c,
            self.moves,
            self.rejected,
            self.liquidated,
            steps,
        )


class Mark:
    """Time-weighted geometric mean of block-end prices over a trailing window."""

    def __init__(self, window, t, s):
        self.window = window
        self.times = [t]
        self.sums = [0.0]
        self.logs = [math.log(s)]

    def push(self, t, s):
        """Price s holds from time t."""
        self.sums.append(self.sums[-1] + self.logs[-1] * (t - self.times[-1]))
        self.times.append(t)
        self.logs.append(math.log(s))

    def _sum_at(self, t):
        i = max(0, bisect_right(self.times, t) - 1)
        return self.sums[i] + self.logs[i] * (t - self.times[i])

    def read(self, now):
        return math.exp((self._sum_at(now) - self._sum_at(now - self.window)) / self.window)


def run_epoch(p, path, dt, policy, capital=1_000_000.0, bond_factor=1.0, spot_shock=None):
    """One epoch along a true sqrt-price path on a uniform grid. The pool trails the true
    price inside the no-arbitrage band and the mark is the geometric mean of the last
    window of pool prices. Amounts come back as fractions of capital."""
    k = p.fee / (1 - p.fee)
    floor, ceil = math.sqrt(1 - p.fee), 1 / math.sqrt(1 - p.fee)
    window = max(1, p.twap // dt)

    pool = mark = path[0]
    vault = Vault(p, policy, pool, mark, capital, bond_factor)
    logs = deque([math.log(pool)] * window, maxlen=window)
    total = window * logs[0]
    smooth = logs[0]
    i = 0
    for i in range(1, len(path)):
        true = path[i]
        nxt = min(max(pool, true * floor), true * ceil)
        if nxt != pool:
            vault.book.accrue(pool, nxt, k)
            pool = nxt
        lp = math.log(pool)
        if p.ema:
            smooth += (lp - smooth) * dt / (p.twap + dt)
            mark = math.exp(smooth)
        else:
            total += lp - logs[0]
            logs.append(lp)
            mark = math.exp(total / window)
        vault.credit.update(pool)
        if not vault.step(pool, mark, pool * spot_shock if spot_shock else None):
            break
    return vault.close(mark, path[i], i)


def run_blocks(p, blocks, policy, capital=1_000_000.0, bond_factor=1.0):
    """One epoch over recorded swaps. blocks is a list of (block number, [sqrt price after
    each swap in the block]). The vault is a price taker. The mark at a block is built from
    prices earlier blocks ended on, so it never includes the block being processed."""
    k = p.fee / (1 - p.fee)
    t0, first = blocks[0]
    pool = first[0]
    oracle = Mark(p.twap, t0, pool)
    mark = pool
    smooth, last = math.log(pool), t0
    vault = Vault(p, policy, pool, mark, capital, bond_factor)
    n = 0
    for t, prices in blocks[1:]:
        if p.ema:
            smooth += (math.log(pool) - smooth) * (t - last) / (p.twap + t - last)
            last = t
            mark = math.exp(smooth)
        else:
            mark = oracle.read(t)
        for s in prices:
            vault.book.accrue(pool, s, k)
            pool = s
        n += 1
        oracle.push(t, pool)
        vault.credit.update(pool)
        if not vault.step(pool, mark):
            break
    return vault.close(mark if p.ema else oracle.read(t), pool, n)
