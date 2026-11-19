# The seat

The manager quotes a yield, depositors are owed the reference plus that yield at each close, and
the manager keeps what is above and pays what is below. Profit is what the manager ends an epoch
with, in bps of managed capital. The mark is the shipped one, smoothed over 900 seconds. Nothing
is forgiven at a close. The bond column is what the book itself needs. To hold the seat a manager
posts more than any book can need, 9.6% of capital at a quote of zero.

G1. Epochs short at the mark, over every run in this file under the rules as shipped: 0 of 30,090.

## Held-out worlds, weekly epochs, seeds 10,000 to 10,399

These worlds have arbitrage flow only, which is the worst case for anyone providing liquidity.
Quotes are per week. Break-even is the quote at which mean profit is zero, and a dash means the
book loses money at a quote of zero. The last two rows are books the hook refuses, run with the
rule switched off to show what it is there for.

| world | book | bond at quote 0 | mean profit at quote 0 | at 25 bps | at 50 | at 100 | break-even quote, bps a week | weeks in profit at quote 0 | worst week at quote 0 |
|---|---|---|---|---|---|---|---|---|---|
| vol 60% | passive | 0.00% | 30.9 | 6.1 | -18.6 | -68.1 | 31.2 | 100% | 18.3 |
| vol 60% | static 10% | 2.10% | -10.1 | -34.8 | -59.6 | -109.1 | - | 59% | -198.7 |
| vol 60% | static 2% | 3.84% | -87.5 | -112.3 | -137.0 | -186.5 | - | 32% | -374.2 |
| vol 60% | static 0.5% | 4.18% | -112.0 | -136.7 | -161.5 | -211.0 | - | 28% | -411.7 |
| vol 60% | recentre 2%, 3x bond | 11.51% | -359.4 | -388.7 | -416.9 | -471.0 | - | 0% | -847.4 |
| vol 60% | tilt | 4.06% | -106.8 | -131.6 | -156.3 | -205.8 | - | 27% | -395.9 |
| vol 60% | idle, rule off | 0.00% | 95.9 | 71.2 | 46.4 | -3.1 | 96.9 | 100% | 0.0 |
| vol 60% | wide 100%, rule off | 0.00% | 76.4 | 51.7 | 26.9 | -22.6 | 77.2 | 100% | 8.8 |
| vol 100% | passive | 0.00% | 54.5 | 30.1 | 5.8 | -43.0 | 55.9 | 100% | 11.6 |
| vol 100% | static 10% | 2.10% | -24.9 | -49.3 | -73.6 | -122.3 | - | 46% | -197.3 |
| vol 100% | static 2% | 3.84% | -129.4 | -153.8 | -178.1 | -226.8 | - | 23% | -372.7 |
| vol 100% | static 0.5% | 4.18% | -157.0 | -181.4 | -205.7 | -254.4 | - | 20% | -413.3 |
| vol 100% | recentre 2%, 3x bond | 11.51% | -695.7 | -753.4 | -812.8 | -926.1 | - | 0% | -1097.2 |
| vol 100% | tilt | 4.06% | -138.3 | -162.7 | -187.1 | -235.8 | - | 20% | -399.3 |
| vol 100% | idle, rule off | 0.00% | 250.2 | 225.9 | 201.5 | 152.8 | 100.0+ | 100% | 0.0 |
| vol 100% | wide 100%, rule off | 0.00% | 187.9 | 163.6 | 139.2 | 90.5 | 100.0+ | 100% | 16.6 |
| crash | passive | 0.00% | 18.1 | -3.1 | -24.3 | -66.6 | 21.3 | 100% | 1.7 |
| crash | static 10% | 2.10% | -140.7 | -161.8 | -183.0 | -225.3 | - | 0% | -206.9 |
| crash | static 2% | 3.84% | -256.5 | -277.6 | -298.8 | -341.1 | - | 0% | -379.6 |
| crash | static 0.5% | 4.18% | -274.2 | -295.4 | -316.5 | -358.9 | - | 0% | -414.0 |
| crash | recentre 2%, 3x bond | 11.51% | -474.2 | -497.1 | -519.7 | -564.1 | - | 0% | -1145.1 |
| crash | tilt | 4.06% | -236.4 | -257.5 | -278.7 | -321.1 | - | 10% | -401.5 |
| crash | idle, rule off | 0.00% | 2299.7 | 2278.5 | 2257.4 | 2215.0 | 100.0+ | 100% | 1041.6 |
| crash | wide 100%, rule off | 0.00% | 1120.6 | 1099.4 | 1078.3 | 1035.9 | 100.0+ | 100% | 697.2 |

