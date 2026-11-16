# The seat

The manager quotes a yield, depositors are owed the reference plus that yield at each close, and
the manager keeps what is above and pays what is below. Profit is what the manager ends an epoch
with, in bps of managed capital. The mark is the shipped one, smoothed over 900 seconds. Nothing
is forgiven at a close.

G1. Epochs short at the mark, over every run in this file under the rules as shipped: 0 of 30,090.

## Held-out worlds, weekly epochs, seeds 10,000 to 10,399

These worlds have arbitrage flow only, which is the worst case for anyone providing liquidity.
Quotes are per week. Break-even is the quote at which mean profit is zero, and a dash means the
book loses money at a quote of zero. The last two rows are books the hook refuses, run with the
rule switched off to show what it is there for.

| world | book | bond at quote 0 | mean profit at quote 0 | at 25 bps | at 50 | at 100 | break-even quote, bps a week | weeks in profit at quote 0 | worst week at quote 0 |
|---|---|---|---|---|---|---|---|---|---|
| vol 60% | passive | 0.00% | 30.9 | 6.1 | -18.6 | -68.1 | 31.2 | 100% | 18.3 |
| vol 60% | static 10% | 2.33% | -14.6 | -39.4 | -64.1 | -113.6 | - | 59% | -222.9 |
| vol 60% | static 2% | 4.26% | -100.7 | -125.4 | -150.2 | -199.7 | - | 32% | -419.6 |
| vol 60% | static 0.5% | 4.64% | -127.8 | -152.6 | -177.3 | -226.8 | - | 27% | -460.7 |
| vol 60% | recentre 2%, 3x bond | 12.79% | -402.2 | -432.0 | -460.0 | -515.4 | - | 0% | -944.9 |
| vol 60% | tilt | 4.52% | 30.8 | 6.1 | -18.7 | -68.2 | 31.1 | 53% | -447.7 |
| vol 60% | idle, rule off | 0.00% | 95.9 | 71.2 | 46.4 | -3.1 | 96.9 | 100% | 0.0 |
| vol 60% | wide 100%, rule off | 0.00% | 76.4 | 51.7 | 26.9 | -22.6 | 77.2 | 100% | 8.8 |
| vol 100% | passive | 0.00% | 54.5 | 30.1 | 5.8 | -43.0 | 55.9 | 100% | 11.6 |
| vol 100% | static 10% | 2.33% | -33.7 | -58.1 | -82.4 | -131.1 | - | 44% | -220.7 |
| vol 100% | static 2% | 4.26% | -149.8 | -174.2 | -198.5 | -247.3 | - | 22% | -420.8 |
| vol 100% | static 0.5% | 4.64% | -180.5 | -204.9 | -229.2 | -277.9 | - | 20% | -461.6 |
| vol 100% | recentre 2%, 3x bond | 12.79% | -776.5 | -834.4 | -892.7 | -1007.2 | - | 0% | -1200.4 |
| vol 100% | tilt | 4.52% | 25.3 | 0.9 | -23.4 | -72.1 | 26.0 | 49% | -447.9 |
| vol 100% | idle, rule off | 0.00% | 250.2 | 225.9 | 201.5 | 152.8 | 100.0+ | 100% | 0.0 |
| vol 100% | wide 100%, rule off | 0.00% | 187.9 | 163.6 | 139.2 | 90.5 | 100.0+ | 100% | 16.6 |
| crash | passive | 0.00% | 18.1 | -3.1 | -24.3 | -66.6 | 21.3 | 100% | 1.7 |
| crash | static 10% | 2.33% | -158.3 | -179.5 | -200.6 | -243.0 | - | 0% | -230.2 |
| crash | static 2% | 4.26% | -287.0 | -308.1 | -329.3 | -371.6 | - | 0% | -422.1 |
| crash | static 0.5% | 4.64% | -306.7 | -327.8 | -349.0 | -391.3 | - | 0% | -460.6 |
| crash | recentre 2%, 3x bond | 12.79% | -528.6 | -551.7 | -574.6 | -618.9 | - | 0% | -1270.4 |
| crash | tilt | 4.52% | 13.3 | -7.8 | -29.0 | -71.3 | 15.8 | 48% | -448.1 |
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
| static 10% | price taker | 2.33% | 126.9 | 91.9 | 56.9 | -13.1 | -153.1 | -433.1 | 18.1 | 6.2 |
| static 10% | 30,000 USDC (3% of range) | 2.33% | 117.4 | 82.4 | 47.4 | -22.6 | -162.6 | -442.6 | 16.8 | 5.4 |
| static 10% | 100,000 USDC (11% of range) | 2.33% | 99.3 | 64.3 | 29.3 | -40.7 | -180.7 | -460.7 | 14.2 | 4.0 |
| static 10% | 300,000 USDC (26% of range) | 2.33% | 66.5 | 31.5 | -3.5 | -73.5 | -213.5 | -493.5 | 9.5 | 1.3 |
| static 10% | 1,000,000 USDC (55% of range) | 2.33% | 23.2 | -11.8 | -46.8 | -116.8 | -256.8 | -536.8 | 3.3 | -2.1 |
| static 5% | price taker | 3.55% | 219.0 | 184.0 | 149.0 | 79.0 | -61.0 | -341.0 | 31.3 | 5.6 |
| static 5% | 30,000 USDC (3% of range) | 3.55% | 185.9 | 150.9 | 115.9 | 45.9 | -94.1 | -374.1 | 26.6 | 2.9 |
| static 5% | 100,000 USDC (11% of range) | 3.55% | 132.0 | 97.0 | 62.0 | -8.0 | -148.0 | -428.0 | 18.9 | -1.4 |
| static 5% | 300,000 USDC (26% of range) | 3.55% | 56.5 | 21.5 | -13.5 | -83.5 | -223.5 | -503.5 | 8.1 | -7.6 |
| static 5% | 1,000,000 USDC (55% of range) | 3.55% | -14.7 | -49.7 | -84.7 | -154.7 | -294.7 | -574.7 | - | -13.4 |
| static 2% | price taker | 4.29% | 404.2 | 369.2 | 334.2 | 264.2 | 124.2 | -155.8 | 57.7 | -25.7 |
| static 2% | 30,000 USDC (3% of range) | 4.29% | 258.4 | 223.4 | 188.4 | 118.4 | -21.6 | -301.6 | 36.9 | -31.9 |
| static 2% | 100,000 USDC (11% of range) | 4.29% | 93.0 | 58.0 | 23.0 | -47.0 | -187.0 | -467.0 | 13.3 | -39.1 |
| static 2% | 300,000 USDC (26% of range) | 4.29% | -57.0 | -92.0 | -127.0 | -197.0 | -336.9 | -616.9 | - | -45.8 |
| static 2% | 1,000,000 USDC (55% of range) | 4.29% | -150.9 | -185.9 | -220.9 | -290.9 | -430.9 | -710.9 | - | -50.1 |
| static 1% | price taker | 4.54% | 498.8 | 463.8 | 428.8 | 358.8 | 218.8 | -61.2 | 71.3 | -50.7 |
| static 1% | 30,000 USDC (3% of range) | 4.54% | 184.5 | 149.5 | 114.5 | 44.5 | -95.5 | -375.5 | 26.4 | -59.2 |
| static 1% | 100,000 USDC (11% of range) | 4.54% | -56.7 | -91.6 | -126.6 | -196.6 | -336.6 | -616.6 | - | -66.2 |
| static 1% | 300,000 USDC (26% of range) | 4.54% | -213.4 | -248.4 | -283.4 | -353.4 | -493.4 | -773.4 | - | -71.0 |
| static 1% | 1,000,000 USDC (55% of range) | 4.54% | -291.8 | -326.8 | -361.8 | -431.8 | -571.8 | -851.8 | - | -73.4 |
| churn 2% / 100 ticks | price taker | 17.16% | 173.4 | 138.4 | 103.4 | 33.4 | -106.6 | -386.6 | 24.8 | -45.7 |
| churn 2% / 100 ticks | 30,000 USDC (3% of range) | 17.16% | -13.1 | -48.1 | -83.1 | -153.1 | -293.1 | -573.1 | - | -69.1 |
| churn 2% / 100 ticks | 100,000 USDC (11% of range) | 17.16% | -200.5 | -235.5 | -270.5 | -340.5 | -480.5 | -760.5 | - | -91.1 |
| churn 2% / 100 ticks | 300,000 USDC (26% of range) | 17.16% | -360.6 | -395.6 | -430.6 | -500.6 | -640.6 | -920.6 | - | -109.2 |
| churn 2% / 100 ticks | 1,000,000 USDC (55% of range) | 17.16% | -461.4 | -496.4 | -531.4 | -601.4 | -741.4 | -1021.4 | - | -120.8 |

