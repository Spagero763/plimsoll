"""Vaults in known states, for the tests that need one."""
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from book import Book
from clmath import amounts, range_around
from paths import START
from policies import fit
from rules import Params, strike, strike_from
from vault import Vault, rate

P = Params()
CAPITAL = 1e6
QUOTE = 0.003
WEEK = P.epoch
EARLY = WEEK + 60
K = P.fee / (1 - P.fee)


def tokens(capital=CAPITAL, spot=START):
    """Both tokens in balance, worth the capital."""
    ref = strike(P, capital, spot)
    return amounts(ref.liq, ref.sa, ref.sb, spot)


def mix(share, capital=CAPITAL, spot=START):
    """Tokens worth the capital with the given share of the value in token0."""
    return share * capital / spot**2, (1 - share) * capital


def near(spot=START):
    """A band a depositor could pass: the mark within 0.4% either way."""
    return spot / 1.004, spot * 1.004


def posted(quote=QUOTE, capital=CAPITAL, times=1.0):
    """What a seat posts for this much capital at this quote."""
    return times * (rate(P, START, quote) + P.margin) * capital


def seated(quote=QUOTE, bond=None, held=None, rest=True):
    """A vault at the close that opens its second epoch, at time WEEK: two depositors, the
    tokens asked for worth the capital, and a manager if a vault holding those can have one.
    The first epoch is spent getting there and owes nothing."""
    v = Vault(P, -WEEK, START)
    x, y = tokens()
    v.commit("ann", 0.6 * x, 0.6 * y, 10 - WEEK, START, near())
    v.commit("bob", 0.4 * x, 0.4 * y, 10 - WEEK, START, near())
    v.bid("mgr", quote, posted(quote, times=1.5) if bond is None else bond, 20 - WEEK, START)
    v.poke(0, START)
    held = held or tokens()
    v.book = Book(*held)
    v.base = v.book.copy()
    v.ref = strike_from(P, *held, START)
    if rest:
        v.poke(WEEK, START)
    else:
        v.observe(WEEK, START)
        v._close()
    return v


def narrow(v, width=0.02, now=EARLY, spot=START):
    v.reposition("mgr", *fit(v.ref, *range_around(spot, width, P.spacing), spot, P.spacing), now, spot)


def worth(v, who, s):
    return v.shares.get(who, 0.0) / v.supply * v.book.value(s)


def hold(v, start, end, spot, step=300):
    """The pool sitting at one price from start to end."""
    for t in range(start, end + 1, step):
        v.observe(t, spot)
