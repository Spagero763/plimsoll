// SPDX-License-Identifier: MIT
pragma solidity ^0.8.26;

import {IHooks} from "v4-core/src/interfaces/IHooks.sol";
import {IPoolManager} from "v4-core/src/interfaces/IPoolManager.sol";
import {IERC20Minimal} from "v4-core/src/interfaces/external/IERC20Minimal.sol";
import {StateLibrary} from "v4-core/src/libraries/StateLibrary.sol";
import {TickMath} from "v4-core/src/libraries/TickMath.sol";
import {FullMath} from "v4-core/src/libraries/FullMath.sol";
import {FixedPoint128} from "v4-core/src/libraries/FixedPoint128.sol";
import {SqrtPriceMath} from "v4-core/src/libraries/SqrtPriceMath.sol";
import {PoolKey} from "v4-core/src/types/PoolKey.sol";
import {PoolId} from "v4-core/src/types/PoolId.sol";
import {Currency} from "v4-core/src/types/Currency.sol";
import {IPlimsoll} from "../interfaces/IPlimsoll.sol";
import {Change, Changes} from "../base/Custody.sol";
import {Mark} from "./Mark.sol";
import {MarginMath, Leg, Book} from "./MarginMath.sol";
import {
    Vault,
    Clock,
    Slot,
    FEE,
    TICK_SPACING,
    REACH,
    GUARD,
    WAD,
    MARGIN,
    SLACK,
    FIXED,
    MANAGED
} from "../types/Vault.sol";

/// @dev Fees a set of positions is owed, split between the vault and whatever closes have
/// set aside inside the same positions.
struct Fees {
    uint256 mine0;
    uint256 mine1;
    uint256 theirs0;
    uint256 theirs1;
}

