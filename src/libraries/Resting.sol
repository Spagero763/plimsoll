// SPDX-License-Identifier: MIT
pragma solidity ^0.8.26;

import {IPoolManager} from "v4-core/src/interfaces/IPoolManager.sol";
import {StateLibrary} from "v4-core/src/libraries/StateLibrary.sol";
import {TickMath} from "v4-core/src/libraries/TickMath.sol";
import {IPlimsoll} from "../interfaces/IPlimsoll.sol";
import {Change} from "../base/Custody.sol";
import {Ledger, Fees} from "./Ledger.sol";
import {MarginMath, Leg, Book} from "./MarginMath.sol";
import {Placement, Placed, Tokens} from "./Placement.sol";
import {Vault, Slot, TICK_SPACING, FLOOR, BOTH, FIXED, MANAGED} from "../types/Vault.sol";

/// @notice Once an epoch, after the close and outside the lock, the vault is put to rest across
/// the new reference range, provided the pool price as the mark reads it is within the guard
/// and the bond covers the result.
library Resting {
    using StateLibrary for IPoolManager;

    struct Plan {
        Placed[3] placed;
        uint256 left0;
        uint256 left1;
        uint160 price;
        uint160 at;
        bool across;
        bool covered;
    }

    function rest(Vault storage v) external {
        if (v.rested) revert IPlimsoll.AlreadyRested();
        if (Ledger.locked(v)) revert IPlimsoll.Locked();
        int24 tick = Ledger.seen(v);
        if (Ledger.off(v, tick)) revert IPlimsoll.PriceOffMark();
        Plan memory plan = _plan(v);
        if (!plan.covered) revert IPlimsoll.BondShort();
        _rest(v, plan);
    }

    /// @notice Rests if it can and does nothing if it cannot.
    function attempt(Vault storage v) external {
        if (v.rested || Ledger.locked(v)) return;
        int24 tick = Ledger.seen(v);
        if (Ledger.off(v, tick)) return;
        Plan memory plan = _plan(v);
        if (plan.covered) _rest(v, plan);
    }

    /// @dev Where everything will land, worked out before anything moves. With the pool price
    /// itself past the guard, which it can only be beyond the vault's own liquidity, nothing
    /// is placed across the range and each token rests on its own side of the mark.
    function _plan(Vault storage v) private view returns (Plan memory plan) {
        (plan.price,,,) = v.pool.getSlot0(v.id);
        plan.at = Ledger.mark(v);
        plan.across = !Ledger.off(v, TickMath.getTickAtSqrtPrice(plan.price));
        (uint256 held0, uint256 held1) = Ledger.tokensAt(v, plan.price);
        (plan.placed, plan.left0, plan.left1) = Placement.place(
            Tokens(
                _less(held0), _less(held1), v.frameLower, v.frameUpper, plan.price, plan.at, TICK_SPACING, plan.across
            )
        );
        plan.covered = v.seat.holder == address(0) || _covered(v, plan);
    }

    function _covered(Vault storage v, Plan memory plan) private view returns (bool) {
        Leg[] memory legs = new Leg[](3);
        uint256 n;
        for (uint256 i; i < 3; ++i) {
            Placed memory p = plan.placed[i];
            if (p.liquidity == 0) continue;
            legs[n++] = Leg(p.liquidity, TickMath.getSqrtPriceAtTick(p.lower), TickMath.getSqrtPriceAtTick(p.upper));
        }
        assembly ("memory-safe") {
            mstore(legs, n)
        }
        return int256(v.seat.bond) >= MarginMath.requirement(Ledger.line(v), Book(legs, plan.left0, plan.left1));
    }

    /// @dev What was set aside is paid out first. Then everything comes out and goes back
    /// around the mark, and a share of every position that lands becomes the floor.
    function _rest(Vault storage v, Plan memory plan) private {
        Ledger.release(v);
        _clear(v);
        Change[] memory adds = new Change[](6);
        Fees memory none;
        uint256 count;
        for (uint256 i; i < 3; ++i) {
            Placed memory p = plan.placed[i];
            uint128 kept = uint128(uint256(p.liquidity) * FLOOR / 100);
            v.floor[i] = Slot(p.lower, p.upper, kept);
            v.legs[i] = Slot(p.lower, p.upper, p.liquidity - kept);
            v.base[i] = Slot(p.lower, p.upper, p.liquidity);
            if (kept != 0) adds[count++] = Change(p.lower, p.upper, int128(kept), FIXED);
            if (p.liquidity != kept) adds[count++] = Change(p.lower, p.upper, int128(p.liquidity - kept), MANAGED);
        }
        assembly ("memory-safe") {
            mstore(adds, count)
        }
        Ledger.change(v, adds, none);
        v.baseIdle0 = v.idle0;
        v.baseIdle1 = v.idle1;
        v.earned0 = 0;
        v.earned1 = 0;
        v.rested = true;
        _reach(v, plan.at);
        emit IPlimsoll.Rested(plan.price, plan.at, plan.across);
    }

    /// @dev Putting a position in as two costs up to a unit more of each token than as one.
    function _less(uint256 amount) private pure returns (uint256) {
        return amount > 8 ? amount - 8 : 0;
    }

    function _clear(Vault storage v) private {
        Change[] memory changes = new Change[](6);
        Fees memory f;
        uint256 count;
        for (uint256 i; i < 3; ++i) {
            Slot memory s = v.floor[i];
            if (s.liquidity != 0) {
                Ledger.owed(v, s, 0, FIXED, f);
                changes[count++] = Change(s.lower, s.upper, -int128(s.liquidity), FIXED);
            }
            s = v.legs[i];
            if (s.liquidity != 0) {
                Ledger.owed(v, s, 0, MANAGED, f);
                changes[count++] = Change(s.lower, s.upper, -int128(s.liquidity), MANAGED);
            }
        }
        assembly ("memory-safe") {
            mstore(changes, count)
        }
        Ledger.change(v, changes, f);
    }

    /// @dev The mark is read across the positions that hold a real share of what a balanced
    /// vault of the same value would rest. A sliver of the scarce token stretched across the
    /// range does not count: the price walks across it for nothing.
    function _reach(Vault storage v, uint160 at) private {
        (uint256 held0, uint256 held1) = Ledger.tokensAt(v, at);
        uint256 thick = Ledger.even(v, at, MarginMath.quote(held0, at, false) + held1) * BOTH / 100;
        if (thick == 0) return;
        bool any;
        int24 lower;
        int24 upper;
        for (uint256 i; i < 3; ++i) {
            Slot memory s = v.base[i];
            if (s.liquidity < thick) continue;
            if (!any || s.lower < lower) lower = s.lower;
            if (!any || s.upper > upper) upper = s.upper;
            any = true;
        }
        if (any) {
            v.clock.spanned = true;
            v.clock.spanLower = lower;
            v.clock.spanUpper = upper;
        }
    }
}
