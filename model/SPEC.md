# Rules

The contract implements exactly this. `rules.py`, `vault.py` and `fixed.py` are the reference; where they and the contract disagree the contract is wrong.

Token1 is the numeraire. `s` is a sqrt price. A position with liquidity `L` on `[sa, sb]` holds `L(1/s - 1/sb)` of token0 and `L(s - sa)` of token1 inside its range, and is worth `value(L, sa, sb, s)` in token1.

## In one paragraph

Depositors pool two tokens. A manager takes the seat by quoting a yield and posting a bond. For each epoch depositors are owed a line: what their own tokens would be worth left at rest across a wide range, plus the quoted yield. The manager places the liquidity, and may only concentrate it. At the close the manager keeps whatever the vault is worth above the line and the bond pays whatever it is short. The hook only lets the manager hold a book the bond already covers at every price.

The vault never swaps. Every move is tokens taken out of positions and put back into others.

## At rest

The reference range is the aligned range `[mark / (1 + w), mark * (1 + w)]`: the half-width as a whole number of ticks either side of the mark's own tick, 1,823 for 20%, widened to the tick spacing. Tokens are at rest when they sit in it with no swap: as much liquidity across the whole range as both tokens allow, and whatever is left over single-sided, from the edge of the price's tick interval to the end of the range on its own side. With the price outside the range a leftover would cover the whole range, and is then part of the position across it: no two positions ever share a range.

`rest()` puts the vault at rest in the new reference range. Anyone can call it, once an epoch, after the close and outside the lock. It runs only while the pool price, as the mark reads it, is within `guard` ticks of the mark, and only if the bond covers the result. The pool price is taken at the middle of its tick, the way the mark takes it.

The vault lands where its line was struck and not where the pool price happens to sit. The position across the whole range is the smaller of what the tokens allow at the pool price and at the mark, and each leftover keeps to its own side of both. Past the vault's own liquidity the pool price moves for nothing, and a vault placed around a price somebody parked there would be sold back to them. So if the pool price itself is further from the mark than the guard, which it can only be out there, nothing is placed across the range at all: each token rests on its own side of the mark until the next rest.

When the vault comes to rest, a share `floor` of each resting position is set apart. The manager cannot move it until the vault next rests.

## Mark

On the first swap of each block the hook reads the pool price before the swap runs. That is the price every earlier block ended on, and it has held for `dt` seconds since the last update. The hook folds its tick into a smoothed tick with a decay that is the same however often it is updated:

    smoothed = tick + (smoothed - tick) * (tau / (tau + 1)) ^ dt

The tick is taken from the price and not from the pool's stored tick, which differs by one on an exact boundary depending on the direction of the last swap. The mark is the sqrt price at the smoothed tick, interpolated between whole ticks. Nothing a transaction does and undoes inside one block reaches it.

Every vault call starts with the same update, so the hook always knows two prices that no transaction in the current block has touched: the mark, and the price the block opened on. The first update after a deadline also keeps the mark as it stood at the deadline, which it can compute exactly because the price it is folding in is the one that held across the deadline.

The price is read no further than the positions that held a real share of the vault when it last came to rest: at least `both` of what a balanced vault of the same value would rest. A sliver of the scarce token stretched across the range does not count, because the price walks across it for nothing. A price past either end reads as the end. With a manager seated that liquidity spans the reference range, and neither the line nor any book the manager can hold has anything outside it: above its top everything is token1 and flat, and below its bottom everything is token0, where reading the end only ever charges the manager more.

## Valuation

The vault's book is the floor, at most two positions the manager placed, the fees owed on all of them, and undeployed tokens.

    V(s) = sum over positions of value(L, sa, sb, s) + (fees0 + idle0) * s^2 + fees1 + idle1

`V` is always computed from liquidity and range, never from the token amounts a position holds at spot. Those amounts move with every swap. Pool fee growth is not read to score anything. Fees enter `V` only as tokens the pool owes the vault's own positions. Balances are tracked internally, so tokens sent straight to the hook count for nothing.

## The line

At each close the hook takes the tokens the vault would hold with the pool at the mark and places them at rest, on paper. Those positions, earning nothing, are the reference `R`. It is worth exactly what the vault is worth at the mark. With the manager's quote `q >= 0` for the epoch, depositors are owed

    F(s) = (1 + q) * R(s),    gap(s) = F(s) - V(s)

The whole line is owed from the first second of the epoch. It does not accrue.

The reference is the vault's own tokens and not an ideal balanced range, because the vault cannot be put back in balance without a swap. Against a balanced range a manager who does nothing is scored on the tokens the last week left behind.

