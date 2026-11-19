# Pass bar

Written before any script in this folder was run. Results are reported against it without moving it. A failed line stays in the results as a failed line.

What was already known when this was written: an earlier study of fee-based benchmarks (kept under `rejected/`) showed that scoring a manager on pool fee growth fails on accuracy and can be bought with wash volume in thin liquidity. That study also ran one real week of Unichain ETH/USDC flow through a handful of range policies. Its numbers informed the design below. None of the thresholds here were checked against this model first.

## What is being tested

A vault whose manager posts a bond. The rule set in `SPEC.md`: positions are valued from liquidity and range at a time-weighted block-end price, never from spot amounts and never from fee growth. A fee-less reference range is struck at each epoch open with the same capital. The bond must cover the worst gap between reference and book inside a price band, checked at every reposition (long horizon) and continuously (short horizon, liquidation). At epoch close any gap above a one-fee-tier allowance moves from the bond to depositors.

## A. The settlement cannot be bought

- A1. For any sequence inside one transaction that returns the pool price to where it started (wash loops, liquidity added or removed anywhere by anyone, a donation attempt), the amount a settlement moves can change only through real fees paid into the vault's own position, and the payer's cost is at least the change. Pass: zero exceptions over the attack catalogue.
- A2. Pushing the block-end price across the settlement window: best attacker profit at the shipped window is at most 5 bps of vault capital per epoch. Also reported: the cost in USDC of moving a settlement by 1 bp of vault capital at the depth observed on the real tape.

Added before `exp_push.py` was written. A2 as worded assumes a push has to trade through liquidity. In a pool where the vault is most of the liquidity that is false wherever the vault has none: the price moves across empty ticks for nothing, nobody can profit by moving it back, and the mark follows it. A depositor could rest the price at the top of the reference range and collect the manager's bond; a manager could rest it where the gap is smallest. Every earlier attack figure in this folder was taken at the depth of a pool with other liquidity providers and does not cover this.

The candidate fix is a floor: a share of the vault that rests across the whole reference range for the whole epoch and that the manager cannot move, with the price the mark reads confined to that range. Inside the range a push then trades through the floor, and outside it changes nothing. A2 is therefore run on the vault's own pool with no other liquidity, for floors of 0, 10, 20, 25 and 33% of the reference liquidity:

- A2a. With an arbitrageur trading the pool back to the edge of the fee band every block, the best profit of an attacker who shifts the mark for a close, counting the free shift inside the fee band, is at most 5 bps of vault capital for a book as mismatched against the line as a book can be. Ship the smallest floor that passes. A floor of 0 is expected to fail without bound and is reported.
- A2b. Reported: the same with the arbitrageur arriving every 12 and every 60 blocks, and the vault size at which a push pays at the depth of the real tape.
- A2c. Reported: how much two-sided liquidity a swap-free move into the new reference range can supply at an open, after a passive week, in the held-out worlds. This bounds the floor the next epoch can have.

## B. The margin rule

Parameter grid: band multiplier k in {2, 3, 4} standard deviations, reposition horizon in {1, 3, 7} days, liquidation horizon in {1, 6} hours. Rule volatility 60% a year. Tuning uses seeds 0 to 399. Pass or fail is judged only on seeds 10,000 to 10,399 and on a block bootstrap of the real tape, with the parameters frozen first.

Policies: static books at half-widths 0.5%, 1%, 2%, 5%, 10%, and the same widths recentred when price leaves the inner half of the range. Each posts the minimum bond the rule accepts for its opening book.

- B1 coverage. An epoch is uncovered when depositors end more than 5 bps of capital below the reference at the true price after the bond has paid. Pass: uncovered epochs are at most 0.5% for every policy when true volatility is at or below the rule's, and the 99.9th percentile of the uncovered amount is at most 25 bps.
- B2 capacity. At the shipped parameters a ±10% book is accepted with a bond of at most 20% of managed capital (five times leverage or better).
- B3 no false liquidation. A one-block push of spot of any size triggers no liquidation. Pass: zero.
- B4 usability. A static book at minimum bond is liquidated in at most 5% of epochs when true volatility equals the rule's.

