// SPDX-License-Identifier: MIT
pragma solidity ^0.8.26;

import {TickMath} from "v4-core/src/libraries/TickMath.sol";
import {FullMath} from "v4-core/src/libraries/FullMath.sol";
import {SqrtPriceMath} from "v4-core/src/libraries/SqrtPriceMath.sol";
import {IPlimsoll} from "../interfaces/IPlimsoll.sol";
import {Ledger} from "./Ledger.sol";
import {Mark} from "./Mark.sol";
import {MarginMath} from "./MarginMath.sol";
import {Vault, Commit, TICK_SPACING, REACH, WAD} from "../types/Vault.sol";

/// @notice The end of an epoch. Accounting only, at the mark as it stood at the deadline:
/// nothing here touches the pool.
library Close {
    int24 internal constant LOWEST = -887270;
    int24 internal constant HIGHEST = 887270;

    struct Terms {
        uint256 held0;
        uint256 held1;
        uint256 base;
        uint256 minted;
        bool first;
    }

    function run(Vault storage v) external {
        uint160 at = Mark.sqrtPrice(v.snap);
        int24 tick = int24(v.snap >> 32);
        int24 lower = _floor(tick - REACH);
        int24 upper = -_floor(-(tick + REACH));
        v.frameLower = lower < LOWEST ? LOWEST : lower;
        v.frameUpper = upper > HIGHEST ? HIGHEST : upper;
        _join(v, at);

        uint32 deadline = v.deadline;
        emit IPlimsoll.Closed(deadline, at, v.frameLower, v.frameUpper);
        v.deadline = block.timestamp - deadline > v.lock ? uint32(block.timestamp) + v.epoch : deadline + v.epoch;
        v.snapped = false;
        v.rested = false;
    }

    function holdings(Vault storage v, uint160 at) external view returns (uint256, uint256) {
        return Ledger.tokensAt(v, at);
    }

    /// @dev Deposits join in the vault's own proportions at the mark, so no price decides what
    /// a deposit is worth against the vault. What does not fit them goes back, and so does a
    /// deposit whose owner did not accept this mark.
    function _join(Vault storage v, uint160 at) private {
        uint256 n = v.queue.length;
        if (n == 0) return;
        Terms memory t = _terms(v, at);
        uint256[] memory parts = new uint256[](n);
        uint256 total;
        for (uint256 i; i < n; ++i) {
            Commit storage c = v.queue[i];
            if (at < c.lo || at > c.hi) continue;
            parts[i] = _part(c.amount0, c.amount1, t.held0, t.held1);
            total += parts[i];
        }
        t.minted = FullMath.mulDiv(t.base, total, WAD);
        bool none = t.first && t.minted <= v.dead;
        uint256 minted;
        for (uint256 i; i < n; ++i) {
            minted += _admit(v, v.queue[i], none ? 0 : parts[i], t);
        }
        delete v.queue;
        v.totalShares += minted;
    }

    /// @dev What a deposit is measured against. A vault holding nothing has no proportions of
    /// its own and takes those of a balanced position across the reference range.
    function _terms(Vault storage v, uint160 at) private view returns (Terms memory t) {
        (t.held0, t.held1) = Ledger.tokensAt(v, at);
        t.base = v.totalShares;
        t.first = t.base == 0;
        if (t.first || (t.held0 == 0 && t.held1 == 0)) {
            uint160 top = TickMath.getSqrtPriceAtTick(v.frameUpper);
            uint160 bottom = TickMath.getSqrtPriceAtTick(v.frameLower);
            t.held0 = SqrtPriceMath.getAmount0Delta(at, top, uint128(WAD), true);
            t.held1 = SqrtPriceMath.getAmount1Delta(bottom, at, uint128(WAD), true);
            t.base = MarginMath.quote(t.held0, at, false) + t.held1;
        }
    }

    /// @dev The largest multiple of the vault's tokens a deposit holds, in WAD.
    function _part(uint256 amount0, uint256 amount1, uint256 held0, uint256 held1) private pure returns (uint256 part) {
        if (held0 == 0 && held1 == 0) return 0;
        part = type(uint256).max;
        if (held0 != 0) part = FullMath.mulDiv(amount0, WAD, held0);
        if (held1 != 0) {
            uint256 by1 = FullMath.mulDiv(amount1, WAD, held1);
            if (by1 < part) part = by1;
        }
    }

    /// @return minted Shares created, those left with nobody included.
    function _admit(Vault storage v, Commit memory c, uint256 part, Terms memory t) private returns (uint256 minted) {
        minted = FullMath.mulDiv(t.base, part, WAD);
        if (minted == 0) {
            Ledger.owe(v, c.who, c.amount0, c.amount1);
            return 0;
        }
        uint256 take0 = FullMath.mulDivRoundingUp(t.held0, part, WAD);
        uint256 take1 = FullMath.mulDivRoundingUp(t.held1, part, WAD);
        if (take0 > c.amount0) take0 = c.amount0;
        if (take1 > c.amount1) take1 = c.amount1;
        uint256 shares = t.first ? minted - FullMath.mulDivRoundingUp(minted, v.dead, t.minted) : minted;
        v.idle0 += take0;
        v.idle1 += take1;
        v.sharesOf[c.who] += shares;
        Ledger.owe(v, c.who, c.amount0 - take0, c.amount1 - take1);
        emit IPlimsoll.Joined(c.who, take0, take1, shares);
    }

    function _floor(int24 tick) private pure returns (int24) {
        int24 whole = tick / TICK_SPACING;
        if (tick % TICK_SPACING < 0) --whole;
        return whole * TICK_SPACING;
    }
}
