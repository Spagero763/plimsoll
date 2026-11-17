# The bond a seat carries at an open

The line is the vault's own tokens at rest, struck at the mark. To take or keep the seat a bond
has to cover the book as it stands and the same tokens at rest, which need the quote on the top
of the line. The move to rest then runs with the pool price off the mark by up to the guard, so
the vault does not land exactly on the line. The margin is there to cover the difference.
20,000 cases of each kind, quotes of 0, 30 and 100 bps.

## Vaults that were at rest through the close

Any mix of the two tokens, at rest in a reference range struck up to 12% away, with fees owed and
deposits waiting.

Bond to take the seat: median 0.89% of capital, 95th percentile 2.31%, largest 3.51%.
Requirement after the move to rest, over what the tokens need at rest, in bps of capital:

| guard, ticks | largest | 99.9th percentile | median | cases over 1% of capital |
|---|---|---|---|---|
| 10 | 5.18 | 4.15 | 0.00 | 0 |
| 25 | 12.23 | 10.43 | 0.00 | 0 |
| 50 | 24.71 | 19.98 | 0.00 | 0 |

## Books carried across the close as a manager left them

One or two positions anywhere within 25% of the mark at half-widths from 0.15% to 20%, books held
in one token, with and without fees and deposits.

Bond to take the seat: median 0.32% of capital, 95th percentile 1.36%, largest 9.93%.
Largest requirement of a book as found, over the cap for its tokens: 0.00 bps of capital.
Requirement after the move to rest, over what the tokens need at rest, in bps of capital:

| guard, ticks | largest | 99.9th percentile | median | cases over 1% of capital |
|---|---|---|---|---|
| 10 | 133.80 | 15.20 | 0.00 | 1 |
| 25 | 374.15 | 41.01 | 0.00 | 4 |
| 50 | 593.30 | 74.14 | 0.00 | 11 |

H4 as first written, margins of 1 to 10 bps at a guard of 50 ticks: none passes.
I3. Shipped: guard 50 ticks, margin 25 bps.