Reported, not gated: the same runs at 100% true volatility, and with jumps (three a week, 4% standard deviation, plus one 10% gap). Losses beyond the bond in a gap are a disclosed weakness, and the size goes in the results.

If no grid point passes B1, B2 and B4 together, the result is published as a failure and the rule changes.

Added after ten single smoke runs and before any grid run. The text above is unchanged and B1 stays the gated line. B1 measures at the true price, so it also counts the difference between a 30-minute mark and the instantaneous price at close, which says nothing about whether the bond was large enough. Two lines are therefore reported next to it:

- B1m. The same thresholds measured at the settlement mark.
- T1. The distribution of the mark-versus-true settlement difference in bps of capital, for windows of 300, 900 and 1,800 seconds on a 60-second grid.

Also reported: recentring books that post twice the minimum bond, since a book at the minimum has nothing spare to move with.

Added after the tuning grid (`results/margin_tuning.md`), which is left as it came out. B1 failed at every grid point, as the note above expected, and B1m read zero at every grid point. The grid also showed the required bond stop growing once the band was wide enough: 2.33% of capital for a ±10% book and 4.52% for ±1%, whatever the multiplier or horizon. The reason is that the gap is bounded over all prices. So the rule changed, as this bar says it must when B1 fails, and it changed to something simpler: the bond must cover the worst gap at every price. That removes the volatility assumption, the band, both horizons and liquidation inside an epoch. B3 and B4 no longer apply. B2 becomes a statement about that requirement. The held-out seeds, the jump world, a 40% crash and the tape bootstrap are run against the new rule in `results/margin_validation.md`, and B1 stays reported as failed at the true price.

## G. The quoted floor

Added after two independent reviews of the rule above. They confirmed the bound, `(sqrt(1 + w) - 1) / 2` of capital for a reference of half-width `w`, and found that a manager could strip everything above a fee-less floor, that depositors could dodge manager pay, that an idle manager was paid, and that the floor itself sat below simply holding. The rule changes again: the manager quotes a yield `q`, depositors are owed `(1 + q)` times the reference at each close, the bond covers the worst case of that at every price, and the manager keeps what is above. Manager pay, the fee credit and the spot tolerance go. Bar D stays in the results as the record of the pay rules that were tried.

Written before any run with a quote:

- G1. On the held-out seeds, with `q` of 0, 50 and 100 bps a week, no epoch is short at the mark. Pass: zero.
- G2. A manager who pushes the price, repositions the vault into a tight range at the pushed price and trades back does not come out ahead once the change in what the vault owes is counted, for pushes of 0.3%, 1% and 5% and for a vault holding 10%, 50% and 90% of in-range liquidity. Pass: zero profitable cases. This is what replaces the spot tolerance.
- G3. Reported: the highest yield each policy can quote and break even, on the real tape as a price taker and with fees shared at 100,000 and 1,000,000 USDC, and on the held-out worlds. The tape excess figures are already in `results/pay_tape.md`, so on that week this is a restatement and not a test.
- G4. Blind, waiting on data: on at least two further real weeks the ordering holds, an active book can quote more than a passive one and break even.

Added before any further week was fetched. The data is the pool's own swap log, pulled by `fetch.py` from a public endpoint: the ETH/USDC 0.05% pool with no hook on Unichain. The week already used is blocks 56,660,356 to 57,265,071, and it is fetched again the same way so that nothing here rests on a file from elsewhere. The two further weeks are the two that follow it, 604,800 blocks each: 57,265,072 to 57,869,871 and 57,869,872 to 58,474,671. They were chosen for being next, and nobody has looked at them. G4 is judged as worded, as a price taker, with the books of `exp_seat.py`. Reported with it: the same at the vault sizes of `exp_seat.py`.

## H. After the second review

