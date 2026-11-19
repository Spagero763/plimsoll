// SPDX-License-Identifier: MIT
pragma solidity ^0.8.26;

import {IPoolManager} from "v4-core/src/interfaces/IPoolManager.sol";
import {TickMath} from "v4-core/src/libraries/TickMath.sol";
import {SqrtPriceMath} from "v4-core/src/libraries/SqrtPriceMath.sol";
import {StateLibrary} from "v4-core/src/libraries/StateLibrary.sol";
import {PoolKey} from "v4-core/src/types/PoolKey.sol";
import {PoolIdLibrary} from "v4-core/src/types/PoolId.sol";
import {Currency} from "v4-core/src/types/Currency.sol";
import {IPlimsoll} from "../src/interfaces/IPlimsoll.sol";
import {Slot, Commit} from "../src/types/Vault.sol";
import {Rig} from "./utils/Rig.sol";

contract PlimsollVaultTest is Rig {
    using StateLibrary for IPoolManager;
    using PoolIdLibrary for PoolKey;

    address internal ann;
    address internal bob;
    address internal cy;

    function setUp() public {
        deployFreshManagerAndRouters();
        deployMintAndApprove2Currencies();
        _open(currency0, currency1, 0x4444);
        ann = _person("ann");
        bob = _person("bob");
        cy = _person("cy");
    }

    function _toDeadline() internal {
        vm.warp(hook.deadline());
    }

    /// @dev Ann and Bob in, the first epoch closed, the vault at rest.
    function _seeded() internal {
        _commit(ann, 1_000e18, 1_000e18);
        _commit(bob, 500e18, 500e18);
        _toDeadline();
        hook.poke();
    }

    // the queue

    function test_depositWaitsInTheQueue() public {
        _commit(ann, 300e18, 200e18);
        _commit(ann, 100e18, 0);

        Commit[] memory queue = hook.queue();
        assertEq(queue.length, 1);
        assertEq(queue[0].who, ann);
        assertEq(queue[0].amount0, 400e18);
        assertEq(queue[0].amount1, 200e18);
        assertEq(hook.totalShares(), 0);
        assertEq(currency0.balanceOf(address(hook)), 400e18);
        _accounted();
    }

    function test_bandHasToHoldTheMarkAndBeNarrow() public {
        uint160 m = hook.mark();
        vm.startPrank(ann);
        vm.expectRevert(IPlimsoll.BandRefused.selector);
        hook.commit(1e18, 1e18, m + 1, m + 2);
        vm.expectRevert(IPlimsoll.BandRefused.selector);
        hook.commit(1e18, 1e18, m - 2, m - 1);
        vm.expectRevert(IPlimsoll.BandRefused.selector);
        hook.commit(1e18, 1e18, uint160(uint256(m) * 99 / 100), uint160(uint256(m) * 1001 / 1000));
        vm.expectRevert(IPlimsoll.BandRefused.selector);
        hook.commit(0, 0, m, m);
        hook.commit(1e18, 1e18, m, m);
        vm.stopPrank();
    }

    function test_cancelledDepositIsOwedBackInFull() public {
        _commit(ann, 300e18, 200e18);
        uint256 had0 = currency0.balanceOf(ann);
        uint256 had1 = currency1.balanceOf(ann);

        vm.prank(ann);
        hook.cancel();
        assertEq(hook.queue().length, 0);
        _accounted();

        vm.prank(ann);
        hook.withdraw();
        assertEq(currency0.balanceOf(ann), had0 + 300e18);
        assertEq(currency1.balanceOf(ann), had1 + 200e18);
        assertEq(currency0.balanceOf(address(hook)), 0);

        vm.prank(ann);
        vm.expectRevert(IPlimsoll.NothingQueued.selector);
        hook.cancel();
    }

    function test_queueIsShutInsideTheLock() public {
        _commit(ann, 300e18, 200e18);
        vm.warp(hook.deadline() - LOCK);
        assertTrue(hook.locked());
        (uint160 lo, uint160 hi) = _band();

        vm.prank(bob);
        vm.expectRevert(IPlimsoll.Locked.selector);
        hook.commit(1e18, 1e18, lo, hi);
        vm.prank(ann);
        vm.expectRevert(IPlimsoll.Locked.selector);
        hook.cancel();

        vm.warp(hook.deadline() - LOCK - 1);
        vm.prank(bob);
        hook.commit(1e18, 1e18, lo, hi);
    }

    function test_fullQueueGivesUpItsSmallestEntryToALarger() public {
        address[] memory crowd = new address[](32);
        for (uint256 i; i < 32; ++i) {
            crowd[i] = _person(string(abi.encodePacked("crowd", vm.toString(i))));
            _commit(crowd[i], uint128((i + 2) * 1e18), uint128((i + 2) * 1e18));
        }
        (uint160 lo, uint160 hi) = _band();

        vm.prank(ann);
        vm.expectRevert(IPlimsoll.QueueFull.selector);
        hook.commit(2e18, 2e18, lo, hi);

        vm.prank(ann);
        hook.commit(3e18, 2e18, lo, hi);
        assertEq(hook.queue().length, 32);
        assertEq(hook.queue()[0].who, ann);
        (uint256 back0, uint256 back1) = hook.owed(crowd[0]);
        assertEq(back0, 2e18);
        assertEq(back1, 2e18);
        _accounted();
    }

    // the first close

    function test_firstDepositsJoinInBalanceAndLeaveSharesWithNobody() public {
        _commit(ann, 1_000e18, 1_000e18);
        _commit(bob, 500e18, 2_000e18);
        _toDeadline();
        uint160 at = hook.mark();
        hook.poke();

        (int24 lower, int24 upper) = hook.frame();
        assertEq(lower, -1830);
        assertEq(upper, 1830);
        uint256 unit0 = SqrtPriceMath.getAmount0Delta(at, TickMath.getSqrtPriceAtTick(upper), 1e18, true);
        uint256 unit1 = SqrtPriceMath.getAmount1Delta(TickMath.getSqrtPriceAtTick(lower), at, 1e18, true);
        uint256[2] memory a = _took(ann, 1_000e18, 1_000e18);
        uint256[2] memory b = _took(bob, 500e18, 2_000e18);

        // each took the balanced proportions and was limited by the token it was short of
        assertApproxEqRel(a[0] * unit1, a[1] * unit0, 1e6);
        assertApproxEqRel(b[0] * unit1, b[1] * unit0, 1e6);
        assertGt(a[1], 1_000e18 - 1e6);
        assertGt(b[0], 500e18 - 1e6);
        assertLt(b[1], 600e18);

        assertApproxEqRel(hook.totalShares(), _worth(a[0], a[1], at) + _worth(b[0], b[1], at), 1e6);
        assertApproxEqAbs(hook.totalShares() - _shares(), DEAD, 4);
        assertApproxEqRel(hook.sharesOf(ann) * b[0], hook.sharesOf(bob) * a[0], 1e6);
        _accounted();
    }

    function _took(address who, uint256 gave0, uint256 gave1) internal view returns (uint256[2] memory took) {
        (uint256 back0, uint256 back1) = hook.owed(who);
        took = [gave0 - back0, gave1 - back1];
    }

    function test_firstDepositsTooSmallToLeaveTheDeadSharesGoBack() public {
        _commit(ann, 4e14, 4e14);
        _toDeadline();
        hook.poke();
        assertEq(hook.totalShares(), 0);
        (uint256 back0, uint256 back1) = hook.owed(ann);
        assertEq(back0, 4e14);
        assertEq(back1, 4e14);
        _accounted();
    }

    function test_depositStruckOutsideItsBandGoesBack() public {
        _seeded();
        _commit(cy, 100e18, 100e18);
        vm.warp(hook.deadline() - 2 * LOCK);
        _swapTo(400);
        _toDeadline();
        hook.poke();

        assertEq(hook.sharesOf(cy), 0);
        (uint256 back0, uint256 back1) = hook.owed(cy);
        assertEq(back0, 100e18);
        assertEq(back1, 100e18);
        _accounted();
    }

    // rest

    function test_restPutsEverythingAcrossTheRangeAndATenthOnTheFloor() public {
        _seeded();
        assertTrue(hook.rested());

        Slot memory floor = hook.position(0, true);
        Slot memory legs = hook.position(0, false);
        assertEq(floor.lower, -1830);
        assertEq(floor.upper, 1830);
        assertEq(legs.lower, -1830);
        assertEq(legs.upper, 1830);
        assertEq(floor.liquidity, (uint256(floor.liquidity) + legs.liquidity) / 10);
        assertGt(legs.liquidity, 0);
        assertGt(_placed(), 0);

        (uint256 idle0, uint256 idle1) = hook.idle();
        assertLt(idle0, 1e6);
        assertLt(idle1, 1e6);

        (bool set, int24 lower, int24 upper) = hook.span();
        assertTrue(set);
        assertEq(lower, -1830);
        assertEq(upper, 1830);
        _accounted();
    }

    function test_restOnlyOnceAnEpochAndNotInTheLock() public {
        _seeded();
        vm.expectRevert(IPlimsoll.AlreadyRested.selector);
        hook.rest();

        _toDeadline();
        _swapTo(60);
        hook.poke();
        assertFalse(hook.rested());
        vm.warp(hook.deadline() - LOCK);
        vm.expectRevert(IPlimsoll.Locked.selector);
        hook.rest();
        hook.poke();
        assertFalse(hook.rested());
    }

    function test_restWaitsForThePoolPriceToSitAtTheMark() public {
        _seeded();
        _toDeadline();
        _swapTo(60);

        vm.expectRevert(IPlimsoll.PriceOffMark.selector);
        hook.rest();
        hook.poke();
        assertFalse(hook.rested());

        vm.warp(block.timestamp + 12);
        vm.expectRevert(IPlimsoll.PriceOffMark.selector);
        hook.rest();

        vm.warp(block.timestamp + 2 hours);
        hook.rest();
        assertTrue(hook.rested());
        (int24 lower, int24 upper) = hook.frame();
        assertEq(hook.position(0, true).lower, lower);
        assertEq(hook.position(0, true).upper, upper);
        _placed();
        _accounted();
    }

    function test_runThroughVaultRestsOnOneSideAndTheMarkStopsAtItsEnd() public {
        _seeded();
        vm.warp(block.timestamp + 1 days);
        _swapTo(-3000);
        assertEq(_tick(), -3000);

        _toDeadline();
        // the price past the vault's liquidity reads as the end of it
        assertApproxEqAbs(hook.smoothedTick() >> 32, -1830, 1);
        hook.poke();
        assertTrue(hook.rested());

        assertEq(hook.position(0, true).liquidity, 0);
        assertEq(hook.position(0, false).liquidity, 0);
        assertEq(hook.position(2, false).liquidity, 0);
        Slot memory above = hook.position(1, false);
        assertGt(above.liquidity, 0);
        assertGe(above.lower, -1830);
        (, int24 top) = hook.frame();
        assertEq(above.upper, top);

        (, uint256 held1) = hook.tokensAt(_price());
        assertLt(held1, 1e6);
        (bool set, int24 lower, int24 upper) = hook.span();
        assertTrue(set);
        assertEq(lower, above.lower);
        assertEq(upper, above.upper);
        _placed();
        _accounted();
    }

    function test_sliverOfTheScarceTokenDoesNotWidenWhereTheMarkIsRead() public {
        _seeded();
        vm.warp(block.timestamp + 1 days);
        _swapTo(-3000);
        _toDeadline();
        hook.poke();
        // all in token0 now, resting above the price. The price comes back a few ticks into it
        vm.warp(block.timestamp + 1 days);
        _swapTo(-1812);
        _toDeadline();
        hook.poke();
        assertTrue(hook.rested());

        (int24 bottom, int24 top) = hook.frame();
        Slot memory across = hook.position(0, false);
        Slot memory above = hook.position(1, false);
        assertGt(across.liquidity, 0);
        assertLt(uint256(across.liquidity) * 100, above.liquidity);
        assertEq(across.lower, bottom);

        // the sliver across the whole range is not somewhere the price has to pay to cross
        (bool set, int24 lower, int24 upper) = hook.span();
        assertTrue(set);
        assertEq(lower, above.lower);
        assertEq(upper, top);
        assertGt(lower, bottom + 1000);
        _placed();
        _accounted();
    }

    function test_pastTheGuardNothingGoesAcrossTheRangeWhateverTheVaultHolds() public {
        _seeded();
        // trade up first, so the vault has earned some token1, then run the price out the bottom
        vm.warp(block.timestamp + 1 days);
        _swapTo(900);
        vm.warp(block.timestamp + 1 days);
        _swapTo(-3000);
        _toDeadline();
        (uint256 held0, uint256 held1) = hook.tokensAt(_price());
        assertGt(held1, 1e15);
        assertGt(held0, held1);
        hook.poke();
        assertTrue(hook.rested());

        // the pool price is parked where it cost nothing to put: nothing is placed around it,
        // and each token rests on its own side of the mark and of the price
        assertEq(hook.position(0, true).liquidity, 0);
        assertEq(hook.position(0, false).liquidity, 0);
        Slot memory above = hook.position(1, false);
        Slot memory below = hook.position(2, false);
        assertGt(above.liquidity, 0);
        assertGt(below.liquidity, 0);
        assertGe(above.lower, -1830);
        assertLe(below.upper, -3000);
        _placed();
        _accounted();
    }

    // later deposits

    function test_laterDepositJoinsInTheVaultsProportionsAndDilutesNobody() public {
        _seeded();
        vm.warp(block.timestamp + 1 days);
        _swapTo(300);
        vm.warp(block.timestamp + 1 days);
        _commit(cy, 200e18, 200e18);

        _toDeadline();
        uint160 at = hook.mark();
        (uint256 was0, uint256 was1) = hook.tokensAt(at);
        uint256 supply = hook.totalShares();
        // an exit of one share closes the epoch and leaves the book where it was
        vm.prank(ann);
        hook.exit(1, 0, 0);
        supply -= 1;

        (uint256 back0, uint256 back1) = hook.owed(cy);
        uint256 in0 = 200e18 - back0;
        uint256 in1 = 200e18 - back1;
        assertGt(back0, 10e18);
        assertLt(back1, 1e6);
        assertApproxEqRel(in0 * was1, in1 * was0, 1e6);
        assertApproxEqRel(hook.sharesOf(cy) * was1, supply * in1, 1e6);

        // a share is backed by at least what it was, and by no more than dust above it
        (uint256 now0, uint256 now1) = hook.tokensAt(at);
        assertGe(now0 * supply + 1e24, was0 * hook.totalShares());
        assertGe(now1 * supply + 1e24, was1 * hook.totalShares());
        assertApproxEqRel(now0 * supply, was0 * hook.totalShares(), 1e6);
        assertApproxEqRel(now1 * supply, was1 * hook.totalShares(), 1e6);
        hook.poke();
        assertTrue(hook.rested());
        _placed();
        _accounted();
    }

    // exits

    function test_exitTakesItsSliceOfPositionsFeesAndIdle() public {
        _seeded();
        vm.warp(block.timestamp + 1 days);
        uint160 home = _price();
        (uint256 flat0, uint256 flat1) = hook.tokensAt(home);
        _swapTo(-500);
        _swapToPrice(home, false);
        (uint256 held0, uint256 held1) = hook.tokensAt(home);
        assertGt(held0, flat0);
        assertGt(held1, flat1);

        uint256 shares = hook.sharesOf(ann) / 2;
        uint256 supply = hook.totalShares();
        uint256 had0 = currency0.balanceOf(ann);
        uint256 had1 = currency1.balanceOf(ann);
        vm.prank(ann);
        (uint256 out0, uint256 out1) = hook.exit(shares, 0, 0);

        assertApproxEqAbs(out0, held0 * shares / supply, 16);
        assertApproxEqAbs(out1, held1 * shares / supply, 16);
        assertLe(out0, held0 * shares / supply);
        assertLe(out1, held1 * shares / supply);
        assertEq(currency0.balanceOf(ann), had0 + out0);
        assertEq(currency1.balanceOf(ann), had1 + out1);
        assertEq(hook.totalShares(), supply - shares);
        _placed();
        _accounted();
    }

    function test_exitHonoursTheCallersMinimum() public {
        _seeded();
        uint256 shares = hook.sharesOf(ann);
        vm.startPrank(ann);
        vm.expectRevert(IPlimsoll.BelowMinimum.selector);
        hook.exit(shares, 1_001e18, 0);
        vm.expectRevert(IPlimsoll.NotEnoughShares.selector);
        hook.exit(shares + 1, 0, 0);
        vm.expectRevert(IPlimsoll.NotEnoughShares.selector);
        hook.exit(0, 0, 0);
        hook.exit(shares, 990e18, 990e18);
        vm.stopPrank();
    }

    function test_exitsStayOpenInTheLockAndBeforeTheVaultHasRested() public {
        _seeded();
        vm.warp(hook.deadline() - 10);
        assertTrue(hook.locked());
        uint256 third = hook.sharesOf(ann) / 3;
        vm.prank(ann);
        hook.exit(third, 0, 0);

        _toDeadline();
        _swapTo(80);
        hook.poke();
        assertFalse(hook.rested());
        uint256 rest = hook.sharesOf(ann);
        vm.prank(ann);
        hook.exit(rest, 0, 0);
        assertEq(hook.sharesOf(ann), 0);
        _placed();
        _accounted();
    }

    function test_everyoneOutLeavesOnlyWhatTheDeadSharesHold() public {
        _seeded();
        vm.startPrank(ann);
        hook.exit(hook.sharesOf(ann), 0, 0);
        vm.stopPrank();
        vm.startPrank(bob);
        hook.exit(hook.sharesOf(bob), 0, 0);
        vm.stopPrank();

        assertApproxEqAbs(hook.totalShares(), DEAD, 4);
        (uint256 left0, uint256 left1) = hook.tokensAt(_price());
        assertLt(_worth(left0, left1, _price()), 2 * DEAD);
        assertGt(left0, 0);
        assertGt(left1, 0);
        _accounted();

        // and the vault can be joined again, in the proportions it was left in
        _commit(cy, 100e18, 100e18);
        _toDeadline();
        hook.poke();
        assertGt(hook.sharesOf(cy), 0);
        (uint256 back0, uint256 back1) = hook.owed(cy);
        assertLt(back0 + back1, 2e18);
        _accounted();
    }

    function test_manyTinyExitsTakeNoMoreThanOneLargeOne() public {
        _seeded();
        vm.warp(block.timestamp + 1 days);
        _swapTo(137);
        uint160 price = _price();
        uint256 shares = hook.sharesOf(bob);
        uint256 start = vm.snapshotState();

        vm.prank(bob);
        (uint256 whole0, uint256 whole1) = hook.exit(600, 0, 0);
        (uint256 after0, uint256 after1) = hook.tokensAt(price);

        vm.revertToState(start);
        uint256 dust0;
        uint256 dust1;
        vm.startPrank(bob);
        for (uint256 i; i < 600; ++i) {
            (uint256 out0, uint256 out1) = hook.exit(1, 0, 0);
            dust0 += out0;
            dust1 += out1;
        }
        vm.stopPrank();
        assertLe(dust0, whole0);
        assertLe(dust1, whole1);
        (uint256 left0, uint256 left1) = hook.tokensAt(price);
        assertGe(left0, after0);
        assertGe(left1, after1);
        assertEq(hook.sharesOf(bob), shares - 600);
        _placed();
        _accounted();
    }

    // the deadline

    function test_closeIsStruckAtTheDeadlineMarkHoweverLateItRuns() public {
        _seeded();
        _commit(cy, 100e18, 100e18);
        vm.warp(hook.deadline() - 3 hours);
        _swapTo(40);
        uint32 due = hook.deadline();
        uint256 start = vm.snapshotState();

        _toDeadline();
        uint160 at = hook.mark();
        hook.poke();
        (int24 lower, int24 upper) = hook.frame();
        uint256 joined = hook.sharesOf(cy);
        assertEq(hook.deadline(), due + EPOCH);
        assertGt(joined, 0);

        vm.revertToState(start);
        vm.warp(due + 1 days);
        _swapTo(900);
        vm.warp(due + 2 days);
        vm.expectEmit(address(hook));
        emit IPlimsoll.Closed(due, at, lower, upper);
        hook.poke();

        assertApproxEqRel(hook.sharesOf(cy), joined, 1e15);
        assertEq(hook.deadline(), uint32(block.timestamp) + EPOCH);
        _accounted();
    }

    function test_closeALittleLateKeepsTheCalendar() public {
        _seeded();
        uint32 due = hook.deadline();
        vm.warp(due + LOCK);
        hook.poke();
        assertEq(hook.deadline(), due + EPOCH);
    }

    function test_swapAfterTheDeadlineDoesNotCloseButFixesTheMark() public {
        _seeded();
        uint32 due = hook.deadline();
        vm.warp(due + 60);
        uint160 at = hook.mark();
        _swapTo(200);
        assertEq(hook.deadline(), due);

        vm.warp(due + 600);
        (int24 lower, int24 upper) = hook.frame();
        vm.expectEmit(address(hook));
        emit IPlimsoll.Closed(due, at, lower, upper);
        hook.poke();
    }

    // reentrancy and the native token

    function test_nativeTokenGoesInAndComesOutAsValue() public {
        _open(Currency.wrap(address(0)), currency1, 0x7777);
        address dee = _person("dee");
        (uint160 lo, uint160 hi) = _band();

        vm.startPrank(dee);
        vm.expectRevert(IPlimsoll.WrongValue.selector);
        hook.commit{value: 1 ether}(2 ether, 2e18, lo, hi);
        hook.commit{value: 50 ether}(50 ether, 50e18, lo, hi);
        vm.stopPrank();
        assertEq(address(hook).balance, 50 ether);

        _toDeadline();
        hook.poke();
        assertTrue(hook.rested());
        assertLt(address(hook).balance, 1 ether);
        _accounted();

        uint256 had = dee.balance;
        vm.startPrank(dee);
        (uint256 out0,) = hook.exit(hook.sharesOf(dee), 0, 0);
        hook.withdraw();
        vm.stopPrank();
        assertGt(out0, 49 ether);
        assertGt(dee.balance, had + 49 ether);
        _accounted();
    }

    function test_tokenPoolRefusesValue() public {
        (uint160 lo, uint160 hi) = _band();
        vm.deal(ann, 1 ether);
        vm.prank(ann);
        vm.expectRevert(IPlimsoll.WrongValue.selector);
        hook.commit{value: 1}(1e18, 1e18, lo, hi);
    }
}
