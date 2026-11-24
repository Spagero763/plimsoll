# Plimsoll

A liquidity vault on Uniswap v4 whose manager owes depositors a stated line, posts a bond against it, and is only ever allowed to hold a book that bond already covers at every price.

The Plimsoll line is the mark on a ship's hull that shows how heavily it may be loaded. Here the hook draws it for a liquidity manager.

## The problem

Depositors in a managed liquidity vault hand two tokens to someone who chooses ranges. When the ranges are wrong the depositors carry the loss, and the manager is still paid, usually a share of fees or of assets. Where a manager is measured at all, it is against holding the tokens, which credits them with everything a position left alone would have earned anyway.

Replaying the Unichain ETH/USDC 0.05% pool's own swaps through this repository's model:

- liquidity left at rest across a range of 20% either side of the price broke even at a promise of 31.2 basis points a week, and no tighter book the rules accept could promise more in a world with only arbitrage flow (`model/results/seat.md`);
- in a week where the price ranged, a book 2% either side broke even at 27.9 bps a day against 7.3 at rest. In a week where the price ran up 8%, every book but the resting one lost money at a promise of nothing (`model/results/weeks.md`).

So concentration is a bet, and today the depositor is the one who covers it.

## What Plimsoll does

Depositors pool two tokens in a vault that is the hook of its own pool. A manager takes **the seat** by quoting a yield and posting a bond in token1. For each weekly epoch depositors are owed **the line**:

    line(price) = (1 + quote) * value of the vault's own tokens left at rest, at that price

"At rest" means placed across the reference range, 20% either side of the price at the open, with no swap and earning nothing. The line is a curve over prices and not a number: it falls when the market falls, exactly as the depositors' own tokens would have. What the manager is on the hook for is the difference they make.

At the close the manager keeps whatever the vault is worth above the line. The bond pays whatever it is short.

Four rules make that promise hold without trusting anyone:

1. **The bond covers every price.** After every move the hook computes the largest amount by which the line can stand above the book at any price a pool can have, from liquidity and ranges and never from spot balances, and refuses the move unless the bond covers it. A book built at a pushed price is charged in full for the push unwinding.
2. **The manager may only concentrate.** A reposition names one range inside the reference range and around the price. Nothing may be left idle, and afterwards the vault may be worth no more at any price than it was at rest plus the fees earned since. Without this a manager who simply withheld liquidity would beat the line for free.
3. **The price it is all measured at cannot be bought.** The mark is a smoothed tick of the price earlier blocks ended on, read before the first swap of a block. Nothing done and undone inside one block reaches it. It is read only across liquidity that held at least 5% of a balanced vault when the vault last came to rest, so parking the pool price out where there is no liquidity moves nothing. A tenth of every resting position is a floor no manager can move.
4. **The seat is contestable.** Anyone can bid a higher quote for the next epoch. Every bid posts the most any book could fall short, about 9.6% of capital plus the quote, so the winner is bonded whatever book they inherit. Everything about the seat freezes an hour before the deadline, and the incumbent's last word comes an hour before that.

The vault never swaps. Every move is tokens taken out of positions and put back into others.

Deposits wait in a queue and join at the close, in the vault's own proportions, so no price decides what a deposit is worth against the vault. Exits are always open, in kind. The rules in full are in [`model/SPEC.md`](model/SPEC.md), which the contracts implement and nothing else.

## One epoch

```
open                                              2h before   1h before    deadline
 |  rest()   reposition()...   bid()   requote()      |           |            |
 |  anyone   the manager       rivals  incumbent      | incumbent | everything |  close: settle,
 |                                                    |  frozen   |  frozen    |  seat, deposits,
 |  commit(), cancel(): depositors, until the lock    |           |  but exits |  strike the line
 |  exit(): always                                                             |
```

The close is accounting only. It is struck at the mark as it stood at the deadline, however late it runs, touches no liquidity and cannot fail. Any call to the vault runs it on the way in. `poke()` runs it and then brings the vault to rest.

## What a swap pays

The pool's swappers pay for one storage slot.

| | gas |
|---|---|
| swap on a pool with no hook | 73,124 |
| swap through Plimsoll, first of a block | 85,257 |
| swap through Plimsoll, later in the block | 76,742 |

The vault's own calls are heavier, since each checks a bond against every range edge: 198k to queue a deposit, 361k to exit, about a million for a reposition or a rest. All of it is in [`snapshots/PlimsollGasTest.json`](snapshots/PlimsollGasTest.json), measured from cold storage.

## How it is checked

Every rule was written in the spec and built in a Python model before it was written in Solidity. Each experiment's pass bar was written down before the run it judged ([`model/BAR.md`](model/BAR.md)), and a line that failed is listed as failed ([`model/RESULTS.md`](model/RESULTS.md)).

