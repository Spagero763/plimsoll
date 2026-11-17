# Half a year of the vault

48 seeds, 26 weekly epochs each, 60% volatility. A manager quoting 20 bps a week runs a
+-5% book and re-centres it; a second manager outbids and sits passive, then resigns; the vault
stands empty-seated for a spell; a third manager takes it. Depositors come and go throughout, the
managers pull spare bond, and someone brings the vault back to rest inside each lock.

| | |
|---|---|
| closes | 1,248 |
| closes with nobody in the seat | 205 |
| changes of seat | 195 |
| exits | 1,609 |
| deposits | 1,344 |
| bond withdrawals | 1,435 |
| repositions accepted | 2,479 |
| repositions refused | 996 |
| locks in which the vault was brought back to rest | 1,120 |
| events checked | 9,910 |
| events after which the bond was below the requirement | 0 |
| closes short at the mark | 0 |
| largest error in value per share against the line at a close, at the mark | 2.2e-16 |

Depositors who stay, at the true price at each close, against what the line promised them:
mean 1.66 bps per epoch, standard error 0.53, standard deviation 17.2, over 1,043 closes.

By who held the seat:

| manager | book | closes | mean, bps | standard error |
|---|---|---|---|---|
| first | +-5%, re-centred | 336 | 0.22 | 0.39 |
| second | at rest | 379 | 0.83 | 0.22 |
| third | at rest | 328 | 4.11 | 1.62 |

By what happened at the close:

| price | deposits joined | closes | mean, bps | standard error | standard deviation |
|---|---|---|---|---|---|
| inside the resting liquidity | no | 238 | -0.16 | 0.25 | 3.9 |
| inside the resting liquidity | yes | 600 | 0.20 | 0.12 | 2.8 |
| past the resting liquidity | no | 164 | 7.65 | 3.20 | 41.0 |
| past the resting liquidity | yes | 41 | 9.68 | 3.03 | 19.4 |

H6. Bond never below the requirement: pass. No close short at the mark: pass. Drift inside two standard errors of zero: fail.
