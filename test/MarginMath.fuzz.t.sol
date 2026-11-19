// SPDX-License-Identifier: MIT
pragma solidity ^0.8.26;

import {Test} from "forge-std/Test.sol";
import {TickMath} from "v4-core/src/libraries/TickMath.sol";
import {FullMath} from "v4-core/src/libraries/FullMath.sol";
import {MarginMath, Leg, Book} from "../src/libraries/MarginMath.sol";

contract MarginMathFuzz is Test {
    uint256 internal constant Q96 = 1 << 96;

    /// Value arithmetic rounds a handful of times per position, and one unit of token0 lost to
    /// rounding is worth the price in token1.
    function _dust(uint160 sqrtPrice) internal pure returns (int256) {
        return int256(32 * (1 + MarginMath.quote(1, sqrtPrice, true)));
    }

    struct Seed {
        int24 markTick;
        uint64 markOffset;
        int24[4] lower;
        uint16[4] width;
        uint96[4] liquidity;
        uint96 held0;
        uint96 held1;
        uint64 lineHeld0;
        uint64 lineHeld1;
        uint16 bandBps;
    }

    function _leg(int24 around, int24 lower, uint16 width, uint96 liquidity) internal pure returns (Leg memory) {
        int24 lo = around + int24(bound(lower, -30_000, 30_000));
        int24 hi = lo + int24(uint24(bound(width, 1, 30_000)));
        return Leg(
            uint128(bound(liquidity, 1, type(uint96).max)),
            TickMath.getSqrtPriceAtTick(lo),
            TickMath.getSqrtPriceAtTick(hi)
        );
    }

    function _build(Seed memory s)
        internal
        pure
        returns (Book memory ref, Book memory book, uint160 mark, uint256 band)
    {
        int24 tick = int24(bound(s.markTick, -300_000, 300_000));
        mark = TickMath.getSqrtPriceAtTick(tick) + s.markOffset % 1e6;
        ref.legs = new Leg[](2);
        ref.legs[0] = _leg(tick, s.lower[0], s.width[0], s.liquidity[0]);
        ref.legs[1] = _leg(tick, s.lower[3], s.width[3], s.liquidity[3]);
        ref.held0 = s.lineHeld0;
        ref.held1 = s.lineHeld1;
        book.legs = new Leg[](2);
        book.legs[0] = _leg(tick, s.lower[1], s.width[1], s.liquidity[1]);
        book.legs[1] = _leg(tick, s.lower[2], s.width[2], s.liquidity[2]);
        book.held0 = s.held0;
        book.held1 = s.held1;
        band = Q96 + Q96 * bound(s.bandBps, 1, 5000) / 10_000;
    }

    function _interval(uint160 mark, uint256 band) internal pure returns (uint256 lo, uint256 hi) {
        lo = FullMath.mulDiv(mark, Q96, band);
        hi = FullMath.mulDivRoundingUp(mark, band, Q96);
    }

    function testFuzz_noPriceInTheIntervalBeatsWorstGap(Seed memory s, uint256 pick) public pure {
        (Book memory ref, Book memory book, uint160 mark, uint256 band) = _build(s);
        (uint256 lo, uint256 hi) = _interval(mark, band);
        uint160 at = uint160(bound(pick, lo, hi));
        assertGe(MarginMath.worstGap(ref, book, lo, hi) + _dust(at), MarginMath.gap(ref, book, at, true));
    }

    function testFuzz_noPriceAnywhereBeatsTheRequirement(Seed memory s, uint256 pick) public pure {
        (Book memory ref, Book memory book,,) = _build(s);
        uint160 at = uint160(bound(pick, TickMath.MIN_SQRT_PRICE, TickMath.getSqrtPriceAtTick(400_000)));
        assertGe(MarginMath.requirement(ref, book) + _dust(at), MarginMath.gap(ref, book, at, true));
    }

    function testFuzz_widerIntervalNeverNeedsLess(Seed memory s, uint16 extraBps) public pure {
        (Book memory ref, Book memory book, uint160 mark, uint256 band) = _build(s);
        (uint256 lo, uint256 hi) = _interval(mark, band);
        (uint256 lo2, uint256 hi2) = _interval(mark, band + Q96 * bound(extraBps, 1, 5000) / 10_000);
        assertGe(MarginMath.worstGap(ref, book, lo2, hi2) + _dust(uint160(hi2)), MarginMath.worstGap(ref, book, lo, hi));
        assertGe(MarginMath.requirement(ref, book) + _dust(uint160(hi2)), MarginMath.worstGap(ref, book, lo2, hi2));
    }

    function testFuzz_bookInTheReferenceRangeOwesNothing(Seed memory s, uint256 pick) public pure {
        (Book memory ref,, uint160 mark, uint256 band) = _build(s);
        Book memory book;
        book.legs = new Leg[](2);
        book.legs[0] = ref.legs[0];
        book.legs[1] = ref.legs[1];
        book.held0 = ref.held0;
        book.held1 = ref.held1;
        (uint256 lo, uint256 hi) = _interval(mark, band);
        uint160 at = uint160(bound(pick, lo, hi));
        assertLe(MarginMath.gap(ref, book, at, true), _dust(at));
        assertLe(MarginMath.gap(ref, book, at, false), 0);
        assertLe(MarginMath.worstGap(ref, book, lo, hi), _dust(uint160(hi)));
        assertLe(MarginMath.requirement(ref, book), _dust(TickMath.MAX_SQRT_PRICE - 1));
        assertEq(MarginMath.settlement(type(uint128).max, ref, book, mark), 0);
    }

    function testFuzz_settlementNeverExceedsBondOrGap(Seed memory s, uint128 bond) public pure {
        (Book memory ref, Book memory book, uint160 mark,) = _build(s);
        uint256 paid = MarginMath.settlement(bond, ref, book, mark);
        assertLe(paid, bond);
        int256 g = MarginMath.gap(ref, book, mark, false);
        assertLe(int256(paid), g > 0 ? g : int256(0));
    }

    function testFuzz_roundingGoesAgainstTheReceiver(Seed memory s) public pure {
        (Book memory ref, Book memory book, uint160 mark,) = _build(s);
        assertLe(MarginMath.value(book, mark, false), MarginMath.value(book, mark, true));
        assertLe(MarginMath.value(ref, mark, false), MarginMath.value(ref, mark, true));
        assertLe(MarginMath.gap(ref, book, mark, false), MarginMath.gap(ref, book, mark, true));
    }
}