/// @notice What every part of the vault reads the same way: the pool price as the mark sees it,
/// the books the bond is measured on, and what is owed to whom.
library Ledger {
    using StateLibrary for IPoolManager;

    int24 internal constant LOWEST = -887270;
    int24 internal constant HIGHEST = 887270;

    function key(Vault storage v) internal view returns (PoolKey memory) {
        return PoolKey(v.currency0, v.currency1, FEE, TICK_SPACING, IHooks(address(this)));
    }

    // prices and time

    /// @notice The pool's tick, read no further than the positions that held a real share of
    /// the vault when it last came to rest. A price past either end reads as the end.
    /// @dev The tick is taken from the price, not from slot0: on an exact tick boundary the pool
    /// reports the tick below after a swap down and the tick itself after a swap up.
    function seen(IPoolManager pool, PoolId id, Clock memory c) internal view returns (int24 tick) {
        (uint160 price,,,) = pool.getSlot0(id);
        tick = TickMath.getTickAtSqrtPrice(price);
        if (c.spanned) {
            if (tick < c.spanLower) tick = c.spanLower;
            else if (tick >= c.spanUpper) tick = c.spanUpper - 1;
        }
    }

    function seen(Vault storage v) internal view returns (int24) {
        return seen(v.pool, v.id, v.clock);
    }

    /// @notice Whether a pool tick, taken at its middle as the mark takes it, is past the guard.
    function off(Vault storage v, int24 tick) internal view returns (bool) {
        int256 gap = int256(tick) * Mark.ONE + Mark.HALF - v.clock.smoothed;
        return (gap < 0 ? -gap : gap) > int256(GUARD) * Mark.ONE;
    }

    function mark(Vault storage v) internal view returns (uint160) {
        return Mark.sqrtPrice(v.clock.smoothed);
    }

    /// @notice The price the block opened on, taken at the middle of its tick as the mark
    /// takes it.
    function openPrice(Vault storage v) internal view returns (uint160) {
        return Mark.sqrtPrice(int64(int256(v.clock.openTick) * Mark.ONE + Mark.HALF));
    }

    function locked(Vault storage v) internal view returns (bool) {
        return block.timestamp + v.lock >= v.clock.deadline;
    }

    /// @notice The incumbent's last word comes one lock-length before bids close.
    function settled(Vault storage v) internal view returns (bool) {
        return block.timestamp + 2 * uint256(v.lock) >= v.clock.deadline;
    }

    function floorTick(int24 tick) internal pure returns (int24) {
        int24 whole = tick / TICK_SPACING;
        if (tick % TICK_SPACING < 0) --whole;
        return whole * TICK_SPACING;
    }

    /// @notice The reference range around a mark's tick.
    function frame(int24 tick) internal pure returns (int24 lower, int24 upper) {
        lower = floorTick(tick - REACH);
        upper = -floorTick(-(tick + REACH));
        if (lower < LOWEST) lower = LOWEST;
        if (upper > HIGHEST) upper = HIGHEST;
    }

    // the seat's arithmetic

    /// @notice What a seat posts per unit of capital, in WAD: the most any book could fall
    /// short of a line struck at this mark with this quote, whatever tokens the vault holds.
    /// @dev The worst case is a vault all in token0 whose book turns to token1 the moment the
    /// price leaves the mark. Its line rests from the tick above the mark to the top of the
    /// range and ends worth (1 + quote) * sqrt(up) * sqrt(top) / mark^2 of what it started at.
    function rate(uint160 at, int24 tick, uint256 quote) internal pure returns (uint256) {
        (, int24 top) = frame(tick);
        int24 up = floorTick(tick) + TICK_SPACING;
        if (up > top) up = top;
        uint256 ends = FullMath.mulDivRoundingUp(
            FullMath.mulDivRoundingUp(WAD + quote, TickMath.getSqrtPriceAtTick(up), at),
            TickMath.getSqrtPriceAtTick(top),
            at
        );
        return ends > WAD + quote ? ends - WAD : quote;
    }

    /// @notice The bond a quote has to carry for this much capital. A seat is never bonded for
    /// less than a vault of the least size.
    function need(Vault storage v, uint160 at, int24 tick, uint256 quote, uint256 capital)
        internal
        view
        returns (uint256)
    {
        return FullMath.mulDivRoundingUp(rate(at, tick, quote) + MARGIN, capital < v.least ? v.least : capital, WAD);
    }

    // books

    /// @notice What the vault holds: the floor, the managed positions, idle tokens and its
    /// share of the fees those positions are owed.
    function book(Vault storage v) internal view returns (Book memory) {
        return _book(v, true);
    }

    /// @param joined Whether the floor and the managed part count as one position where they
    /// share a range. Valuing them as one is cheaper. The pool pays them out as two, each
    /// rounded down, so anything that has to match the pool to the unit keeps them apart.
    function _book(Vault storage v, bool joined) private view returns (Book memory) {
        Leg[] memory legs = new Leg[](6);
        Fees memory f;
        uint256 n;
        for (uint256 i; i < 3; ++i) {
            Slot memory fixed_ = v.floor[i];
            Slot memory moved = v.legs[i];
            uint256 both = uint256(fixed_.liquidity) + moved.liquidity;
            if (joined && fixed_.lower == moved.lower && fixed_.upper == moved.upper && both <= type(uint128).max) {
                n = _leg(legs, n, fixed_, uint128(both));
            } else {
                n = _leg(legs, n, fixed_, fixed_.liquidity);
                n = _leg(legs, n, moved, moved.liquidity);
            }
            owed(v, fixed_, v.floorAside[i], FIXED, f);
            owed(v, moved, v.legsAside[i], MANAGED, f);
        }
        assembly ("memory-safe") {
            mstore(legs, n)
        }
        return Book(legs, v.idle0 + f.mine0, v.idle1 + f.mine1);
    }

    /// @notice What closes have set aside for managers. It sits in the same positions and is
    /// counted in nothing of the vault's.
    function asideBook(Vault storage v) internal view returns (Book memory) {
        Leg[] memory legs = new Leg[](6);
        Fees memory f;
        uint256 n;
        for (uint256 i; i < 3; ++i) {
            n = _leg(legs, n, v.floor[i], v.floorAside[i]);
            n = _leg(legs, n, v.legs[i], v.legsAside[i]);
            owed(v, v.floor[i], v.floorAside[i], FIXED, f);
            owed(v, v.legs[i], v.legsAside[i], MANAGED, f);
        }
        assembly ("memory-safe") {
            mstore(legs, n)
        }
        return Book(legs, v.aside0 + f.theirs0, v.aside1 + f.theirs1);
    }

    /// @notice What depositors are owed for the epoch: their own tokens at rest, scaled up by
    /// the quote.
    function line(Vault storage v) internal view returns (Book memory) {
        Leg[] memory legs = new Leg[](3);
        uint256 n;
        for (uint256 i; i < 3; ++i) {
            n = _leg(legs, n, v.line[i], v.line[i].liquidity);
        }
        assembly ("memory-safe") {
            mstore(legs, n)
        }
        return Book(legs, 0, 0);
    }

    /// @notice The most the vault may be worth at any price after a move its manager makes:
    /// what it was as it came to rest, plus the fees it has earned since.
    /// @param held The vault's book now, for the fees it is owed and has not collected.
    function ceiling(Vault storage v, Book memory held) internal view returns (Book memory) {
        Leg[] memory legs = new Leg[](3);
        uint256 n;
        for (uint256 i; i < 3; ++i) {
            Slot memory s = v.base[i];
            if (s.liquidity == 0) continue;
            legs[n++] = Leg(
                uint128(s.liquidity + SLACK), TickMath.getSqrtPriceAtTick(s.lower), TickMath.getSqrtPriceAtTick(s.upper)
            );
        }
        assembly ("memory-safe") {
            mstore(legs, n)
        }
        (uint256 dust0, uint256 dust1) = dust(v);
        return Book(
            legs,
            v.baseIdle0 + v.earned0 + (held.held0 - v.idle0) + dust0,
            v.baseIdle1 + v.earned1 + (held.held1 - v.idle1) + dust1
        );
    }

    /// @notice What a few units of liquidity across the reference range can hold of each
    /// token: more than the rounding of a placement can leave unplaced, whatever the two
    /// tokens' units are worth against each other.
    function dust(Vault storage v) internal view returns (uint256 dust0, uint256 dust1) {
        uint160 bottom = TickMath.getSqrtPriceAtTick(v.frameLower);
        uint160 top = TickMath.getSqrtPriceAtTick(v.frameUpper);
        dust0 = SqrtPriceMath.getAmount0Delta(bottom, top, uint128(SLACK), true) + SLACK;
        dust1 = SqrtPriceMath.getAmount1Delta(bottom, top, uint128(SLACK), true) + SLACK;
    }

    function _leg(Leg[] memory legs, uint256 n, Slot memory slot, uint128 liquidity) private pure returns (uint256) {
        if (liquidity == 0) return n;
        legs[n] = Leg(liquidity, TickMath.getSqrtPriceAtTick(slot.lower), TickMath.getSqrtPriceAtTick(slot.upper));
        return n + 1;
    }

    /// @notice Both balances the vault would hold if every position were closed with the pool
    /// at this price: positions from liquidity and range, plus fees owed and idle tokens.
    function tokensAt(Vault storage v, uint160 at) internal view returns (uint256 amount0, uint256 amount1) {
        Book memory b = _book(v, false);
        amount0 = b.held0;
        amount1 = b.held1;
        for (uint256 i; i < b.legs.length; ++i) {
            Leg memory leg = b.legs[i];
            if (at <= leg.sqrtLower) {
                amount0 += SqrtPriceMath.getAmount0Delta(leg.sqrtLower, leg.sqrtUpper, leg.liquidity, false);
            } else if (at >= leg.sqrtUpper) {
                amount1 += SqrtPriceMath.getAmount1Delta(leg.sqrtLower, leg.sqrtUpper, leg.liquidity, false);
            } else {
                amount0 += SqrtPriceMath.getAmount0Delta(at, leg.sqrtUpper, leg.liquidity, false);
                amount1 += SqrtPriceMath.getAmount1Delta(leg.sqrtLower, at, leg.liquidity, false);
            }
        }
    }

    /// @notice The liquidity a vault worth this much would rest across the reference range if
    /// it held the two tokens in balance.
    function even(Vault storage v, uint160 at, uint256 worth) internal view returns (uint256) {
        Leg memory unit =
            Leg(uint128(WAD), TickMath.getSqrtPriceAtTick(v.frameLower), TickMath.getSqrtPriceAtTick(v.frameUpper));
        uint256 each = MarginMath.value(unit, at, true);
        return each == 0 ? 0 : FullMath.mulDiv(worth, WAD, each);
    }

    // fees and the pool

    /// @notice Adds the fees the pool owes one position to `f`, without collecting them.
    /// @dev The same arithmetic the pool uses when the position is next touched.
    function owed(Vault storage v, Slot memory slot, uint128 aside, bytes32 salt, Fees memory f) internal view {
        if (slot.liquidity == 0 && aside == 0) return;
        (uint128 liquidity, uint256 last0, uint256 last1) =
            v.pool.getPositionInfo(v.id, address(this), slot.lower, slot.upper, salt);
        (uint256 now0, uint256 now1) = v.pool.getFeeGrowthInside(v.id, slot.lower, slot.upper);
        uint256 fees0;
        uint256 fees1;
        unchecked {
            fees0 = FullMath.mulDiv(now0 - last0, liquidity, FixedPoint128.Q128);
            fees1 = FullMath.mulDiv(now1 - last1, liquidity, FixedPoint128.Q128);
        }
        uint256 theirs0 = aside == 0 ? 0 : FullMath.mulDiv(fees0, aside, liquidity);
        uint256 theirs1 = aside == 0 ? 0 : FullMath.mulDiv(fees1, aside, liquidity);
        f.theirs0 += theirs0;
        f.theirs1 += theirs1;
        f.mine0 += fees0 - theirs0;
        f.mine1 += fees1 - theirs1;
    }

    /// @notice Makes changes to the vault's own liquidity. `f` is what the touched positions
    /// were owed: the vault's part counts as earned, the part set aside goes to its pot, and
    /// everything else the changes cost or released moves through the idle balances.
    function change(Vault storage v, Change[] memory changes, Fees memory f)
        internal
        returns (int256 net0, int256 net1)
    {
        if (changes.length == 0) return (0, 0);
        (net0, net1,,) = Changes.make(v.pool, changes);
        v.earned0 += f.mine0;
        v.earned1 += f.mine1;
        v.aside0 += f.theirs0;
        v.aside1 += f.theirs1;
        int256 now0 = int256(v.idle0) + net0 - int256(f.theirs0);
        int256 now1 = int256(v.idle1) + net1 - int256(f.theirs1);
        if (now0 < 0 || now1 < 0) revert IPlimsoll.Short();
        v.idle0 = uint256(now0);
        v.idle1 = uint256(now1);
    }

    /// @notice Closes whatever was set aside and credits it, in kind, to the managers it was
    /// set aside for.
    /// @dev The list grows by at most one name a close and anyone can empty it.
    function release(Vault storage v) internal {
        uint256 n = v.cutOwners.length;
        if (n == 0) return;
        Change[] memory changes = new Change[](6);
        Fees memory f;
        uint256 count;
        for (uint256 i; i < 3; ++i) {
            count = _free(v, changes, count, v.floor[i], v.floorAside[i], FIXED, f);
            count = _free(v, changes, count, v.legs[i], v.legsAside[i], MANAGED, f);
            v.floorAside[i] = 0;
            v.legsAside[i] = 0;
        }
        uint256 out0 = v.aside0;
        uint256 out1 = v.aside1;
        v.aside0 = 0;
        v.aside1 = 0;
        if (count != 0) {
            assembly ("memory-safe") {
                mstore(changes, count)
            }
            (int256 net0, int256 net1,,) = Changes.make(v.pool, changes);
            out0 += uint256(net0) - f.mine0;
            out1 += uint256(net1) - f.mine1;
            v.earned0 += f.mine0;
            v.earned1 += f.mine1;
            v.idle0 += f.mine0;
            v.idle1 += f.mine1;
        }
        uint256 paid0;
        uint256 paid1;
        for (uint256 i; i < n; ++i) {
            address who = v.cutOwners[i];
            uint256 part0 = FullMath.mulDiv(out0, v.cutOf[who], WAD);
            uint256 part1 = FullMath.mulDiv(out1, v.cutOf[who], WAD);
            delete v.cutOf[who];
            owe(v, who, part0, part1);
            paid0 += part0;
            paid1 += part1;
        }
        delete v.cutOwners;
        v.idle0 += out0 - paid0;
        v.idle1 += out1 - paid1;
    }

    function _free(
        Vault storage v,
        Change[] memory changes,
        uint256 count,
        Slot memory slot,
        uint128 aside,
        bytes32 salt,
        Fees memory f
    ) private view returns (uint256) {
        if (aside == 0) return count;
        owed(v, slot, aside, salt, f);
        changes[count] = Change(slot.lower, slot.upper, -int128(aside), salt);
        return count + 1;
    }

    // tokens

    function owe(Vault storage v, address who, uint256 amount0, uint256 amount1) internal {
        if (amount0 == 0 && amount1 == 0) return;
        v.owed0[who] += amount0;
        v.owed1[who] += amount1;
        emit IPlimsoll.Returned(who, amount0, amount1);
    }

    function pull(Currency currency, uint256 amount) internal {
        if (amount == 0 || currency.isAddressZero()) return;
        (bool ok, bytes memory data) = Currency.unwrap(currency)
            .call(abi.encodeCall(IERC20Minimal.transferFrom, (msg.sender, address(this), amount)));
        if (!ok || (data.length != 0 && !abi.decode(data, (bool)))) revert IPlimsoll.TransferFailed();
    }
}
