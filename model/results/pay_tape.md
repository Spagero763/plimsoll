# Manager pay on the real tape

Seven daily epochs, share 20%. Amounts in bps of capital, for a vault small enough not to move
the pool: the whole pool collected about 6,700 USDC in fees that week. The fee-credit scale and the hurdle
are fitted on days 1 to 3 and judged on the rest.

Fitted scale on the block-sampled credit: 1.908. Fitted hurdle: 15.1 bps a day.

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
| static 5% | 355.3 | 288.1 | 219.9 | 0.0 | 0 | 44.0 | 28.2 | 24.8 | 0 |
| static 2% | 429.1 | 608.9 | 406.8 | 20.6 | 0 | 86.5 | 71.9 | 68.4 | 0 |
| churn 2% / 100 ticks | 1716.4 | 698.4 | 257.3 | 56.5 | 45 | 64.8 | 52.3 | 49.9 | 0 |
| churn 0.5% / 50 ticks | 1867.3 | 2047.4 | 492.1 | 49.2 | 141 | 111.3 | 100.7 | 99.2 | 0 |

## The same week for a vault that is not small

Above, the vault is a price taker. Here it only takes its share of the fees the pool really
collected, as if it had brought no extra volume. The truth for a vault of this size lies between.
Whole week, bps of capital.

| book | capital, USDC | fees as price taker | fees shared | excess as price taker | excess shared | taken from bond, shared |
|---|---|---|---|---|---|---|
| passive | 10,000 | 80.3 | 79.3 | 80.2 | 79.3 | 0.0 |
| passive | 100,000 | 80.3 | 71.6 | 80.2 | 71.6 | 0.0 |
| passive | 1,000,000 | 80.3 | 36.4 | 80.2 | 36.4 | 0.0 |
| static 5% | 10,000 | 288.1 | 276.1 | 219.9 | 207.9 | 0.0 |
| static 5% | 100,000 | 288.1 | 201.1 | 219.9 | 132.9 | 0.0 |
| static 5% | 1,000,000 | 288.1 | 54.3 | 219.9 | -13.8 | 9.4 |
| static 2% | 10,000 | 608.9 | 551.0 | 406.8 | 348.9 | 23.1 |
| static 2% | 100,000 | 608.9 | 297.6 | 406.8 | 95.7 | 38.4 |
| static 2% | 1,000,000 | 608.9 | 53.7 | 406.8 | -148.2 | 129.0 |
| churn 2% / 100 ticks | 10,000 | 698.4 | 617.1 | 257.3 | 176.4 | 72.8 |
| churn 2% / 100 ticks | 100,000 | 698.4 | 317.9 | 257.3 | -121.7 | 169.6 |
| churn 2% / 100 ticks | 1,000,000 | 698.4 | 59.5 | 257.3 | -379.2 | 344.2 |
| churn 0.5% / 50 ticks | 10,000 | 2047.4 | 1185.5 | 492.1 | -359.8 | 410.7 |
| churn 0.5% / 50 ticks | 100,000 | 2047.4 | 307.3 | 492.1 | -1236.1 | 1201.1 |
| churn 0.5% / 50 ticks | 1,000,000 | 2047.4 | 67.6 | 492.1 | -1421.2 | 1386.2 |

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
| static 5% | 1 | 37.0 | 24.4 | 0.0 | 0 | 0 |
| static 5% | 2 | 72.0 | 59.2 | 0.0 | 0 | 0 |
| static 5% | 3 | 53.5 | 43.3 | 0.0 | 0 | 0 |
| static 5% | 4 | 36.1 | 34.6 | 0.0 | 0 | 0 |
| static 5% | 5 | 37.1 | 24.9 | 0.0 | 0 | 0 |
| static 5% | 6 | 29.1 | 27.9 | 0.0 | 0 | 0 |
| static 5% | 7 | 23.4 | 5.6 | 0.0 | 0 | 0 |
| static 2% | 1 | 83.3 | 45.8 | 0.0 | 0 | 0 |
| static 2% | 2 | 161.2 | 123.6 | 0.0 | 0 | 0 |
| static 2% | 3 | 127.7 | 97.5 | 0.0 | 0 | 0 |
| static 2% | 4 | 84.7 | 80.3 | 0.0 | 0 | 0 |
| static 2% | 5 | 55.4 | 19.2 | 0.0 | 0 | 0 |
| static 2% | 6 | 69.7 | 66.1 | 0.0 | 0 | 0 |
| static 2% | 7 | 26.9 | -25.6 | 20.6 | 0 | 0 |
| churn 2% / 100 ticks | 1 | 76.9 | -47.5 | 42.5 | 8 | 107 |
| churn 2% / 100 ticks | 2 | 199.6 | 149.2 | 0.0 | 12 | 235 |
| churn 2% / 100 ticks | 3 | 124.4 | 54.5 | 0.0 | 9 | 152 |
| churn 2% / 100 ticks | 4 | 83.6 | 54.2 | 0.0 | 3 | 67 |
| churn 2% / 100 ticks | 5 | 91.3 | 13.8 | 0.0 | 5 | 193 |
| churn 2% / 100 ticks | 6 | 66.2 | 52.1 | 0.0 | 4 | 62 |
| churn 2% / 100 ticks | 7 | 56.4 | -18.9 | 13.9 | 4 | 429 |
| churn 0.5% / 50 ticks | 1 | 245.1 | -29.0 | 24.0 | 18 | 384 |
| churn 0.5% / 50 ticks | 2 | 496.8 | 177.8 | 0.0 | 32 | 363 |
| churn 0.5% / 50 ticks | 3 | 337.5 | 102.1 | 0.0 | 23 | 344 |
| churn 0.5% / 50 ticks | 4 | 354.0 | 234.7 | 0.0 | 16 | 84 |
| churn 0.5% / 50 ticks | 5 | 250.9 | -21.5 | 16.5 | 23 | 356 |
| churn 0.5% / 50 ticks | 6 | 182.9 | 41.8 | 0.0 | 17 | 47 |
| churn 0.5% / 50 ticks | 7 | 180.2 | -13.7 | 8.7 | 12 | 534 |
