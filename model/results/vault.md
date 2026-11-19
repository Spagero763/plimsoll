# Half a year of the vault

48 seeds, 26 weekly epochs each, 60% volatility. A manager quoting 20 bps a week runs a
+-5% book and re-centres it; a second manager outbids and sits passive, then resigns; the vault
stands empty-seated for a spell; a third manager takes it. Depositors come and go throughout and
the managers pull spare bond. Deposits are committed just before each lock, in the vault's own
proportions. A vault left holding too little of one token has no seat.

| | |
|---|---|
| closes | 1,248 |
| closes with nobody in the seat | 672 |
| changes of seat | 157 |
| exits | 1,568 |
| deposits | 594 |
| bond withdrawals | 1,296 |
| repositions accepted | 2,085 |
| repositions refused | 499 |
| events checked | 8,194 |
| events after which the bond was below the requirement | 0 |
| closes short at the mark | 0 |
| largest error in value per share against the line at a close, at the mark | 0.0e+00 |

The vault never swaps, so a book that is run through leaves it in one token, and a vault holding
too little of one token has no seat. How often a close left it that way, by what had the seat.
(In this script nobody bids for an empty seat until week 18, so the last row is long.)

| the seat was held by | closes | left unseatable |
|---|---|---|
| a +-5% book, re-centred | 254 | 28 |
| a vault at rest | 123 | 10 |
| a vault at rest, later | 199 | 9 |
| nobody | 672 | 282 |

After a close the vault rests once the pool price is within 10 ticks of the mark. Someone tried every
five minutes: the wait was 20 minutes at the median, 70 at the 95th percentile, 215 at most.

Depositors who stay, at the true price at each close, against what the line promised them:
mean -0.04 bps per epoch, standard error 0.23, standard deviation 5.5, over 561 closes.

By who held the seat:

| manager | book | closes | mean, bps | standard error |
|---|---|---|---|---|
| first | +-5%, re-centred | 239 | -0.08 | 0.54 |
| second | at rest | 123 | 0.04 | 0.03 |
| third | at rest | 199 | -0.03 | 0.06 |

By what happened at the close:

| price | deposits joined | closes | mean, bps | standard error | standard deviation |
|---|---|---|---|---|---|
| inside the resting liquidity | no | 310 | -0.45 | 0.31 | 5.5 |
| inside the resting liquidity | yes | 228 | 0.16 | 0.25 | 3.8 |
| past the resting liquidity | no | 9 | 1.53 | 1.28 | 3.8 |
| past the resting liquidity | yes | 14 | 4.91 | 4.57 | 17.1 |

H6. Bond never below the requirement: pass. No close short at the mark: pass. Drift inside two standard errors of zero: pass.