A second adversarial review of the quoted floor (commit `0ee351a`) found the bond arithmetic sound and found that the seat went to a manager who provided no liquidity: holding the opening tokens beats a fee-less range at every price, so it needed no bond, never lost, and out-quoted every other book in the arbitrage-only worlds (88 bps a week against 31 for a passive range). It also found that the one-fee-tier allowance was a 5 bps transfer to the manager at every close, and a list of timing choices around the close. The rule changes: the manager may only concentrate (one range, no wider than the reference, around the price, nothing left undeployed), the allowance goes, every close is struck at the mark as of the deadline, and bids and deposits lock before the deadline in place of a second settlement for a leaving manager.

`results/seat.md` was rerun after the concentrate rule and before this section was written, so the lines about it are restatements. The lines below it were written before any run of `exp_lock.py` or `exp_open.py` and before `vault.py` existed.

- H1. Restated: with the rule on, holding the opening tokens is refused, no accepted book is ahead of the line at any price at the open, and the passive range is the only accepted book that needs no bond (`tests/test_concentrate.py`). With the rule off the idle result reproduces.
- H2. Restated: in the arbitrage-only worlds no accepted book has a higher break-even quote than the passive range by more than its own standard error. This includes a book built to provide as little liquidity as the rule allows.
- H3. The lock. A manager, bidder or depositor who acts only when the settlement error visible at the lock is in their favour gains at most 0.5 bps of capital per close, for static books of half-width 0.5%, 2% and 10% and the passive book, at 60% volatility on a 60-second grid, seeds 10,000 to 10,399. Test lock lengths of 900, 1,800 and 3,600 seconds and ship the shortest that passes. Reported next to it: the same number with no lock.
- H4. The open. A bid posts the largest bond any book of equal value can need, plus a margin. Over 20,000 random inherited books, with the pool price anywhere within the guard of the mark, moving the vault into the new reference range never leaves the requirement above that bond. Test margins of 1, 2, 5 and 10 bps of capital with a guard of 50 ticks and ship the smallest that passes.
- H5. The vault. Every finding of the review that takes money is reproduced as a test against `vault.py` and closed: an exit that does not scale the reference, a bond withdrawal below the requirement, an exit priced at a pushed spot, a third party's sandwich of a reposition, a deposit flood, a bid or deposit placed after the strike is visible, the instant of the close, the share issue ratio and the first deposit. Pass: every test.
- H6. Over 26 weekly epochs with exits, deposits, a change of manager and a vacant spell, on 48 seeds: the bond is never below the requirement after any event, no close is short at the mark, and depositors who stay end within noise of the chain of lines (mean drift per epoch inside two standard errors of zero).

Added after `exp_vault.py` was run once. H6 passed its two safety lines and failed its drift line: depositors' real value per share at a close sat 0.35 bps below the line at the true price, with a standard error of 0.17. That line stays failed. The reading: value per share equals the line at the mark to rounding at every close, and the next line is struck on the marked value, so the difference between real and marked wealth is whatever the current book is worth at the price against at the mark. That is a level and cannot build up. It should be about half the book's extra curvature over the reference times the variance of the price over the smoothing window, which is 0.37 bps for a +-5% book, and nothing for a passive one. Written before the run that checks it:

- H7. Reported: the level by book (passive, half-widths 5%, 1% and the narrowest range the hook takes) and by how long before the deadline the book was last moved (60, 900, 3,600 and 7,200 seconds). Decision rule: if any book moved inside the lock leaves the level more than 2 bps worse than the same book moved before the lock, the book is frozen inside the lock along with everything else.

## I. The vault's own tokens, the floor, and where the mark is read

Two results forced another change. A2 showed that a price resting where the pool has no liquidity costs nothing to hold, so a mark read there can be set by anyone. And `results/inherit.md` showed what a reference struck as a balanced range does to a manager who does nothing: after one passive week the vault cannot be put back in balance without a swap, so against a balanced line it starts the next week needing 1.50% of capital in bond on average, ends behind in 35% of weeks, and its result has a standard deviation of 125 bps. Against its own tokens at rest it needs nothing, is never behind, and the standard deviation is 10 bps. A manager was being scored on tokens it inherited.

