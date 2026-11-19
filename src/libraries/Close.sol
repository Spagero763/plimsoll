// SPDX-License-Identifier: MIT
pragma solidity ^0.8.26;

import {TickMath} from "v4-core/src/libraries/TickMath.sol";
import {FullMath} from "v4-core/src/libraries/FullMath.sol";
import {SqrtPriceMath} from "v4-core/src/libraries/SqrtPriceMath.sol";
import {IPlimsoll} from "../interfaces/IPlimsoll.sol";
import {Ledger} from "./Ledger.sol";
import {Mark} from "./Mark.sol";
import {MarginMath, Book} from "./MarginMath.sol";
import {Placement, Placed, Tokens} from "./Placement.sol";
import {Vault, Slot, Commit, Seat, Bid, TICK_SPACING, BOTH, WAD, MARGIN, STEP, SPARE} from "../types/Vault.sol";

/// @notice The end of an epoch. Accounting only, at the mark as it stood at the deadline:
/// nothing here touches the pool. In order: the bond pays what the vault is short of its line
/// or the excess is set aside for the manager, the seat is decided, deposits join, and the
/// next line is struck from the tokens the vault then holds.
library Close {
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
        uint256 worth = _settle(v, at);
        (v.frameLower, v.frameUpper) = Ledger.frame(tick);
        _seat(v, at, tick, worth);
        _join(v, at, _room(v, at, tick, worth));
        _strike(v, at);

        uint32 deadline = v.clock.deadline;
        emit IPlimsoll.Closed(deadline, at, v.frameLower, v.frameUpper);
        v.clock.deadline = block.timestamp - deadline > v.lock ? uint32(block.timestamp) + v.epoch : deadline + v.epoch;
        v.clock.snapped = false;
        v.rested = false;
    }

    function holdings(Vault storage v, uint160 at) external view returns (uint256, uint256) {
        return Ledger.tokensAt(v, at);
    }

    // settlement

    /// @return worth What the vault is worth at the mark once settled, in token1.
    function _settle(Vault storage v, uint160 at) private returns (uint256 worth) {
        Book memory held = Ledger.book(v);
        worth = MarginMath.value(held, at, false);
        address holder = v.seat.holder;
        if (holder == address(0)) return worth;

        Book memory owed = Ledger.line(v);
        uint256 paid = MarginMath.settlement(v.seat.bond, owed, held, at);
        if (paid != 0) {
            v.seat.bond -= paid;
            v.idle1 += paid;
            emit IPlimsoll.Settled(holder, paid, 0);
            return worth + paid;
        }
        uint256 line = MarginMath.value(owed, at, true);
        if (line == 0 || worth <= line) return worth;
        _cut(v, at, holder, worth - line, worth);
        emit IPlimsoll.Settled(holder, 0, worth - line);
        return line;
    }

    /// @dev Sets the same share of every position and idle balance aside. It stays where it
    /// is, earning its own fees, until the vault next rests or somebody claims it.
    function _cut(Vault storage v, uint160 at, address holder, uint256 kept, uint256 worth) private {
        uint256 before = MarginMath.value(Ledger.asideBook(v), at, false);
        uint256 share = FullMath.mulDiv(kept, WAD, worth);
        for (uint256 i; i < 3; ++i) {
            uint128 part = uint128(uint256(v.floor[i].liquidity) * share / WAD);
            v.floor[i].liquidity -= part;
            v.floorAside[i] += part;
            part = uint128(uint256(v.legs[i].liquidity) * share / WAD);
            v.legs[i].liquidity -= part;
            v.legsAside[i] += part;
        }
        uint256 part0 = FullMath.mulDiv(v.idle0, share, WAD);
        uint256 part1 = FullMath.mulDiv(v.idle1, share, WAD);
        v.idle0 -= part0;
        v.idle1 -= part1;
        v.aside0 += part0;
        v.aside1 += part1;

        // whoever already had something set aside keeps the same value of a larger pot
        uint256 n = v.cutOwners.length;
        bool listed;
        for (uint256 i; i < n; ++i) {
            address who = v.cutOwners[i];
            v.cutOf[who] = FullMath.mulDiv(v.cutOf[who], before, before + kept);
            if (who == holder) listed = true;
        }
        v.cutOf[holder] += FullMath.mulDiv(kept, WAD, before + kept);
        if (!listed) v.cutOwners.push(holder);
    }

    // the seat

    /// @dev A bonded rival takes the seat if its quote is a step above the incumbent's standing
    /// quote, or the incumbent has resigned or is no longer bonded. Otherwise a bonded
    /// incumbent stays at its standing quote. Every bond that did not win is released.
    function _seat(Vault storage v, uint160 at, int24 tick, uint256 worth) private {
        bool fit = _seatable(v, at);
        Seat memory s = v.seat;
        Bid memory r = v.rival;
        bool stay =
            fit && s.holder != address(0) && !s.resigned && s.bond >= Ledger.need(v, at, tick, s.standing, worth);
        bool take = fit && r.who != address(0) && r.bond >= Ledger.need(v, at, tick, r.quote, worth);

        if (take && !(stay && r.quote < uint256(s.standing) + STEP)) {
            _vacate(v);
            v.seat = Seat(r.who, r.quote, false, r.quote, r.bond, r.most);
            emit IPlimsoll.Seated(r.who, r.quote, r.bond, r.most);
        } else {
            if (r.who != address(0)) Ledger.owe(v, r.who, 0, r.bond);
            if (stay) v.seat.quote = s.standing;
            else _vacate(v);
        }
        delete v.rival;
    }

    function _vacate(Vault storage v) private {
        address holder = v.seat.holder;
        if (holder == address(0)) return;
        Ledger.owe(v, holder, 0, v.seat.bond);
        delete v.seat;
        emit IPlimsoll.Vacated(holder);
    }

    /// @dev A line is only struck for a vault that can rest enough across the whole range. One
    /// that has been run through to a single token waits without a seat.
    function _seatable(Vault storage v, uint160 at) private view returns (bool) {
        (uint256 held0, uint256 held1) = Ledger.tokensAt(v, at);
        uint256 worth = MarginMath.quote(held0, at, false) + held1;
        if (worth == 0) return true;
        (Placed[3] memory placed,,) =
            Placement.place(Tokens(held0, held1, v.frameLower, v.frameUpper, at, 0, TICK_SPACING, true));
        return uint256(placed[0].liquidity) * 100 >= BOTH * Ledger.even(v, at, worth);
    }

    // deposits

    /// @dev Deposits join in the vault's own proportions at the mark, so no price decides what
    /// a deposit is worth against the vault. What does not fit them, or the room the seat has
    /// left, goes back, and so does a deposit whose owner did not accept this mark.
    function _join(Vault storage v, uint160 at, uint256 room) private {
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
        total = _fit(room, at, t, parts, total);
        t.minted = FullMath.mulDiv(t.base, total, WAD);
        bool none = t.first && t.minted <= v.dead;
        uint256 minted;
        for (uint256 i; i < n; ++i) {
            minted += _admit(v, v.queue[i], none ? 0 : parts[i], t);
        }
        delete v.queue;
        v.totalShares += minted;
    }

    /// @dev With a manager seated deposits are taken, pro rata, only as far as the bond and the
    /// capital the bid named will carry, less a tenth.
    function _room(Vault storage v, uint160 at, int24 tick, uint256 worth) private view returns (uint256 room) {
        if (v.seat.holder == address(0)) return type(uint256).max;
        uint256 carried = FullMath.mulDiv(v.seat.bond, WAD, Ledger.rate(at, tick, v.seat.quote) + MARGIN);
        if (v.seat.most < carried) carried = v.seat.most;
        room = FullMath.mulDiv(carried, 100, 100 + SPARE);
        room = room > worth ? room - worth : 0;
    }

    function _fit(uint256 room, uint160 at, Terms memory t, uint256[] memory parts, uint256 total)
        private
        pure
        returns (uint256)
    {
        if (total == 0 || room == type(uint256).max) return total;
        uint256 joining = FullMath.mulDiv(MarginMath.quote(t.held0, at, false) + t.held1, total, WAD);
        if (room >= joining) return total;
        total = 0;
        for (uint256 i; i < parts.length; ++i) {
            parts[i] = FullMath.mulDiv(parts[i], room, joining);
            total += parts[i];
        }
        return total;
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

    // the next line

    /// @dev The vault's own tokens placed across the new reference range with no swap, earning
    /// nothing, scaled up by the quote. Worth what the tokens are worth at the mark.
    function _strike(Vault storage v, uint160 at) private {
        if (v.seat.holder == address(0)) {
            delete v.line;
            return;
        }
        (uint256 held0, uint256 held1) = Ledger.tokensAt(v, at);
        (Placed[3] memory placed,,) =
            Placement.place(Tokens(held0, held1, v.frameLower, v.frameUpper, at, 0, TICK_SPACING, true));
        uint256 scale = WAD + v.seat.quote;
        for (uint256 i; i < 3; ++i) {
            uint256 liquidity = FullMath.mulDiv(placed[i].liquidity, scale, WAD);
            if (liquidity > type(uint128).max) liquidity = type(uint128).max;
            v.line[i] = Slot(placed[i].lower, placed[i].upper, uint128(liquidity));
        }
    }
}
