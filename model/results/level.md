# The level at a close

A close is struck at the mark. This is how far below the line the vault then sits at the true
price, in bps of capital, mean and standard error. The vault rests in the reference range all week
and is moved once into the book shown, the given time before the deadline. 60% volatility, weekly
epochs, 60-second grid, seeds 10,000 to 10,399.

| book | moved 7,200 s before | 3,600 s | 900 s | 60 s |
|---|---|---|---|---|
| passive | -0.00 +- 0.00 | -0.00 +- 0.00 | -0.00 +- 0.00 | -0.00 +- 0.00 |
| 5% | 0.53 +- 0.07 | 0.61 +- 0.06 | 0.28 +- 0.03 | -0.08 +- 0.01 |
| 1% | 2.64 +- 0.37 | 3.38 +- 0.32 | 1.77 +- 0.17 | -0.50 +- 0.05 |
| narrowest | 3.49 +- 0.50 | 5.39 +- 0.45 | 5.92 +- 0.42 | -2.62 +- 0.26 |

H7. Largest amount by which a move inside the lock worsens the level against the same book moved before it: 2.43 bps. The book is frozen inside the lock.