The rules now: the line is the vault's own tokens placed across the reference range with no swap, plus the quote. A share of every position that rests is a floor the manager cannot move. The mark is read only across the range where that resting liquidity sits. To take or keep the seat a bond covers the book as it stands and the same tokens at rest, plus a margin. Inside the lock anyone can bring the vault back to rest.

Written after `exp_inherit.py`, `exp_push.py` and the tests in `tests/test_floor.py`, and before any other experiment was rerun under these rules:

- I1. Restated from tests: tokens at rest need no bond against their own line for any mix of the two; no accepted book is ahead of the line at any price whatever the tokens; no book worth the same needs more than the cap for its tokens; a price parked beyond the resting liquidity moves no settlement.
- I2. The floor share is the 10% that A2a chose.
- I3. H4 again. The move to rest runs with the pool price off the mark, so the vault does not land exactly on a line struck from its tokens at the mark. One test has already shown 18.9 bps of capital at a guard of 50 ticks, so the margins first listed are expected to fail and margins of 25 and 50 bps are added. Judged on vaults that were at rest through the close: ship a guard of 50 ticks with the smallest margin that covers every case, and if none does, a guard of 25. Reported: the same for books carried across the close as a manager left them, and how often bringing those to rest takes more than 1% of capital.
- I4. `results/seat.md` again with the floor in place. G1 and H2 are judged again as written.
- I5. `results/vault.md` again, with someone resting the vault inside each lock. H6's three lines are judged again as written. The first run's failed line stays on record in `results/vault_first_run.md`.

Added after the first runs under section I, which changed two things and failed one line again.

I3 was first run before a resting vault's one-sided position was tied to the mark: the largest miss was 27.37 bps of capital, which by the rule gave a margin of 50 bps. The half-year run then deadlocked: once the price left the resting liquidity the mark, which is read no further than that liquidity, could never come within the guard of the pool price again, so the vault could never be brought back to rest. Two changes fixed it. The guard compares the mark with the pool price as the mark reads it, and a vault coming to rest keeps its one-sided position on its own side of the mark as well as of the pool price, which is where the line's sits. I3 was run again after that: 24.71 bps, a margin of 25 bps. A rest that the bond does not cover is refused and can be tried again nearer the mark, so the margin decides how often that happens and not whether anything is safe.

I5 passed its two safety lines and failed the drift line in the other direction from the first run: depositors ended 1.66 bps above the line at the true price, standard error 0.53. With the price inside the resting liquidity they are on the line (-0.16 and 0.20 bps, standard errors 0.25 and 0.12). The surplus is all in the closes struck with the price past the resting liquidity, where the mark reads the end of it and the manager is charged at that end. The line stays failed as worded.

## J. After the third review

Two independent reviews of the rules in section I, one of the line, the floor and the mark, one of the vault's lifecycle. With one fix, a bond that could be withdrawn below zero, neither could put the bond below the requirement or a close short at the mark, in 62,409 fuzzed calls and 1,116 closes. They reproduced the push costs of A2 in the pool engine. What they broke:

- A vault coming to rest was placed at the pool price after its guard had been checked on the price as the mark reads it. Past a one-sided vault's liquidity the pool price moves for nothing: 454 bps of the vault in one transaction.
- Deposits were valued at the mark. A deposit of the scarce token at a pushed mark took 17 to 43 bps of the vault with an arbitrageur every block and 213 to 461 every twelve. A first deposit into an empty pool could lose 8% to 91%.
- A reposition into the whole reference range, once the price was inside the line's one-sided position, was ahead of the line at every price with no bond: 15 to 25 bps a week over a resting vault at 60% volatility with 26 to 60% less liquidity. H1, H2 and I1 held only for a vault in balance.
- The seat contest cost the incumbent nothing: a tight book in the last block before the lock, or fees washed into the vault inside it, raised what a challenger had to cover after bids had frozen.
- The rest inside the lock let the manager pin the mark, 5 to 14 bps a close.
- A one-sided vault cannot follow the price. No rule fixes that in a vault that never swaps.

The rules changed as `SPEC.md` now has them. Written after the reviews and the tests in `tests/test_lifecycle.py`, and before any experiment was rerun under them:

