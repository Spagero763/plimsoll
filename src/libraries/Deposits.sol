// SPDX-License-Identifier: MIT
pragma solidity ^0.8.26;

import {IERC20Minimal} from "v4-core/src/interfaces/external/IERC20Minimal.sol";
import {FullMath} from "v4-core/src/libraries/FullMath.sol";
import {Currency} from "v4-core/src/types/Currency.sol";
import {IPlimsoll} from "../interfaces/IPlimsoll.sol";
import {Change, Changes} from "../base/Custody.sol";
import {Ledger} from "./Ledger.sol";
import {Mark} from "./Mark.sol";
import {MarginMath} from "./MarginMath.sol";
import {Vault, Slot, Commit, QUEUE, FIXED, MANAGED} from "../types/Vault.sol";

/// @notice The way in and the way out. Deposits wait for the next close. Exits are always open.
library Deposits {
    function commit(Vault storage v, uint128 amount0, uint128 amount1, uint160 lo, uint160 hi) external {
        if (Ledger.locked(v)) revert IPlimsoll.Locked();
        uint160 at = Mark.sqrtPrice(v.smoothed);
        if (at < lo || at > hi || uint256(hi) * 100 > uint256(lo) * 101 || (amount0 == 0 && amount1 == 0)) {
            revert IPlimsoll.BandRefused();
        }
        if (msg.value != (v.currency0.isAddressZero() ? amount0 : 0)) revert IPlimsoll.WrongValue();
        _pull(v.currency0, amount0);
        _pull(v.currency1, amount1);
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

    function exit(Vault storage v, uint256 shares, uint256 min0, uint256 min1)
        external
        returns (uint256 out0, uint256 out1)
    {
        if (shares == 0 || shares > v.sharesOf[msg.sender]) revert IPlimsoll.NotEnoughShares();
        uint256 supply = v.totalShares;
        (int256 net0, int256 net1, uint256 fees0, uint256 fees1) = _take(v, shares, supply);
        uint256 share0 = FullMath.mulDiv(v.idle0 + fees0, shares, supply);
        uint256 share1 = FullMath.mulDiv(v.idle1 + fees1, shares, supply);
        out0 = uint256(net0) - fees0 + share0;
        out1 = uint256(net1) - fees1 + share1;
        if (out0 < min0 || out1 < min1) revert IPlimsoll.BelowMinimum();
        v.idle0 = v.idle0 + fees0 - share0;
        v.idle1 = v.idle1 + fees1 - share1;
        v.sharesOf[msg.sender] -= shares;
        v.totalShares = supply - shares;
        emit IPlimsoll.Exited(msg.sender, shares, out0, out1);
        v.currency0.transfer(msg.sender, out0);
        v.currency1.transfer(msg.sender, out1);
    }

    /// @dev Takes a slice of every position out of the pool. Touching a position collects all
    /// the fees it is owed, so those come back whole and are shared out by the caller.
    function _take(Vault storage v, uint256 shares, uint256 supply) private returns (int256, int256, uint256, uint256) {
        Change[] memory changes = new Change[](6);
        uint256 count;
        for (uint256 i; i < 3; ++i) {
            count = _shrink(changes, count, v.floor[i], FIXED, shares, supply);
            count = _shrink(changes, count, v.legs[i], MANAGED, shares, supply);
        }
        if (count == 0) return (0, 0, 0, 0);
        assembly ("memory-safe") {
            mstore(changes, count)
        }
        return Changes.make(v.manager, changes);
    }

    function _shrink(
        Change[] memory changes,
        uint256 count,
        Slot storage slot,
        bytes32 salt,
        uint256 shares,
        uint256 supply
    ) private returns (uint256) {
        uint128 liquidity = slot.liquidity;
        if (liquidity == 0) return count;
        uint128 out = uint128(FullMath.mulDiv(liquidity, shares, supply));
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

    function _pull(Currency currency, uint256 amount) private {
        if (amount == 0 || currency.isAddressZero()) return;
        (bool ok, bytes memory data) = Currency.unwrap(currency)
            .call(abi.encodeCall(IERC20Minimal.transferFrom, (msg.sender, address(this), amount)));
        if (!ok || (data.length != 0 && !abi.decode(data, (bool)))) revert IPlimsoll.TransferFailed();
    }
}
