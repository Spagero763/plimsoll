# Rules

The contract implements exactly this. `rules.py`, `vault.py` and `fixed.py` are the reference; where they and the contract disagree the contract is wrong.

Token1 is the numeraire. `s` is a sqrt price. A position with liquidity `L` on `[sa, sb]` holds `L(1/s - 1/sb)` of token0 and `L(s - sa)` of token1 inside its range, and is worth `value(L, sa, sb, s)` in token1.

## In one paragraph

Depositors pool two tokens. A manager takes the seat by quoting a yield and posting a bond. For each epoch depositors are owed a line: what their own tokens would be worth left at rest across a wide range, plus the quoted yield. The manager places the liquidity, and may only concentrate it. At the close the manager keeps whatever the vault is worth above the line and the bond pays whatever it is short. The hook only lets the manager hold a book the bond already covers at every price.

## At rest

The reference range is the aligned range `[mark / (1 + w), mark * (1 + w)]`. Tokens are at rest when they sit in it with no swap: as much liquidity across the whole range as both tokens allow, and whatever one token is left over in a second position, single-sided, from the edge of the price's tick interval to the end of the range on its own side.

`rest()` puts the vault at rest. Anyone can call it, twice an epoch: once after a close, into the new reference range, and once inside the lock, back from wherever the manager had the book. It runs only while the pool price is within `guard` ticks of the mark, and only if the bond covers the result.

When the vault comes to rest, a share `floor` of each resting position is set apart. The manager cannot move it until the vault next rests.

## Mark

On the first swap of each block the hook reads the pool price before the swap runs. That is the price every earlier block ended on, and it has held for `dt` seconds since the last update. The hook folds its tick into a smoothed tick with a decay that is the same however often it is updated:

    smoothed = tick + (smoothed - tick) * (tau / (tau + 1)) ^ dt

The tick is taken from the price and not from the pool's stored tick, which differs by one on an exact boundary depending on the direction of the last swap. The mark is the sqrt price at the smoothed tick, interpolated between whole ticks. Nothing a transaction does and undoes inside one block reaches it.

Every vault call starts with the same update, so the hook always knows two prices that no transaction in the current block has touched: the mark, and the price the block opened on. The first update after a deadline also keeps the mark as it stood at the deadline, which it can compute exactly because the price it is folding in is the one that held across the deadline.

Where a pool has no liquidity its price moves for nothing, and nobody can profit by moving it back. So the price is read no further than the liquidity the hook itself keeps in place. While at least a `floor` share of a balanced vault's liquidity rests across the whole reference range, that is the reference range. Otherwise it is the range of the one-sided position. A price past either end reads as that end. Neither the line nor any book the manager can hold has anything out there: above its top everything is token1 and flat, and below its bottom everything is token0, where reading the end only ever charges the manager more.

## Valuation

The vault's book is the floor, at most two positions the manager placed, the fees owed on all of them, and undeployed tokens.

    V(s) = sum over positions of value(L, sa, sb, s) + (fees0 + idle0) * s^2 + fees1 + idle1

`V` is always computed from liquidity and range, never from the token amounts a position holds at spot. Those amounts move with every swap. Pool fee growth is not read to score anything. Fees enter `V` only as tokens the pool owes the vault's own positions. Balances are tracked internally, so tokens sent straight to the hook count for nothing.

## The line

At each close the hook takes the tokens the vault would hold with the pool at the mark and places them at rest, on paper. Those one or two positions, earning nothing, are the reference `R`. It is worth exactly what the vault is worth at the mark. With the manager's quote `q >= 0` for the epoch, depositors are owed

    F(s) = (1 + q) * R(s),    gap(s) = F(s) - V(s)

The whole line is owed from the first second of the epoch. It does not accrue.

The reference is the vault's own tokens and not an ideal balanced range, because the vault cannot be put back in balance without a swap. Against a balanced range a manager who does nothing is scored on the tokens the last week left behind.

## Bond

The bond is held in token1. The requirement is the largest value the gap takes at any price, with the book held still and no further fees:

    requirement = max over every s of gap(s)

It is finite. Far above every range both sides are all token1 and the gap is flat. Far below, both are all token0 and the gap shrinks with the price. Between range edges the gap is a quadratic in `s`, so the maximum is on a range edge or the vertex of one piece.

A vault at rest needs the quote and nothing else: `q * R(top)`. The most any book worth the same can need is what a book needs that turns into one token the moment the price leaves the mark. For a balanced vault at `q = 0` that is `(sqrt(1 + w) - 1) / 2` of capital, 4.77% at a half-width of 20%, and for a vault all in token0 it is `sqrt(1 + w) - 1`, 9.5%.

`bond >= requirement` is checked after every event that can raise the requirement or lower the bond: taking the seat, a reposition, a rest, a bond withdrawal. Nothing else can. Fees only shrink the gap. An exit scales the line down with the book. A deposit is accepted only while the bond covers the vault with it. So the bond covers the gap at every price on every path, and a close is never short at the mark.

The requirement is computed from liquidity and ranges, so a book built at a pushed price is charged in full for the push unwinding.

## What the manager may hold

A reposition names one range. The hook removes everything but the floor and adds it back inside one unlock, with no swap, placed the way tokens at rest are placed but inside the named range. The range is accepted only if