- J1. Restated from tests: each finding above that takes money is closed, and each is shown open with the rule taken away. No run of accepted repositions gets ahead of the vault as it came to rest except by the fees it has earned, over 300 random runs of six moves from vaults of five mixes.
- J2. G1 again: no epoch short at the mark in `results/seat.md`.
- J3. H2 again: in the arbitrage-only worlds no accepted book has a higher break-even quote than a resting vault by more than its own standard error.
- J4. H6 again, as worded, in `results/vault.md`.
- J5. What a seat posts covers every inherited book and the move to rest within the guard, with the smallest margin of those listed in H4. Reported.
- J6. Reported: how often the seat is empty because the vault holds too little of one token, in the half-year run.

## K. After the fourth review

One review of the rules of section J. It could not break the accounting: over 96,000 fuzzed calls and 11,302 closes the bond was never below the requirement, no close was short at the mark, and every token put in was accounted for. What it broke, each with a rule it tested or a one-line change:

- The mark was read across every position, a sliver of fee dust included. In a vault left in one token the price walks across the sliver for nothing: 834 bps of the vault an epoch. Now the mark is read only across positions holding at least `both` of a balanced vault's liquidity, and `both` is 5%.
- A rest with the pool price past the guard sized the position across the range at the mark and paid for it at the pool price: up to 54 bps. Now nothing is placed across the range then.
- A deposit that named no band joined at whatever mark it was struck at: up to 8% of itself lost at a mark 17% away, 23% for a first deposit into an empty pool. No holder gained or lost. A band is now required, has to hold the mark, and is at most 1% wide.
- A rest 50 ticks to one side left a lopsided vault up to 27 bps ahead of its line. The guard is now 10 ticks.
- A rest could run inside the lock. A bid was tested on a vault value that fees could inflate. The capital a bid named was held against its own seat. Deposits filled a vault to exactly the room. A seat holder could withdraw to just under what the rest needed and hold the last manager's share. One unit of one token committed first made a new vault one-sided. A rival one part in a billion above the incumbent took the seat. Each is closed in `SPEC.md` and has a test.

Left as found and stated in `SPEC.md`: in a lopsided vault the never-worth-more check refuses most attempts to re-centre a tight book (62 to 88 weeks in 100 in the review's runs, 3 to 13 bps a week). The alternative, testing liquidity next to the price, lets a manager follow the price but has no proof behind it.

Restated from tests and reruns after these changes: J1 to J4 again (`tests/test_lifecycle.py`, `results/seat.md`, `results/vault.md`). Reported: how long a vault waits to rest at a guard of 10 ticks, and how often a close leaves it unseatable at 5%.

## C. Epoch length

- C1. With a ±20% reference at the 5 bps tier, the settlement difference between marking at the pool's time-weighted price and at the true price is at most 5% of the reference range's fee income over the epoch at the median and 10% at the 95th percentile. Test 7 days first. If it fails, test 14 and ship the shortest that passes.

## D. Manager pay

Three candidate rules. P1: a share of real fees, held until close, capped by the excess over the reference. P2: a share of the excess over the reference plus a block-sampled fee credit. P4: a share of the excess over the reference plus a fixed hurdle rate.

- D1. A manager who sits in the reference range and never moves is paid at most 1 bp of capital a week, on the real tape and at the synthetic median.
- D2. A tight churning book (±0.5%, recentred every 50 ticks) is paid nothing in any week where it ends below the reference.
- D3. No action by the manager or a depositor returns more than it costs through the pay rule.
- D4. Any fitted parameter is fitted on days 1 to 3 of the tape and D1 is judged on days 4 to 7.

Ship the rule that passes all four with the fewest fitted parameters. If none passes, ship the one that passes D2 and D3 and publish the D1 number.

## E. Telling skill from noise

Reported, not gated: how many epochs it takes to separate each policy from a manager who picks widths at random, at the 5% level.

## F. Integer agreement

The integer implementation that mirrors the contract agrees with the float model to 1e-9 relative on position value, worst gap and settlement amount over 10,000 random cases, and every rounding goes against whoever receives funds.
