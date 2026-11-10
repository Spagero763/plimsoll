// SPDX-License-Identifier: MIT
pragma solidity ^0.8.26;

import {IHooks} from "v4-core/src/interfaces/IHooks.sol";
import {IPoolManager} from "v4-core/src/interfaces/IPoolManager.sol";
import {Hooks} from "v4-core/src/libraries/Hooks.sol";
import {StateLibrary} from "v4-core/src/libraries/StateLibrary.sol";
import {TickMath} from "v4-core/src/libraries/TickMath.sol";
import {PoolKey} from "v4-core/src/types/PoolKey.sol";
import {PoolId, PoolIdLibrary} from "v4-core/src/types/PoolId.sol";
import {BeforeSwapDelta, BeforeSwapDeltaLibrary} from "v4-core/src/types/BeforeSwapDelta.sol";
import {SwapParams} from "v4-core/src/types/PoolOperation.sol";
import {HookBase} from "./base/HookBase.sol";
import {Mark} from "./libraries/Mark.sol";

contract Plimsoll is HookBase {
    using StateLibrary for IPoolManager;
    using PoolIdLibrary for PoolKey;
    using Mark for Mark.State;

    error PoolAlreadyBound();
    error UnsupportedPool();
    error DonationsRefused();

    uint24 public constant FEE = 500;
    int24 public constant TICK_SPACING = 10;

    /// @notice Time constant of the mark, in seconds.
    uint32 public immutable tau;

    PoolKey public poolKey;
    PoolId public poolId;
    bool public bound;

    Mark.State internal _mark;

    constructor(IPoolManager poolManager_, uint32 tau_) HookBase(poolManager_) {
        tau = tau_;
    }

    function permissions() public pure override returns (Hooks.Permissions memory p) {
        p.beforeInitialize = true;
        p.afterInitialize = true;
        p.beforeSwap = true;
        p.beforeDonate = true;
    }

    /// @notice The price the vault is valued at: the smoothed block-end price, as a sqrt price.
    function mark() public view returns (uint160) {
        return Mark.sqrtPrice(_peek());
    }

    function smoothedTick() external view returns (int64) {
        return _peek();
    }

    function beforeInitialize(address, PoolKey calldata key, uint160) external override onlyPoolManager returns (bytes4) {
        if (bound) revert PoolAlreadyBound();
        if (key.fee != FEE || key.tickSpacing != TICK_SPACING) revert UnsupportedPool();
        bound = true;
        poolKey = key;
        poolId = key.toId();
        return IHooks.beforeInitialize.selector;
    }

    function afterInitialize(address, PoolKey calldata, uint160, int24 tick)
        external
        override
        onlyPoolManager
        returns (bytes4)
    {
        _mark.start(tick, uint32(block.timestamp));
        return IHooks.afterInitialize.selector;
    }

    function beforeSwap(address, PoolKey calldata, SwapParams calldata, bytes calldata)
        external
        override
        onlyPoolManager
        returns (bytes4, BeforeSwapDelta, uint24)
    {
        _observe();
        return (IHooks.beforeSwap.selector, BeforeSwapDeltaLibrary.ZERO_DELTA, 0);
    }

    /// @dev A donation is fee income nobody traded for. Refusing it keeps what the vault is owed
    /// tied to swaps that paid for it.
    function beforeDonate(address, PoolKey calldata, uint256, uint256, bytes calldata)
        external
        pure
        override
        returns (bytes4)
    {
        revert DonationsRefused();
    }

    /// @dev Before the first swap of a block the pool still sits where the last block left it.
    /// Later calls in the same block change nothing.
    function _observe() internal returns (int64) {
        if (_mark.time == block.timestamp) return _mark.smoothed;
        return _mark.update(_poolTick(), uint32(block.timestamp), tau);
    }

    function _peek() internal view returns (int64) {
        Mark.State memory m = _mark;
        if (m.time == block.timestamp) return m.smoothed;
        return Mark.peek(m, _poolTick(), uint32(block.timestamp), tau);
    }

    /// @dev Taken from the price, not from slot0. On an exact tick boundary the pool reports the
    /// tick below after a swap down and the tick itself after a swap up, for the same price.
    function _poolTick() internal view returns (int24) {
        (uint160 sqrtPrice,,,) = poolManager.getSlot0(poolId);
        return TickMath.getTickAtSqrtPrice(sqrtPrice);
    }
}
