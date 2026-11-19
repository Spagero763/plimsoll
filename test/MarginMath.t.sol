// SPDX-License-Identifier: MIT
pragma solidity ^0.8.26;

import {Test} from "forge-std/Test.sol";
import {MarginMath, Leg, Book} from "../src/libraries/MarginMath.sol";

/// Every number here was produced by the integer model in model/fixed.py.
/// Regenerate with: python3 model/vectors.py
contract MarginMathVectors is Test {
    struct Case {
        uint256 mark;
        uint256 lo;
        uint256 hi;
        uint256 refLiquidity;
        uint256 refLower;
        uint256 refUpper;
        uint256 wallLiquidity;
        uint256 wallLower;
        uint256 wallUpper;
        uint256 lineHeld0;
        uint256 lineHeld1;
        uint256 aLiquidity;
        uint256 aLower;
        uint256 aUpper;
        uint256 bLiquidity;
        uint256 bLower;
        uint256 bUpper;
        uint256 held0;
        uint256 held1;
        uint256 bond;
        uint256 valueDown;
        uint256 valueUp;
        int256 gapDown;
        int256 gapUp;
        int256 worstGap;
        int256 requirement;
        uint256 paid;
    }

    Case[] internal cases;

    function setUp() public {
        Case[] memory loaded = abi.decode(vm.parseBytes(vm.readFile("test/vectors/margin.hex")), (Case[]));
        for (uint256 i; i < loaded.length; ++i) {
            cases.push(loaded[i]);
        }
    }

    function _unpack(Case memory c) internal pure returns (Book memory ref, Book memory book, uint160 mark) {
        ref.legs = new Leg[](2);
        ref.legs[0] = Leg(uint128(c.refLiquidity), uint160(c.refLower), uint160(c.refUpper));
        ref.legs[1] = Leg(uint128(c.wallLiquidity), uint160(c.wallLower), uint160(c.wallUpper));
        ref.held0 = c.lineHeld0;
        ref.held1 = c.lineHeld1;
        book.legs = new Leg[](2);
        book.legs[0] = Leg(uint128(c.aLiquidity), uint160(c.aLower), uint160(c.aUpper));
        book.legs[1] = Leg(uint128(c.bLiquidity), uint160(c.bLower), uint160(c.bUpper));
        book.held0 = c.held0;
        book.held1 = c.held1;
        mark = uint160(c.mark);
    }

    function test_matchesModel_value() public view {
        assertGt(cases.length, 0);
        for (uint256 i; i < cases.length; ++i) {
            Case memory c = cases[i];
            (, Book memory book, uint160 mark) = _unpack(c);
            assertEq(MarginMath.value(book, mark, false), c.valueDown);
            assertEq(MarginMath.value(book, mark, true), c.valueUp);
        }
    }

    function test_matchesModel_gap() public view {
        for (uint256 i; i < cases.length; ++i) {
            Case memory c = cases[i];
            (Book memory ref, Book memory book, uint160 mark) = _unpack(c);
            assertEq(MarginMath.gap(ref, book, mark, false), c.gapDown);
            assertEq(MarginMath.gap(ref, book, mark, true), c.gapUp);
        }
    }

    function test_matchesModel_worstGap() public view {
        for (uint256 i; i < cases.length; ++i) {
            Case memory c = cases[i];
            (Book memory ref, Book memory book,) = _unpack(c);
            assertEq(MarginMath.worstGap(ref, book, c.lo, c.hi), c.worstGap);
            assertEq(MarginMath.requirement(ref, book), c.requirement);
        }
    }

    function test_matchesModel_settlement() public view {
        for (uint256 i; i < cases.length; ++i) {
            Case memory c = cases[i];
            (Book memory ref, Book memory book, uint160 mark) = _unpack(c);
            assertEq(MarginMath.settlement(c.bond, ref, book, mark), c.paid);
        }
    }
}
