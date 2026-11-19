// SPDX-License-Identifier: MIT
pragma solidity ^0.8.26;

import {IPoolManager} from "v4-core/src/interfaces/IPoolManager.sol";
import {StateLibrary} from "v4-core/src/libraries/StateLibrary.sol";
import {TickMath} from "v4-core/src/libraries/TickMath.sol";
import {IPlimsoll} from "../interfaces/IPlimsoll.sol";
import {Change} from "../base/Custody.sol";
import {Ledger, Fees} from "./Ledger.sol";
import {MarginMath, Book} from "./MarginMath.sol";
import {Placement, Placed, Tokens} from "./Placement.sol";
import {Vault, Slot, Bid, TICK_SPACING, STEP, SPARE, MAX_QUOTE, MANAGED} from "../types/Vault.sol";

/// @notice The seat: how it is bid for, what its holder may do with the book, and the bond
/// that stands behind the line.
library Seating {
    using StateLibrary for IPoolManager;

    // bids

    /// @notice A bid is a quote, a bond, and the most capital it will take in deposits. It is
    /// refused unless what it posts carries the vault as it stands with a tenth to spare.
    /// There is one standing rival, displaced only by a quote a step higher. A bid cannot be
    /// withdrawn: it wins or is released at the next close.
    function bid(Vault storage v, uint64 quote, uint256 bond, uint256 most) external {
        if (Ledger.locked(v)) revert IPlimsoll.Locked();
        if (msg.sender == v.seat.holder || quote > MAX_QUOTE) revert IPlimsoll.BidRefused();
        uint160 at = Ledger.mark(v);
        uint256 stake = _stake(v, at);
        if (bond < Ledger.need(v, at, int24(v.clock.smoothed >> 32), quote, stake + stake * SPARE / 100)) {
            revert IPlimsoll.BondShort();
        }
        Bid memory rival = v.rival;
        if (rival.who != address(0)) {
            if (quote < uint256(rival.quote) + STEP) revert IPlimsoll.Outbid();
            Ledger.owe(v, rival.who, 0, rival.bond);
        }
        Ledger.pull(v.currency1, bond);
        v.rival = Bid(msg.sender, quote, bond, most);
        emit IPlimsoll.BidPlaced(msg.sender, quote, bond, most);
    }

    function raiseBid(Vault storage v, uint256 amount) external {
        if (Ledger.locked(v)) revert IPlimsoll.Locked();
        if (msg.sender != v.rival.who || amount == 0) revert IPlimsoll.BidRefused();
        Ledger.pull(v.currency1, amount);
        v.rival.bond += amount;
        emit IPlimsoll.BidPlaced(msg.sender, v.rival.quote, v.rival.bond, v.rival.most);
    }

    /// @dev What a bid has to carry: the vault's value, or the line where the vault is above
    /// it, since the excess is set aside at the close. Fees paid into the vault do not raise it.
    function _stake(Vault storage v, uint160 at) private view returns (uint256 stake) {
        stake = MarginMath.value(Ledger.book(v), at, true);
        if (v.seat.holder != address(0)) {
            uint256 line = MarginMath.value(Ledger.line(v), at, true);
            if (line < stake) stake = line;
        }
        if (stake < v.least) stake = v.least;
    }

    // the incumbent

    /// @notice The quote the holder will carry into the next epoch. It can only be raised.
    function requote(Vault storage v, uint64 quote) external {
        _holder(v);
        if (Ledger.settled(v)) revert IPlimsoll.TooLate();
        if (v.seat.resigned || quote < v.seat.standing || quote > MAX_QUOTE) revert IPlimsoll.BidRefused();
        v.seat.standing = quote;
        emit IPlimsoll.Requoted(msg.sender, quote);
    }

    /// @notice Gives the seat up at the next close. It stands until then.
    function resign(Vault storage v) external {
        _holder(v);
        if (Ledger.settled(v)) revert IPlimsoll.TooLate();
        v.seat.resigned = true;
        emit IPlimsoll.Resigned(msg.sender);
    }

    function addBond(Vault storage v, uint256 amount) external {
        _holder(v);
        if (Ledger.locked(v)) revert IPlimsoll.Locked();
        Ledger.pull(v.currency1, amount);
        v.seat.bond += amount;
        emit IPlimsoll.BondChanged(msg.sender, v.seat.bond);
    }

    /// @notice Down to the requirement and never below zero, and not before the vault has
    /// rested in this epoch: until then the bond is what lets it rest.
    function withdrawBond(Vault storage v, uint256 amount) external {
        _holder(v);
        if (Ledger.locked(v)) revert IPlimsoll.Locked();
        if (!v.rested) revert IPlimsoll.NotRested();
        uint256 bond = v.seat.bond;
        if (amount > bond) revert IPlimsoll.BondShort();
        int256 required = MarginMath.requirement(Ledger.line(v), Ledger.book(v));
        if (int256(bond - amount) < required) revert IPlimsoll.BondShort();
        v.seat.bond = bond - amount;
        Ledger.owe(v, msg.sender, 0, amount);
        emit IPlimsoll.BondChanged(msg.sender, bond - amount);
    }

    function requirement(Vault storage v) external view returns (int256) {
        if (v.seat.holder == address(0)) return 0;
        return MarginMath.requirement(Ledger.line(v), Ledger.book(v));
    }

    function _holder(Vault storage v) private view {
        if (msg.sender != v.seat.holder) revert IPlimsoll.NotSeated();
    }

    // the book

    /// @notice Moves everything the manager may move into one range. The manager may only
    /// concentrate: the range lies inside the reference range and around the price, nothing
    /// is left idle that could have been placed, the vault ends worth no more at any price
    /// than it was as it came to rest plus the fees earned since, and the bond covers the
    /// result at every price.
    function reposition(Vault storage v, int24 lower, int24 upper, uint160 minPrice, uint160 maxPrice) external {
        _holder(v);
        if (Ledger.locked(v)) revert IPlimsoll.Locked();
        if (!v.rested) revert IPlimsoll.NotRested();
        (uint160 price,,,) = v.pool.getSlot0(v.id);
        if (price < minPrice || price > maxPrice) revert IPlimsoll.PriceOutOfBounds();
        if (!_admissible(v, lower, upper, price)) revert IPlimsoll.RangeRefused();

        _move(v, lower, upper, price);

        Book memory held = Ledger.book(v);
        _nothingIdle(v, held, lower, upper, price);
        if (MarginMath.requirement(held, Ledger.ceiling(v, held)) > 0) revert IPlimsoll.Ahead();
        if (int256(v.seat.bond) < MarginMath.requirement(Ledger.line(v), held)) revert IPlimsoll.BondShort();
        emit IPlimsoll.Repositioned(msg.sender, lower, upper);
    }

    /// @dev A token stays undeployed only where the reference range has no tick left on its
    /// side of the price, or as the dust a placement cannot place.
    function _nothingIdle(Vault storage v, Book memory held, int24 lower, int24 upper, uint160 price) private view {
        uint256 worth = MarginMath.value(held, price, false);
        (uint256 dust0, uint256 dust1) = Ledger.dust(v);
        if (upper < v.frameUpper && v.idle0 > dust0 && MarginMath.quote(v.idle0, price, false) > worth / 1e9) {
            revert IPlimsoll.IdleRefused();
        }
        if (lower > v.frameLower && v.idle1 > dust1 && v.idle1 > worth / 1e9) revert IPlimsoll.IdleRefused();
    }

    /// @dev Inside the reference range and around the price. With the price outside the
    /// reference range, the range starts at the end nearest the price.
    function _admissible(Vault storage v, int24 lower, int24 upper, uint160 price) private view returns (bool) {
        int24 bottom = v.frameLower;
        int24 top = v.frameUpper;
        if (lower % TICK_SPACING != 0 || upper % TICK_SPACING != 0) return false;
        if (lower < bottom || lower >= upper || upper > top) return false;
        if (price < TickMath.getSqrtPriceAtTick(bottom)) return lower == bottom;
        if (price >= TickMath.getSqrtPriceAtTick(top)) return upper == top;
        return TickMath.getSqrtPriceAtTick(lower) <= price && price < TickMath.getSqrtPriceAtTick(upper);
    }

    /// @dev The floor stays where it is. Everything else comes out and goes into the new
    /// range with no swap: as much as both tokens allow across it, the rest on its own side.
    function _move(Vault storage v, int24 lower, int24 upper, uint160 price) private {
        Change[] memory changes = new Change[](3);
        Fees memory f;
        uint256 count;
        for (uint256 i; i < 3; ++i) {
            Slot memory s = v.legs[i];
            if (s.liquidity == 0) continue;
            Ledger.owed(v, s, 0, MANAGED, f);
            changes[count++] = Change(s.lower, s.upper, -int128(s.liquidity), MANAGED);
        }
        assembly ("memory-safe") {
            mstore(changes, count)
        }
        Ledger.change(v, changes, f);

        (Placed[3] memory placed,,) =
            Placement.place(Tokens(v.idle0, v.idle1, lower, upper, price, 0, TICK_SPACING, true));
        changes = new Change[](3);
        count = 0;
        for (uint256 i; i < 3; ++i) {
            Placed memory p = placed[i];
            v.legs[i] = Slot(p.lower, p.upper, p.liquidity);
            if (p.liquidity != 0) changes[count++] = Change(p.lower, p.upper, int128(p.liquidity), MANAGED);
        }
        assembly ("memory-safe") {
            mstore(changes, count)
        }
        Fees memory none;
        Ledger.change(v, changes, none);
    }

    // what was set aside

    /// @notice Pays out, in kind, whatever closes have set aside for managers.
    function claim(Vault storage v) external {
        if (v.cutOwners.length == 0) revert IPlimsoll.NothingAside();
        Ledger.release(v);
    }
}