## Who can quote the most on the tape

Break-even quote in bps a day, by size of vault.

| vault | passive | static 10% | static 5% | static 2% | static 1% | churn 2% / 100 ticks | highest |
|---|---|---|---|---|---|---|---|
| price taker | 11.5 | 18.1 | 31.3 | 57.7 | 71.3 | 24.8 | static 1% |
| 30,000 USDC (3% of range) | 11.1 | 16.8 | 26.6 | 36.9 | 26.4 | - | static 2% |
| 100,000 USDC (11% of range) | 10.2 | 14.2 | 18.9 | 13.3 | - | - | static 5% |
| 300,000 USDC (26% of range) | 8.4 | 9.5 | 8.1 | - | - | - | static 10% |
| 1,000,000 USDC (55% of range) | 5.2 | 3.3 | - | - | - | - | passive |

## The same tape as one weekly epoch

One epoch is one sample. Profit at a quote of zero, which is the most that book could have
quoted for the week and broken even.

| vault | passive | static 10% | static 5% | static 2% | static 1% | churn 2% / 100 ticks |
|---|---|---|---|---|---|---|
| price taker | 80.3 | 149.1 | 284.1 | 334.4 | 268.4 | 348.0 |
| 30,000 USDC (3% of range) | 77.5 | 139.6 | 250.6 | 249.2 | 154.7 | 135.5 |
| 100,000 USDC (11% of range) | 71.6 | 121.4 | 196.5 | 155.4 | 73.6 | -66.7 |
| 300,000 USDC (26% of range) | 58.8 | 88.4 | 121.2 | 73.1 | 23.8 | -232.0 |
| 1,000,000 USDC (55% of range) | 36.3 | 45.2 | 50.9 | 22.9 | -0.3 | -333.1 |
