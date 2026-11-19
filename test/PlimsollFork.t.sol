// SPDX-License-Identifier: MIT
pragma solidity ^0.8.26;

import {IERC20Minimal} from "v4-core/src/interfaces/external/IERC20Minimal.sol";
import {IHooks} from "v4-core/src/interfaces/IHooks.sol";
import {IPoolManager} from "v4-core/src/interfaces/IPoolManager.sol";
import {StateLibrary} from "v4-core/src/libraries/StateLibrary.sol";
import {TickMath} from "v4-core/src/libraries/TickMath.sol";
import {PoolId} from "v4-core/src/types/PoolId.sol";
import {Currency} from "v4-core/src/types/Currency.sol";
import {SwapParams} from "v4-core/src/types/PoolOperation.sol";
import {PoolSwapTest} from "v4-core/src/test/PoolSwapTest.sol";
import {IPlimsoll} from "../src/interfaces/IPlimsoll.sol";
import {Slot} from "../src/types/Vault.sol";
import {Rig} from "./utils/Rig.sol";

/// @notice The vault on Unichain's own pool manager, with native ETH against USDC, opened at
/// the price of the live 0.05% pool.
/// @dev Skipped unless the tests run on a fork of Unichain:
/// forge test --match-contract PlimsollForkTest --fork-url https://mainnet.unichain.org
contract PlimsollForkTest is Rig {
    using StateLibrary for IPoolManager;

    IPoolManager internal constant UNICHAIN = IPoolManager(0x1F98400000000000000000000000000000000004);
    address internal constant USDC = 0x078D782b760474a361dDA0AF3839290b0EF57AD6;
    PoolId internal constant LIVE = PoolId.wrap(0x3258f413c7a88cda2fa8709a589d221a80f6574f63df5a5b6774485d8acc39d9);
    uint64 internal constant QUOTE = 2e15;

    address internal ann;
    address internal bob;
    address internal mgr;
    uint160 internal opened;
    uint256 internal dollarsPerEth;

    function setUp() public {
        if (block.chainid != 130) {
            vm.skip(true);
            return;
        }
        manager = UNICHAIN;
        swapRouter = new PoolSwapTest(manager);
        (opened,,,) = manager.getSlot0(LIVE);
        dollarsPerEth = _worth(1 ether, 0, opened) / 1e6;
        assertGt(dollarsPerEth, 100);
        assertLt(dollarsPerEth, 100_000);

        hook = _deploy(0x4444, 10_000e6, 1e6);
        (key,) = initPool(Currency.wrap(address(0)), Currency.wrap(USDC), IHooks(address(hook)), 500, opened);
        ann = _funded("ann");
        bob = _funded("bob");
        mgr = _funded("mgr");
        deal(USDC, address(this), 100_000_000e6);
        vm.deal(address(this), 100_000 ether);
        IERC20Minimal(USDC).approve(address(swapRouter), type(uint256).max);
    }

    function _funded(string memory name) internal returns (address who) {
        who = makeAddr(name);
        people.push(who);
        vm.deal(who, 1_000 ether);
        deal(USDC, who, 10_000_000e6);
        vm.prank(who);
        IERC20Minimal(USDC).approve(address(hook), type(uint256).max);
    }

    function _move(int24 by) internal {
        uint160 target = TickMath.getSqrtPriceAtTick(_tick() + by);
        bool down = target < _price();
        swapRouter.swap{value: down ? 10_000 ether : 0}(
            key, SwapParams(down, -int256(1e30), target), PoolSwapTest.TestSettings(false, false), ""
        );
    }

    function test_wholeEpochOnTheLivePoolManager() public {
        uint256 capital = _seat();
        _trade(capital);
        _leaveHalf(capital);
        _close();

        vm.startPrank(ann);
        hook.exit(hook.sharesOf(ann), 0, 0);
        vm.stopPrank();
        vm.startPrank(bob);
        hook.exit(hook.sharesOf(bob), 0, 0);
        vm.stopPrank();
        assertApproxEqAbs(hook.totalShares(), 1e6, 4);
        _accounted();
    }

    /// @dev Two depositors and a bid, in ether and dollars, then the first close.
    function _seat() internal returns (uint256 capital) {
        _commit(ann, 60 ether, uint128(60 * dollarsPerEth * 1e6));
        _commit(bob, 40 ether, uint128(40 * dollarsPerEth * 1e6));
        capital = 200 * dollarsPerEth * 1e6;
        uint256 bond = 3 * _posts(QUOTE, capital) / 2;
        vm.prank(mgr);
        hook.bid(QUOTE, bond, type(uint256).max);
        assertEq(address(hook).balance, 100 ether);

        vm.warp(hook.deadline());
        hook.poke();
        assertEq(hook.seat().holder, mgr);
        assertTrue(hook.rested());
        uint160 at = hook.mark();
        assertApproxEqRel(_vaultWorth(at), capital, 1e16);
        assertApproxEqRel(_lineWorth(at), _vaultWorth(at) * (1e18 + QUOTE) / 1e18, 1e12);
        assertGt(_placed(), 0);
        assertLt(address(hook).balance, 1 ether);
        _accounted();
    }

    /// @dev The manager concentrates and the price trades through the book both ways.
    function _trade(uint256 capital) internal {
        int24 centre = _tick() / 10 * 10;
        vm.prank(mgr);
        hook.reposition(centre - 400, centre + 400, 0, type(uint160).max);
        assertLe(hook.requirement(), int256(hook.seat().bond));
        for (uint256 i; i < 3; ++i) {
            vm.warp(block.timestamp + 1 days);
            _move(-250);
            vm.warp(block.timestamp + 1 days);
            _move(250);
        }
        assertGt(_vaultWorth(_price()), capital);
    }

    /// @dev An exit in kind: ether as value, dollars as tokens.
    function _leaveHalf(uint256 capital) internal {
        uint256 shares = hook.sharesOf(ann) / 2;
        uint256 had = ann.balance;
        uint256 hadDollars = IERC20Minimal(USDC).balanceOf(ann);
        vm.prank(ann);
        (uint256 out0, uint256 out1) = hook.exit(shares, 0, 0);
        assertEq(ann.balance, had + out0);
        assertEq(IERC20Minimal(USDC).balanceOf(ann), hadDollars + out1);
        assertApproxEqRel(_worth(out0, out1, hook.mark()), capital * 3 / 10, 2e16);
        _placed();
        _accounted();
    }

    /// @dev The bond pays or the excess is set aside, and the seat is kept.
    function _close() internal {
        vm.warp(hook.deadline());
        uint160 at = hook.mark();
        uint256 line = _lineWorth(at);
        uint256 worth = _vaultWorth(at);
        uint256 bond = hook.seat().bond;
        hook.poke();
        assertEq(hook.seat().holder, mgr);
        if (worth < line) {
            assertApproxEqAbs(hook.seat().bond, bond - (line - worth), 10);
        } else {
            (uint256 kept0, uint256 kept1) = hook.owed(mgr);
            assertApproxEqRel(_worth(kept0, kept1, at), worth - line, 1e16);
        }
        assertTrue(hook.rested());
        assertLe(hook.requirement(), int256(hook.seat().bond));
        _placed();
        _accounted();
    }

    function test_deadSharesHoldBothTokensOnceEveryoneHasLeft() public {
        _commit(ann, 10 ether, uint128(10 * dollarsPerEth * 1e6));
        vm.warp(hook.deadline());
        hook.poke();
        vm.startPrank(ann);
        hook.exit(hook.sharesOf(ann), 0, 0);
        vm.stopPrank();

        (uint256 left0, uint256 left1) = hook.tokensAt(_price());
        assertGt(left0, 1e9);
        assertGt(left1, 100_000);

        // and the vault can be joined again in both tokens
        _commit(bob, 10 ether, uint128(10 * dollarsPerEth * 1e6));
        vm.warp(hook.deadline());
        hook.poke();
        (uint256 back0, uint256 back1) = hook.owed(bob);
        assertLt(_worth(back0, back1, hook.mark()), 20 * dollarsPerEth * 1e6 / 50);
        assertGt(hook.sharesOf(bob), 0);
        _accounted();
    }

    function test_swapsCostTheSameAsOnTheLivePoolPlusOneRead() public {
        _commit(ann, 60 ether, uint128(60 * dollarsPerEth * 1e6));
        vm.warp(hook.deadline());
        hook.poke();
        vm.warp(block.timestamp + 12);
        _move(-5);
        uint256 before = gasleft();
        _move(-5);
        uint256 later = before - gasleft();
        vm.warp(block.timestamp + 12);
        before = gasleft();
        _move(-5);
        uint256 first = before - gasleft();
        emit log_named_uint("swap through the test router, first of a block", first);
        emit log_named_uint("swap through the test router, later in the block", later);
        assertLt(first, later + 30_000);
    }
}
