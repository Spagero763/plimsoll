// SPDX-License-Identifier: MIT
pragma solidity ^0.8.26;

import {TickMath} from "v4-core/src/libraries/TickMath.sol";
import {IPlimsoll} from "../src/interfaces/IPlimsoll.sol";
import {Slot, Seat, Bid} from "../src/types/Vault.sol";
import {Rig} from "./utils/Rig.sol";

contract PlimsollSeatTest is Rig {
    uint64 internal constant QUOTE = 3e15;
    uint256 internal constant CAPITAL = 2_000e18;
    uint256 internal constant ANY = type(uint256).max;

    address internal ann;
    address internal bob;
    address internal mgr;
    address internal eve;

    function setUp() public {
        deployFreshManagerAndRouters();
        deployMintAndApprove2Currencies();
        _open(currency0, currency1, 0x4444);
        ann = _person("ann");
        bob = _person("bob");
        mgr = _person("mgr");
        eve = _person("eve");
    }

    function _toDeadline() internal {
        vm.warp(hook.deadline());
    }

    function _bid(address who, uint64 quote, uint256 bond, uint256 most) internal {
        vm.prank(who);
        hook.bid(quote, bond, most);
    }

    /// @dev Two depositors in, a manager seated at the quote with half again what it has to
    /// post, the vault at rest, the second epoch just open.
    function _seated(uint64 quote) internal {
        _commit(ann, 600e18, 600e18);
        _commit(bob, 400e18, 400e18);
        _bid(mgr, quote, 3 * _posts(quote, CAPITAL) / 2, ANY);
        _toDeadline();
        hook.poke();
        assertEq(hook.seat().holder, mgr);
        assertTrue(hook.rested());
    }

    /// @dev Closes the epoch without resting the vault.
    function _closeOnly() internal {
        _toDeadline();
        vm.prank(ann);
        hook.exit(1, 0, 0);
        assertFalse(hook.rested());
    }

    function _earnFees(uint256 trips) internal {
        vm.warp(block.timestamp + 1 days);
        uint160 home = _price();
        for (uint256 i; i < trips; ++i) {
            _swapTo(-900);
            _swapToPrice(home, false);
        }
        vm.warp(block.timestamp + 6 hours);
    }

    function _narrow(int24 half) internal {
        int24 centre = _tick() / 10 * 10;
        vm.prank(mgr);
        hook.reposition(centre - half, centre + half + 10, 0, type(uint160).max);
    }

    // bids

    function test_seatPostsTheMostAnyBookCouldFallShort() public view {
        assertApproxEqAbs(_rate(0), 0.0963e18, 1e14);
        assertApproxEqAbs(_rate(1e16) - _rate(0), 0.010963e18, 1e14);
    }

    function test_bidHasToCarryTheVaultWithATenthToSpare() public {
        _seated(0);
        uint256 stake = _lineWorth(hook.mark());
        uint256 enough = _posts(QUOTE, stake * 110 / 100);

        vm.startPrank(eve);
        vm.expectRevert(IPlimsoll.BondShort.selector);
        hook.bid(QUOTE, enough * 999 / 1000, ANY);
        hook.bid(QUOTE, enough * 1001 / 1000, ANY);
        vm.stopPrank();

        Bid memory rival = hook.rival();
        assertEq(rival.who, eve);
        assertEq(rival.quote, QUOTE);
        assertEq(rival.bond, enough * 1001 / 1000);
        _accounted();
    }

    function test_emptyVaultCannotBeHeldForNothing() public {
        uint256 enough = _posts(QUOTE, LEAST * 110 / 100);
        vm.startPrank(mgr);
        vm.expectRevert(IPlimsoll.BondShort.selector);
        hook.bid(QUOTE, enough - 1e15, ANY);
        hook.bid(QUOTE, enough, ANY);
        vm.stopPrank();

        _toDeadline();
        hook.poke();
        assertEq(hook.seat().holder, mgr);
        assertEq(hook.seat().bond, enough);
    }

    function test_feesPaidIntoTheVaultRaiseNothingARivalMustCarry() public {
        _seated(0);
        uint256 before = _lineWorth(hook.mark());
        _earnFees(4);
        assertGt(_vaultWorth(hook.mark()), before + 1e18);
        assertApproxEqRel(_lineWorth(hook.mark()), before, 1e12);
        _bid(eve, QUOTE, _posts(QUOTE, before * 1101 / 1000), ANY);
    }

    function test_standingBidIsDisplacedOnlyByAQuoteAStepHigher() public {
        _seated(0);
        uint256 bond = _posts(QUOTE, CAPITAL * 12 / 10);
        _bid(eve, QUOTE, bond, ANY);

        vm.startPrank(bob);
        vm.expectRevert(IPlimsoll.Outbid.selector);
        hook.bid(QUOTE, 2 * bond, ANY);
        vm.expectRevert(IPlimsoll.Outbid.selector);
        hook.bid(QUOTE + 1e14 - 1, 2 * bond, ANY);
        hook.bid(QUOTE + 1e14, 2 * bond, ANY);
        vm.stopPrank();

        assertEq(hook.rival().who, bob);
        (, uint256 back) = hook.owed(eve);
        assertEq(back, bond);
        _accounted();
    }

    function test_rivalCanAddToItsBondAndNobodyElseCan() public {
        _seated(0);
        uint256 bond = _posts(QUOTE, CAPITAL * 12 / 10);
        _bid(eve, QUOTE, bond, ANY);

        vm.prank(bob);
        vm.expectRevert(IPlimsoll.BidRefused.selector);
        hook.raiseBid(1e18);
        vm.prank(eve);
        hook.raiseBid(5e18);
        assertEq(hook.rival().bond, bond + 5e18);
        _accounted();
    }

    function test_managerCannotBidAgainstItself() public {
        _seated(0);
        vm.prank(mgr);
        vm.expectRevert(IPlimsoll.BidRefused.selector);
        hook.bid(QUOTE, 1_000e18, ANY);
    }

    // the seat at the close

    function test_winningBidTakesTheSeatAndTheLineIsStruckFromTheVaultsOwnTokens() public {
        _seated(QUOTE);
        Seat memory seat = hook.seat();
        assertEq(seat.quote, QUOTE);
        assertEq(seat.standing, QUOTE);
        assertEq(seat.bond, 3 * _posts(QUOTE, CAPITAL) / 2);
        assertEq(hook.rival().who, address(0));

        uint160 at = hook.mark();
        uint256 worth = _vaultWorth(at);
        assertApproxEqRel(_lineWorth(at), worth * (1e18 + QUOTE) / 1e18, 1e12);
        Slot memory across = hook.line(0);
        (int24 lower, int24 upper) = hook.frame();
        assertEq(across.lower, lower);
        assertEq(across.upper, upper);

        // the bond covers the book at every price, with room
        int256 required = hook.requirement();
        assertGt(required, int256(worth * QUOTE / 1e18) - 1e15);
        assertLt(required, int256(seat.bond));
        _accounted();
    }

    function test_rivalHasToBeatTheIncumbentByAStep() public {
        _seated(QUOTE);
        _bid(eve, QUOTE + 1e14 - 1, _posts(QUOTE + 1e14, CAPITAL * 12 / 10), ANY);
        uint256 posted = hook.rival().bond;
        _toDeadline();
        hook.poke();

        assertEq(hook.seat().holder, mgr);
        (, uint256 back) = hook.owed(eve);
        assertEq(back, posted);
        _accounted();
    }

    function test_rivalAStepAboveTakesTheSeatAndTheOldBondIsReleased() public {
        _seated(QUOTE);
        _bid(eve, QUOTE + 1e14, _posts(QUOTE + 1e14, CAPITAL * 12 / 10), ANY);
        uint256 posted = hook.rival().bond;
        uint256 old = hook.seat().bond;
        _toDeadline();
        uint256 short = _lineWorth(hook.mark()) - _vaultWorth(hook.mark());
        hook.poke();

        assertEq(hook.seat().holder, eve);
        assertEq(hook.seat().quote, QUOTE + 1e14);
        assertEq(hook.seat().bond, posted);
        (, uint256 back) = hook.owed(mgr);
        assertApproxEqAbs(back, old - short, 1e6);
        _accounted();
    }

    function test_incumbentKeepsTheSeatByMatchingBeforeBidsClose() public {
        _seated(QUOTE);
        _bid(eve, QUOTE + 5e14, _posts(QUOTE + 5e14, CAPITAL * 12 / 10), ANY);

        vm.startPrank(mgr);
        vm.expectRevert(IPlimsoll.BidRefused.selector);
        hook.requote(QUOTE - 1);
        hook.requote(QUOTE + 5e14);
        vm.warp(hook.deadline() - 2 * LOCK);
        vm.expectRevert(IPlimsoll.TooLate.selector);
        hook.requote(QUOTE + 1e15);
        vm.expectRevert(IPlimsoll.TooLate.selector);
        hook.resign();
        vm.stopPrank();

        _toDeadline();
        hook.poke();
        assertEq(hook.seat().holder, mgr);
        assertEq(hook.seat().quote, QUOTE + 5e14);
    }

    function test_resignedManagerLeavesTheVaultWithoutALine() public {
        _seated(QUOTE);
        vm.prank(eve);
        vm.expectRevert(IPlimsoll.NotSeated.selector);
        hook.resign();
        vm.prank(mgr);
        hook.resign();
        uint256 bond = hook.seat().bond;

        _toDeadline();
        uint256 short = _lineWorth(hook.mark()) - _vaultWorth(hook.mark());
        hook.poke();
        assertEq(hook.seat().holder, address(0));
        assertEq(hook.line(0).liquidity, 0);
        assertEq(hook.requirement(), 0);
        (, uint256 back) = hook.owed(mgr);
        assertApproxEqAbs(back, bond - short, 1e6);
        _accounted();
    }

    function test_vaultRunThroughToOneTokenHasNoSeat() public {
        _seated(QUOTE);
        _bid(eve, QUOTE + 1e15, 1_000e18, ANY);
        vm.warp(hook.deadline() - 3 hours);
        _swapTo(2600);
        _toDeadline();
        hook.poke();

        assertEq(hook.seat().holder, address(0));
        assertEq(hook.rival().who, address(0));
        (, uint256 back) = hook.owed(eve);
        assertEq(back, 1_000e18);
        _accounted();
    }

    function test_seatIsLostWhenItsBondNoLongerCarriesTheLeastVault() public {
        _seated(QUOTE);
        vm.startPrank(ann);
        hook.exit(hook.sharesOf(ann), 0, 0);
        vm.stopPrank();
        vm.startPrank(bob);
        hook.exit(hook.sharesOf(bob) * 98 / 100, 0, 0);
        vm.stopPrank();
        // a balanced vault a sixth the least size is left. The bond is taken down to what
        // would carry it, which is less than what carries the least vault
        uint256 worth = _vaultWorth(hook.mark());
        assertLt(worth, LEAST / 4);
        uint256 kept = 2 * _posts(QUOTE, worth * (1e18 + QUOTE) / 1e18);
        assertLt(kept, _posts(QUOTE, LEAST) / 2);
        vm.startPrank(mgr);
        hook.withdrawBond(hook.seat().bond - kept);
        vm.stopPrank();

        _toDeadline();
        hook.poke();
        assertEq(hook.seat().holder, address(0));
        assertEq(hook.line(0).liquidity, 0);
        _accounted();
    }

    function test_rivalWhoseBondDoesNotCarryTheSettledVaultIsNotSeated() public {
        // the incumbent owes 15% and the vault is that far under its line: the bond will pay it in
        _seated(15e16);
        uint256 worth = _vaultWorth(hook.mark());
        uint256 enough = _posts(16e16, worth * 110 / 100) + 1e15;
        _bid(eve, 16e16, enough, ANY);

        _toDeadline();
        hook.poke();
        // what the rival posted carried the vault as it stood with a tenth to spare, and the
        // vault it would have to carry is now 15% larger
        assertGt(_vaultWorth(hook.mark()), worth * 113 / 100);
        assertTrue(hook.seat().holder != eve);
        (, uint256 back) = hook.owed(eve);
        assertEq(back, enough);
        _accounted();
    }

    // deposits against the seat

    function test_depositsAreTakenOnlyAsFarAsTheBondCarries() public {
        _commit(ann, 600e18, 600e18);
        _commit(bob, 400e18, 400e18);
        _bid(mgr, QUOTE, _posts(QUOTE, 1_100e18), ANY);
        _toDeadline();
        hook.poke();

        uint160 at = hook.mark();
        assertApproxEqRel(_vaultWorth(at), 1_000e18, 1e15);
        (uint256 ann0, uint256 ann1) = hook.owed(ann);
        (uint256 bob0, uint256 bob1) = hook.owed(bob);
        assertApproxEqRel(ann0 + ann1, 600e18, 2e15);
        assertApproxEqRel(bob0 + bob1, 400e18, 2e15);
        assertApproxEqRel(hook.sharesOf(ann) * 2, hook.sharesOf(bob) * 3, 1e12);
        assertLt(hook.requirement(), int256(hook.seat().bond));

        // filled to its room, the vault still has its manager a week later
        _toDeadline();
        hook.poke();
        assertEq(hook.seat().holder, mgr);
        _accounted();
    }

    function test_bidTakesNoMoreCapitalThanItNamed() public {
        _commit(ann, 600e18, 600e18);
        _commit(bob, 400e18, 400e18);
        _bid(mgr, QUOTE, _posts(QUOTE, 5_000e18), 550e18);
        _toDeadline();
        hook.poke();
        assertApproxEqRel(_vaultWorth(hook.mark()), 500e18, 1e15);
        assertEq(hook.seat().most, 550e18);
        _accounted();
    }

    // settlement

    function test_bondPaysWhatTheVaultIsShortOfItsLine() public {
        _seated(QUOTE);
        uint256 bond = hook.seat().bond;
        _toDeadline();
        uint160 at = hook.mark();
        uint256 worth = _vaultWorth(at);
        uint256 short = _lineWorth(at) - worth;
        assertApproxEqRel(short, worth * QUOTE / 1e18, 1e13);

        vm.expectEmit(true, false, false, false, address(hook));
        emit IPlimsoll.Settled(mgr, short, 0);
        hook.poke();

        assertApproxEqAbs(hook.seat().bond, bond - short, 1e6);
        assertApproxEqRel(_vaultWorth(at), worth + short, 1e12);
        assertEq(hook.seat().holder, mgr);
        assertLt(hook.requirement(), int256(hook.seat().bond));
        _accounted();
    }

    function test_bondPaysInFullAfterATightBookIsRunThroughAndTheSeatIsLost() public {
        _seated(QUOTE);
        vm.warp(hook.deadline() - 3 hours);
        _narrow(100);
        vm.startPrank(mgr);
        hook.withdrawBond(hook.seat().bond - uint256(hook.requirement()) - 1e12);
        vm.stopPrank();
        uint256 bond = hook.seat().bond;
        _swapTo(-1500);

        _toDeadline();
        uint160 at = hook.mark();
        uint256 line = _lineWorth(at);
        uint256 short = line - _vaultWorth(at);
        assertGt(short, CAPITAL / 100);
        assertLe(short, bond);
        (, uint256 out) = hook.owed(mgr);
        hook.poke();

        // depositors are made whole at the mark and the manager, no longer bonded, is out
        assertApproxEqRel(_vaultWorth(at), line, 1e12);
        assertEq(hook.seat().holder, address(0));
        (, uint256 back) = hook.owed(mgr);
        assertApproxEqAbs(back - out, bond - short, 1e6);
        _accounted();
    }

    function test_aboveTheLineTheExcessIsSetAsideAndPaidWhenTheVaultNextRests() public {
        _seated(0);
        _earnFees(4);
        _toDeadline();
        uint160 at = hook.mark();
        uint256 line = _lineWorth(at);
        uint256 kept = _vaultWorth(at) - line;
        assertGt(kept, 1e18);

        _closeOnly();
        assertApproxEqRel(_vaultWorth(at), line, 1e12);
        (,, uint128 inFloor) = hook.aside(0, true);
        (,, uint128 inLegs) = hook.aside(0, false);
        assertGt(inFloor, 0);
        assertGt(inLegs, 0);
        (uint256 owed0, uint256 owed1) = hook.owed(mgr);
        assertEq(owed0 + owed1, 0);
        _placed();
        _accounted();

        hook.rest();
        (owed0, owed1) = hook.owed(mgr);
        assertApproxEqRel(_worth(owed0, owed1, at), kept, 1e13);
        (,, inFloor) = hook.aside(0, true);
        assertEq(inFloor, 0);
        assertLt(hook.requirement(), int256(hook.seat().bond));
        _placed();
        _accounted();
    }

    function test_whatWasSetAsideCanBeClaimedWithoutWaitingForARest() public {
        _seated(0);
        _earnFees(4);
        _toDeadline();
        _swapTo(400);
        uint160 at = hook.mark();
        uint256 kept = _vaultWorth(at) - _lineWorth(at);
        _closeOnly();

        vm.expectRevert(IPlimsoll.PriceOffMark.selector);
        hook.rest();
        hook.claim();
        (uint256 owed0, uint256 owed1) = hook.owed(mgr);
        // closed out away from the mark it comes to a little more than it was set aside at
        assertGe(_worth(owed0, owed1, at), kept);
        assertApproxEqRel(_worth(owed0, owed1, at), kept, 1e16);
        assertFalse(hook.rested());
        vm.expectRevert(IPlimsoll.NothingAside.selector);
        hook.claim();
        _placed();
        _accounted();
    }

    function test_whatWasSetAsideEarnsItsOwnFeesUntilItIsPaid() public {
        _seated(0);
        _earnFees(4);
        _toDeadline();
        _swapTo(400);
        uint160 at = hook.mark();
        uint256 worth = _vaultWorth(at);
        uint256 kept = worth - _lineWorth(at);
        _closeOnly();
        uint160 parked = _price();
        uint256 start = vm.snapshotState();

        hook.claim();
        (uint256 owed0, uint256 owed1) = hook.owed(mgr);
        uint256 atOnce = _worth(owed0, owed1, parked);

        // the same claim after the price has traded away and back through every position
        vm.revertToState(start);
        uint256 before = _vaultWorth(parked);
        for (uint256 i; i < 3; ++i) {
            _swapTo(-600);
            _swapToPrice(parked, false);
        }
        uint256 earned = _vaultWorth(parked) - before;
        assertGt(earned, 1e18);
        hook.claim();
        (owed0, owed1) = hook.owed(mgr);
        uint256 later = _worth(owed0, owed1, parked);

        // its share of the fees is what its share of the liquidity earned, no more and no less
        assertApproxEqRel(later - atOnce, earned * kept / (worth - kept), 2e16);
        _placed();
        _accounted();
    }

    function test_tradingInsideTheBlockOfTheCloseChangesNothingItDoesNotPayFor() public {
        _seated(QUOTE);
        _toDeadline();
        uint160 at = hook.mark();
        uint256 start = vm.snapshotState();

        hook.poke();
        uint256 bond = hook.seat().bond;
        uint256 worth = _vaultWorth(at);
        (int24 lower, int24 upper) = hook.frame();

        // the same close after the price has been run to the end of the book and back
        vm.revertToState(start);
        uint160 home = _price();
        _swapTo(-1700);
        _swapToPrice(home, false);
        uint256 fees = _vaultWorth(at) - (worth - (hook.seat().bond - bond));
        assertGt(fees, 1e17);
        hook.poke();

        // struck at the same mark, around the same range. The fees the trade paid went to the
        // vault and came off what the bond owed, and that is all that moved
        (int24 lower2, int24 upper2) = hook.frame();
        assertEq(lower2, lower);
        assertEq(upper2, upper);
        assertApproxEqRel(hook.seat().bond - bond, fees, 1e15);
        assertApproxEqRel(_vaultWorth(at), worth, 1e12);
        _accounted();
    }

    // the bond

    function test_bondComesOutOnlyDownToWhatTheBookRequires() public {
        _seated(QUOTE);
        _narrow(300);
        uint256 bond = hook.seat().bond;
        uint256 spare = bond - uint256(hook.requirement());
        assertGt(spare, 0);

        vm.startPrank(mgr);
        vm.expectRevert(IPlimsoll.BondShort.selector);
        hook.withdrawBond(spare + 1e12);
        hook.withdrawBond(spare - 1e12);
        vm.stopPrank();
        assertGe(int256(hook.seat().bond), hook.requirement());
        (, uint256 out) = hook.owed(mgr);
        assertEq(out, spare - 1e12);
        _accounted();
    }

    function test_bondNeverGoesBelowZeroWhenTheVaultIsAheadEverywhere() public {
        _seated(0);
        _earnFees(4);
        assertLt(hook.requirement(), 0);
        uint256 bond = hook.seat().bond;
        vm.startPrank(mgr);
        vm.expectRevert(IPlimsoll.BondShort.selector);
        hook.withdrawBond(bond + 1);
        hook.withdrawBond(bond);
        vm.stopPrank();
        assertEq(hook.seat().bond, 0);
    }

    function test_noBondLeavesBeforeTheVaultHasRested() public {
        _seated(QUOTE);
        _closeOnly();
        vm.startPrank(mgr);
        vm.expectRevert(IPlimsoll.NotRested.selector);
        hook.withdrawBond(1e18);
        hook.rest();
        hook.withdrawBond(1e18);
        vm.stopPrank();
    }

    function test_bondCanBeToppedUpByItsHolderOnly() public {
        _seated(QUOTE);
        uint256 bond = hook.seat().bond;
        vm.prank(eve);
        vm.expectRevert(IPlimsoll.NotSeated.selector);
        hook.addBond(1e18);
        vm.prank(mgr);
        hook.addBond(7e18);
        assertEq(hook.seat().bond, bond + 7e18);
        _accounted();
    }

    // exits against the line

    function test_belowTheLineAnExitIsTheExactSliceAndTakesNothingFromTheBond() public {
        _seated(QUOTE);
        uint256 bond = hook.seat().bond;
        uint160 price = _price();
        uint256 before = _vaultWorth(price);
        uint256 shares = hook.sharesOf(ann) / 2;
        uint256 supply = hook.totalShares();

        vm.prank(ann);
        (uint256 out0, uint256 out1) = hook.exit(shares, 0, 0);
        assertApproxEqRel(_worth(out0, out1, price), before * shares / supply, 1e12);
        assertEq(hook.seat().bond, bond);
        _accounted();
    }

    function test_aboveTheLineAnExitLeavesTheExcessToTheManager() public {
        _seated(0);
        _earnFees(6);
        uint160 at = hook.mark();
        uint256 line = _lineWorth(at);
        uint256 worth = _vaultWorth(at);
        assertGt(worth, line + line / 2000);
        uint256 shares = hook.sharesOf(ann) / 2;
        uint256 supply = hook.totalShares();

        vm.prank(ann);
        (uint256 out0, uint256 out1) = hook.exit(shares, 0, 0);
        assertApproxEqRel(_worth(out0, out1, at), line * shares / supply, 1e14);
        // the whole excess is still in the vault, over a smaller line
        assertApproxEqRel(_vaultWorth(at) - _lineWorth(at), worth - line, 2e15);
        assertApproxEqRel(_lineWorth(at), line * (supply - shares) / supply, 1e12);
        _placed();
        _accounted();
    }

    function test_exitScalesTheLineSoTheRequirementNeverRises() public {
        _seated(QUOTE);
        _narrow(200);
        vm.startPrank(mgr);
        hook.withdrawBond(hook.seat().bond - uint256(hook.requirement()) - 1e9);
        vm.stopPrank();

        uint256 shares = hook.sharesOf(ann) * 2 / 3;
        vm.prank(ann);
        hook.exit(shares, 0, 0);
        assertLe(hook.requirement(), int256(hook.seat().bond));
        _accounted();
    }

    function test_priceMovedInsideTheTransactionChangesNothingAboutTheScale() public {
        _seated(0);
        _earnFees(6);
        uint256 shares = hook.sharesOf(ann) / 2;
        uint160 at = hook.mark();
        uint256 start = vm.snapshotState();
        vm.prank(ann);
        (uint256 out0, uint256 out1) = hook.exit(shares, 0, 0);
        uint256 quiet = _worth(out0, out1, at);

        vm.revertToState(start);
        uint160 home = _price();
        _swapTo(-1200);
        _swapToPrice(home, false);
        vm.prank(ann);
        (out0, out1) = hook.exit(shares, 0, 0);
        assertGe(_worth(out0, out1, at) + 1e12, quiet);
        assertApproxEqRel(_worth(out0, out1, at), quiet, 1e15);
    }

    // moves

    function test_onlyTheManagerMovesTheBookAndOnlyAfterTheVaultHasRested() public {
        _seated(QUOTE);
        vm.prank(eve);
        vm.expectRevert(IPlimsoll.NotSeated.selector);
        hook.reposition(-300, 300, 0, type(uint160).max);

        _closeOnly();
        vm.startPrank(mgr);
        vm.expectRevert(IPlimsoll.NotRested.selector);
        hook.reposition(-300, 300, 0, type(uint160).max);
        hook.rest();
        hook.reposition(-300, 300, 0, type(uint160).max);
        vm.stopPrank();
    }

    function test_rangeHasToLieInsideTheReferenceRangeAndAroundThePrice() public {
        _seated(QUOTE);
        vm.startPrank(mgr);
        int24[2][6] memory bad = [
            [int24(-305), 300],
            [int24(-300), -300],
            [int24(300), -300],
            [int24(-1840), 1830],
            [int24(-1830), 1840],
            [int24(10), 500]
        ];
        for (uint256 i; i < bad.length; ++i) {
            vm.expectRevert(IPlimsoll.RangeRefused.selector);
            hook.reposition(bad[i][0], bad[i][1], 0, type(uint160).max);
        }
        hook.reposition(-1830, 1830, 0, type(uint160).max);
        vm.stopPrank();
    }

    function test_moveOutsideTheCallersPriceBoundIsRefused() public {
        _seated(QUOTE);
        uint160 seen = _price();
        _swapTo(150);
        vm.startPrank(mgr);
        vm.expectRevert(IPlimsoll.PriceOutOfBounds.selector);
        hook.reposition(-300, 400, uint160(uint256(seen) * 999 / 1000), uint160(uint256(seen) * 1001 / 1000));
        hook.reposition(-300, 400, seen, type(uint160).max);
        vm.stopPrank();
    }

    function test_tighterBookIsAllowedTheFloorStaysAndNothingIsLeftIdle() public {
        _seated(QUOTE);
        uint160 price = _price();
        uint256 before = _vaultWorth(price);
        Slot memory floor = hook.position(0, true);
        uint128 wide = hook.position(0, false).liquidity;

        int24[4] memory halves = [int24(1000), 400, 100, 30];
        for (uint256 i; i < halves.length; ++i) {
            _narrow(halves[i]);
            Slot memory legs = hook.position(0, false);
            assertEq(legs.lower, -halves[i]);
            assertEq(legs.upper, halves[i] + 10);
            assertGt(legs.liquidity, wide);
            wide = legs.liquidity;
            (uint256 idle0, uint256 idle1) = hook.idle();
            assertLt(_worth(idle0, idle1, price), before / 1e9);
            assertLe(hook.requirement(), int256(hook.seat().bond));
        }
        assertEq(hook.position(0, true).liquidity, floor.liquidity);
        assertEq(hook.position(0, true).lower, floor.lower);
        assertApproxEqAbs(_vaultWorth(price), before, 64);
        _placed();
        _accounted();
    }

    function test_moveTheBondDoesNotCoverIsRefused() public {
        _seated(QUOTE);
        vm.startPrank(mgr);
        hook.withdrawBond(hook.seat().bond - uint256(hook.requirement()) - 1e15);
        vm.expectRevert(IPlimsoll.BondShort.selector);
        hook.reposition(-50, 60, 0, type(uint160).max);
        vm.stopPrank();
    }

    function test_rangeThatLeavesATokenIdleIsRefused() public {
        _seated(QUOTE);
        _swapTo(205);
        // the price sits in the last tick interval of this range: token0 has nowhere to go
        vm.startPrank(mgr);
        vm.expectRevert(IPlimsoll.IdleRefused.selector);
        hook.reposition(-600, 210, 0, type(uint160).max);
        hook.reposition(-600, 300, 0, type(uint160).max);
        vm.stopPrank();
    }

    function test_spreadingWiderOnceThePriceIsInsideTheOneSidedPositionIsRefused() public {
        _seated(0);
        vm.warp(hook.deadline() - 3 hours);
        _swapTo(1500);
        _toDeadline();
        hook.poke();
        assertEq(hook.seat().holder, mgr);
        assertTrue(hook.rested());
        // most of the vault now rests as token1 below the price
        assertGt(hook.position(2, false).liquidity, hook.position(0, false).liquidity);

        vm.warp(block.timestamp + 1 hours);
        _swapTo(550);
        (int24 lower, int24 upper) = hook.frame();
        vm.prank(mgr);
        vm.expectRevert(IPlimsoll.Ahead.selector);
        hook.reposition(lower, upper, 0, type(uint160).max);
    }

    // the lock

    function test_nothingAboutTheSeatChangesInsideTheLock() public {
        _seated(QUOTE);
        _bid(eve, QUOTE + 1e15, _posts(QUOTE + 1e15, CAPITAL * 12 / 10), ANY);
        vm.warp(hook.deadline() - LOCK);

        vm.startPrank(bob);
        vm.expectRevert(IPlimsoll.Locked.selector);
        hook.bid(QUOTE + 5e15, 1_000e18, ANY);
        vm.stopPrank();
        vm.prank(eve);
        vm.expectRevert(IPlimsoll.Locked.selector);
        hook.raiseBid(1e18);

        vm.startPrank(mgr);
        vm.expectRevert(IPlimsoll.Locked.selector);
        hook.addBond(1e18);
        vm.expectRevert(IPlimsoll.Locked.selector);
        hook.withdrawBond(1e18);
        vm.expectRevert(IPlimsoll.Locked.selector);
        hook.reposition(-300, 300, 0, type(uint160).max);
        vm.stopPrank();

        uint256 shares = hook.sharesOf(ann);
        vm.prank(ann);
        hook.exit(shares, 0, 0);
    }
}