A line is struck only for a vault that can rest at least `both` of a balanced vault's liquidity across the whole range. A vault that has been run through to one token has no line and no seat until the price comes back through it.

## Bond

The bond is held in token1. The requirement is the largest value the gap takes at any price, with the book held still and no further fees:

    requirement = max over every s of gap(s)

It is finite. Far above every range both sides are all token1 and the gap is flat. Far below, both are all token0 and the gap shrinks with the price. Between range edges the gap is a quadratic in `s`, so the maximum is on a range edge or the vertex of one piece.

A vault at rest needs the quote and nothing else. The most any book worth the same can need is what a book needs that turns into one token the moment the price leaves the mark. For a balanced vault at `q = 0` that is `(sqrt(1 + w) - 1) / 2` of capital, 4.77% at a half-width of 20%. For a vault all in token0 it is `sqrt(1 + w) - 1`, 9.5%, and that is the most for any tokens.

`bond >= requirement` is checked after every event that can raise the requirement or lower the bond: taking the seat, a reposition, a rest, a bond withdrawal. No bond is withdrawn between a close and the rest that follows it. Nothing else can. Fees only shrink the gap. An exit scales the line down with the book. A deposit joins in the vault's own proportions and only as far as the seat carries it. So the bond covers the gap at every price on every path, and a close is never short at the mark. In the contract every valuation rounds against the manager by a unit or two a position, so two readings of the same requirement can differ by that much.

The requirement is computed from liquidity and ranges, so a book built at a pushed price is charged in full for the push unwinding.

## What the manager may hold

A reposition names one range. The hook removes everything but the floor and adds it back inside one unlock, with no swap, placed the way tokens at rest are placed but inside the named range. It is accepted only if

- the vault has rested in this epoch and is not inside the lock,
- the range lies inside the reference range and contains the price, or, with the price outside the reference range, starts at the end of it nearest the price,
- nothing is left undeployed, except a token for which the reference range has no tick left on its side of the price,
- afterwards the vault is worth no more, at any price, than it was as it came to rest at the open plus the fees it has earned since,
- the bond covers the result,
- the pool price is inside the bound the caller passed.

The fourth condition is what "may only concentrate" means. Tokens held idle beat the same tokens at rest at every price, and so does any placement that provides less liquidity than the vault at rest. Without the condition a manager who withheld liquidity would need no bond, never end an epoch behind, and outbid everyone who provided it. With it, a manager gets ahead of the line only by earning fees. It is checked with the same scan as the requirement. The contract allows the moved book 64 units of liquidity a position over the ceiling, and of each token what 64 units of liquidity across the reference range can hold. That is more than its own rounding can come to whatever the two tokens' units are worth against each other, and nothing in proportion to the vault.

## Epochs and the lock

A deadline falls one epoch after the last. During the last `lock` seconds before it nothing about the vault changes except exits: no bids, no bond in or out, no deposit committed or cancelled, no reposition. The incumbent's own quote and its choice to resign freeze one lock-length earlier still, so a rival always has the last word.

A close is struck at a mark that trails the price, so each close is a little better or worse for the manager than one struck at the price itself, and the opposite for whoever joins at that open. The error is zero on average. Anyone allowed to act after seeing its sign would collect the favourable half. An hour before the deadline the sign cannot be seen.

## Close

The first vault call after a deadline closes the epoch. So does `poke()`, which anyone can call. The close is accounting only. It is struck at the mark as it stood at the deadline, it touches no liquidity and it cannot fail. In order:

1. Settle. If the vault is worth less than the line, the difference moves from the bond into the vault. If it is worth more, that share of every position, fee and idle balance is set aside for the manager and is no longer the vault's. It is paid out in kind when the vault next rests. Until then it stays inside the same positions and earns its own fees, which are split by liquidity whenever a position is touched. Either way what is left is worth exactly the line.
2. Seat. A seat posts, per unit of capital, the most any book could fall short of a line struck with its quote, plus `margin`. That is `(1 + q) * sqrt(up) * sqrt(top) / mark^2 - 1`, where `up` is the first aligned tick above the mark and `top` the top of the reference range: the line of a vault all in token0 once the price has run through it, against a book that stopped being worth more the moment the price left the mark. A quote is bonded if what it posts carries the vault as it now stands, and at least a vault of `least` size. A bonded rival takes the seat if its quote is at least `step` above the incumbent's standing quote, or if the incumbent has resigned or is not bonded. Otherwise a bonded incumbent stays at its standing quote. Otherwise the seat is empty. Every bond that did not win is released.
3. Deposits. Each deposit that accepts the mark joins in the vault's own proportions, and whatever of it does not fit them goes back. No price decides what a deposit is worth against the vault. An empty vault takes the proportions of a balanced range at the mark. With a manager seated deposits are taken, pro rata, only as far as the bond and the capital the bid named will carry, less a tenth, so that a vault filled to its room still has its manager a week later.
4. Strike. The new reference is struck at the same mark from the tokens the vault now holds, and the next deadline is one epoch after this one, or one epoch from now if the close ran more than a lock-length late.

