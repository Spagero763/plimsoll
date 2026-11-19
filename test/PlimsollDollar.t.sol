// SPDX-License-Identifier: MIT
pragma solidity ^0.8.26;

import {IHooks} from "v4-core/src/interfaces/IHooks.sol";
import {Slot} from "../src/types/Vault.sol";
import {Rig} from "./utils/Rig.sol";

/// @notice A pool sized like ether against a dollar of six decimals, where one unit of
/// liquidity costs about two thousand units of token0 and rounding is no longer a unit or two.
contract PlimsollDollarTest is Rig {
    uint160 internal constant START = 3350000000000000000000000;

    address internal ann;
    address internal bob;
    address internal mgr;

    function setUp() public {
        deployFreshManagerAndRouters();
        deployMintAndApprove2Currencies();
        hook = _deploy(0x4444, 100e6, 1e3);
        (key,) = initPool(currency0, currency1, IHooks(address(hook)), 500, START);
        ann = _person("ann");
        bob = _person("bob");
        mgr = _person("mgr");
    }

    /// @dev Ann and Bob in with this much ether between them and the dollars to match, a
    /// manager seated at a quote of zero, the vault at rest.
    function _seated(uint256 eth) internal {
        uint256 dollars = _worth(eth, 0, hook.mark());
        _commit(ann, uint128(eth * 6 / 10), uint128(dollars * 6 / 10));
        _commit(bob, uint128(eth * 4 / 10), uint128(dollars * 4 / 10));
        uint256 bond = 3 * _posts(0, 2 * dollars) / 2;
        vm.prank(mgr);
        hook.bid(0, bond, type(uint256).max);
        vm.warp(hook.deadline());
        hook.poke();
        assertEq(hook.seat().holder, mgr);
        assertTrue(hook.rested());
    }

    function test_moveWithThePriceUnderTheRangeIsOnePositionAndItsFeesAreCountedOnce() public {
        _seated(2_000 ether);
        (int24 bottom,) = hook.frame();
        vm.warp(block.timestamp + 1 days);
        _swapTo(bottom - 20);
        vm.warp(block.timestamp + 1 hours);

        // every range that starts at the bottom of the reference range, with the price under
        // it: whatever is left over after the first position covers the same range, and has
        // to be the same position
        uint256 accepted;
        int24 top;
        for (uint24 i = 1; i <= 364; ++i) {
            uint256 start = vm.snapshotState();
            vm.prank(mgr);
            try hook.reposition(bottom, bottom + int24(i) * 10, 0, type(uint160).max) {
                ++accepted;
                top = bottom + int24(i) * 10;
                _placed();
            } catch {}
            vm.revertToState(start);
        }
        assertGt(accepted, 100);

        vm.startPrank(mgr);
        hook.reposition(bottom, top, 0, type(uint160).max);
        hook.resign();
        vm.stopPrank();
        Slot memory second = hook.position(1, false);
        assertEq(second.liquidity, 0);

        // the market comes back through the range and leaves fees waiting in it
        vm.warp(block.timestamp + 1 days);
        for (uint256 i; i < 3; ++i) {
            _swapTo(top + 20);
            _swapTo(bottom - 20);
        }
        _swapToPrice(START, false);

        // exits stay open, and the close leaves the holders on their line
        uint256 some = hook.sharesOf(ann) / 100;
        vm.prank(ann);
        hook.exit(some, 0, 0);
        vm.warp(hook.deadline());
        uint160 at = hook.mark();
        uint256 line = _lineWorth(at);
        hook.poke();
        assertTrue(hook.rested());
        assertGe(_vaultWorth(at) + line / 1e9, line);
        _placed();
        _accounted();
    }

    function test_moveWithThePriceOverTheRangeIsOnePositionToo() public {
        _seated(2_000 ether);
        (, int24 top) = hook.frame();
        vm.warp(block.timestamp + 1 days);
        _swapTo(top + 20);
        vm.warp(block.timestamp + 1 hours);

        uint256 accepted;
        for (uint24 i = 1; i <= 364; ++i) {
            uint256 start = vm.snapshotState();
            vm.prank(mgr);
            try hook.reposition(top - int24(i) * 10, top, 0, type(uint160).max) {
                ++accepted;
                _placed();
            } catch {}
            vm.revertToState(start);
        }
        assertGt(accepted, 100);
    }
}
