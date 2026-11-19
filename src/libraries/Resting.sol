// SPDX-License-Identifier: MIT
pragma solidity ^0.8.26;

import {IPoolManager} from "v4-core/src/interfaces/IPoolManager.sol";
import {StateLibrary} from "v4-core/src/libraries/StateLibrary.sol";
import {TickMath} from "v4-core/src/libraries/TickMath.sol";
import {FullMath} from "v4-core/src/libraries/FullMath.sol";
import {IPlimsoll} from "../interfaces/IPlimsoll.sol";
import {Change} from "../base/Custody.sol";
import {Ledger} from "./Ledger.sol";
import {Mark} from "./Mark.sol";
import {MarginMath, Leg} from "./MarginMath.sol";
import {Placement, Placed, Tokens} from "./Placement.sol";
import {Vault, Slot, TICK_SPACING, FLOOR, BOTH, WAD, FIXED, MANAGED} from "../types/Vault.sol";

/// @notice Once an epoch, after the close and outside the lock, the vault is put to rest across
/// the new reference range, provided the pool price as the mark reads it is within the guard.
library Resting {
    using StateLibrary for IPoolManager;

    function rest(Vault storage v) external {
        if (v.rested) revert IPlimsoll.AlreadyRested();
        if (Ledger.locked(v)) revert IPlimsoll.Locked();
        (int24 tick,) = Ledger.seen(v);
        if (Ledger.off(v, tick)) revert IPlimsoll.PriceOffMark();
        _rest(v);
    }

    /// @notice Rests if it can and does nothing if it cannot.
    function attempt(Vault storage v) external {
        if (v.rested || Ledger.locked(v)) return;
        (int24 tick,) = Ledger.seen(v);
        if (!Ledger.off(v, tick)) _rest(v);
    }

    /// @dev Everything comes out, then goes back around the mark. With the pool price itself
    /// past the guard, which it can only be beyond the vault's own liquidity, nothing is placed
    /// across the range and each token rests on its own side.
    function _rest(Vault storage v) private {
        (uint160 price,,,) = v.manager.getSlot0(v.id);
        uint160 at = Mark.sqrtPrice(v.smoothed);
        bool across = !Ledger.off(v, TickMath.getTickAtSqrtPrice(price));

        Ledger.collect(v, _removals(v));
        (Placed[3] memory placed,,) = Placement.place(
            Tokens(_less(v.idle0), _less(v.idle1), v.frameLower, v.frameUpper, price, at, TICK_SPACING, across)
        );
        Change[] memory adds = new Change[](6);
        uint256 count;
        for (uint256 i; i < 3; ++i) {
            Placed memory p = placed[i];
            uint128 kept = uint128(uint256(p.liquidity) * FLOOR / 100);
            v.floor[i] = Slot(p.lower, p.upper, kept);
            v.legs[i] = Slot(p.lower, p.upper, p.liquidity - kept);
            if (kept != 0) adds[count++] = Change(p.lower, p.upper, int128(kept), FIXED);
            if (p.liquidity != kept) adds[count++] = Change(p.lower, p.upper, int128(p.liquidity - kept), MANAGED);
        }
        assembly ("memory-safe") {
            mstore(adds, count)
        }
        Ledger.collect(v, adds);
        v.rested = true;
        _reach(v, at);
        emit IPlimsoll.Rested(price, at, across);
    }

    /// @dev Putting a position in as two costs up to a unit more of each token than as one.
    function _less(uint256 amount) private pure returns (uint256) {
        return amount > 8 ? amount - 8 : 0;
    }

    function _removals(Vault storage v) private returns (Change[] memory changes) {
        changes = new Change[](6);
        uint256 count;
        for (uint256 i; i < 3; ++i) {
            Slot memory f = v.floor[i];
            Slot memory l = v.legs[i];
            if (f.liquidity != 0) {
                changes[count++] = Change(f.lower, f.upper, -int128(f.liquidity), FIXED);
                v.floor[i].liquidity = 0;
            }
            if (l.liquidity != 0) {
                changes[count++] = Change(l.lower, l.upper, -int128(l.liquidity), MANAGED);
                v.legs[i].liquidity = 0;
            }
        }
        assembly ("memory-safe") {
            mstore(changes, count)
        }
    }

    /// @dev The mark is read across the positions that hold a real share of what a balanced
    /// vault of the same value would rest. A sliver of the scarce token stretched across the
    /// range does not count: the price walks across it for nothing.
    function _reach(Vault storage v, uint160 at) private {
        (uint256 held0, uint256 held1) = Ledger.tokensAt(v, at);
        uint256 worth = MarginMath.quote(held0, at, false) + held1;
        Leg memory unit =
            Leg(uint128(WAD), TickMath.getSqrtPriceAtTick(v.frameLower), TickMath.getSqrtPriceAtTick(v.frameUpper));
        uint256 each = MarginMath.value(unit, at, true);
        if (worth == 0 || each == 0) return;
        uint256 thick = FullMath.mulDiv(worth, WAD, each) * BOTH / 100;
        bool any;
        int24 lower;
        int24 upper;
        for (uint256 i; i < 3; ++i) {
            Slot memory s = v.floor[i];
            if (s.lower == s.upper || uint256(s.liquidity) + v.legs[i].liquidity < thick) continue;
            if (!any || s.lower < lower) lower = s.lower;
            if (!any || s.upper > upper) upper = s.upper;
            any = true;
        }
        if (any) {
            v.spanned = true;
            v.spanLower = lower;
            v.spanUpper = upper;
        }
    }
}
