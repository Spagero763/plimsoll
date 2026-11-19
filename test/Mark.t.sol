// SPDX-License-Identifier: MIT
pragma solidity ^0.8.26;

import {Test} from "forge-std/Test.sol";
import {TickMath} from "v4-core/src/libraries/TickMath.sol";
import {Mark} from "../src/libraries/Mark.sol";

contract MarkTest is Test {
    using Mark for Mark.State;

    struct Case {
        int256 start;
        uint256 tau;
        int256[8] ticks;
        uint256[8] gaps;
        int256[8] smoothed;
        uint256[8] prices;
    }

    Mark.State internal state;

    /// Numbers produced by model/fixed.py. Regenerate with: python3 model/vectors.py
    function test_matchesModel() public {
        Case[] memory cases = abi.decode(vm.parseBytes(vm.readFile("test/vectors/mark.hex")), (Case[]));
        assertGt(cases.length, 0);
        for (uint256 i; i < cases.length; ++i) {
            Case memory c = cases[i];
            state.start(int24(c.start), 0);
            uint32 time;
            for (uint256 j; j < 8; ++j) {
                time += uint32(c.gaps[j]);
                int64 smoothed = state.update(int24(c.ticks[j]), time, uint32(c.tau));
                assertEq(smoothed, c.smoothed[j]);
                assertEq(Mark.sqrtPrice(smoothed), c.prices[j]);
            }
        }
    }

    function testFuzz_staysBetweenWhereItWasAndWhereThePoolIs(int24 from, int24 to, uint32 dt, uint32 tau) public {
        from = int24(bound(from, -400_000, 400_000));
        to = int24(bound(to, -400_000, 400_000));
        tau = uint32(bound(tau, 1, 7 days));
        dt = uint32(bound(dt, 0, 365 days));
        state.start(from, 1);
        int64 before = state.smoothed;
        int64 target = int64(int256(to) * Mark.ONE + Mark.HALF);
        int64 next = state.update(to, 1 + dt, tau);
        if (target >= before) {
            assertGe(next, before);
            assertLe(next, target);
        } else {
            assertLe(next, before);
            assertGe(next, target);
        }
    }

    function testFuzz_sameBlockChangesNothing(int24 from, int24 to, uint32 tau) public {
        from = int24(bound(from, -400_000, 400_000));
        to = int24(bound(to, -400_000, 400_000));
        tau = uint32(bound(tau, 1, 7 days));
        state.start(from, 100);
        int64 before = state.smoothed;
        assertEq(state.update(to, 100, tau), before);
    }

    function testFuzz_oneBlockPushMovesItByItsWeight(int24 from, int24 push, uint32 tau) public {
        from = int24(bound(from, -300_000, 300_000));
        push = int24(bound(push, -50_000, 50_000));
        tau = uint32(bound(tau, 60, 7 days));
        state.start(from, 1);
        int64 before = state.smoothed;
        int64 next = state.update(from + push, 2, tau);
        int256 moved = int256(next) - int256(before);
        int256 whole = int256(push) * Mark.ONE / int256(uint256(tau) + 1);
        assertApproxEqAbs(moved, whole, 2);
    }

    function testFuzz_twoUpdatesLandWhereOneWould(int24 from, int24 to, uint32 first, uint32 second, uint32 tau)
        public
    {
        from = int24(bound(from, -300_000, 300_000));
        to = int24(bound(to, -300_000, 300_000));
        tau = uint32(bound(tau, 60, 7 days));
        first = uint32(bound(first, 1, 30 days));
        second = uint32(bound(second, 1, 30 days));

        state.start(from, 1);
        int64 once = state.update(to, 1 + first + second, tau);

        state.start(from, 1);
        state.update(to, 1 + first, tau);
        int64 twice = state.update(to, 1 + first + second, tau);

        assertApproxEqAbs(int256(once), int256(twice), 64);
    }

    function testFuzz_decayNeverGrows(uint32 tau, uint32 dt) public pure {
        tau = uint32(bound(tau, 1, 7 days));
        assertLe(Mark.decay(tau, uint256(dt) + 1), Mark.decay(tau, dt));
        assertLe(Mark.decay(tau, dt), 1 << 64);
    }

    function testFuzz_priceIsMonotoneInTheSmoothedTick(int64 a, int64 b) public pure {
        a = int64(bound(a, -400_000 * Mark.ONE, 400_000 * Mark.ONE));
        b = int64(bound(b, -400_000 * Mark.ONE, 400_000 * Mark.ONE));
        if (a > b) (a, b) = (b, a);
        assertLe(Mark.sqrtPrice(a), Mark.sqrtPrice(b));
    }

    function testFuzz_priceAtAWholeTickIsThatTick(int24 tick) public pure {
        tick = int24(bound(tick, -400_000, 400_000));
        assertEq(Mark.sqrtPrice(int64(int256(tick) * Mark.ONE)), TickMath.getSqrtPriceAtTick(tick));
    }
}
