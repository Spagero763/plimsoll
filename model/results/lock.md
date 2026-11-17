# The lock

A close is struck at a mark that trails the price, so each close is a little better or worse for
the manager than one struck at the price itself, and the opposite for whoever joins at that open.
The error is zero on average. Someone who could decide to leave, bid or deposit after seeing its
sign would collect the favourable half. The table is what that choice is worth per close, in bps
of capital, when the decision has to be made a given time before the deadline with the error as
it stood then. 60% volatility, weekly epochs, 60-second grid, seeds 10,000 to 10,399.

| book | error at the close, mean | standard deviation | choosing at the deadline | locked 900 s before | 1,800 s | 3,600 s |
|---|---|---|---|---|---|---|
| passive, quote 30 bps | -0.00 | 0.03 | 0.01 | 0.00 | 0.00 | -0.00 |
| static 10% | -0.13 | 2.85 | 1.05 | 0.37 | 0.24 | 0.05 |
| static 2% | -0.08 | 6.15 | 2.29 | 0.88 | 0.48 | -0.13 |
| static 0.5% | -0.09 | 6.69 | 2.56 | 0.98 | 0.55 | -0.18 |

Largest over the books: 2.56 at 0 s, 0.98 at 900 s, 0.55 at 1,800 s, 0.05 at 3,600 s.
H3. Shortest lock that keeps the choice under 0.5 bps for every book: 3,600 s.
