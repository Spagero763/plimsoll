# Manager pay on the real tape

Seven daily epochs, share 20%. Amounts in bps of capital, for a vault small enough not to move
the pool: the whole pool collected about 6,700 USDC in fees that week. The fee-credit scale and the hurdle
are fitted on days 1 to 3 and judged on the rest.

Fitted scale on the block-sampled credit: 1.907. Fitted hurdle: 15.1 bps a day.

## Credit against what the reference range really collected

| day | reference fees | raw credit | credit / fees | scaled credit / fees |
|---|---|---|---|---|
| 1 | 10.2 | 5.5 | 0.54 | 1.03 |
| 2 | 20.2 | 10.3 | 0.51 | 0.98 |
| 3 | 14.8 | 7.9 | 0.53 | 1.01 |
| 4 | 10.1 | 4.8 | 0.48 | 0.91 |
| 5 | 10.3 | 5.2 | 0.51 | 0.96 |
| 6 | 8.2 | 4.6 | 0.56 | 1.07 |
| 7 | 6.5 | 3.3 | 0.51 | 0.98 |

## D1. Paid to a manager who never leaves the reference range, days 4 to 7, scaled to a week

| rule | pay | bar (1 bp) |
|---|---|---|
| P1 fee share | 12.3 | fail |
| P2 over fee credit | 0.5 | pass |
| P4 over fixed hurdle | 0.0 | pass |

## D1 with the split reversed

Added after the table above showed P2 and P4 both passing with one fitted number each, which
the bar's tie-break does not separate. Fitted on days 4 to 7, judged on days 1 to 3.

| rule | pay | bar (1 bp) |
|---|---|---|
| P2 over fee credit (scale 1.957) | 0.0 | pass |
| P4 over fixed hurdle (8.8 bps a day) | 8.8 | fail |

## Every book, whole week

| book | bond | fees | excess over reference | taken from bond | moves | pay P1 | pay P2 | pay P4 | days below reference with pay |
|---|---|---|---|---|---|---|---|---|---|
| passive | 0.0 | 80.3 | 80.2 | 0.0 | 0 | 16.0 | 0.4 | 1.0 | 0 |
| static 5% | 319.8 | 267.3 | 205.1 | 0.0 | 0 | 41.0 | 25.3 | 21.8 | 0 |
| static 2% | 386.2 | 556.0 | 371.8 | 22.5 | 0 | 78.9 | 64.2 | 60.8 | 0 |
| churn 2% / 100 ticks | 1544.8 | 635.0 | 164.1 | 99.0 | 52 | 52.6 | 42.1 | 40.5 | 0 |
| churn 0.5% / 50 ticks | 1680.6 | 1942.4 | -24.5 | 330.5 | 180 | 61.2 | 56.4 | 55.2 | 0 |

## The same week for a vault that is not small

Above, the vault is a price taker. Here it only takes its share of the fees the pool really
collected, as if it had brought no extra volume. The truth for a vault of this size lies between.
Whole week, bps of capital.

| book | capital, USDC | fees as price taker | fees shared | excess as price taker | excess shared | taken from bond, shared |
|---|---|---|---|---|---|---|
| passive | 10,000 | 80.3 | 79.3 | 80.2 | 79.3 | 0.0 |
| passive | 100,000 | 80.3 | 71.6 | 80.2 | 71.6 | 0.0 |
| passive | 1,000,000 | 80.3 | 36.4 | 80.2 | 36.4 | 0.0 |
| static 5% | 10,000 | 267.3 | 257.0 | 205.1 | 194.8 | 0.0 |
| static 5% | 100,000 | 267.3 | 190.7 | 205.1 | 128.6 | 0.5 |
| static 5% | 1,000,000 | 267.3 | 53.5 | 205.1 | -8.6 | 20.4 |
| static 2% | 10,000 | 556.0 | 507.5 | 371.8 | 323.3 | 24.6 |
| static 2% | 100,000 | 556.0 | 285.1 | 371.8 | 100.9 | 41.4 |
| static 2% | 1,000,000 | 556.0 | 54.0 | 371.8 | -130.1 | 135.2 |
| churn 2% / 100 ticks | 10,000 | 635.0 | 570.0 | 164.1 | 99.3 | 122.1 |
| churn 2% / 100 ticks | 100,000 | 635.0 | 307.6 | 164.1 | -162.3 | 211.1 |
| churn 2% / 100 ticks | 1,000,000 | 635.0 | 59.3 | 164.1 | -409.8 | 409.8 |
| churn 0.5% / 50 ticks | 10,000 | 1942.4 | 1175.7 | -24.5 | -777.4 | 841.1 |
| churn 0.5% / 50 ticks | 100,000 | 1942.4 | 317.0 | -24.5 | -1620.7 | 1620.7 |
| churn 0.5% / 50 ticks | 1,000,000 | 1942.4 | 67.9 | -24.5 | -1865.3 | 1865.3 |

