// SPDX-License-Identifier: MIT
pragma solidity ^0.8.26;

import {FullMath} from "v4-core/src/libraries/FullMath.sol";
import {IPlimsoll} from "../interfaces/IPlimsoll.sol";
import {Change} from "../base/Custody.sol";
import {Ledger, Fees} from "./Ledger.sol";
import {MarginMath, Book} from "./MarginMath.sol";
import {Vault, Slot, Commit, QUEUE, WAD, FIXED, MANAGED} from "../types/Vault.sol";

/// @notice The way in and the way out. Deposits wait for the next close. Exits are always open.
library Deposits {
    function commit(Vault storage v, uint128 amount0, uint128 amount1, uint160 lo, uint160 hi) external {
        if (Ledger.locked(v)) revert IPlimsoll.Locked();
        uint160 at = Ledger.mark(v);
        if (at < lo || at > hi || uint256(hi) * 100 > uint256(lo) * 101 || (amount0 == 0 && amount1 == 0)) {
            revert IPlimsoll.BandRefused();
        }
        if (msg.value != (v.currency0.isAddressZero() ? amount0 : 0)) revert IPlimsoll.WrongValue();
        Ledger.pull(v.currency0, amount0);
        Ledger.pull(v.currency1, amount1);
        emit IPlimsoll.Committed(msg.sender, amount0, amount1);

        uint256 n = v.queue.length;
        for (uint256 i; i < n; ++i) {
            Commit storage held = v.queue[i];
            if (held.who != msg.sender) continue;
            held.amount0 += amount0;
            held.amount1 += amount1;
            held.lo = lo;
            held.hi = hi;
            return;
        }
        Commit memory c = Commit(msg.sender, amount0, amount1, lo, hi);
        if (n < QUEUE) {
            v.queue.push(c);
            return;
        }
        // a full queue gives up its smallest entry to a larger one
        uint256 least = _smallest(v, at);
        Commit memory out = v.queue[least];
        if (_worth(out, at) >= _worth(c, at)) revert IPlimsoll.QueueFull();
        v.queue[least] = c;
        Ledger.owe(v, out.who, out.amount0, out.amount1);
    }

    function cancel(Vault storage v) external {
        if (Ledger.locked(v)) revert IPlimsoll.Locked();
        uint256 n = v.queue.length;
        for (uint256 i; i < n; ++i) {
            Commit memory c = v.queue[i];
            if (c.who != msg.sender) continue;
            v.queue[i] = v.queue[n - 1];
            v.queue.pop();
            Ledger.owe(v, c.who, c.amount0, c.amount1);
            return;
        }
        revert IPlimsoll.NothingQueued();
    }

    function withdraw(Vault storage v) external {
        uint256 amount0 = v.owed0[msg.sender];
        uint256 amount1 = v.owed1[msg.sender];
        v.owed0[msg.sender] = 0;
        v.owed1[msg.sender] = 0;
        v.currency0.transfer(msg.sender, amount0);
        v.currency1.transfer(msg.sender, amount1);
    }

    /// @dev An exit of a fraction f of the shares takes f * k of every position, the floor
    /// included, and of every fee and idle balance. The line is scaled by 1 - f.
    function exit(Vault storage v, uint256 shares, uint256 min0, uint256 min1)
        external
        returns (uint256 out0, uint256 out1)
    {
        if (shares == 0 || shares > v.sharesOf[msg.sender]) revert IPlimsoll.NotEnoughShares();
        uint256 supply = v.totalShares;
        (out0, out1) = _take(v, shares * _scale(v), supply * WAD);
        if (out0 < min0 || out1 < min1) revert IPlimsoll.BelowMinimum();
        for (uint256 i; i < 3; ++i) {
            v.line[i].liquidity = uint128(FullMath.mulDiv(v.line[i].liquidity, supply - shares, supply));
        }
        v.sharesOf[msg.sender] -= shares;
        v.totalShares = supply - shares;
        emit IPlimsoll.Exited(msg.sender, shares, out0, out1);
        v.currency0.transfer(msg.sender, out0);
        v.currency1.transfer(msg.sender, out1);
    }

    /// @dev Where the vault is above the line the excess is the manager's and stays. Read at
    /// the mark and at the price the block opened on, never at a price set inside the
    /// transaction.
    function _scale(Vault storage v) private view returns (uint256 k) {
        k = WAD;
        if (v.seat.holder == address(0)) return k;
        Book memory held = Ledger.book(v);
        Book memory owed = Ledger.line(v);
        uint160[2] memory prices = [Ledger.mark(v), Ledger.openPrice(v)];
        for (uint256 i; i < 2; ++i) {
            uint256 worth = MarginMath.value(held, prices[i], true);
            if (worth == 0) continue;
            uint256 ratio = FullMath.mulDiv(MarginMath.value(owed, prices[i], false), WAD, worth);
            if (ratio < k) k = ratio;
        }
    }

    /// @dev Takes num / den of every position out of the pool, and of the fees and idle
    /// balances. Touching a position collects all the fees it is owed, so those come back
    /// whole and the leaver's part is shared out of them here.
    function _take(Vault storage v, uint256 num, uint256 den) private returns (uint256 out0, uint256 out1) {
        Change[] memory changes = new Change[](6);
        Fees memory f;
        uint256 count;
        for (uint256 i; i < 3; ++i) {
            count = _shrink(v, changes, count, v.floor[i], v.floorAside[i], FIXED, f, num, den);
            count = _shrink(v, changes, count, v.legs[i], v.legsAside[i], MANAGED, f, num, den);
            v.base[i].liquidity -= uint128(FullMath.mulDiv(v.base[i].liquidity, num, den));
        }
        assembly ("memory-safe") {
            mstore(changes, count)
        }
        uint256 had0 = v.idle0;
        uint256 had1 = v.idle1;
        (int256 net0, int256 net1) = Ledger.change(v, changes, f);
        out0 = uint256(net0) - f.mine0 - f.theirs0 + FullMath.mulDiv(had0 + f.mine0, num, den);
        out1 = uint256(net1) - f.mine1 - f.theirs1 + FullMath.mulDiv(had1 + f.mine1, num, den);
        v.idle0 -= out0;
        v.idle1 -= out1;
        v.earned0 -= FullMath.mulDiv(v.earned0, num, den);
        v.earned1 -= FullMath.mulDiv(v.earned1, num, den);
        v.baseIdle0 -= FullMath.mulDiv(v.baseIdle0, num, den);
        v.baseIdle1 -= FullMath.mulDiv(v.baseIdle1, num, den);
    }

    function _shrink(
        Vault storage v,
        Change[] memory changes,
        uint256 count,
        Slot storage slot,
        uint128 aside,
        bytes32 salt,
        Fees memory f,
        uint256 num,
        uint256 den
    ) private returns (uint256) {
        uint128 liquidity = slot.liquidity;
        if (liquidity == 0) return count;
        Ledger.owed(v, slot, aside, salt, f);
        uint128 out = uint128(FullMath.mulDiv(liquidity, num, den));
        slot.liquidity = liquidity - out;
        changes[count] = Change(slot.lower, slot.upper, -int128(out), salt);
        return count + 1;
    }

    function _worth(Commit memory c, uint160 at) private pure returns (uint256) {
        return MarginMath.quote(c.amount0, at, false) + c.amount1;
    }

    function _smallest(Vault storage v, uint160 at) private view returns (uint256 least) {
        uint256 low = type(uint256).max;
        uint256 n = v.queue.length;
        for (uint256 i; i < n; ++i) {
            uint256 w = _worth(v.queue[i], at);
            if (w < low) (low, least) = (w, i);
        }
    }
}
