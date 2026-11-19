// SPDX-License-Identifier: MIT
pragma solidity ^0.8.26;

import {TickMath} from "v4-core/src/libraries/TickMath.sol";
import {SqrtPriceMath} from "v4-core/src/libraries/SqrtPriceMath.sol";
import {FullMath} from "v4-core/src/libraries/FullMath.sol";
import {FixedPoint96} from "v4-core/src/libraries/FixedPoint96.sol";

struct Placed {
    uint128 liquidity;
    int24 lower;
    int24 upper;
}

/// @param anchor Zero, or a second price. Slot 0 is then no larger than the balances would
/// allow at the anchor, and the leftovers keep to their own side of it as well.
/// @param across False leaves slot 0 empty: each balance rests on its own side and nothing
/// spans the range. For a pool price that sits where it cost nothing to put.
struct Tokens {
    uint256 amount0;
    uint256 amount1;
    int24 lower;
    int24 upper;
    uint160 sqrtPrice;
    uint160 anchor;
    int24 spacing;
    bool across;
}

/// @notice Where two token balances go when they are put into a range with no swap.
/// @dev Slot 0 is across the whole range, as much as both balances allow. Slot 1 is token0
/// left over, single-sided from the edge of the price's tick interval up to the top of the
/// range. Slot 2 is token1 left over, from the bottom of the range up to that interval. No two
/// slots ever share a range: with the price outside the range a leftover would cover all of
/// it, and is added to slot 0 instead.
/// Liquidity rounds down and its cost rounds up, as the pool charges it, so the three never
/// cost more than was given.
library Placement {
    error TooMuchLiquidity();

    function place(Tokens memory t) internal pure returns (Placed[3] memory out, uint256 left0, uint256 left1) {
        uint160 sqrtLower = TickMath.getSqrtPriceAtTick(t.lower);
        uint160 sqrtUpper = TickMath.getSqrtPriceAtTick(t.upper);
        left0 = t.amount0;
        left1 = t.amount1;

        uint128 across = t.across ? _across(t.amount0, t.amount1, sqrtLower, sqrtUpper, t.sqrtPrice, t.anchor) : 0;
        if (across != 0) {
            (uint256 cost0, uint256 cost1) = _cost(across, sqrtLower, sqrtUpper, t.sqrtPrice);
            left0 -= cost0;
            left1 -= cost1;
            out[0] = Placed(across, t.lower, t.upper);
        }

        (int24 down, int24 up) = _sides(t.sqrtPrice, t.anchor, t.spacing);
        if (up < t.lower) up = t.lower;
        if (down > t.upper) down = t.upper;
        if (up < t.upper) {
            uint160 from = TickMath.getSqrtPriceAtTick(up);
            uint128 liquidity = _narrow(_for0(from, sqrtUpper, left0));
            if (liquidity != 0 && up == t.lower) {
                // with the price under the range this is the whole range again: one position
                liquidity = _narrow(uint256(out[0].liquidity) + liquidity);
                left0 = t.amount0 - SqrtPriceMath.getAmount0Delta(sqrtLower, sqrtUpper, liquidity, true);
                out[0] = Placed(liquidity, t.lower, t.upper);
            } else if (liquidity != 0) {
                left0 -= SqrtPriceMath.getAmount0Delta(from, sqrtUpper, liquidity, true);
                out[1] = Placed(liquidity, up, t.upper);
            }
        }
        if (down > t.lower) {
            uint160 to = TickMath.getSqrtPriceAtTick(down);
            uint128 liquidity = _narrow(_for1(sqrtLower, to, left1));
            if (liquidity != 0 && down == t.upper) {
                liquidity = _narrow(uint256(out[0].liquidity) + liquidity);
                left1 = t.amount1 - SqrtPriceMath.getAmount1Delta(sqrtLower, sqrtUpper, liquidity, true);
                out[0] = Placed(liquidity, t.lower, t.upper);
            } else if (liquidity != 0) {
                left1 -= SqrtPriceMath.getAmount1Delta(sqrtLower, to, liquidity, true);
                out[2] = Placed(liquidity, t.lower, down);
            }
        }
    }

    function _across(
        uint256 amount0,
        uint256 amount1,
        uint160 sqrtLower,
        uint160 sqrtUpper,
        uint160 sqrtPrice,
        uint160 anchor
    ) private pure returns (uint128) {
        uint256 liquidity = _both(amount0, amount1, sqrtLower, sqrtUpper, sqrtPrice);
        if (anchor != 0) {
            uint256 there = _both(amount0, amount1, sqrtLower, sqrtUpper, anchor);
            if (there < liquidity) liquidity = there;
        }
        return _narrow(liquidity);
    }

    /// @dev The smaller of what each balance allows is taken before narrowing, so a price a
    /// hair inside one end of the range, where one side alone would overflow, still places.
    function _both(uint256 amount0, uint256 amount1, uint160 sqrtLower, uint160 sqrtUpper, uint160 sqrtPrice)
        private
        pure
        returns (uint256)
    {
        if (sqrtPrice <= sqrtLower) return _for0(sqrtLower, sqrtUpper, amount0);
        if (sqrtPrice >= sqrtUpper) return _for1(sqrtLower, sqrtUpper, amount1);
        uint256 by0 = _for0(sqrtPrice, sqrtUpper, amount0);
        uint256 by1 = _for1(sqrtLower, sqrtPrice, amount1);
        return by0 < by1 ? by0 : by1;
    }

    function _for0(uint160 a, uint160 b, uint256 amount0) private pure returns (uint256) {
        return FullMath.mulDiv(amount0, FullMath.mulDiv(a, b, FixedPoint96.Q96), b - a);
    }

    function _for1(uint160 a, uint160 b, uint256 amount1) private pure returns (uint256) {
        return FullMath.mulDiv(amount1, FixedPoint96.Q96, b - a);
    }

    function _narrow(uint256 liquidity) private pure returns (uint128) {
        if (liquidity > type(uint128).max) revert TooMuchLiquidity();
        return uint128(liquidity);
    }

    /// @dev The aligned ticks just below and just above the price, widened to clear the anchor.
    function _sides(uint160 sqrtPrice, uint160 anchor, int24 spacing) private pure returns (int24 down, int24 up) {
        down = _floor(TickMath.getTickAtSqrtPrice(sqrtPrice), spacing);
        up = down + spacing;
        if (anchor != 0) {
            int24 below = _floor(TickMath.getTickAtSqrtPrice(anchor), spacing);
            if (below < down) down = below;
            if (below + spacing > up) up = below + spacing;
        }
    }

    function _cost(uint128 liquidity, uint160 sqrtLower, uint160 sqrtUpper, uint160 sqrtPrice)
        private
        pure
        returns (uint256 cost0, uint256 cost1)
    {
        if (sqrtPrice <= sqrtLower) {
            cost0 = SqrtPriceMath.getAmount0Delta(sqrtLower, sqrtUpper, liquidity, true);
        } else if (sqrtPrice >= sqrtUpper) {
            cost1 = SqrtPriceMath.getAmount1Delta(sqrtLower, sqrtUpper, liquidity, true);
        } else {
            cost0 = SqrtPriceMath.getAmount0Delta(sqrtPrice, sqrtUpper, liquidity, true);
            cost1 = SqrtPriceMath.getAmount1Delta(sqrtLower, sqrtPrice, liquidity, true);
        }
    }

    function _floor(int24 tick, int24 spacing) private pure returns (int24) {
        int24 whole = tick / spacing;
        if (tick % spacing < 0) --whole;
        return whole * spacing;
    }
}
