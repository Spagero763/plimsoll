# Rules

The contract implements exactly this. `rules.py`, `book.py` and `sim.py` are the reference; where the two disagree the contract is wrong.

Token1 is the numeraire. `s` is a sqrt price. A position with liquidity `L` on `[sa, sb]` holds `L(1/s - 1/sb)` of token0 and `L(s - sa)` of token1 inside its range, and is worth `value(L, sa, sb, s)` in token1.

## Mark

The hook records the pool's sqrt price once per block, before the first swap of the block, so each sample is the price the previous block ended on. The mark is the geometric mean of those samples over a fixed window. Nothing a transaction does and undoes inside one block reaches the mark.

## Valuation

The vault's book is its positions, the fees owed on them, and any undeployed tokens.

    V(s) = sum over positions of value(L, sa, sb, s) + (fees0 + idle0) * s^2 + fees1 + idle1

`V` is always evaluated at the mark, from liquidity and range. It is never computed from the token amounts a position holds at spot. Those amounts move with every swap, and a position valued at a fixed mark from spot amounts is worth more the further spot sits from the mark, so anyone could raise it for the length of one transaction by pushing spot, settling, and pushing back.

Fee growth is not read anywhere. Fees enter `V` only as tokens the pool owes the vault.

## Reference

At each epoch open the hook strikes a reference: a position on the aligned range `[mark / (1 + w), mark * (1 + w)]` with liquidity chosen so that it is worth exactly what the vault is worth at the opening mark. It earns nothing. Its value at any later mark is `R(s) = value(Lref, ra, rb, s)`. Deposits and exits scale `Lref` by the same fraction as shares.

    gap(s) = R(s) - V(s)

## Bond

The manager's bond is held in token1. For a horizon `h` the band is

    u(h) = exp(k * sigma * sqrt(h / year) / 2)

and the worst gap is the maximum of `gap` over `[mark / u, mark * u]` with the book held still and no further fees. Between range edges the gap is a quadratic in `s`, so the maximum is on a range edge, an end of the band, or the vertex of one piece.

- A reposition is accepted only if spot is within tolerance of the mark and `bond >= worstGap(new book, reposition horizon)`.
- A deposit is accepted only if the same holds after it.
- The vault is liquidatable when `bond < worstGap(book, liquidation horizon)`.

A move into the reference range is always accepted.

## Reposition

Remove everything, then add to the new range with what came out. No swap. The token left over goes single-sided on its own side of spot inside the new range.

## Settlement

At epoch close, and at liquidation:

    paid = min(bond, max(0, gap(mark) - fee * capital))

`paid` moves from the bond to depositors in proportion to share-seconds held during the epoch. A new reference is struck. On liquidation the manager is removed and the vault moves to the reference range, where it stays until a new manager posts a bond.

## Exits

A depositor can always withdraw a pro rata slice of every position, fee and idle balance. No price enters share accounting.

## Parameters under test

Fee tier 0.05%. Reference half-width 20%. Epoch 7 days. Mark window 1,800 seconds. Rule volatility 60% a year. `k`, the two horizons and the spot tolerance are chosen by the runs described in `BAR.md`.
