"""Breaks one rule at a time in a copy of the contracts and checks that a test notices.
Run from the repository root: python3 script/mutate.py [name filter]
A mutant that every test passes is printed as SURVIVED and has to be explained or caught."""
import pathlib
import re
import shutil
import subprocess
import sys

ROOT = pathlib.Path(__file__).resolve().parent.parent
WORK = ROOT.parent / (ROOT.name + "-mutants")
LOCKED = "if (Ledger.locked(v)) revert IPlimsoll.Locked();"
SETTLED = "if (Ledger.settled(v)) revert IPlimsoll.TooLate();"
RESTED = "if (!v.rested) revert IPlimsoll.NotRested();"

# name, file under src/, text to find, replacement, which occurrence
MUTANTS = [
    ("mark read a hundred times further from the pool before a rest", "libraries/Ledger.sol", "> int256(GUARD) * Mark.ONE", "> 100 * int256(GUARD) * Mark.ONE", 1),
    ("no margin over what a seat posts", "libraries/Ledger.sol", "rate(at, tick, quote) + MARGIN, capital", "rate(at, tick, quote), capital", 1),
    ("a seat bonded for less than the least vault", "libraries/Ledger.sol", "capital < v.least ? v.least : capital", "capital", 1),
    ("mark read past the bottom of the resting liquidity", "libraries/Ledger.sol", "if (tick < c.spanLower) tick = c.spanLower;", "if (false) tick = c.spanLower;", 1),
    ("what was set aside earns nothing", "libraries/Ledger.sol", "uint256 theirs1 = aside == 0 ? 0 : FullMath.mulDiv(fees1, aside, liquidity);", "uint256 theirs1 = 0;", 1),
    ("what was set aside is never paid out", "libraries/Ledger.sol", "out0 += uint256(net0) - f.mine0;", "out0 += 0;", 1),
    ("ceiling forgets the fees earned", "libraries/Ledger.sol", "v.baseIdle1 + v.earned1 + (held.held1 - v.idle1) + dust1", "v.baseIdle1 + dust1", 1),
    ("bond not charged at the close", "libraries/Close.sol", "v.seat.bond -= paid;", "", 1),
    ("set-aside share measured on the wrong base", "libraries/Close.sol", "FullMath.mulDiv(kept, WAD, worth);", "FullMath.mulDiv(kept, WAD, worth + kept);", 1),
    ("resignation ignored", "libraries/Close.sol", "!s.resigned && ", "", 1),
    ("rival wins without beating the incumbent by a step", "libraries/Close.sol", "r.quote < uint256(s.standing) + STEP", "r.quote < uint256(s.standing)", 1),
    ("rival seated without being bonded", "libraries/Close.sol", "r.bond >= Ledger.need(v, at, tick, r.quote, worth)", "true", 1),
    ("one-token vault given a seat", "libraries/Close.sol", "bool fit = _seatable(v, at);", "bool fit = true;", 1),
    ("capital the bid named ignored", "libraries/Close.sol", "if (v.seat.most < carried) carried = v.seat.most;", "", 1),
    ("deposits filled to the last unit the bond carries", "libraries/Close.sol", "room = FullMath.mulDiv(carried, 100, 100 + SPARE);", "room = carried;", 1),
    ("no shares left with nobody", "libraries/Close.sol", "minted - FullMath.mulDivRoundingUp(minted, v.dead, t.minted)", "minted", 1),
    ("deposit joins outside its band", "libraries/Close.sol", "if (at < c.lo || at > c.hi) continue;", "", 1),
    ("late close keeps the old calendar", "libraries/Close.sol", "block.timestamp - deadline > v.lock ?", "false ?", 1),
    ("line struck without the quote", "libraries/Close.sol", "uint256 scale = WAD + v.seat.quote;", "uint256 scale = WAD;", 1),
    ("deposit committed inside the lock", "libraries/Deposits.sol", LOCKED, "", 1),
    ("deposit cancelled inside the lock", "libraries/Deposits.sol", LOCKED, "", 2),
    ("band of any width", "libraries/Deposits.sol", "uint256(hi) * 100 > uint256(lo) * 101 || ", "", 1),
    ("exit takes its slice of the excess", "libraries/Deposits.sol", "if (ratio < k) k = ratio;", "", 1),
    ("line not scaled down by an exit", "libraries/Deposits.sol", "v.line[i].liquidity = uint128(FullMath.mulDiv(v.line[i].liquidity, supply - shares, supply));", "", 1),
    ("full queue gives way to a smaller deposit", "libraries/Deposits.sol", "_worth(out, at) >= _worth(c, at)", "_worth(out, at) < _worth(c, at)", 1),
    ("leaver takes all the fees collected", "libraries/Deposits.sol", "FullMath.mulDiv(had0 + f.mine0, num, den);", "f.mine0;", 1),
    ("rest inside the lock", "libraries/Resting.sol", LOCKED, "", 1),
    ("rest with the pool price off the mark", "libraries/Resting.sol", "if (Ledger.off(v, tick)) revert IPlimsoll.PriceOffMark();", "", 1),
    ("rest without the bond covering it", "libraries/Resting.sol", "if (!plan.covered) revert IPlimsoll.BondShort();", "", 1),
    ("position across the range past the guard", "libraries/Resting.sol", "plan.across = !Ledger.off(v, TickMath.getTickAtSqrtPrice(plan.price));", "plan.across = true;", 1),
    ("no floor", "libraries/Resting.sol", "* FLOOR / 100", "* 0 / 100", 1),
    ("mark read across a sliver", "libraries/Resting.sol", "* BOTH / 100", "* BOTH / 100_000", 1),
    ("bid needs nothing to spare", "libraries/Seating.sol", "stake + stake * SPARE / 100", "stake", 1),
    ("standing bid displaced by an equal quote", "libraries/Seating.sol", "if (quote < uint256(rival.quote) + STEP) revert IPlimsoll.Outbid();", "", 1),
    ("manager bids against itself", "libraries/Seating.sol", "msg.sender == v.seat.holder || ", "", 1),
    ("bid inside the lock", "libraries/Seating.sol", LOCKED, "", 1),
    ("bid raised inside the lock", "libraries/Seating.sol", LOCKED, "", 2),
    ("bond added inside the lock", "libraries/Seating.sol", LOCKED, "", 3),
    ("bond withdrawn inside the lock", "libraries/Seating.sol", LOCKED, "", 4),
    ("move inside the lock", "libraries/Seating.sol", LOCKED, "", 5),
    ("requote after bids are settled", "libraries/Seating.sol", SETTLED, "", 1),
    ("resignation after bids are settled", "libraries/Seating.sol", SETTLED, "", 2),
    ("quote lowered", "libraries/Seating.sol", "quote < v.seat.standing || ", "", 1),
    ("bond out before the vault has rested", "libraries/Seating.sol", RESTED, "", 1),
    ("move before the vault has rested", "libraries/Seating.sol", RESTED, "", 2),
    ("bond out below the requirement", "libraries/Seating.sol", "if (int256(bond - amount) < required) revert IPlimsoll.BondShort();", "", 1),
    ("move that leaves the vault ahead", "libraries/Seating.sol", "if (MarginMath.requirement(held, Ledger.ceiling(v, held)) > 0) revert IPlimsoll.Ahead();", "", 1),
    ("move the bond does not cover", "libraries/Seating.sol", "if (int256(v.seat.bond) < MarginMath.requirement(Ledger.line(v), held)) revert IPlimsoll.BondShort();", "", 1),
    ("move that leaves a token idle", "libraries/Seating.sol", "_nothingIdle(v, held, lower, upper, price);", "", 1),
    ("range away from the price", "libraries/Seating.sol", "return TickMath.getSqrtPriceAtTick(lower) <= price && price < TickMath.getSqrtPriceAtTick(upper);", "return true;", 1),
    ("move outside the price bound", "libraries/Seating.sol", "if (price < minPrice || price > maxPrice) revert IPlimsoll.PriceOutOfBounds();", "", 1),
    ("close struck at the mark when it runs", "Plimsoll.sol", "v.snap = Mark.peek(m, tick, c.deadline, c.tau);", "v.snap = Mark.peek(m, tick, uint32(block.timestamp), c.tau);", 1),
    ("donations accepted", "Plimsoll.sol", "revert DonationsRefused();", "return IHooks.beforeDonate.selector;", 1),
    ("vault calls do not update the mark", "Plimsoll.sol", "if (v.clock.time != block.timestamp) _observe(v.id);", "", 1),
    ("swaps do not update the mark", "Plimsoll.sol", "if (v.clock.time != block.timestamp) _observe(key.toId());", "", 1),
    ("second pool bound to the hook", "Plimsoll.sol", "if (PoolId.unwrap(v.id) != 0) revert PoolAlreadyBound();", "", 1),
    ("half a tick dropped from the mark", "libraries/Mark.sol", "int256 target = int256(tick) * ONE + HALF;", "int256 target = int256(tick) * ONE;", 1),
    ("rest sized at the pool price alone", "libraries/Placement.sol", "if (there < liquidity) liquidity = there;", "", 1),
    ("settlement not capped at the bond", "libraries/MarginMath.sol", "return uint256(owed) < bond ? uint256(owed) : bond;", "return uint256(owed);", 1),
    ("anyone drives the pool callback", "base/Custody.sol", "if (msg.sender != address(manager)) revert OnlyThePool();", "", 1),
]