Whoever calls the close late leaves the fees earned in between with the outgoing manager, so a keeper should call it at the deadline.

The close leaves the book where it was. The manager cannot move it until the vault has rested. `poke()` closes and then tries to rest.

With the seat empty no line applies, exits take their full slice, and all fees belong to the holders. The seat is taken only at a close.

## The seat

- A bid is a quote, a bond, and the most capital it will take in deposits. It is refused unless what it posts carries the vault as it stands with a tenth to spare. Where the vault is above its line, what it has to carry is the line. There is one standing rival, and it is displaced only by a quote at least `step` higher. A rival can add to its bond. A bid cannot be withdrawn. It wins or is released at the next close.
- What a bid has to carry is the line, which does not grow with fees paid into the vault, and does not depend on the book the incumbent is running.
- The incumbent's standing quote for the next epoch starts at the current quote and can only be raised. The incumbent can resign, which stands until the close.
- The bond can be topped up, and once the vault has rested, withdrawn down to the requirement and never below zero.
- What was set aside for a manager at a close is paid at the next rest, or at any time by `claim()`.
- A manager whose bond no longer carries the vault after paying loses the seat. Staying takes spare bond.

## Deposits and exits

Shares are a pro rata claim on every position, fee and idle balance. A share is one unit of token1 of value at the first close. The first deposits leave `dead` shares with nobody, so value paid into the vault cannot make one share swallow a later deposit, and deposits too small to leave them go back. `dead` is set per vault, large enough that what those shares hold is more than a few units of either token: a vault whose last holder has left can then still be joined in the proportions it was left in. A vault that holds nothing at all takes balanced proportions.

Deposits are committed outside the lock with the range of marks the owner will join at, can be cancelled outside the lock, and join at the next close. The range has to hold the mark when the deposit is committed and be no wider than `band`. A deposit joins in the vault's proportions at the mark, so it gives the holders nothing to lose, and the band is what keeps the depositor from paying for a mark that has moved. The queue is bounded, and when it is full a larger deposit takes the place of the smallest.

Exits are always open and in kind. An exit of a fraction `f` of the shares takes `f * k` of every position, the floor included, and of every fee and idle balance, and the line is scaled by `1 - f`:

    k = min(1, F / V at the mark, F / V at the price the block opened on)

Where the vault is above the line the excess is the manager's and stays. Where it is below, the exit takes its exact slice and nothing from the bond. `k` is never read at a price set inside the transaction, and the caller passes the least of each token it will accept. The line is guaranteed to those who are in at the close.

## What the guarantee is, and what it is not

At every close the holders' shares are worth the line at the mark, to rounding, and after every event the bond covers the largest gap at any price.

The mark is the pool's own price. Inside the resting liquidity it costs real money to move, as long as someone trades the pool back: `results/push.md`. Inside the fee band nobody does, and a price resting at one edge of the band shifts a close by up to half the fee tier of capital for a book held in one token, and by nothing for a vault at rest.

The mark trails the price, so at the true price a close can sit below the line, by about half the book's extra curvature times the variance of the price over the smoothing window: `results/level.md`. This is a level and not a rate. The next line is struck on the marked value, so whoever holds the seat next starts from it.

The vault does not chase the price. A book that is run through leaves it in one token, and it then waits, with no seat, for the price to come back.

The manager is held to what the vault was worth as it came to rest, not to how much liquidity it provides. In a vault that holds much more of one token than the other, a tight book that has traded into the scarce one can be refused a move back around the price. That costs such a manager a few bps a week and is the price of a condition that cannot be gamed.

A new pool has no price but the one somebody sets. The first deposits should be made with the pool, by whoever creates it.

The quote is set by whoever bids. With nobody bidding against it, a seat at a quote of zero keeps the fees the holders of an empty-seat vault would have had.

## Parameters

Fee tier 0.05%, tick spacing 10. Reference half-width 20%. Epoch 7 days. `tau` 900 seconds. Lock 3,600 seconds. Guard 10 ticks. Floor 10%. `both` 5%. Band 1% in sqrt price. Margin 1 bp of capital. Bid step 1 bp. Spare on a bid and on deposits 10%. Queue 32. A quote is at most 100% an epoch. `least` and `dead` are set per vault, in token1. The epoch, the lock and `tau` are fixed when a vault is deployed. The figures here are the ones every result in this repository was run with.