| what | where | result |
|---|---|---|
| The rules as a model | `model/vault.py`, `model/tests/` | 120 tests, among them one for each finding of four adversarial reviews of the rules |
| Half a year of the model on the pool's own volatility | `model/results/vault.md` | 8,194 events, 1,248 closes: bond never short, no close short, depositors on the line to -0.04 bps (s.e. 0.23) |
| Arithmetic against an integer model | `test/MarginMath.t.sol`, `test/Mark.t.sol`, `test/Placement.t.sol` | equal to the unit on 1,900 generated cases |
| The contracts on the real pool manager | `test/Plimsoll*.t.sol` | one test for each rule, none against a mock |
| The same at the scale of ether against a dollar | `test/PlimsollDollar.t.sol` | where a unit of liquidity costs thousands of token units and rounding is no longer a unit or two |
| Seven invariants, on two pools | `test/PlimsollVault.invariant.t.sol` | every token accounted for to the unit, pool liquidity equal to the books, the bond covering the book at every price after every call, exits and `poke()` never reverting, no exit leaving a remaining share backed by less. One pool is two 18-decimal tokens at a price of one; the other is sized like ether against a 6-decimal dollar |
| The contracts against the model | `model/scenarios.py`, `test/PlimsollReplay.t.sol` | 116 steps: two whole-vault scenarios, each run on both pools, 22 of the steps calls the vault must refuse. The contract lands within 11 parts in a million of the model at every step |
| Unichain's own pool manager | `test/PlimsollFork.t.sol` | a whole epoch with native ETH and USDC, opened at the live pool's price |
| One rule broken at a time | `script/mutate.py` | 60 mutants, 59 caught by a test. The survivor removes the bond check inside `rest()`, which nothing can reach: a seat is kept or taken only with a bond that already covers any book of the vault |

```sh
forge test                                                        # everything but the fork
forge test --match-contract PlimsollForkTest --fork-url https://mainnet.unichain.org
FOUNDRY_PROFILE=long forge test --match-contract Invariant       # 600 runs of 512 calls
python3 model/scenarios.py && forge test --match-contract Replay # regenerate and replay
python3 -m unittest discover -s model/tests                      # the model
python3 script/mutate.py                                          # the mutation pass
```

The fork test is what found the one bug no local test could: on ether against a 6-decimal dollar one unit of liquidity costs about two thousand units of token0, and an allowance for rounding that had been written as a count of token units refused the first move after a rest. It is now a count of liquidity.

The swap data is the pool's own log, fetched from the public endpoint by `model/fetch.py`.

## What it does not do

- **The mark is only as good as arbitrage on the pool.** With an arbitrageur every block, pushing it across a close moves a settlement by at most 2.3 bps, all of it inside the fee band. With one every 12 blocks that is 22 bps, and 114 with one every 60 (`model/results/push.md`). A vault in a pool nobody arbitrages should not be trusted.
- **A vault that never swaps can be left in one token.** A book that the price runs through ends all in one token. Such a vault has no line and no seat until the price comes back through it: 11% of closes under a manager who re-centres a 5% book, 4.5% to 8% under a vault at rest (`model/results/vault.md`).
- **Tight books are not a free lunch and the model says so.** The pre-registered test that tight books beat resting on further weeks of data failed on a trending week. In that week the bond is what pays.
- **Skill is slow to see.** Telling a given book from a manager choosing widths at random takes 16 to 190 weekly epochs (`model/results/skill.md`). The seat is won on the quote, not on a track record.
- **An uncontested seat at a quote of zero keeps the fees.** The contest is the only thing that makes a manager quote.
- **A close is struck at a mark that trails the price.** Each one is a little better or worse for the manager than a close at the price itself, zero on average. The lock exists so that nobody can act on the sign.
- **The ceiling refuses most re-centring of a tight book in a lopsided vault.** That costs such a manager 3 to 13 bps a week in the model.
- **A vault that has never rested has no liquidity in its pool, so its price costs nothing to move.** Someone willing to pay gas every block can hold it off the mark and delay the first rest. Nothing is lost and exits stay open, and one rest ends it for good, since from then on the mark is read only across the vault. Whoever opens a pool should see it through its first rest.
- **The first deposits into a new pool should come from whoever opens it**, and the vault has not been audited. The reviews it has had are listed above and were adversarial, but they are not an audit.
- **Uniswap's own router will not find the pool until the hook is allowlisted.** The hook uses `beforeSwap`, only to record the price the last block ended on, and hooks with that flag are reviewed by hand before the Labs router considers them ([Routing for hooked pools](https://support.uniswap.org/hc/en-us/articles/48291859140621-Routing-for-hooked-pools)). Nothing else about it stands in the way: the fee is fixed, the curve is untouched (no swap deltas), there is no proxy, and a swap needs no hook data. Any router given the pool key can trade against it, and Uniswap's quoter returns a quote through it.
- Tokens that take a fee on transfer or change balances by themselves are not supported.

## Related work

Managing pooled liquidity on v4 from a hook is not new, and neither is measuring the manager. LPDAO pays an elected manager a share of profit over holding. Maestro leases the right to set a pooled position's range by Harberger auction against prepaid rent. Rudder charges a performance fee over a hold benchmark at a time-weighted price, keeps an on-chain record of the excess, and bounds what its curator may do. Bonds that are cut on an outcome the pool measures exist too, for swappers and swap executors.

