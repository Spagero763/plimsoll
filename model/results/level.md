# The level at a close

A close is struck at the mark. This is how far below the line the vault then sits at the true
price, in bps of capital, mean and standard error. The vault rests in the reference range all week
and is moved once into the book shown, the given time before the deadline. 60% volatility, weekly
epochs, 60-second grid, seeds 10,000 to 10,399.

| book | moved 7,200 s before | 3,600 s | 900 s | 60 s |
|---|---|---|---|---|
| passive | -0.00 +- 0.00 | -0.00 +- 0.00 | -0.00 +- 0.00 | -0.00 +- 0.00 |
| 5% | 0.59 +- 0.08 | 0.68 +- 0.07 | 0.32 +- 0.03 | -0.09 +- 0.01 |
| 1% | 2.94 +- 0.41 | 3.76 +- 0.35 | 1.97 +- 0.19 | -0.55 +- 0.06 |
| narrowest | 3.88 +- 0.56 | 5.99 +- 0.50 | 6.58 +- 0.46 | -2.92 +- 0.29 |

H7. Largest amount by which a move inside the lock worsens the level against the same book moved before it: 2.70 bps. The book is frozen inside the lock.
