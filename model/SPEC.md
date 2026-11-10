# Rules

The contract implements exactly this. `rules.py`, `fixed.py` and `sim.py` are the reference; where they and the contract disagree the contract is wrong.

Token1 is the numeraire. `s` is a sqrt price. A position with liquidity `L` on `[sa, sb]` holds `L(1/s - 1/sb)` of token0 and `L(s - sa)` of token1 inside its range, and is worth `value(L, sa, sb, s)` in token1.

## Mark

On the first swap of each block the hook reads the pool tick before the swap runs. That tick is the price every earlier block ended on, and it has held since the last update `dt` seconds ago. The hook folds it into a smoothed tick:

    smoothed += (tick - smoothed) * dt / (tau + dt)

The mark is the sqrt price at the smoothed tick, interpolated between whole ticks. Nothing a transaction does and undoes inside one block reaches it, and a price held across one block boundary moves it by `dt / (tau + dt)` of the push. One storage slot, no history to search.

## Valuation

The vault's book is at most two positions, the fees owed on them, and undeployed tokens.

    V(s) = sum over positions of value(L, sa, sb, s) + (fees0 + idle0) * s^2 + fees1 + idle1

`V` is always evaluated at the mark, from liquidity and range. It is never computed from the token amounts a position holds at spot. Those amounts move with every swap, and a position valued at a fixed mark from spot amounts is worth more the further spot sits from the mark, so anyone could raise it for the length of one transaction by pushing spot, settling, and pushing back.

Pool fee growth is not read to score anything. Fees enter `V` only as tokens the pool owes the vault's own positions. Balances are tracked internally, so tokens sent straight to the hook count for nothing.

## Reference

At each epoch open the hook strikes a reference: a position on the aligned range `[mark / (1 + w), mark * (1 + w)]` with liquidity chosen so that it is worth exactly what the vault is worth at the opening mark. It earns nothing. Its value at any later mark is `R(s) = value(Lref, ra, rb, s)`. Deposits and exits scale `Lref` by the same fraction as shares.

    gap(s) = R(s) - V(s)

## Bond

The manager's bond is held in token1. For a horizon `h` the band is

    u(h) = exp(k * sigma * sqrt(h / year) / 2)

and the worst gap is the maximum of `gap` over `[mark / u, mark * u]` with the book held still and no further fees. Between range edges the gap is a quadratic in `s`, so the maximum is on a range edge, an end of the band, or the vertex of one piece.

- A reposition is accepted only if spot is within tolerance of the mark and `bond >= worstGap(new book, reposition band)`.
- A deposit is accepted only if the same holds after it.
- The vault is liquidatable when `bond < worstGap(book, liquidation band)`.

A move into the reference range is always accepted.

When a reposition passes at mark `m`, no mark inside `[m * uLiq / uRep, m * uRep / uLiq]` can make the vault liquidatable, because every liquidation band around such a mark sits inside the band that was just checked and fees only help. The hook stores that interval as two ticks. The swap path compares the smoothed tick against them and does the full check only outside.

## Reposition

Remove everything, then add to the new range with what came out, inside one unlock so only the net moves. No swap. The token left over goes single-sided on its own side of spot inside the new range.

## Settlement

    paid = min(bond, max(0, gap(mark) - fee * capital))

At epoch close `paid` moves from the bond into the vault, a new reference is struck, and the next epoch opens. The first swap after the epoch ends does this. So does `poke()`, which anyone can call.

At liquidation the same amount moves, the rest of the bond goes back to the manager, the seat is vacated, and the vault moves to the reference range. The first swap that finds the vault under margin does this, or `poke()`.

## Manager pay

During an epoch the hook builds a fee credit from the same block-end ticks: it follows the price in swings, ignores any reversal smaller than four fee tiers, and for each completed swing adds what the reference range would have collected on it. At close

    pay = share * max(0, -gap(mark) - scale * credit(mark))

and is paid in newly minted vault shares, so nothing is sold to pay it.

## Deposits and exits

Shares are a pro rata claim on every position, fee and idle balance. A deposit adds to each in proportion and a withdrawal removes from each in proportion, so no price enters share accounting. Deposits are taken only while the seat is vacant or in the first part of an epoch, so that nobody can arrive just before a settlement and collect compensation for a loss they did not bear. Withdrawals are always open. A withdrawal during an epoch is paid its share of what a settlement at the current mark would move.

## Parameters under test

Fee tier 0.05%. Reference half-width 20%. Epoch 7 days. Rule volatility 60% a year. `k`, the two horizons, `tau` and the spot tolerance are chosen by the runs described in `BAR.md`.
