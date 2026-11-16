# Pass bar

Written before any script in this folder was run. Results are reported against it without moving it. A failed line stays in the results as a failed line.

What was already known when this was written: an earlier study of fee-based benchmarks (kept under `rejected/`) showed that scoring a manager on pool fee growth fails on accuracy and can be bought with wash volume in thin liquidity. That study also ran one real week of Unichain ETH/USDC flow through a handful of range policies. Its numbers informed the design below. None of the thresholds here were checked against this model first.

## What is being tested

A vault whose manager posts a bond. The rule set in `SPEC.md`: positions are valued from liquidity and range at a time-weighted block-end price, never from spot amounts and never from fee growth. A fee-less reference range is struck at each epoch open with the same capital. The bond must cover the worst gap between reference and book inside a price band, checked at every reposition (long horizon) and continuously (short horizon, liquidation). At epoch close any gap above a one-fee-tier allowance moves from the bond to depositors.

## A. The settlement cannot be bought

- A1. For any sequence inside one transaction that returns the pool price to where it started (wash loops, liquidity added or removed anywhere by anyone, a donation attempt), the amount a settlement moves can change only through real fees paid into the vault's own position, and the payer's cost is at least the change. Pass: zero exceptions over the attack catalogue.
- A2. Pushing the block-end price across the settlement window: best attacker profit at the shipped window is at most 5 bps of vault capital per epoch. Also reported: the cost in USDC of moving a settlement by 1 bp of vault capital at the depth observed on the real tape.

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