What I did not find in any of them is a manager whose own stake shrinks when the position they manage does worse than those same tokens left alone, with the hook refusing in advance any book the stake would not cover. That, and a benchmark that is the depositors' own tokens at rest in the same pool, which is not credited to the manager, is what this repository adds.

## The keeper

A close waits for a call. `src/keeper/Alarm.sol` lives on Reactive and asks for one on a timer, and again whenever the vault reports a close, since any call can close an epoch on its way in and the rest has to follow. `src/keeper/Keeper.sol` lives on the vault's chain, pays for the callbacks, and pokes the vault only when a close or a rest is due. Anyone else may call `poke()` too.

## Live on Unichain Sepolia

A demonstration vault: native ETH against a test dollar anyone can mint, with an epoch of one hour so that a close can be watched.

The interface: https://plimsoll-iota.vercel.app

| | network | address |
|---|---|---|
| Vault and hook | Unichain Sepolia | [`0x76f3E4C9b60A9f931cC10BEF49C8a03FC9F970a0`](https://sepolia.uniscan.xyz/address/0x76f3E4C9b60A9f931cC10BEF49C8a03FC9F970a0) |
| Test dollar | Unichain Sepolia | [`0x8B8f06724dBEee6e209D5aB18EE9134e42eB40f4`](https://sepolia.uniscan.xyz/address/0x8B8f06724dBEee6e209D5aB18EE9134e42eB40f4) |
| Keeper | Unichain Sepolia | [`0xD728Ee518cEAa6A0c3984397e9FF7522A6E9A870`](https://sepolia.uniscan.xyz/address/0xD728Ee518cEAa6A0c3984397e9FF7522A6E9A870) |
| Alarm | Reactive Lasna | [`0xC30501f471DCC9ea152F6f9707ACA4df9537A27D`](https://lasna.reactscan.net/address/0xC30501f471DCC9ea152F6f9707ACA4df9537A27D) |

A second vault uses a test ether in place of the native token, so both sides can be minted from the interface and it can be tried at any size, and its epoch is ten minutes, so a whole cycle can be watched: [`0xf72AFfb0FB6d49cE531c04958438F5105f9a70a0`](https://sepolia.uniscan.xyz/address/0xf72AFfb0FB6d49cE531c04958438F5105f9a70a0), with its keeper at [`0x6dd0830037Bf88FDD3828Ab2813246B3b95e97F1`](https://sepolia.uniscan.xyz/address/0x6dd0830037Bf88FDD3828Ab2813246B3b95e97F1). This is the one the interface opens on.

The first epoch of the first vault, with nobody calling it at its deadline:

| step | transaction |
|---|---|
| A deposit is queued | [`0xcbb72be4...`](https://sepolia.uniscan.xyz/tx/0xcbb72be43c27fe3dd5dab2b9de7344cef74c148f9ac9916764c59202734d8dc7) |
| A bid for the seat at 0.3% an epoch | [`0xef52ce2b...`](https://sepolia.uniscan.xyz/tx/0xef52ce2b1894e59795adbdb5205b04d2c0dbc8e1e454a3f3042732f636f47da8) |
| Reactive's timer reaches the keeper, nothing due, nothing done | [`0xa84450f1...`](https://sepolia.uniscan.xyz/tx/0xa84450f19f9c977321c4f3a07d77cc70cf8fddf20f04f602951079cb9a0ba8ad) |
| 90 seconds after the deadline the same path closes the epoch: the bid is seated, the deposit joins, the line is struck, the vault comes to rest | [`0x069dba1e...`](https://sepolia.uniscan.xyz/tx/0x069dba1e351722c4a3de09bec3c4d844f7937ed72cda6898640e95562b20af36) |

The last of these was sent by Reactive's relayer through its callback proxy, and used 1,223,743 gas.

## Layout

```
model/            the rules: SPEC.md, the Python model, the pass bar, results, the pool data fetcher
src/Plimsoll.sol  the hook: the swap path, the mark, the entry points
src/libraries/    Close, Deposits, Resting, Seating: what happens behind each entry point
                  Ledger, MarginMath, Mark, Placement: what they are built on
src/keeper/       the keeper and its alarm
script/           deployment, and the mutation pass
test/             everything above
```

The hook is split from its libraries because one contract was over the size limit before the seat was written. Everything a swap touches is in the hook, in one slot.

## Deploying

```sh
POOL_MANAGER=... TOKEN0=0x0000000000000000000000000000000000000000 TOKEN1=... \
SQRT_PRICE=... LEAST=10000000000 DEAD=1000000 \
forge script script/Deploy.s.sol --rpc-url $RPC --broadcast
```

The script finds an address that carries the hook's flags, deploys the libraries and the vault, and opens the pool. `LEAST` is the smallest vault a seat is ever bonded for and `DEAD` the shares the first deposits leave with nobody, both in token1.

## License

MIT
