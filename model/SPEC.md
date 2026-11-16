# Rules

The contract implements exactly this. `rules.py`, `fixed.py` and `sim.py` are the reference; where they and the contract disagree the contract is wrong.

Token1 is the numeraire. `s` is a sqrt price. A position with liquidity `L` on `[sa, sb]` holds `L(1/s - 1/sb)` of token0 and `L(s - sa)` of token1 inside its range, and is worth `value(L, sa, sb, s)` in token1.

## In one paragraph

Depositors pool two tokens. A manager takes the seat by quoting a yield and posting a bond. For each epoch depositors are owed a line: what a passive range would be worth, plus the quoted yield. The manager places the liquidity. At the close the manager keeps whatever the vault is worth above the line and the bond pays whatever it is short. The hook only lets the manager hold a book the bond already covers at every price.

## Mark

On the first swap of each block the hook reads the pool price before the swap runs. That is the price every earlier block ended on, and it has held for `dt` seconds since the last update. The hook folds its tick into a smoothed tick with a decay that is the same however often it is updated:

    smoothed = tick + (smoothed - tick) * (tau / (tau + 1)) ^ dt

The tick is taken from the price and not from the pool's stored tick, which differs by one on an exact boundary depending on the direction of the last swap. The mark is the sqrt price at the smoothed tick, interpolated between whole ticks. Nothing a transaction does and undoes inside one block reaches it. One storage slot.

## Valuation

The vault's book is at most two positions, the fees owed on them, and undeployed tokens.

    V(s) = sum over positions of value(L, sa, sb, s) + (fees0 + idle0) * s^2 + fees1 + idle1

`V` is always computed from liquidity and range, never from the token amounts a position holds at spot. Those amounts move with every swap. Pool fee growth is not read to score anything. Fees enter `V` only as tokens the pool owes the vault's own positions. Balances are tracked internally, so tokens sent straight to the hook count for nothing.

## The line

At each epoch open the hook strikes a reference: a position on the aligned range `[mark / (1 + w), mark * (1 + w)]` worth exactly what the vault is worth at the opening mark. It earns nothing. With the manager's quote `q` for the epoch, depositors are owed

    F(s) = (1 + q) * R(s),    gap(s) = F(s) - V(s)

## Bond

The bond is held in token1. The requirement is the largest value the gap takes at any price, with the book held still and no further fees:

    requirement = max over every s of gap(s)

It is finite. Far above every range both sides are all token1 and the gap is flat. Far below, both are all token0 and the gap shrinks with the price. Between range edges the gap is a quadratic in `s`, so the maximum is on a range edge or the vertex of one piece. For a single position worth the same as the reference at the strike, the worst case at `q = 0` is `(sqrt(1 + w) - 1) / 2` of capital: 4.77% for a half-width of 20%.

The seat can be taken, and a reposition is accepted, only if `bond >= requirement` afterwards. There is no other condition on a reposition. The requirement is computed from liquidity and ranges, so a book built at a pushed price is charged in full for the push unwinding.

Between checks the book does not change and fees only shrink the gap. So the bond covers the gap at every price on every path, and a close is never short at the mark.

## Reposition

Remove everything, then add to the new range with what came out, inside one unlock so only the net moves. No swap. The token left over goes single-sided on its own side of spot inside the new range.

## Close

The first swap after an epoch ends closes it. So does `poke()`, which anyone can call. At the mark `m`:

- If `gap(m)` is more than one fee tier of capital, that excess moves from the bond into the vault.
- If the vault is worth more than the line, the manager is issued new shares worth the difference.
- The seat goes to the highest quote on offer for the next epoch whose bond covers the book against the new line. The outgoing manager's bond stays locked for a settling period, and if the same close, recomputed at the mark after that period, would have moved more, the difference is taken from it.
- A new reference is struck and the next epoch opens. If nobody holds the seat, the vault moves into the reference range and no line applies until someone takes it.

## Deposits and exits

Shares are a pro rata claim on every position, fee and idle balance, so no price enters share accounting. Deposits are taken at an epoch open, before the line can have moved away from the vault. Withdrawals are always open and in kind. A withdrawal during an epoch takes its slice of the vault scaled down to the line where the vault is above it, using the less favourable of mark and spot, and is not topped up from the bond where the vault is below it. The line is guaranteed to those who are in at the close.

## Parameters under test

Fee tier 0.05%. Reference half-width 20%. Epoch 7 days. `tau` 900 seconds.
