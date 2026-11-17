# Settlement timing

Difference between the gap at the true closing price and the gap at the mark, for static books
at 60% volatility on a 60-second grid, held-out seeds 10,000 to 10,199. Positive means depositors
were owed more than the mark paid.

| epoch | mark | book | mean, bps | median size, bps | 95th pct size, bps | share over 5 bps | median as share of reference fees | 95th pct as share of reference fees |
|---|---|---|---|---|---|---|---|---|
| 7 d | mean 300 s | static 1% | -0.19 | 2.0 | 6.8 | 14% | 4% | 14% |
| 7 d | mean 300 s | static 5% | -0.21 | 1.3 | 5.3 | 6% | 3% | 11% |
| 7 d | mean 300 s | static 10% | -0.10 | 0.7 | 2.9 | 0% | 1% | 6% |
| 7 d | mean 900 s | static 1% | -0.32 | 3.2 | 11.5 | 30% | 6% | 23% |
| 7 d | mean 900 s | static 5% | -0.36 | 2.1 | 8.7 | 18% | 4% | 17% |
| 7 d | mean 900 s | static 10% | -0.22 | 1.0 | 5.8 | 6% | 2% | 12% |
| 7 d | mean 1800 s | static 1% | -0.25 | 4.0 | 16.8 | 42% | 8% | 34% |
| 7 d | mean 1800 s | static 5% | -0.39 | 2.7 | 11.4 | 32% | 5% | 23% |
| 7 d | mean 1800 s | static 10% | -0.24 | 1.3 | 8.0 | 14% | 3% | 16% |
| 7 d | smoothed 900 s | static 1% | -0.24 | 3.4 | 14.7 | 39% | 7% | 29% |
| 7 d | smoothed 900 s | static 5% | -0.35 | 2.5 | 10.1 | 25% | 5% | 20% |
| 7 d | smoothed 900 s | static 10% | -0.22 | 1.2 | 7.0 | 10% | 2% | 14% |
| 7 d | smoothed 1800 s | static 1% | -0.11 | 5.0 | 20.6 | 49% | 10% | 41% |
| 7 d | smoothed 1800 s | static 5% | -0.30 | 3.0 | 16.1 | 38% | 6% | 32% |
| 7 d | smoothed 1800 s | static 10% | -0.21 | 1.5 | 9.6 | 20% | 3% | 19% |
| 7 d | | reference range fee income, median | 50.1 | | | | | |
| 14 d | mean 300 s | static 1% | 0.04 | 1.7 | 6.6 | 12% | 2% | 7% |
| 14 d | mean 300 s | static 5% | 0.17 | 1.2 | 5.0 | 4% | 1% | 5% |
| 14 d | mean 300 s | static 10% | 0.06 | 0.6 | 3.1 | 0% | 1% | 3% |
| 14 d | mean 900 s | static 1% | 0.27 | 2.2 | 11.2 | 27% | 2% | 11% |
| 14 d | mean 900 s | static 5% | 0.36 | 1.6 | 9.2 | 21% | 2% | 9% |
| 14 d | mean 900 s | static 10% | 0.20 | 0.9 | 5.8 | 8% | 1% | 6% |
| 14 d | mean 1800 s | static 1% | 0.15 | 3.2 | 15.3 | 36% | 3% | 15% |
| 14 d | mean 1800 s | static 5% | 0.29 | 2.2 | 11.8 | 28% | 2% | 12% |
| 14 d | mean 1800 s | static 10% | 0.14 | 1.3 | 8.2 | 14% | 1% | 8% |
| 14 d | smoothed 900 s | static 1% | 0.18 | 2.7 | 13.6 | 30% | 3% | 14% |
| 14 d | smoothed 900 s | static 5% | 0.28 | 2.2 | 11.0 | 22% | 2% | 11% |
| 14 d | smoothed 900 s | static 10% | 0.12 | 1.3 | 6.9 | 9% | 1% | 7% |
| 14 d | smoothed 1800 s | static 1% | 0.10 | 3.6 | 19.8 | 42% | 4% | 20% |
| 14 d | smoothed 1800 s | static 5% | 0.24 | 2.7 | 13.6 | 34% | 3% | 14% |
| 14 d | smoothed 1800 s | static 10% | 0.04 | 1.6 | 8.5 | 18% | 2% | 9% |
| 14 d | | reference range fee income, median | 99.1 | | | | | |