- the vault has rested in this epoch,
- it lies inside the reference range,
- it contains the price, or, with the price outside the reference range, it starts at the end of the reference range nearest the price,
- nothing is left undeployed, except a token for which the reference range has no tick left on its side of the price,
- the bond covers the result,
- the pool price is inside the bound the caller passed,
- the vault is not inside the lock.

The manager may only concentrate. Without this the line is worth nothing: holding tokens idle beats the same tokens at rest at every price, so an idle manager would need no bond, never end an epoch behind, and outbid everyone who provides liquidity. With it, a vault at rest is the only book that needs nothing beyond the quote, and no accepted book is ahead of the line at any price. A manager gets ahead of the line by earning fees.

## Epochs and the lock

Deadlines sit on a fixed grid one epoch apart. During the last `lock` seconds before a deadline nothing about the vault changes except exits and the one rest: no bids, no change of quote, no resignation, no bond in or out, no deposit committed or cancelled, no reposition.

A close is struck at a mark that trails the price, so each close is a little better or worse for the manager than one struck at the price itself, and the opposite for whoever joins at that open. The error is zero on average. Anyone allowed to act after seeing its sign would collect the favourable half. An hour before the deadline the sign cannot be seen. A vault brought to rest inside the lock also closes on a book whose value hardly depends on where in that hour the mark sits.

## Close

The first vault call after a deadline closes the epoch. So does `poke()`, which anyone can call. The close is accounting only. It is struck at the mark as it stood at the deadline, it touches no liquidity, it cannot fail, and it comes out the same whenever it runs. In order:

1. Settle. If the vault is worth less than the line, the difference moves from the bond into the vault. If it is worth more, the manager is issued `S * (V - F) / F` new shares, which leaves the other holders with exactly the line.
2. Seat. A quote is bonded if its bond covers the book as it stands against the line that quote would strike, and covers the same tokens at rest, plus `margin` times the vault's value. The margin is for the rest, which runs at a pool price a little off the mark. The bond is never taken as enough for less than a vault of `least` size at rest, so an empty vault cannot be held for nothing. A bonded rival takes the seat if its quote is above the incumbent's standing quote, or if the incumbent has resigned or is not bonded. Otherwise a bonded incumbent stays at its standing quote. Otherwise the seat is empty. Every bond that did not win is released.
3. Deposits. Committed deposits are valued at the same mark and join at the vault's value per share. With a manager seated they are accepted as far as the bond stays enough for the vault with them in it, pro rata, and the rest is returned.
4. Strike. The new reference is struck at the same mark from the tokens the vault now holds, and the next deadline is the next point on the grid.

The close leaves the book where it was. The manager cannot move it until the vault has rested in the new reference range. `poke()` closes and then tries to rest.

With the seat empty no line applies, exits take their full slice, and all fees belong to the holders. The seat is taken only at a close.

## The seat

- A bid is a quote and a bond. It is refused unless it is bonded for the vault as it stands with a tenth to spare. There is one standing rival. A new bid replaces it by quoting at least `step` more, or at any quote once the rival no longer covers the vault with that spare. A bid cannot be withdrawn. It wins or is released at the next close.
- The incumbent's standing quote for the next epoch starts at the current quote and can only be raised. The incumbent can resign, which stands until the close.
- The bond can be topped up, and withdrawn down to the requirement.
- A manager bonded at exactly the minimum loses the seat once the bond has paid anything. Staying takes spare bond.

## Deposits and exits

Shares are a pro rata claim on every position, fee and idle balance. The first deposit leaves 1,000 shares with nobody, so value paid into the vault cannot make one share swallow a later deposit.

Deposits are committed outside the lock, can be cancelled outside the lock, and join at the next close.

Exits are always open and in kind. An exit of a fraction `f` of the shares takes `f * k` of every position, the floor included, and of every fee and idle balance, and the line is scaled by `1 - f`:

    k = min(1, F / V at the mark, F / V at the price the block opened on)

Where the vault is above the line the excess is the manager's and stays. Where it is below, the exit takes its exact slice and nothing from the bond. `k` is never read at a price set inside the transaction, and the caller passes the least of each token it will accept. The line is guaranteed to those who are in at the close.

## What the guarantee is

At every close the holders' shares are worth the line at the mark, to rounding, and after every event the bond covers the largest gap at any price.

The mark is the pool's own price. Inside the resting liquidity it costs real money to move, as long as someone trades the pool back: `results/push.md`. Inside the fee band nobody does, and a price resting at one edge of the band shifts a close by up to half the fee tier of capital for a book held in one token, and by nothing for a vault at rest.

The mark trails the price, so at the true price a close can sit below the line. For a vault at rest it does not. For a tighter book carried through the close it does, by about half the book's extra curvature times the variance of the price over the smoothing window: `results/level.md`. This is a level and not a rate. The next line is struck on the marked value, so whoever holds the seat next starts from it and owes the line again at the following mark.

## Parameters

Fee tier 0.05%, tick spacing 10. Reference half-width 20%. Epoch 7 days. `tau` 900 seconds. Lock 3,600 seconds. Guard 50 ticks. Floor 10%. Margin 50 bps of capital. Bid step 1 bp. Spare on a bid 10%. `least` is set per vault.
