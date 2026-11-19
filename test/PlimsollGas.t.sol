// SPDX-License-Identifier: MIT
pragma solidity ^0.8.26;

import {IHooks} from "v4-core/src/interfaces/IHooks.sol";
import {PoolKey} from "v4-core/src/types/PoolKey.sol";
import {Currency} from "v4-core/src/types/Currency.sol";
import {ModifyLiquidityParams, SwapParams} from "v4-core/src/types/PoolOperation.sol";
import {PoolSwapTest} from "v4-core/src/test/PoolSwapTest.sol";
import {Rig} from "./utils/Rig.sol";

/// @notice What each call costs, written to snapshots/PlimsollGasTest.json.
contract PlimsollGasTest is Rig {
    uint64 internal constant QUOTE = 3e15;

    address internal ann;
    address internal bob;
    address internal mgr;
    PoolKey internal plain;

    function setUp() public {
        deployFreshManagerAndRouters();
        deployMintAndApprove2Currencies();
        _open(currency0, currency1, 0x4444);
        ann = _person("ann");
        bob = _person("bob");
        mgr = _person("mgr");
        (plain,) = initPool(currency0, currency1, IHooks(address(0)), 500, SQRT_PRICE_1_1);
        modifyLiquidityRouter.modifyLiquidity(plain, ModifyLiquidityParams(-1830, 1830, 11_000e18, 0), ZERO_BYTES);
    }

    function _trade(PoolKey memory pool, bool down) internal {
        swapRouter.swap(
            pool,
            SwapParams(down, -1e18, down ? MIN_PRICE_LIMIT : MAX_PRICE_LIMIT),
            PoolSwapTest.TestSettings(false, false),
            ZERO_BYTES
        );
    }

    /// @dev One test is one transaction, so everything it has touched is warm. A swap on chain
    /// starts cold.
    function _cold() internal {
        vm.cool(address(manager));
        vm.cool(address(hook));
        vm.cool(address(swapRouter));
        vm.cool(Currency.unwrap(currency0));
        vm.cool(Currency.unwrap(currency1));
    }

    function test_whatEachCallCosts() public {
        (uint160 lo, uint160 hi) = _band();
        vm.prank(ann);
        hook.commit(600e18, 600e18, lo, hi);
        vm.snapshotGasLastCall("commit");
        vm.prank(bob);
        hook.commit(400e18, 400e18, lo, hi);
        uint256 bond = 3 * _posts(QUOTE, 2_000e18) / 2;
        vm.prank(mgr);
        hook.bid(QUOTE, bond, type(uint256).max);
        vm.snapshotGasLastCall("bid");

        vm.warp(hook.deadline());
        hook.poke();
        vm.snapshotGasLastCall("poke: close with two deposits and a new seat, then rest");

        // the same small swap three ways, each from cold storage
        _trade(plain, true);
        _trade(key, true);
        _cold();
        _trade(plain, true);
        vm.snapshotGasLastCall("swap on a pool with no hook");
        vm.warp(block.timestamp + 12);
        _cold();
        _trade(key, true);
        vm.snapshotGasLastCall("swap, first of a block");
        _cold();
        _trade(key, true);
        vm.snapshotGasLastCall("swap, later in the block");

        vm.prank(mgr);
        hook.reposition(-300, 300, 0, type(uint160).max);
        vm.snapshotGasLastCall("reposition");
        vm.prank(mgr);
        hook.withdrawBond(1e18);
        vm.snapshotGasLastCall("withdrawBond");
        vm.prank(mgr);
        hook.requote(QUOTE + 1e15);
        vm.snapshotGasLastCall("requote");
        vm.prank(mgr);
        hook.withdraw();
        vm.snapshotGasLastCall("withdraw");

        uint256 shares = hook.sharesOf(ann) / 2;
        vm.prank(ann);
        hook.exit(shares, 0, 0);
        vm.snapshotGasLastCall("exit");

        vm.warp(hook.deadline());
        _swapTo(60);
        hook.poke();
        vm.snapshotGasLastCall("poke: close alone, the bond paying");
        vm.warp(block.timestamp + 3 hours);
        hook.rest();
        vm.snapshotGasLastCall("rest");
    }
}
