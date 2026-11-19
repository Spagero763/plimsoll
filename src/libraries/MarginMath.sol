// SPDX-License-Identifier: MIT
pragma solidity ^0.8.26;

import {FullMath} from "v4-core/src/libraries/FullMath.sol";
import {SqrtPriceMath} from "v4-core/src/libraries/SqrtPriceMath.sol";
import {FixedPoint96} from "v4-core/src/libraries/FixedPoint96.sol";
import {TickMath} from "v4-core/src/libraries/TickMath.sol";

struct Leg {
    uint128 liquidity;
    uint160 sqrtLower;
    uint160 sqrtUpper;
}

/// @dev held0 and held1 are fees owed plus undeployed tokens.
struct Book {
    Leg[] legs;
    uint256 held0;
    uint256 held1;
}

/// @notice Values two books at a sqrt price and bounds how far one can stand above the other.
/// @dev The first book is what is owed or allowed: the line, or the ceiling a move is held under.
/// The second is what the vault holds. `up` rounds toward a larger result. Margin checks round
/// the gap up, payments round it down. Positions are valued from liquidity and range, never
/// from the token amounts they hold at spot.
library MarginMath {
    uint256 internal constant Q96 = FixedPoint96.Q96;

    function quote(uint256 amount0, uint160 sqrtPrice, bool up) internal pure returns (uint256) {
        if (up) {
            return FullMath.mulDivRoundingUp(FullMath.mulDivRoundingUp(amount0, sqrtPrice, Q96), sqrtPrice, Q96);
        }
        return FullMath.mulDiv(FullMath.mulDiv(amount0, sqrtPrice, Q96), sqrtPrice, Q96);
    }

    function value(Leg memory leg, uint160 sqrtPrice, bool up) internal pure returns (uint256) {
        if (sqrtPrice <= leg.sqrtLower) {
            return quote(SqrtPriceMath.getAmount0Delta(leg.sqrtLower, leg.sqrtUpper, leg.liquidity, up), sqrtPrice, up);
        }
        if (sqrtPrice >= leg.sqrtUpper) {
            return SqrtPriceMath.getAmount1Delta(leg.sqrtLower, leg.sqrtUpper, leg.liquidity, up);
        }
        return quote(SqrtPriceMath.getAmount0Delta(sqrtPrice, leg.sqrtUpper, leg.liquidity, up), sqrtPrice, up)
            + SqrtPriceMath.getAmount1Delta(leg.sqrtLower, sqrtPrice, leg.liquidity, up);
    }

    function value(Book memory book, uint160 sqrtPrice, bool up) internal pure returns (uint256 total) {
        total = quote(book.held0, sqrtPrice, up) + book.held1;
        for (uint256 i; i < book.legs.length; ++i) {
            total += value(book.legs[i], sqrtPrice, up);
        }
    }

    /// @notice Value of the line minus value of the book. Positive when the book is behind.
    function gap(Book memory line, Book memory book, uint160 sqrtPrice, bool up) internal pure returns (int256) {
        return int256(value(line, sqrtPrice, up)) - int256(value(book, sqrtPrice, !up));
    }

    /// @notice Largest gap at any price a pool can have, with the book held still.
    /// @dev Finite: far above every range both sides are all token1 and the gap is flat, far
    /// below both are all token0 and it shrinks with the price. A bond that covers this covers
    /// the book on every price path.
    function requirement(Book memory line, Book memory book) internal pure returns (int256) {
        return worstGap(line, book, TickMath.MIN_SQRT_PRICE, TickMath.MAX_SQRT_PRICE - 1);
    }

    /// @notice Largest gap at any sqrt price in [lo, hi], with the book held still.
    /// @dev Between range edges the gap is a quadratic in sqrt price, so the maximum sits on a
    /// range edge, an end of the interval, or the vertex of one piece.
    function worstGap(Book memory line, Book memory book, uint256 lo, uint256 hi) internal pure returns (int256 worst) {
        uint256[] memory cuts = new uint256[](2 * (line.legs.length + book.legs.length) + 2);
        cuts[0] = lo;
        cuts[1] = hi;
        uint256 count = 2;
        for (uint256 i; i < line.legs.length; ++i) {
            count = _cut(cuts, count, line.legs[i], lo, hi);
        }
        for (uint256 i; i < book.legs.length; ++i) {
            count = _cut(cuts, count, book.legs[i], lo, hi);
        }
        _sort(cuts, count);

        worst = type(int256).min;
        for (uint256 i; i < count; ++i) {
            // positions that share an edge give the same price twice
            if (i != 0 && cuts[i] == cuts[i - 1]) continue;
            int256 g = gap(line, book, uint160(cuts[i]), true);
            if (g > worst) worst = g;
        }

        for (uint256 i; i + 1 < count; ++i) {
            uint256 vertex = _vertex(line, book, cuts[i], cuts[i + 1]);
            if (vertex != 0) {
                int256 g = gap(line, book, uint160(vertex), true);
                if (g > worst) worst = g;
            }
        }
    }

    /// @dev Where the gap peaks strictly inside (p, q), or zero if it does not.
    function _vertex(Book memory line, Book memory book, uint256 p, uint256 q) private pure returns (uint256) {
        if (q <= p) return 0;
        uint256 mid = (p + q) / 2;
        int256 a = int256(line.held0) - int256(book.held0);
        int256 active;
        for (uint256 j; j < line.legs.length; ++j) {
            (int256 legA, int256 legActive) = _curve(line.legs[j], mid);
            a += legA;
            active += legActive;
        }
        for (uint256 j; j < book.legs.length; ++j) {
            (int256 legA, int256 legActive) = _curve(book.legs[j], mid);
            a -= legA;
            active -= legActive;
        }
        if (a >= 0 || active <= 0) return 0;
        uint256 vertex = (uint256(active) << 96) / uint256(-a);
        return vertex > p && vertex < q ? vertex : 0;
    }

    /// @notice What moves from the bond to depositors at a settlement.
    function settlement(uint256 bond, Book memory line, Book memory book, uint160 mark)
        internal
        pure
        returns (uint256)
    {
        int256 owed = gap(line, book, mark, false);
        if (owed <= 0) return 0;
        return uint256(owed) < bond ? uint256(owed) : bond;
    }

    /// @dev Coefficient on sqrtPrice^2 in token0 units, and the liquidity active at sqrtPrice.
    function _curve(Leg memory leg, uint256 sqrtPrice) private pure returns (int256 a, int256 active) {
        if (sqrtPrice < leg.sqrtLower) {
            a = int256(SqrtPriceMath.getAmount0Delta(leg.sqrtLower, leg.sqrtUpper, leg.liquidity, false));
        } else if (sqrtPrice <= leg.sqrtUpper) {
            a = -int256((uint256(leg.liquidity) << 96) / leg.sqrtUpper);
            active = int256(uint256(leg.liquidity));
        }
    }

    function _cut(uint256[] memory cuts, uint256 count, Leg memory leg, uint256 lo, uint256 hi)
        private
        pure
        returns (uint256)
    {
        if (leg.sqrtLower > lo && leg.sqrtLower < hi) cuts[count++] = leg.sqrtLower;
        if (leg.sqrtUpper > lo && leg.sqrtUpper < hi) cuts[count++] = leg.sqrtUpper;
        return count;
    }

    function _sort(uint256[] memory xs, uint256 count) private pure {
        for (uint256 i = 1; i < count; ++i) {
            uint256 x = xs[i];
            uint256 j = i;
            while (j > 0 && xs[j - 1] > x) {
                xs[j] = xs[j - 1];
                --j;
            }
            xs[j] = x;
        }
    }
}
