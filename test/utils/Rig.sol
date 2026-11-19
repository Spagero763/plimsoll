// SPDX-License-Identifier: MIT
pragma solidity ^0.8.26;

import {Test} from "forge-std/Test.sol";
import {Deployers} from "v4-core/test/utils/Deployers.sol";
import {MockERC20} from "solmate/src/test/utils/mocks/MockERC20.sol";
import {IHooks} from "v4-core/src/interfaces/IHooks.sol";
import {IPoolManager} from "v4-core/src/interfaces/IPoolManager.sol";
import {Hooks} from "v4-core/src/libraries/Hooks.sol";
import {TickMath} from "v4-core/src/libraries/TickMath.sol";
import {FullMath} from "v4-core/src/libraries/FullMath.sol";
import {StateLibrary} from "v4-core/src/libraries/StateLibrary.sol";
import {PoolKey} from "v4-core/src/types/PoolKey.sol";
import {PoolIdLibrary} from "v4-core/src/types/PoolId.sol";
import {Currency} from "v4-core/src/types/Currency.sol";
import {SwapParams} from "v4-core/src/types/PoolOperation.sol";
import {PoolSwapTest} from "v4-core/src/test/PoolSwapTest.sol";
import {Plimsoll} from "../../src/Plimsoll.sol";
import {Slot, Commit, FIXED, MANAGED} from "../../src/types/Vault.sol";

abstract contract Rig is Test, Deployers {
    using StateLibrary for IPoolManager;
    using PoolIdLibrary for PoolKey;

    uint32 internal constant TAU = 900;
    uint32 internal constant EPOCH = 7 days;
    uint32 internal constant LOCK = 1 hours;
    uint256 internal constant LEAST = 100e18;
    uint256 internal constant DEAD = 1e15;
    uint256 internal constant Q96 = 1 << 96;
    uint160 internal constant FLAGS = uint160(
        Hooks.BEFORE_INITIALIZE_FLAG | Hooks.AFTER_INITIALIZE_FLAG | Hooks.BEFORE_SWAP_FLAG | Hooks.BEFORE_DONATE_FLAG
    );

    Plimsoll internal hook;
    address[] internal people;

    /// @dev The constructor has to run at an address that carries the hook's flags.
    function _deploy(uint160 prefix) internal returns (Plimsoll) {
        address at = address(FLAGS ^ (prefix << 144));
        vm.etch(at, abi.encodePacked(type(Plimsoll).creationCode, abi.encode(manager, TAU, EPOCH, LOCK, LEAST, DEAD)));
        (bool ok, bytes memory runtime) = at.call("");
        require(ok, "constructor");
        vm.etch(at, runtime);
        return Plimsoll(payable(at));
    }

    function _open(Currency a, Currency b, uint160 prefix) internal {
        hook = _deploy(prefix);
        (key,) = initPool(a, b, IHooks(address(hook)), 500, SQRT_PRICE_1_1);
    }

    function _person(string memory name) internal returns (address who) {
        who = makeAddr(name);
        people.push(who);
        _give(key.currency0, who);
        _give(key.currency1, who);
    }

    function _give(Currency currency, address who) internal {
        if (currency.isAddressZero()) {
            vm.deal(who, 1e24);
            return;
        }
        currency.transfer(who, 1e24);
        vm.prank(who);
        MockERC20(Currency.unwrap(currency)).approve(address(hook), type(uint256).max);
    }

    function _band() internal view returns (uint160 lo, uint160 hi) {
        uint256 m = hook.mark();
        return (uint160(m * 997 / 1000), uint160(m * 1003 / 1000));
    }

    function _commit(address who, uint128 amount0, uint128 amount1) internal {
        (uint160 lo, uint160 hi) = _band();
        vm.prank(who);
        hook.commit{value: key.currency0.isAddressZero() ? amount0 : 0}(amount0, amount1, lo, hi);
    }

    function _price() internal view returns (uint160 sqrtPrice) {
        (sqrtPrice,,,) = manager.getSlot0(key.toId());
    }

    function _tick() internal view returns (int24) {
        return TickMath.getTickAtSqrtPrice(_price());
    }

    function _swapTo(int24 tick) internal {
        uint160 target = TickMath.getSqrtPriceAtTick(tick);
        _swapToPrice(target, target < _price());
    }

    function _swapToPrice(uint160 target, bool zeroForOne) internal {
        swapRouter.swap(
            key,
            SwapParams(zeroForOne, -int256(1e30), target),
            PoolSwapTest.TestSettings({takeClaims: false, settleUsingBurn: false}),
            ZERO_BYTES
        );
    }

    function _worth(uint256 amount0, uint256 amount1, uint160 at) internal pure returns (uint256) {
        return FullMath.mulDiv(FullMath.mulDiv(amount0, at, Q96), at, Q96) + amount1;
    }

    /// @dev Every token the hook holds is idle, queued or owed to somebody.
    function _accounted() internal view {
        (uint256 sum0, uint256 sum1) = hook.idle();
        Commit[] memory queue = hook.queue();
        for (uint256 i; i < queue.length; ++i) {
            sum0 += queue[i].amount0;
            sum1 += queue[i].amount1;
        }
        for (uint256 i; i < people.length; ++i) {
            (uint256 owed0, uint256 owed1) = hook.owed(people[i]);
            sum0 += owed0;
            sum1 += owed1;
        }
        assertEq(key.currency0.balanceOf(address(hook)), sum0, "token0 not accounted for");
        assertEq(key.currency1.balanceOf(address(hook)), sum1, "token1 not accounted for");
    }

    /// @dev The pool holds exactly the liquidity the hook has on its books.
    function _placed() internal view returns (uint256 total) {
        for (uint256 i; i < 3; ++i) {
            total += _matches(hook.position(i, true), FIXED) + _matches(hook.position(i, false), MANAGED);
        }
    }

    function _matches(Slot memory slot, bytes32 salt) private view returns (uint128 liquidity) {
        liquidity = manager.getPositionLiquidity(
            key.toId(), keccak256(abi.encodePacked(address(hook), slot.lower, slot.upper, salt))
        );
        if (slot.lower != slot.upper) assertEq(liquidity, slot.liquidity, "books and pool disagree");
    }

    function _shares() internal view returns (uint256 total) {
        for (uint256 i; i < people.length; ++i) {
            total += hook.sharesOf(people[i]);
        }
    }
}