## Real tape, seven daily epochs

One recorded week of the Unichain ETH/USDC 5 bps pool. Quotes are per day. A price taker earns
on the price path as recorded, which suits a vault that is small against the pool. The sized
rows share the fees that were really paid, as if the vault brought no volume of its own, which
is the floor for a vault of that size.

| book | vault | bond at quote 0 | week's profit at quote 0 | at 5 bps a day | at 10 | at 20 | at 40 | at 80 | break-even quote, bps a day | worst day at quote 0 |
|---|---|---|---|---|---|---|---|---|---|---|
| passive | price taker | 0.00% | 80.2 | 45.2 | 10.2 | -59.8 | -199.8 | -479.8 | 11.5 | 6.5 |
| passive | 30,000 USDC (3% of range) | 0.00% | 77.4 | 42.4 | 7.4 | -62.6 | -202.6 | -482.6 | 11.1 | 6.2 |
| passive | 100,000 USDC (11% of range) | 0.00% | 71.6 | 36.6 | 1.6 | -68.4 | -208.4 | -488.4 | 10.2 | 5.8 |
| passive | 300,000 USDC (26% of range) | 0.00% | 58.9 | 23.9 | -11.1 | -81.1 | -221.1 | -501.1 | 8.4 | 4.8 |
| passive | 1,000,000 USDC (55% of range) | 0.00% | 36.4 | 1.4 | -33.6 | -103.6 | -243.6 | -523.6 | 5.2 | 2.9 |
| static 10% | price taker | 2.10% | 122.2 | 87.2 | 52.2 | -17.8 | -157.8 | -437.8 | 17.5 | 6.2 |
| static 10% | 30,000 USDC (3% of range) | 2.10% | 113.5 | 78.5 | 43.5 | -26.5 | -166.5 | -446.5 | 16.2 | 5.5 |
| static 10% | 100,000 USDC (11% of range) | 2.10% | 96.9 | 61.9 | 26.9 | -43.1 | -183.1 | -463.1 | 13.8 | 4.2 |
| static 10% | 300,000 USDC (26% of range) | 2.10% | 66.2 | 31.2 | -3.8 | -73.8 | -213.8 | -493.8 | 9.5 | 1.7 |
| static 10% | 1,000,000 USDC (55% of range) | 2.10% | 24.8 | -10.2 | -45.2 | -115.2 | -255.2 | -535.2 | 3.5 | -1.6 |
| static 5% | price taker | 3.20% | 205.1 | 170.1 | 135.1 | 65.1 | -74.9 | -354.9 | 29.3 | 5.7 |
| static 5% | 30,000 USDC (3% of range) | 3.20% | 176.3 | 141.3 | 106.4 | 36.4 | -103.6 | -383.6 | 25.2 | 3.4 |
| static 5% | 100,000 USDC (11% of range) | 3.20% | 128.6 | 93.6 | 58.6 | -11.4 | -151.4 | -431.4 | 18.4 | -0.5 |
| static 5% | 300,000 USDC (26% of range) | 3.20% | 59.3 | 24.3 | -10.7 | -80.7 | -220.7 | -500.7 | 8.5 | -6.1 |
| static 5% | 1,000,000 USDC (55% of range) | 3.20% | -8.6 | -43.6 | -78.6 | -148.6 | -288.6 | -568.6 | - | -11.6 |
| static 2% | price taker | 3.86% | 371.8 | 336.8 | 301.8 | 231.8 | 91.8 | -188.2 | 53.1 | -22.5 |
| static 2% | 30,000 USDC (3% of range) | 3.86% | 248.0 | 213.0 | 178.0 | 108.0 | -32.0 | -312.0 | 35.4 | -27.8 |
| static 2% | 100,000 USDC (11% of range) | 3.86% | 100.9 | 65.9 | 30.9 | -39.1 | -179.1 | -459.1 | 14.4 | -34.2 |
| static 2% | 300,000 USDC (26% of range) | 3.86% | -39.0 | -74.0 | -109.0 | -179.0 | -319.0 | -599.0 | - | -40.4 |
| static 2% | 1,000,000 USDC (55% of range) | 3.86% | -130.1 | -165.1 | -200.1 | -270.1 | -410.1 | -690.1 | - | -44.6 |
| static 1% | price taker | 4.09% | 456.9 | 421.9 | 386.9 | 316.9 | 176.9 | -103.1 | 65.3 | -45.0 |
| static 1% | 30,000 USDC (3% of range) | 4.09% | 189.4 | 154.4 | 119.4 | 49.4 | -90.6 | -370.6 | 27.1 | -52.2 |
| static 1% | 100,000 USDC (11% of range) | 4.09% | -29.7 | -64.7 | -99.7 | -169.7 | -309.7 | -589.7 | - | -58.6 |
| static 1% | 300,000 USDC (26% of range) | 4.09% | -179.2 | -214.2 | -249.2 | -319.1 | -459.1 | -739.1 | - | -63.1 |
| static 1% | 1,000,000 USDC (55% of range) | 4.09% | -256.4 | -291.4 | -326.4 | -396.4 | -536.4 | -816.4 | - | -65.5 |
| churn 2% / 100 ticks | price taker | 15.45% | 164.1 | 129.1 | 94.1 | 24.1 | -115.9 | -395.9 | 23.4 | -40.1 |
| churn 2% / 100 ticks | 30,000 USDC (3% of range) | 15.45% | 5.5 | -29.5 | -64.5 | -134.5 | -274.5 | -554.5 | 0.8 | -60.0 |
| churn 2% / 100 ticks | 100,000 USDC (11% of range) | 15.45% | -162.3 | -197.3 | -232.3 | -302.3 | -442.3 | -722.3 | - | -79.8 |
| churn 2% / 100 ticks | 300,000 USDC (26% of range) | 15.45% | -312.2 | -347.2 | -382.2 | -452.2 | -592.2 | -872.2 | - | -96.8 |
| churn 2% / 100 ticks | 1,000,000 USDC (55% of range) | 15.45% | -409.8 | -444.8 | -479.8 | -549.8 | -689.8 | -969.8 | - | -108.1 |

