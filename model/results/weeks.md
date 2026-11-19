# Further weeks of the same pool

The ETH/USDC 0.05% pool with no hook on Unichain, one week of its swaps at a time, seven daily
epochs each. Break-even quote in bps a day: the most a manager running that book could have
quoted and not lost money over the week. A dash means it lost at a quote of zero. A price taker
earns on the price path as recorded. The sized rows share the fees that were really paid.

## week 1, blocks 56,660,356 to 57,265,071

55,823 swaps. Price 2,416 to 2,436, low 2,358, high 2,565.

| vault | at rest | 10% | 5% | 2% | 1% | churn 2% / 100 ticks | highest |
|---|---|---|---|---|---|---|---|
| price taker | 11.5 | 17.5 | 29.3 | 53.1 | 65.3 | 23.4 | 1% |
| 30,000 USDC (3% of range) | 11.1 | 16.2 | 25.2 | 35.4 | 27.1 | 0.8 | 2% |
| 100,000 USDC (11% of range) | 10.2 | 13.8 | 18.4 | 14.4 | - | - | 5% |
| 300,000 USDC (26% of range) | 8.4 | 9.5 | 8.5 | - | - | - | 10% |
| 1,000,000 USDC (55% of range) | 5.2 | 3.5 | - | - | - | - | at rest |

## week 2, blocks 57,265,072 to 57,869,871

43,620 swaps. Price 2,436 to 2,455, low 2,357, high 2,545.

| vault | at rest | 10% | 5% | 2% | 1% | churn 2% / 100 ticks | highest |
|---|---|---|---|---|---|---|---|
| price taker | 7.3 | 11.4 | 19.3 | 27.9 | 21.8 | 6.7 | 2% |
| 30,000 USDC (3% of range) | 7.1 | 10.6 | 16.7 | 18.5 | 5.2 | - | 2% |
| 100,000 USDC (10% of range) | 6.6 | 9.1 | 12.5 | 7.2 | - | - | 5% |
| 300,000 USDC (25% of range) | 5.5 | 6.4 | 6.2 | - | - | - | 10% |
| 1,000,000 USDC (52% of range) | 3.4 | 2.6 | - | - | - | - | at rest |

## week 3, blocks 57,869,872 to 58,474,671

42,003 swaps. Price 2,455 to 2,542, low 2,407, high 2,664.

| vault | at rest | 10% | 5% | 2% | 1% | churn 2% / 100 ticks | highest |
|---|---|---|---|---|---|---|---|
| price taker | 7.5 | 3.2 | - | - | - | - | at rest |
| 30,000 USDC (3% of range) | 7.3 | 2.4 | - | - | - | - | at rest |
| 100,000 USDC (9% of range) | 6.8 | 1.0 | - | - | - | - | at rest |
| 300,000 USDC (23% of range) | 5.7 | - | - | - | - | - | at rest |
| 1,000,000 USDC (50% of range) | 3.6 | - | - | - | - | - | at rest |

G4. As a price taker, a book other than resting quotes the most in 2 of 3 weeks, the two further ones included: fail.
