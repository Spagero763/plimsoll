# Half a year of the vault

48 seeds, 26 weekly epochs each, 60% volatility. A manager quoting 20 bps a week runs a
+-5% book and re-centres it; a second manager outbids and sits passive, then resigns; the vault
stands empty-seated for a spell; a third manager takes it. Depositors come and go throughout and
the managers pull spare bond. A vault left holding too little of one token has no seat.

| | |
|---|---|
| closes | 1,248 |
| closes with nobody in the seat | 434 |
| closes after which the vault held too little of one token to be seated | 96 |
| changes of seat | 177 |
| exits | 1,556 |
| deposits | 1,537 |
| bond withdrawals | 988 |
| repositions accepted | 2,542 |
| repositions refused | 587 |
| events checked | 8,595 |
| events after which the bond was below the requirement | 0 |
| closes short at the mark | 0 |
| largest error in value per share against the line at a close, at the mark | 0.0e+00 |

Depositors who stay, at the true price at each close, against what the line promised them:
mean -0.12 bps per epoch, standard error 0.16, standard deviation 4.7, over 814 closes.

By who held the seat:

| manager | book | closes | mean, bps | standard error |
|---|---|---|---|---|
| first | +-5%, re-centred | 299 | -0.06 | 0.39 |
| second | at rest | 221 | -0.08 | 0.18 |
| third | at rest | 294 | -0.21 | 0.16 |

By what happened at the close:

| price | deposits joined | closes | mean, bps | standard error | standard deviation |
|---|---|---|---|---|---|
| inside the resting liquidity | no | 567 | 0.03 | 0.20 | 4.7 |
| inside the resting liquidity | yes | 218 | -0.24 | 0.17 | 2.5 |
| past the resting liquidity | no | 22 | 0.02 | 1.96 | 9.2 |
| past the resting liquidity | yes | 7 | -8.25 | 6.48 | 17.1 |

H6. Bond never below the requirement: pass. No close short at the mark: pass. Drift inside two standard errors of zero: pass.
