// SPDX-License-Identifier: MIT
pragma solidity ^0.8.26;

import {Test} from "forge-std/Test.sol";
import {Deployers} from "v4-core/test/utils/Deployers.sol";
import {IHooks} from "v4-core/src/interfaces/IHooks.sol";
import {Hooks} from "v4-core/src/libraries/Hooks.sol";
import {TickMath} from "v4-core/src/libraries/TickMath.sol";
import {StateLibrary} from "v4-core/src/libraries/StateLibrary.sol";
import {IPoolManager} from "v4-core/src/interfaces/IPoolManager.sol";
import {PoolKey} from "v4-core/src/types/PoolKey.sol";
import {PoolIdLibrary} from "v4-core/src/types/PoolId.sol";
import {Currency} from "v4-core/src/types/Currency.sol";
import {ModifyLiquidityParams, SwapParams} from "v4-core/src/types/PoolOperation.sol";
import {PoolSwapTest} from "v4-core/src/test/PoolSwapTest.sol";
import {Plimsoll} from "../src/Plimsoll.sol";
import {Mark} from "../src/libraries/Mark.sol";

contract PlimsollMarkTest is Test, Deployers {
    using StateLibrary for IPoolManager;
    using PoolIdLibrary for PoolKey;

    uint32 internal constant TAU = 900;
    uint160 internal constant FLAGS = uint160(
        Hooks.BEFORE_INITIALIZE_FLAG | Hooks.AFTER_INITIALIZE_FLAG | Hooks.BEFORE_SWAP_FLAG | Hooks.BEFORE_DONATE_FLAG
    );

    Plimsoll internal hook;
    uint32 internal opened;

    function setUp() public {
        deployFreshManagerAndRouters();
        deployMintAndApprove2Currencies();
        hook = _deploy(0x4444);
        opened = uint32(block.timestamp);
        (key,) = initPool(currency0, currency1, IHooks(address(hook)), 500, SQRT_PRICE_1_1);
        modifyLiquidityRouter.modifyLiquidity(key, ModifyLiquidityParams(-60_000, 60_000, 1_000_000e18, 0), ZERO_BYTES);
    }

    function _deploy(uint160 prefix) internal returns (Plimsoll) {
        address at = address(FLAGS ^ (prefix << 144));
        deployCodeTo("Plimsoll.sol:Plimsoll", abi.encode(manager, TAU), at);
        return Plimsoll(at);
    }

    function _tick() internal view returns (int24) {
        (uint160 sqrtPrice,,,) = manager.getSlot0(key.toId());
        return TickMath.getTickAtSqrtPrice(sqrtPrice);
    }

    function test_sameBoundaryPriceReadsTheSameWhicheverWayItWasReached() public {
        (uint160 home, int24 reported,,) = manager.getSlot0(key.toId());
        assertEq(reported, 0);
        _touch();
        (uint160 price, int24 after_,,) = manager.getSlot0(key.toId());
        assertEq(price, home);
        assertEq(after_, -1);

        vm.warp(block.timestamp + 600);
        assertEq(hook.smoothedTick(), Mark.HALF);
    }

    function _swapTo(int24 tick) internal {
        uint160 target = TickMath.getSqrtPriceAtTick(tick);
        (uint160 current,,,) = manager.getSlot0(key.toId());
        _swapToPrice(target, target < current);
    }

    function _swapToPrice(uint160 target, bool zeroForOne) internal {
        swapRouter.swap(
            key,
            SwapParams(zeroForOne, -int256(1e30), target),
            PoolSwapTest.TestSettings({takeClaims: false, settleUsingBurn: false}),
            ZERO_BYTES
        );
    }

    function _touch() internal {
        swapRouter.swap(
            key,
            SwapParams(true, -1, TickMath.MIN_SQRT_PRICE + 1),
            PoolSwapTest.TestSettings({takeClaims: false, settleUsingBurn: false}),
            ZERO_BYTES
        );
    }

    function test_bindsToOnePool() public {
        (Currency a, Currency b) = deployMintAndApprove2Currencies();
        PoolKey memory other = PoolKey(a, b, 500, 10, IHooks(address(hook)));
        vm.expectRevert();
        manager.initialize(other, SQRT_PRICE_1_1);
    }

    function test_refusesOtherFeeTiers() public {
        Plimsoll fresh = _deploy(0x5555);
        PoolKey memory wrong = PoolKey(currency0, currency1, 3000, 60, IHooks(address(fresh)));
        vm.expectRevert();
        manager.initialize(wrong, SQRT_PRICE_1_1);
    }

    function test_refusesDonations() public {
        vm.expectRevert();
        donateRouter.donate(key, 1e18, 1e18, ZERO_BYTES);
    }

    function test_startsAtTheOpeningPrice() public view {
        assertEq(hook.smoothedTick(), Mark.HALF);
        assertEq(hook.mark(), Mark.sqrtPrice(int64(Mark.HALF)));
    }

    function test_swapsInTheOpeningBlockDoNotMoveIt() public {
        _swapTo(-3000);
        _swapTo(2500);
        assertEq(hook.smoothedTick(), Mark.HALF);
    }

    function test_followsThePriceThePreviousBlockEndedOn() public {
        _swapTo(-3000);
        _swapTo(1200);
        int24 ended = _tick();

        vm.warp(block.timestamp + 12);
        _swapTo(-5000);

        Mark.State memory before = Mark.State(int64(Mark.HALF), opened);
        assertEq(hook.smoothedTick(), Mark.peek(before, ended, opened + 12, TAU));
    }

    function test_roundTripInsideOneBlockLeavesNoTrace() public {
        vm.warp(block.timestamp + 12);
        _touch();
        (uint160 home,,,) = manager.getSlot0(key.toId());
        uint256 snapshot = vm.snapshotState();

        vm.warp(block.timestamp + 12);
        _touch();
        int64 quiet = hook.smoothedTick();

        vm.revertToState(snapshot);
        _swapTo(-40_000);
        _swapToPrice(home, false);
        vm.warp(block.timestamp + 12);
        _touch();
        assertEq(hook.smoothedTick(), quiet);
    }

    function test_pushHeldAcrossOneBlockMovesItByItsWeight() public {
        vm.warp(block.timestamp + 12);
        _touch();
        int64 before = hook.smoothedTick();

        _swapTo(-20_000);
        int24 pushed = _tick();
        vm.warp(block.timestamp + 1);
        _touch();

        int256 moved = int256(hook.smoothedTick()) - before;
        int256 expected = (int256(pushed) * Mark.ONE + Mark.HALF - before) / int256(uint256(TAU) + 1);
        assertApproxEqAbs(moved, expected, 2);
        assertLt(-moved, 23 * Mark.ONE);
    }

    function test_viewAgreesWithWhatTheNextSwapRecords() public {
        _swapTo(700);
        vm.warp(block.timestamp + 300);
        int64 seen = hook.smoothedTick();
        uint160 price = hook.mark();
        _swapTo(-900);
        assertEq(hook.smoothedTick(), seen);
        assertEq(hook.mark(), price);
    }
}
