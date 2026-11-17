# Shifting the mark

The vault's own pool with no other liquidity. An attacker pushes the price at the end of a block
so the next block opens on it, an arbitrageur trades it back to the edge of the fee band, and the
attacker pushes again, for as long as pays, ending at a deadline. The gain is the shift in the
mark times how mismatched the book is against the line, taken at its largest (0.5 of capital per
unit of price, a book held in one token). The floor is the share of a balanced vault's resting
liquidity that stays in place whatever the manager does. Depth is taken as the floor alone.

| floor | arbitrage every block: best profit, bps of capital | push | held, s | every 12 blocks | every 60 blocks |
|---|---|---|---|---|---|
| none | unbounded: the price moves for nothing, so the whole requirement can be taken | any | any | unbounded | unbounded |
| 10% | 2.31 | 0.047% | 3,600 | 21.73 | 114.43 |
| 20% | 2.31 | 0.047% | 3,600 | 10.22 | 56.34 |
| 25% | 2.31 | 0.047% | 3,600 | 7.95 | 44.79 |
| 33% | 2.31 | 0.047% | 3,600 | 5.80 | 33.65 |
| 100% | 2.30 | 0.047% | 3,600 | 2.34 | 10.21 |

Of every figure above, 2.50 bps is the shift available inside the fee band, where no arbitrageur
trades and the price costs nothing to rest. No floor removes it.

A2a. Smallest floor with a best profit of at most 5 bps of capital under arbitrage every block: 10%.

## At the depth of the real tape

The recorded pool's virtual depth is 4,600,203 USDC. Cost of holding a push across blocks against an
arbitrageur every block, and the vault above which it pays for a book held in one token:

| push | held, s | mark moves, bps | attacker loses, USDC | vault size above which it pays, USDC |
|---|---|---|---|---|
| 0.1% | 60 | 0.64 | 87 | 2,701,587 |
| 0.1% | 900 | 6.32 | 1,293 | 4,095,350 |
| 0.5% | 60 | 3.21 | 2,010 | 12,506,313 |
| 0.5% | 900 | 31.52 | 30,143 | 19,127,860 |
| 2.0% | 900 | 125.14 | 425,723 | 68,041,641 |

## How one-sided an open is

After a week at rest the vault is moved into the new reference range with no swap. Liquidity it
can rest on both sides of the price, as a share of a balanced vault's. Below the floor share the
mark is read only across the one-sided position. Seeds 10,000 to 10,399.

| volatility | mean | 25th percentile | 5th percentile | 1st percentile | opens at or above 10% | 20% | 25% | 33% |
|---|---|---|---|---|---|---|---|---|
| 60% | 65% | 50% | 16% | 0% | 95.8% | 93.8% | 91.8% | 88.0% |
| 100% | 47% | 12% | 0% | 0% | 76.0% | 71.8% | 68.8% | 63.8% |
