// SPDX-License-Identifier: MIT
pragma solidity ^0.8.26;

import {Test} from "forge-std/Test.sol";
import {TickMath} from "v4-core/src/libraries/TickMath.sol";
import {SqrtPriceMath} from "v4-core/src/libraries/SqrtPriceMath.sol";
import {Placement, Placed, Tokens} from "../src/libraries/Placement.sol";

contract PlacementTest is Test {
    struct Slot {
        uint256 liquidity;
        int256 lower;
        int256 upper;
    }

    struct Case {
        uint256 amount0;
        uint256 amount1;
        int256 lower;
        int256 upper;
        uint256 sqrtPrice;
        uint256 anchor;
        bool across;
        Slot[3] slots;
        uint256 left0;
        uint256 left1;
    }

    /// Numbers produced by model/fixed.py. Regenerate with: python3 model/vectors.py
    function test_matchesModel() public view {
        Case[] memory cases = abi.decode(vm.parseBytes(vm.readFile("test/vectors/placement.hex")), (Case[]));
        assertGt(cases.length, 0);
        for (uint256 i; i < cases.length; ++i) {
            Case memory c = cases[i];
            (Placed[3] memory out, uint256 left0, uint256 left1) = Placement.place(
                Tokens(
                    c.amount0,
                    c.amount1,
                    int24(c.lower),
                    int24(c.upper),
                    uint160(c.sqrtPrice),
                    uint160(c.anchor),
                    10,
                    c.across
                )
            );
            for (uint256 j; j < 3; ++j) {
                assertEq(out[j].liquidity, c.slots[j].liquidity);
                assertEq(out[j].lower, c.slots[j].lower);
                assertEq(out[j].upper, c.slots[j].upper);
            }
            assertEq(left0, c.left0);
            assertEq(left1, c.left1);
        }
    }

    /// Amounts stay under 2^72: a balance that size in ten ticks is already past what a pool can hold.
    struct Seed {
        uint72 amount0;
        uint72 amount1;
        int24 tick;
        uint64 offset;
        int16 below;
        uint16 width;
        int8 away;
        bool anchored;
    }

    function testFuzz_neverCostsMoreThanItWasGiven(Seed memory s) public pure {
        int24 tick = int24(bound(s.tick, -300_000, 300_000));
        uint160 sqrtPrice = TickMath.getSqrtPriceAtTick(tick) + s.offset % 1e6;
        int24 lower = (tick - int24(bound(s.below, -300, 3000))) / 10 * 10;
        int24 upper = lower + int24(uint24(bound(s.width, 1, 400))) * 10;
        uint160 anchor = s.anchored ? TickMath.getSqrtPriceAtTick(tick + s.away) : 0;
        (Placed[3] memory out, uint256 left0, uint256 left1) =
            Placement.place(Tokens(s.amount0, s.amount1, lower, upper, sqrtPrice, anchor, 10, s.away % 5 != 0));
        for (uint256 j; j < 3; ++j) {
            if (out[j].liquidity == 0) continue;
            assertGe(out[j].lower, lower);
            assertLe(out[j].upper, upper);
            assertLt(out[j].lower, out[j].upper);
        }
        (uint256 cost0, uint256 cost1) = _cost(out, sqrtPrice);
        assertEq(cost0 + left0, s.amount0);
        assertEq(cost1 + left1, s.amount1);
    }

    function _cost(Placed[3] memory out, uint160 sqrtPrice) internal pure returns (uint256 cost0, uint256 cost1) {
        for (uint256 j; j < 3; ++j) {
            if (out[j].liquidity == 0) continue;
            uint160 a = TickMath.getSqrtPriceAtTick(out[j].lower);
            uint160 b = TickMath.getSqrtPriceAtTick(out[j].upper);
            if (sqrtPrice <= a) {
                cost0 += SqrtPriceMath.getAmount0Delta(a, b, out[j].liquidity, true);
            } else if (sqrtPrice >= b) {
                cost1 += SqrtPriceMath.getAmount1Delta(a, b, out[j].liquidity, true);
            } else {
                cost0 += SqrtPriceMath.getAmount0Delta(sqrtPrice, b, out[j].liquidity, true);
                cost1 += SqrtPriceMath.getAmount1Delta(a, sqrtPrice, out[j].liquidity, true);
            }
        }
    }

    function testFuzz_leftoversSitOnTheirOwnSideOfThePrice(uint72 amount0, uint72 amount1, int24 tick, uint16 width)
        public
        pure
    {
        tick = int24(bound(tick, -300_000, 300_000));
        uint160 sqrtPrice = TickMath.getSqrtPriceAtTick(tick) + 1;
        int24 lower = (tick - 2000) / 10 * 10;
        int24 upper = lower + int24(uint24(bound(width, 1, 400))) * 10;
        (Placed[3] memory out,,) = Placement.place(Tokens(amount0, amount1, lower, upper, sqrtPrice, 0, 10, true));
        if (out[1].liquidity != 0) assertGt(TickMath.getSqrtPriceAtTick(out[1].lower), sqrtPrice);
        if (out[2].liquidity != 0) assertLe(TickMath.getSqrtPriceAtTick(out[2].upper), sqrtPrice);
    }

    /// @dev Where a unit of liquidity costs thousands of units of token0, what is left after the
    /// position across the range can afford another unit of it.
    function testFuzz_noTwoSlotsShareARange(uint256 amount, int24 tick, uint16 beyond, uint16 width, bool under)
        public
        pure
    {
        amount = bound(amount, 1e15, 2 ** 80);
        tick = int24(bound(tick, -204_000, -199_000));
        int24 lower;
        int24 upper;
        if (under) {
            lower = tick / 10 * 10 + int24(uint24(bound(beyond, 0, 300))) * 10;
            upper = lower + int24(uint24(bound(width, 1, 400))) * 10;
        } else {
            upper = tick / 10 * 10 - 10 - int24(uint24(bound(beyond, 0, 300))) * 10;
            lower = upper - int24(uint24(bound(width, 1, 400))) * 10;
        }
        uint160 sqrtPrice = TickMath.getSqrtPriceAtTick(tick);
        uint256 dollars = amount * sqrtPrice / 2 ** 96 * sqrtPrice / 2 ** 96;
        (Placed[3] memory out,,) = Placement.place(Tokens(amount, dollars, lower, upper, sqrtPrice, 0, 10, true));
        for (uint256 i; i < 3; ++i) {
            for (uint256 j = i + 1; j < 3; ++j) {
                if (out[i].liquidity == 0 || out[j].liquidity == 0) continue;
                assertFalse(out[i].lower == out[j].lower && out[i].upper == out[j].upper);
            }
        }
    }
}
