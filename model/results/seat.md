# The seat

The manager quotes a yield, depositors are owed the reference plus that yield at each close, and
the manager keeps what is above and pays what is below. Profit is what the manager ends an epoch
with, in bps of managed capital.

G1. Epochs short at the mark, over every run in this file: 0 of 22,356.

## Real tape, seven daily epochs

Quotes are per day. Break-even is the quote at which the week's profit is zero. A dash means the
book loses money even at a quote of zero. The price-taker view suits a vault small against the
pool; the shared views are the floor for a vault of that size.

| book | view | bond at quote 0 | week's profit at quote 0 | at 5 bps a day | at 10 | at 20 | at 40 | at 80 | break-even quote, bps a day | worst day at quote 0 |
|---|---|---|---|---|---|---|---|---|---|---|
| passive | price taker | 0.00% | 80.2 | 45.2 | 15.5 | -29.8 | -164.8 | -444.8 | 13.4 | 6.5 |
| passive | shared, 100,000 USDC | 0.00% | 71.6 | 36.6 | 11.2 | -36.2 | -173.4 | -453.4 | 12.4 | 5.8 |
| passive | shared, 1,000,000 USDC | 0.00% | 36.4 | 5.9 | -4.5 | -68.6 | -208.6 | -488.6 | 7.8 | 2.9 |
| static 5% | price taker | 3.55% | 219.9 | 184.9 | 154.2 | 84.9 | -35.1 | -305.1 | 34.2 | 5.6 |
| static 5% | shared, 100,000 USDC | 3.55% | 134.3 | 102.9 | 67.9 | 8.2 | -114.0 | -392.1 | 21.3 | 0.0 |
| static 5% | shared, 1,000,000 USDC | 3.55% | 1.2 | -24.3 | -48.9 | -118.8 | -258.8 | -538.7 | 0.2 | -8.3 |
| static 2% | price taker | 4.29% | 411.8 | 376.8 | 341.8 | 272.8 | 136.8 | -133.2 | 60.3 | -20.6 |
| static 2% | shared, 100,000 USDC | 4.29% | 105.7 | 74.4 | 40.7 | -29.3 | -156.1 | -429.3 | 15.8 | -34.1 |
| static 2% | shared, 1,000,000 USDC | 4.29% | -123.2 | -154.0 | -183.2 | -253.2 | -393.2 | -673.1 | - | -45.0 |
| static 1% | price taker | 4.54% | 512.9 | 477.9 | 442.9 | 372.9 | 232.9 | -42.1 | 73.9 | -45.6 |
| static 1% | shared, 100,000 USDC | 4.54% | -36.2 | -67.5 | -102.5 | -171.1 | -301.5 | -577.5 | - | -61.1 |
| static 1% | shared, 1,000,000 USDC | 4.54% | -259.0 | -287.7 | -322.7 | -392.7 | -532.7 | -812.7 | - | -68.4 |
| churn 2% / 100 ticks | price taker | 17.16% | 187.5 | 152.5 | 117.5 | 47.5 | -92.5 | -362.5 | 26.8 | -41.3 |
| churn 2% / 100 ticks | shared, 100,000 USDC | 17.16% | -166.4 | -201.4 | -233.3 | -294.2 | -426.4 | -706.4 | - | -86.7 |
| churn 2% / 100 ticks | shared, 1,000,000 USDC | 17.16% | -428.9 | -463.9 | -498.9 | -568.9 | -708.9 | -988.8 | - | -116.4 |
| churn 0.5% / 50 ticks | price taker | 18.67% | -14.2 | -49.2 | -84.2 | -154.2 | -294.2 | -574.2 | - | -148.5 |
| churn 0.5% / 50 ticks | shared, 100,000 USDC | 18.67% | -1713.2 | -1748.2 | -1783.2 | -1853.2 | -1993.2 | -2273.2 | - | -531.9 |
| churn 0.5% / 50 ticks | shared, 1,000,000 USDC | 18.67% | -1955.0 | -1990.0 | -2025.0 | -2095.0 | -2235.0 | -2515.0 | - | -590.1 |

## Held-out worlds, weekly epochs, seeds 10,000 to 10,399

These worlds have arbitrage flow only, which is the worst case for anyone providing liquidity.
Quotes are per week.

| world | book | bond at quote 0 | mean profit at quote 0 | at 50 bps | at 100 bps | weeks in profit at quote 0 | worst week at quote 0 |
|---|---|---|---|---|---|---|---|
| vol 60% | passive | 0.00% | 30.9 | -13.6 | -63.1 | 100% | 18.3 |
| vol 60% | static 10% | 2.33% | -12.6 | -60.4 | -108.6 | 59% | -217.9 |
| vol 60% | static 2% | 4.26% | -97.3 | -146.2 | -195.4 | 32% | -414.6 |
| vol 60% | static 0.5% | 4.64% | -124.2 | -173.2 | -222.4 | 27% | -455.8 |
| vol 60% | recentre 2%, 3x bond | 12.79% | -397.3 | -455.0 | -510.3 | 0% | -942.7 |
| vol 60% | recentre 0.5%, 3x bond | 13.92% | -966.7 | -1094.0 | -1223.6 | 0% | -1350.7 |
| vol 100% | passive | 0.00% | 54.5 | 6.3 | -38.0 | 100% | 11.6 |
| vol 100% | static 10% | 2.33% | -31.0 | -79.1 | -126.7 | 44% | -215.7 |
| vol 100% | static 2% | 4.26% | -146.0 | -194.4 | -242.8 | 23% | -415.7 |
| vol 100% | static 0.5% | 4.64% | -176.5 | -224.9 | -273.4 | 20% | -456.6 |
| vol 100% | recentre 2%, 3x bond | 12.79% | -771.7 | -887.8 | -1002.3 | 0% | -1195.4 |
| vol 100% | recentre 0.5%, 3x bond | 13.92% | -1132.6 | -1275.9 | -1418.9 | 0% | -1377.4 |
| crash | passive | 0.00% | 18.1 | -19.3 | -61.6 | 100% | 1.7 |
| crash | static 10% | 2.33% | -153.3 | -195.6 | -238.0 | 0% | -225.2 |
| crash | static 2% | 4.26% | -282.0 | -324.3 | -366.7 | 0% | -417.1 |
| crash | static 0.5% | 4.64% | -301.7 | -344.0 | -386.4 | 0% | -455.6 |
| crash | recentre 2%, 3x bond | 12.79% | -523.6 | -569.6 | -613.9 | 0% | -1265.4 |
| crash | recentre 0.5%, 3x bond | 13.92% | -857.4 | -933.4 | -1005.6 | 0% | -1382.3 |
