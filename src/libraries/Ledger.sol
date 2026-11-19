// SPDX-License-Identifier: MIT
pragma solidity ^0.8.26;

import {IHooks} from "v4-core/src/interfaces/IHooks.sol";
import {IPoolManager} from "v4-core/src/interfaces/IPoolManager.sol";
import {StateLibrary} from "v4-core/src/libraries/StateLibrary.sol";
import {TickMath} from "v4-core/src/libraries/TickMath.sol";
import {FullMath} from "v4-core/src/libraries/FullMath.sol";
import {FixedPoint128} from "v4-core/src/libraries/FixedPoint128.sol";
import {SqrtPriceMath} from "v4-core/src/libraries/SqrtPriceMath.sol";
import {PoolKey} from "v4-core/src/types/PoolKey.sol";
import {IPlimsoll} from "../interfaces/IPlimsoll.sol";
import {Change, Changes} from "../base/Custody.sol";
import {Mark} from "./Mark.sol";
import {Vault, Slot, FEE, TICK_SPACING, GUARD, FIXED, MANAGED} from "../types/Vault.sol";

/// @notice What every part of the vault reads the same way: the pool price as the mark sees it,
/// the tokens behind the shares, and what is owed to whom.
library Ledger {
    using StateLibrary for IPoolManager;

    function key(Vault storage v) internal view returns (PoolKey memory) {
        return PoolKey(v.currency0, v.currency1, FEE, TICK_SPACING, IHooks(address(this)));
    }

    /// @notice The pool's tick and price, read no further than the positions that held a real
    /// share of the vault when it last came to rest. A price past either end reads as the end.
    /// @dev The tick is taken from the price, not from slot0: on an exact tick boundary the pool
    /// reports the tick below after a swap down and the tick itself after a swap up.
    function seen(Vault storage v) internal view returns (int24 tick, uint160 price) {
        (price,,,) = v.manager.getSlot0(v.id);
        tick = TickMath.getTickAtSqrtPrice(price);
        if (v.spanned) {
            if (tick < v.spanLower) {
                tick = v.spanLower;
                price = TickMath.getSqrtPriceAtTick(tick);
            } else if (tick >= v.spanUpper) {
                tick = v.spanUpper - 1;
                price = TickMath.getSqrtPriceAtTick(v.spanUpper);
            }
        }
    }

    /// @notice Whether a pool tick, taken at its middle as the mark takes it, is past the guard.
    function off(Vault storage v, int24 tick) internal view returns (bool) {
        int256 gap = int256(tick) * Mark.ONE + Mark.HALF - v.smoothed;
        return (gap < 0 ? -gap : gap) > int256(GUARD) * Mark.ONE;
    }

    function locked(Vault storage v) internal view returns (bool) {
        return block.timestamp + v.lock >= v.deadline;
    }

    /// @notice Both balances the vault would hold if every position were closed with the pool
    /// at this price: positions from liquidity and range, plus fees owed and idle tokens.
    function tokensAt(Vault storage v, uint160 at) internal view returns (uint256 amount0, uint256 amount1) {
        amount0 = v.idle0;
        amount1 = v.idle1;
        for (uint256 i; i < 3; ++i) {
            (uint256 a0, uint256 a1) = _slotAt(v, v.floor[i], FIXED, at);
            (uint256 b0, uint256 b1) = _slotAt(v, v.legs[i], MANAGED, at);
            amount0 += a0 + b0;
            amount1 += a1 + b1;
        }
    }

    function _slotAt(Vault storage v, Slot memory slot, bytes32 salt, uint160 at)
        private
        view
        returns (uint256 amount0, uint256 amount1)
    {
        if (slot.liquidity == 0) return (0, 0);
        uint160 a = TickMath.getSqrtPriceAtTick(slot.lower);
        uint160 b = TickMath.getSqrtPriceAtTick(slot.upper);
        if (at <= a) {
            amount0 = SqrtPriceMath.getAmount0Delta(a, b, slot.liquidity, false);
        } else if (at >= b) {
            amount1 = SqrtPriceMath.getAmount1Delta(a, b, slot.liquidity, false);
        } else {
            amount0 = SqrtPriceMath.getAmount0Delta(at, b, slot.liquidity, false);
            amount1 = SqrtPriceMath.getAmount1Delta(a, at, slot.liquidity, false);
        }
        (uint256 fees0, uint256 fees1) = _feesOwed(v, slot.lower, slot.upper, salt);
        amount0 += fees0;
        amount1 += fees1;
    }

    /// @dev Fees the pool owes one of the vault's positions and has not yet paid out.
    function _feesOwed(Vault storage v, int24 lower, int24 upper, bytes32 salt)
        private
        view
        returns (uint256 fees0, uint256 fees1)
    {
        (uint128 liquidity, uint256 last0, uint256 last1) =
            v.manager.getPositionInfo(v.id, address(this), lower, upper, salt);
        (uint256 now0, uint256 now1) = v.manager.getFeeGrowthInside(v.id, lower, upper);
        unchecked {
            fees0 = FullMath.mulDiv(now0 - last0, liquidity, FixedPoint128.Q128);
            fees1 = FullMath.mulDiv(now1 - last1, liquidity, FixedPoint128.Q128);
        }
    }

    function owe(Vault storage v, address who, uint256 amount0, uint256 amount1) internal {
        if (amount0 == 0 && amount1 == 0) return;
        v.owed0[who] += amount0;
        v.owed1[who] += amount1;
        emit IPlimsoll.Returned(who, amount0, amount1);
    }

    /// @notice Makes the changes and moves what they cost or released through the idle balances.
    function collect(Vault storage v, Change[] memory changes) internal {
        if (changes.length == 0) return;
        (int256 net0, int256 net1,,) = Changes.make(v.manager, changes);
        int256 now0 = int256(v.idle0) + net0;
        int256 now1 = int256(v.idle1) + net1;
        if (now0 < 0 || now1 < 0) revert IPlimsoll.Short();
        v.idle0 = uint256(now0);
        v.idle1 = uint256(now1);
    }
}
