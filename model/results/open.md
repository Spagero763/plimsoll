# The bond a bid posts

20,000 random inherited books, each worth the capital at the mark: one or two positions anywhere
within 25% of the mark at half-widths from 0.15% to 20%, with and without owed fees and undeployed
deposits, and books held entirely in one token. Quotes of 0, 30 and 100 bps. The cap is what a
book held entirely in token1 needs against the new line.

Largest requirement of a book as inherited, over the cap: 0.000 bps of capital.

After the vault is moved into the new reference range with the pool price off the mark by up to
the guard, requirement over the cap in bps of capital:

| guard, ticks | largest | 99.9th percentile | cases over the cap |
|---|---|---|---|
| 10 | 0.000 | 0.000 | 0 |
| 25 | 0.000 | 0.000 | 0 |
| 50 | 0.000 | 0.000 | 0 |
| 100 | 0.000 | 0.000 | 0 |

H4. Smallest margin that covers every case at a guard of 50 ticks: 1 bps.