## Who can quote the most on the tape

Break-even quote in bps a day, by size of vault.

| vault | passive | static 10% | static 5% | static 2% | static 1% | churn 2% / 100 ticks | highest |
|---|---|---|---|---|---|---|---|
| price taker | 11.5 | 17.5 | 29.3 | 53.1 | 65.3 | 23.4 | static 1% |
| 30,000 USDC (3% of range) | 11.1 | 16.2 | 25.2 | 35.4 | 27.1 | 0.8 | static 2% |
| 100,000 USDC (11% of range) | 10.2 | 13.8 | 18.4 | 14.4 | - | - | static 5% |
| 300,000 USDC (26% of range) | 8.4 | 9.5 | 8.5 | - | - | - | static 10% |
| 1,000,000 USDC (55% of range) | 5.2 | 3.5 | - | - | - | - | passive |

## The same tape as one weekly epoch

One epoch is one sample. Profit at a quote of zero, which is the most that book could have
quoted for the week and broken even.

| vault | passive | static 10% | static 5% | static 2% | static 1% | churn 2% / 100 ticks |
|---|---|---|---|---|---|---|
| price taker | 80.3 | 142.3 | 263.7 | 309.0 | 249.6 | 321.2 |
| 30,000 USDC (3% of range) | 77.5 | 133.5 | 234.6 | 236.6 | 152.6 | 140.3 |
| 100,000 USDC (11% of range) | 71.6 | 116.8 | 186.6 | 153.0 | 78.5 | -41.2 |
| 300,000 USDC (26% of range) | 58.8 | 86.0 | 117.5 | 75.9 | 30.7 | -196.4 |
| 1,000,000 USDC (55% of range) | 36.3 | 44.6 | 50.4 | 26.7 | 6.4 | -294.4 |
