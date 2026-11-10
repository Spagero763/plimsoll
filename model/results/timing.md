# Settlement timing

Difference between the gap at the true closing price and the gap at the mark, for static books
at 60% volatility on a 60-second grid, held-out seeds 10,000 to 10,199. Positive means depositors
were owed more than the mark paid.

| epoch | mark | book | mean, bps | median size, bps | 95th pct size, bps | share over 5 bps | median as share of reference fees | 95th pct as share of reference fees |
|---|---|---|---|---|---|---|---|---|
| 7 d | mean 300 s | static 1% | -0.22 | 2.3 | 7.5 | 18% | 5% | 15% |
| 7 d | mean 300 s | static 5% | -0.23 | 1.5 | 5.9 | 8% | 3% | 12% |
| 7 d | mean 300 s | static 10% | -0.12 | 0.8 | 3.3 | 0% | 2% | 6% |
| 7 d | mean 900 s | static 1% | -0.36 | 3.5 | 12.8 | 36% | 7% | 25% |
| 7 d | mean 900 s | static 5% | -0.40 | 2.3 | 9.7 | 22% | 5% | 19% |
| 7 d | mean 900 s | static 10% | -0.25 | 1.1 | 6.5 | 8% | 2% | 13% |
| 7 d | mean 1800 s | static 1% | -0.27 | 4.5 | 18.7 | 46% | 9% | 37% |
| 7 d | mean 1800 s | static 5% | -0.43 | 3.0 | 12.6 | 35% | 6% | 25% |
| 7 d | mean 1800 s | static 10% | -0.26 | 1.5 | 8.9 | 15% | 3% | 18% |
| 7 d | smoothed 900 s | static 1% | -0.27 | 4.0 | 16.8 | 43% | 8% | 33% |
| 7 d | smoothed 900 s | static 5% | -0.39 | 2.8 | 11.5 | 30% | 6% | 23% |
| 7 d | smoothed 900 s | static 10% | -0.24 | 1.4 | 7.9 | 12% | 3% | 16% |
| 7 d | smoothed 1800 s | static 1% | -0.11 | 5.6 | 23.1 | 56% | 11% | 46% |
| 7 d | smoothed 1800 s | static 5% | -0.33 | 3.4 | 18.1 | 41% | 7% | 36% |
| 7 d | smoothed 1800 s | static 10% | -0.23 | 1.7 | 10.8 | 22% | 3% | 22% |
| 7 d | | reference range fee income, median | 50.1 | | | | | |
| 14 d | mean 300 s | static 1% | 0.05 | 1.9 | 7.4 | 14% | 2% | 7% |
| 14 d | mean 300 s | static 5% | 0.19 | 1.3 | 5.5 | 8% | 1% | 6% |
| 14 d | mean 300 s | static 10% | 0.06 | 0.7 | 3.5 | 0% | 1% | 3% |
| 14 d | mean 900 s | static 1% | 0.30 | 2.5 | 12.5 | 28% | 3% | 13% |
| 14 d | mean 900 s | static 5% | 0.40 | 1.8 | 10.2 | 22% | 2% | 10% |
| 14 d | mean 900 s | static 10% | 0.22 | 1.0 | 6.5 | 10% | 1% | 7% |
| 14 d | mean 1800 s | static 1% | 0.17 | 3.5 | 17.0 | 41% | 4% | 17% |
| 14 d | mean 1800 s | static 5% | 0.32 | 2.4 | 13.1 | 32% | 2% | 13% |
| 14 d | mean 1800 s | static 10% | 0.16 | 1.5 | 9.1 | 16% | 1% | 9% |
| 14 d | smoothed 900 s | static 1% | 0.20 | 3.1 | 15.4 | 34% | 3% | 16% |
| 14 d | smoothed 900 s | static 5% | 0.31 | 2.5 | 12.2 | 24% | 3% | 12% |
| 14 d | smoothed 900 s | static 10% | 0.13 | 1.5 | 7.8 | 12% | 1% | 8% |
| 14 d | smoothed 1800 s | static 1% | 0.11 | 4.0 | 22.2 | 44% | 4% | 22% |
| 14 d | smoothed 1800 s | static 5% | 0.26 | 2.9 | 15.1 | 38% | 3% | 15% |
| 14 d | smoothed 1800 s | static 10% | 0.04 | 1.8 | 9.4 | 21% | 2% | 9% |
| 14 d | | reference range fee income, median | 99.1 | | | | | |
