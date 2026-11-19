# Results against the bar

Every line of `BAR.md`, in the order it was registered, with where the result is and how it came out. A line that failed is listed as failed even where the rule it tested has since changed. Tests are in `tests/`, tables in `results/`.

| line | what it asks | result | where |
|---|---|---|---|
| A1 | Nothing done and undone inside one transaction moves a settlement | pass, six attacks | `test_unbuyable.py` |
| A2 | Pushing the mark across a close pays at most 5 bps of capital | fail as first worded: in the vault's own pool, where it has no liquidity, the price moves for nothing and the attack is unbounded | `push.md` |
| A2a | The same with a floor in place and an arbitrageur every block | pass at a 10% floor: 2.31 bps, all of it the shift inside the fee band | `push.md` |
| A2b | Slower arbitrage, and the real pool's depth | reported: 21.7 bps with an arbitrageur every 12 blocks, 114 every 60, at a 10% floor | `push.md` |
| A2c | How one-sided an open is | reported | `push.md` |
| B1 | Epochs uncovered at the true price at most 0.5% | fail by construction: a close is struck at a mark that trails the price | `margin_validation.md`, `margin_tuning.md` |
| B1m | The same at the mark | pass: none, in six worlds | `margin_validation.md` |
| B2 | A +-10% book is accepted with a bond of at most 20% | pass: 2.10% | `margin_validation.md` |
| B3, B4 | No false liquidation; few liquidations | no longer apply: the rule that liquidated was replaced | `BAR.md` |
| C1 | Settlement difference small against the reference's fee income | fail at 7 and at 14 days | `timing.md` |
| T1 | Size of the difference between a close at the mark and at the price | reported | `timing.md` |
| D1 to D4 | Manager pay rules | every pay rule was dropped for the quoted yield; the record of what was tried stays | `pay_tape.md` |
| E | Epochs needed to tell a book from a manager who picks a width at random | reported: 16 to 190 weekly epochs for most books when each is seen on its own, and a book in the middle cannot be told apart | `skill.md` |
| F | Integer model agrees with the float model | pass on 10,000 cases for a reference of one position and 4,000 for two. `MarginMath` matches the integer model to the unit on 1,000 cases with two positions and held tokens on both sides | `test_fixed.py`, `test/MarginMath.t.sol` |
| G1 | No epoch short at the mark with a quote | pass: 0 of 30,090 | `seat.md` |
| G2 | A manager who sandwiches its own reposition does not come out ahead | pass, 18 cases | `test_sandwich.py` |
| G3 | Highest quote each book can break even on | reported | `seat.md` |
| G4 | The ordering holds on two further real weeks | fail: it holds in the first (a +-2% book breaks even at 27.9 bps a day against 7.3 at rest) and not in the second, where the price ran up 8% and every book but the resting one lost at a quote of zero | `weeks.md` |
| H1 | Idle and wider-than-reference books are refused; no accepted book is ahead of the line | pass at the strike price. The third review showed it failing later in an epoch for any vault not in balance; closed by J1 | `test_concentrate.py` |
| H2 | No accepted book out-quotes a resting vault in the arbitrage-only worlds | pass: 31.1 against 31.2 bps a week | `seat.md` |
| H3 | Choosing after the lock is worth at most 0.5 bps a close | pass at 3,600 s; 900 s and 1,800 s fail | `lock.md` |
| H4 | A margin of 1 to 10 bps covers the move to rest | fail under the line as it now is; replaced by I3 | `open.md` |
| H5 | Each way of taking money found in the second review is closed | pass, now in `test_lifecycle.py` | `test_lifecycle.py` |
| H6 | Half a year: bond never short, no close short, depositors on the line | bond and closes pass. Drift failed: 0.36 bps under the line, standard error 0.17 | `vault_first_run.md` |
| H7 | The level at a close by book and by when it was last moved | reported; by the rule written first, the book is frozen inside the lock | `level.md` |
| I1 | Own tokens at rest need nothing; no accepted book ahead whatever the tokens; the cap bounds every book; a parked price moves no settlement | pass as tested, at the strike price. See J1 | `test_floor.py` |
| I2 | Floor share | 10%, from A2a | `push.md` |
| I3 | Margin that covers the move to rest for a vault at rest through the close | 25 bps at a guard of 50 ticks under the seat rule of section I. Superseded by J5 | `open.md` |
| I4 | G1 and H2 again with the floor | pass | `seat.md` |
| I5 | H6 again with the vault brought to rest inside each lock | bond and closes passed. Drift failed in the other direction: 1.66 bps over the line, standard error 0.53. The rest inside the lock was later removed | `BAR.md` |
| J1 | Each finding of the third review that takes money is closed, and is open with its rule taken away; no run of accepted moves gets ahead except by fees | pass | `test_lifecycle.py` |
| J2 | G1 again | pass: 0 of 30,090 | `seat.md` |
| J3 | H2 again | pass: a resting vault breaks even at 31.2 bps a week and every other accepted book loses at a quote of zero, the least-liquidity book included | `seat.md` |
| J4 | H6 again, as worded | passed on all three under the rules of section J; run again under section K below | `vault.md` |
| J5 | What a seat posts covers every inherited book and the guarded move to rest | pass with the smallest margin listed, 1 bp, over 40,000 cases. The fourth review found seatable vaults where the room to spare is 27 bps, not the 3.7% of capital this run showed | `open.md` |
| J6 | How often the vault holds too little of one token to be seated | reported under section K below | `vault.md` |
| K | Each finding of the fourth review that takes money or locks funds is closed | pass: a test for each, and for the first two a test that shows the loss with the rule taken away | `test_lifecycle.py` |
| K | Random calls against the vault | pass: 18,000 calls on 60 seeds with the price moving, bond never below the requirement and no close short; 18,000 with it still, every token accounted for after every call | `test_fuzz.py` |
| K | H6 again, as worded | pass on all three: 8,194 events, 1,248 closes, drift -0.04 bps with a standard error of 0.23 | `vault.md` |
| K | How long a vault waits to rest at a guard of 10 ticks, tried every five minutes | reported: 20 minutes at the median, 70 at the 95th percentile, 215 at most | `vault.md` |
| K | How often a close leaves the vault unseatable at 5% | reported: 11% of closes under a +-5% book that re-centres, 4.5% to 8% under a vault at rest | `vault.md` |

## What failed and what was done about it

- A2 and B1 are limits of marking to a pool price and are stated as such in `SPEC.md`. A2 led to the floor and to reading the mark only across resting liquidity.
- C1 is a property of a mark that trails the price. The vault is brought to rest inside the lock so that a close depends as little as possible on where the mark sits.
- H6 and I5 failed the same line in opposite directions, and J4 passes it. None of the three was a rate: value per share equals the line at the mark to rounding at every close.
- G4 failed on a trending week. A tight book earns more than a resting vault while the price stays near it and loses when the price runs through it, and a week of each is in the data. The mechanism does not need tight books to win: in the losing week the bond is what pays, and the quote a manager can afford falls to what resting earns.
- The third review's findings are listed in `BAR.md` section J with the rule that closed each. What no rule closes is stated in `SPEC.md`: a vault that never swaps is left in one token by a book that is run through, and waits there.
