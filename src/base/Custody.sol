// SPDX-License-Identifier: MIT
pragma solidity ^0.8.26;

import {IPoolManager} from "v4-core/src/interfaces/IPoolManager.sol";
import {IUnlockCallback} from "v4-core/src/interfaces/callback/IUnlockCallback.sol";
import {PoolKey} from "v4-core/src/types/PoolKey.sol";
import {Currency} from "v4-core/src/types/Currency.sol";
import {BalanceDelta} from "v4-core/src/types/BalanceDelta.sol";
import {ModifyLiquidityParams} from "v4-core/src/types/PoolOperation.sol";

/// @dev Negative liquidity removes. Zero collects the fees owed and nothing else.
struct Change {
    int24 lower;
    int24 upper;
    int128 liquidity;
    bytes32 salt;
}

library Changes {
    /// @return net0 Token0 received less token0 paid, fees included.
    /// @return net1 The same for token1.
    /// @return fees0 Fees in token0 collected from the positions touched.
    /// @return fees1 The same for token1.
    function make(IPoolManager manager, Change[] memory changes)
        internal
        returns (int256 net0, int256 net1, uint256 fees0, uint256 fees1)
    {
        return abi.decode(manager.unlock(abi.encode(changes)), (int256, int256, uint256, uint256));
    }
}

/// @notice Changes this contract's own positions in one pool inside a single unlock, so that
/// taking liquidity out of some ranges and putting it into others moves only the difference.
/// @dev Nothing here swaps. Tokens are held by this contract and never left with the pool
/// manager between calls.
abstract contract Custody is IUnlockCallback {
    error OnlyThePool();

    function _pool() internal view virtual returns (IPoolManager, PoolKey memory);

    function _change(Change[] memory changes)
        internal
        returns (int256 net0, int256 net1, uint256 fees0, uint256 fees1)
    {
        (IPoolManager manager,) = _pool();
        return Changes.make(manager, changes);
    }

    function unlockCallback(bytes calldata data) external returns (bytes memory) {
        (IPoolManager manager, PoolKey memory key) = _pool();
        if (msg.sender != address(manager)) revert OnlyThePool();
        Change[] memory changes = abi.decode(data, (Change[]));

        int256 net0;
        int256 net1;
        uint256 fees0;
        uint256 fees1;
        for (uint256 i; i < changes.length; ++i) {
            Change memory c = changes[i];
            (BalanceDelta delta, BalanceDelta fees) =
                manager.modifyLiquidity(key, ModifyLiquidityParams(c.lower, c.upper, c.liquidity, c.salt), "");
            net0 += delta.amount0();
            net1 += delta.amount1();
            fees0 += uint128(fees.amount0());
            fees1 += uint128(fees.amount1());
        }
        _square(manager, key.currency0, net0);
        _square(manager, key.currency1, net1);
        return abi.encode(net0, net1, fees0, fees1);
    }

    function _square(IPoolManager manager, Currency currency, int256 net) private {
        if (net > 0) {
            manager.take(currency, address(this), uint256(net));
        } else if (net < 0) {
            if (currency.isAddressZero()) {
                manager.settle{value: uint256(-net)}();
            } else {
                manager.sync(currency);
                currency.transfer(address(manager), uint256(-net));
                manager.settle();
            }
        }
    }
}
