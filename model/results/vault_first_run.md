# Half a year of the vault

48 seeds, 26 weekly epochs each, 60% volatility. A manager quoting 20 bps a week runs a
+-5% book and re-centres it; a second manager outbids and sits passive, then resigns; the vault
stands empty-seated for a spell; a third manager takes it. Depositors come and go throughout and the
managers pull spare bond.

| | |
|---|---|
| closes | 1,248 |
| closes with nobody in the seat | 192 |
| changes of seat | 192 |
| exits | 1,610 |
| deposits | 1,608 |
| bond withdrawals | 1,225 |
| repositions accepted | 3,056 |
| repositions refused | 465 |
| events checked | 9,569 |
| events after which the bond was below the requirement | 0 |
| closes short at the mark | 0 |
| largest error in value per share against the line at a close, at the mark | 2.2e-16 |

Depositors who stay, at the true price at each close, against what the line promised them:
mean -0.35 bps per epoch, standard error 0.17, standard deviation 5.5, over 1,056 closes.

H6. Bond never below the requirement: pass. No close short at the mark: pass. Drift inside two standard errors of zero: fail.