## Day by day

| book | day | fees | excess | taken from bond | moves | refused |
|---|---|---|---|---|---|---|
| passive | 1 | 10.2 | 10.2 | 0.0 | 0 | 0 |
| passive | 2 | 20.2 | 20.2 | 0.0 | 0 | 0 |
| passive | 3 | 14.8 | 14.8 | 0.0 | 0 | 0 |
| passive | 4 | 10.1 | 10.1 | 0.0 | 0 | 0 |
| passive | 5 | 10.3 | 10.3 | 0.0 | 0 | 0 |
| passive | 6 | 8.2 | 8.2 | 0.0 | 0 | 0 |
| passive | 7 | 6.5 | 6.5 | 0.0 | 0 | 0 |
| static 5% | 1 | 34.3 | 23.3 | 0.0 | 0 | 0 |
| static 5% | 2 | 66.8 | 54.3 | 0.0 | 0 | 0 |
| static 5% | 3 | 49.6 | 41.2 | 0.0 | 0 | 0 |
| static 5% | 4 | 33.5 | 32.1 | 0.0 | 0 | 0 |
| static 5% | 5 | 34.4 | 23.2 | 0.0 | 0 | 0 |
| static 5% | 6 | 27.0 | 25.5 | 0.0 | 0 | 0 |
| static 5% | 7 | 21.7 | 5.7 | 0.0 | 0 | 0 |
| static 2% | 1 | 76.0 | 43.1 | 0.0 | 0 | 0 |
| static 2% | 2 | 147.1 | 110.2 | 0.0 | 0 | 0 |
| static 2% | 3 | 116.4 | 91.3 | 0.0 | 0 | 0 |
| static 2% | 4 | 77.3 | 73.0 | 0.0 | 0 | 0 |
| static 2% | 5 | 50.9 | 17.6 | 0.0 | 0 | 0 |
| static 2% | 6 | 63.5 | 59.1 | 0.0 | 0 | 0 |
| static 2% | 7 | 24.8 | -22.5 | 22.5 | 0 | 0 |
| churn 2% / 100 ticks | 1 | 84.1 | -29.1 | 29.1 | 8 | 0 |
| churn 2% / 100 ticks | 2 | 170.9 | 88.5 | 0.0 | 16 | 0 |
| churn 2% / 100 ticks | 3 | 107.6 | 75.3 | 0.0 | 6 | 0 |
| churn 2% / 100 ticks | 4 | 85.1 | 54.1 | 0.0 | 5 | 0 |
| churn 2% / 100 ticks | 5 | 75.8 | -40.1 | 40.1 | 6 | 0 |
| churn 2% / 100 ticks | 6 | 61.2 | 45.1 | 0.0 | 5 | 0 |
| churn 2% / 100 ticks | 7 | 50.4 | -29.7 | 29.7 | 6 | 0 |
| churn 0.5% / 50 ticks | 1 | 242.0 | -60.7 | 60.7 | 19 | 0 |
| churn 0.5% / 50 ticks | 2 | 482.7 | -134.4 | 134.4 | 57 | 0 |
| churn 0.5% / 50 ticks | 3 | 341.6 | 130.6 | 0.0 | 23 | 0 |
| churn 0.5% / 50 ticks | 4 | 282.6 | 175.5 | 0.0 | 15 | 0 |
| churn 0.5% / 50 ticks | 5 | 248.2 | -23.7 | 23.7 | 25 | 0 |
| churn 0.5% / 50 ticks | 6 | 170.7 | -24.0 | 24.0 | 21 | 0 |
| churn 0.5% / 50 ticks | 7 | 174.7 | -87.8 | 87.8 | 20 | 0 |