def replace_nth(text, old, new, n):
    at = -1
    for _ in range(n):
        at = text.find(old, at + 1)
        if at < 0:
            return None
    return text[:at] + new + text[at + len(old):]


def main():
    only = sys.argv[1] if len(sys.argv) > 1 else ""
    # a frozen copy, so the repository can change while this runs
    shutil.rmtree(WORK, ignore_errors=True)
    shutil.copytree(ROOT, WORK, symlinks=True, ignore=shutil.ignore_patterns("model", ".git", "out", "cache"))
    shutil.copytree(WORK / "src", WORK / "pristine")
    survived, broken = [], []
    for name, path, old, new, n in MUTANTS:
        if only not in name:
            continue
        shutil.rmtree(WORK / "src")
        shutil.copytree(WORK / "pristine", WORK / "src")
        target = WORK / "src" / path
        text = replace_nth(target.read_text(), old, new, n)
        if text is None:
            broken.append(name)
            print(f"NOT FOUND  {name}", flush=True)
            continue
        target.write_text(text)
        run = subprocess.run(
            ["forge", "test", "--no-match-contract", "Invariant|Fork|Gas", "--no-match-test", "testFuzz"],
            cwd=WORK, capture_output=True, text=True,
        )
        out = run.stdout + run.stderr
        failed = re.findall(r"\[FAIL[^\]]*\] (\w+)", out)
        if "Compiler run failed" in out or "Error (" in out:
            broken.append(name)
            print(f"NO BUILD   {name}", flush=True)
        elif failed:
            print(f"caught     {name}  ({len(set(failed))} tests, first {failed[0]})", flush=True)
        else:
            survived.append(name)
            print(f"SURVIVED   {name}", flush=True)
    print(f"\n{len(MUTANTS)} mutants, {len(survived)} survived, {len(broken)} not run")
    for name in survived:
        print("  survived:", name)
    for name in broken:
        print("  not run:", name)


if __name__ == "__main__":
    main()
