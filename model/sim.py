import math
from bisect import bisect_right
from collections import deque, namedtuple

from book import Book
from clmath import amounts
from rules import Credit, concentrate, gap, reposition_ok, settle, strike, worst_gap

Result = namedtuple(
    "Result",
    "bond gap_mark gap_true paid residual fees credit moves rejected steps",
)


class Refused(Exception):
    pass


class Vault:
    """One epoch of a managed vault: reference, book, bond, and the check the hook runs."""

    def __init__(self, p, policy, spot, mark, capital, bond_factor, quote=0.0):
        self.p = p
        self.policy = policy
        self.capital = capital
        opening = strike(p, capital, mark)
        self.book = Book(*amounts(opening.liq, opening.sa, opening.sb, spot))
        self.ref = strike(p, capital, mark, quote)
        if p.concentrate:
            self.book.rest(opening.lo, opening.hi, spot, p.spacing, p.floor)
        rested = self.book.copy()
        want = policy.open(spot, p, self.ref)
        if want:
            self.book = concentrate(p, self.ref, self.book, *want, spot)
        elif p.concentrate:
            self.book = None
        if self.book is None:
            raise Refused(policy.name)
        self.rested = rested
        self.bond = bond_factor * worst_gap(self.ref, self.book)
        self.credit = Credit(p, self.ref, spot)
        self.moves = self.rejected = 0

    def ahead(self, trial, spot):
        """Whether a move would leave the vault worth more, at some price, than it was as it
        came to rest plus the fees it has earned since."""
        top = self.rested.copy()
        top.x += self.book.earned0
        top.y += self.book.earned1
        return worst_gap(trial, top) > 1e-9 * trial.value(spot)

    def step(self, spot, mark, trade_at=None):
        want = self.policy.target(self.book, spot, self.p, self.ref)
        if want:
            trial = concentrate(self.p, self.ref, self.book, *want, trade_at or spot)
            if trial is not None and self.p.concentrate and self.ahead(trial, trade_at or spot):
                trial = None
            if trial is not None and reposition_ok(self.bond, self.ref, trial):
                self.book = trial
                self.policy.accept(spot)
                self.moves += 1
            else:
                self.rejected += 1

    def close(self, mark, true, steps):
        c = self.capital
        paid = settle(self.bond, self.ref, self.book, mark)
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


def run_epoch(p, path, dt, policy, capital=1_000_000.0, bond_factor=1.0, spot_shock=None, quote=0.0):
    """One epoch along a true sqrt-price path on a uniform grid. The pool trails the true
    price inside the no-arbitrage band. The mark is either the geometric mean of the last
    window of pool prices or, with p.ema, the smoothed price the contract keeps. Amounts
    come back as fractions of capital."""
    k = p.fee / (1 - p.fee)
    floor, ceil = math.sqrt(1 - p.fee), 1 / math.sqrt(1 - p.fee)
    window = max(1, p.twap // dt)

    pool = mark = path[0]
    vault = Vault(p, policy, pool, mark, capital, bond_factor, quote)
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
            smooth += (lp - smooth) * (1 - (p.twap / (p.twap + 1)) ** dt)
            mark = math.exp(smooth)
        else:
            total += lp - logs[0]
            logs.append(lp)
            mark = math.exp(total / window)
        vault.credit.update(pool)
        vault.step(pool, mark, pool * spot_shock if spot_shock else None)
    return vault.close(mark, path[i], i)


def run_blocks(p, blocks, policy, capital=1_000_000.0, bond_factor=1.0, shared=False, quote=0.0):
    """One epoch over recorded swaps, as produced by paths.tape_blocks. The price path is
    taken as recorded. With shared unset the vault is a price taker, which is right for a
    vault small against the pool. With shared set it only takes its share of the fees that
    were really paid, which is the floor for a vault of the given capital. The mark at a
    block is built from prices earlier blocks ended on."""
    k = p.fee / (1 - p.fee)
    t0, first = blocks[0]
    pool = first[0][0]
    oracle = Mark(p.twap, t0, pool)
    mark = pool
    smooth, last = math.log(pool), t0
    vault = Vault(p, policy, pool, mark, capital, bond_factor, quote)
    n = 0
    for t, prices in blocks[1:]:
        if p.ema:
            smooth += (math.log(pool) - smooth) * (1 - (p.twap / (p.twap + 1)) ** (t - last))
            last = t
            mark = math.exp(smooth)
        else:
            mark = oracle.read(t)
        for s, others in prices:
            vault.book.accrue(pool, s, k, others if shared else None)
            pool = s
        n += 1
        oracle.push(t, pool)
        vault.credit.update(pool)
        vault.step(pool, mark)
    return vault.close(mark if p.ema else oracle.read(t), pool, n)
