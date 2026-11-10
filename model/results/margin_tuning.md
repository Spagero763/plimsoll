# Margin grid, tuning seeds 0 to 399

One row per grid point. Worst case over the ten policies and the two gated volatilities.
B4 is static books only, at 60% volatility.

| k | reposition days | liquidation hours | bond for static 10% | bond for static 1% | B1 uncovered at true price | B1m uncovered at mark | B4 static liquidated | B2 | B4 |
|---|---|---|---|---|---|---|---|---|---|
| 2 | 1 | 1 | 0.51% | 2.39% | 86.25% | 0.00% | 77.50% | pass | fail |
| 2 | 1 | 6 | 0.51% | 2.39% | 88.50% | 0.00% | 97.50% | pass | fail |
| 2 | 3 | 1 | 1.51% | 3.69% | 58.25% | 0.00% | 28.50% | pass | fail |
| 2 | 3 | 6 | 1.51% | 3.69% | 64.00% | 0.00% | 37.75% | pass | fail |
| 2 | 7 | 1 | 2.29% | 4.47% | 52.50% | 0.00% | 0.25% | pass | pass |
| 2 | 7 | 6 | 2.29% | 4.47% | 52.50% | 0.00% | 0.25% | pass | pass |
| 3 | 1 | 1 | 1.16% | 3.34% | 68.75% | 0.00% | 48.75% | pass | fail |
| 3 | 1 | 6 | 1.16% | 3.34% | 79.00% | 0.00% | 80.50% | pass | fail |
| 3 | 3 | 1 | 2.27% | 4.46% | 52.75% | 0.00% | 0.25% | pass | pass |
| 3 | 3 | 6 | 2.27% | 4.46% | 52.75% | 0.00% | 0.25% | pass | pass |
| 3 | 7 | 1 | 2.33% | 4.52% | 52.50% | 0.00% | 0.00% | pass | pass |
| 3 | 7 | 6 | 2.33% | 4.52% | 52.50% | 0.00% | 0.00% | pass | pass |
| 4 | 1 | 1 | 1.84% | 4.02% | 59.50% | 0.00% | 10.75% | pass | fail |
| 4 | 1 | 6 | 1.84% | 4.02% | 66.50% | 0.00% | 22.75% | pass | fail |
| 4 | 3 | 1 | 2.33% | 4.52% | 52.50% | 0.00% | 0.00% | pass | pass |
| 4 | 3 | 6 | 2.33% | 4.52% | 52.50% | 0.00% | 0.00% | pass | pass |
| 4 | 7 | 1 | 2.33% | 4.52% | 52.50% | 0.00% | 0.00% | pass | pass |
| 4 | 7 | 6 | 2.33% | 4.52% | 52.50% | 0.00% | 0.00% | pass | pass |
