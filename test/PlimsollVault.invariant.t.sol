// SPDX-License-Identifier: MIT
pragma solidity ^0.8.26;

import {Test} from "forge-std/Test.sol";
import {IPoolManager} from "v4-core/src/interfaces/IPoolManager.sol";
import {TickMath} from "v4-core/src/libraries/TickMath.sol";
import {StateLibrary} from "v4-core/src/libraries/StateLibrary.sol";
import {PoolKey} from "v4-core/src/types/PoolKey.sol";
import {PoolIdLibrary} from "v4-core/src/types/PoolId.sol";
import {Currency} from "v4-core/src/types/Currency.sol";
import {SwapParams} from "v4-core/src/types/PoolOperation.sol";
import {PoolSwapTest} from "v4-core/src/test/PoolSwapTest.sol";
import {Plimsoll} from "../src/Plimsoll.sol";
import {Rig} from "./utils/Rig.sol";

/// @dev Four depositors, a trader and a clock, driven at random.
contract Crowd is Test {
    using StateLibrary for IPoolManager;
    using PoolIdLibrary for PoolKey;

    Plimsoll internal hook;
    IPoolManager internal manager;
    PoolSwapTest internal router;
    PoolKey internal key;
    address[] internal actors;

    bool public exitFailed;
    bool public exitUnfair;
    bool public pokeFailed;
    uint256 public exits;
    uint256 public closes;
    uint256 public rests;
    uint256[4] public unfair;

    uint32 internal due;
    bool internal rested = true;

    /// @dev Any call can close the epoch on its way in, and a poke or a rest can then rest it.
    modifier counted() {
        _;
        bool closed = hook.deadline() != due;
        if (closed) ++closes;
        if (hook.rested() && (closed || !rested)) ++rests;
        due = hook.deadline();
        rested = hook.rested();
    }

    constructor(
        Plimsoll hook_,
        IPoolManager manager_,
        PoolSwapTest router_,
        PoolKey memory key_,
        address[] memory actors_
    ) {
        hook = hook_;
        manager = manager_;
        router = router_;
        key = key_;
        actors = actors_;
        due = hook_.deadline();
    }

    function commit(uint256 who, uint256 amount0, uint256 amount1, uint256 shape) external counted {
        amount0 = bound(amount0, 0, 1e22);
        amount1 = bound(amount1, 0, 1e22);
        if (shape % 5 == 0) amount0 = 0;
        if (shape % 7 == 0) amount1 = 0;
        uint256 m = hook.mark();
        vm.prank(actors[who % actors.length]);
        hook.commit(uint128(amount0), uint128(amount1), uint160(m * 997 / 1000), uint160(m * 1003 / 1000));
    }

    function cancel(uint256 who) external counted {
        vm.prank(actors[who % actors.length]);
        hook.cancel();
    }

    function withdraw(uint256 who) external {
        vm.prank(actors[who % actors.length]);
        hook.withdraw();
    }

    function exit(uint256 who, uint256 portion) external counted {
        _poke();
        address actor = actors[who % actors.length];
        uint256 has = hook.sharesOf(actor);
        if (has == 0) return;
        uint256 shares = portion % 3 == 0 ? has : bound(portion, 1, has);
        uint256 supply = hook.totalShares();
        (uint160 price,,,) = manager.getSlot0(key.toId());
        (uint256 held0, uint256 held1) = hook.tokensAt(price);

        vm.prank(actor);
        try hook.exit(shares, 0, 0) returns (uint256 out0, uint256 out1) {
            ++exits;
            (uint256 left0, uint256 left1) = hook.tokensAt(price);
            if (_unfair(held0, out0, left0, shares, supply) || _unfair(held1, out1, left1, shares, supply)) {
                exitUnfair = true;
                unfair = [held0, out0, held1, out1];
            }
        } catch {
            exitFailed = true;
        }
    }

    /// @dev The leaver gets its slice to within the rounding of six positions, and what is
    /// left backs each remaining share with no less than before.
    function _unfair(uint256 held, uint256 out, uint256 left, uint256 shares, uint256 supply)
        internal
        pure
        returns (bool)
    {
        uint256 slice = held * shares / supply;
        if (out > slice + 8 || slice > out + 16) return true;
        return (left + 16) * supply < held * (supply - shares);
    }

    function poke() external counted {
        _poke();
    }

    function rest() external counted {
        hook.rest();
    }

    function swap(int256 by) external {
        (uint160 price,,,) = manager.getSlot0(key.toId());
        int256 tick = TickMath.getTickAtSqrtPrice(price) + bound(by, -400, 400);
        if (tick < -9000) tick = -9000;
        if (tick > 9000) tick = 9000;
        uint160 target = TickMath.getSqrtPriceAtTick(int24(tick));
        if (target == price) return;
        router.swap(key, SwapParams(target < price, -int256(1e30), target), PoolSwapTest.TestSettings(false, false), "");
    }

    function wait(uint256 time) external {
        vm.warp(block.timestamp + bound(time, 1, 3 days));
    }

    function waitForTheDeadline(uint256 late) external {
        uint256 to = hook.deadline() + (late % 4 == 0 ? bound(late, 0, 2 days) : 0);
        if (to > block.timestamp) vm.warp(to);
    }

    function _poke() internal {
        try hook.poke() {}
        catch {
            pokeFailed = true;
        }
    }
}

contract PlimsollVaultInvariantTest is Rig {
    Crowd internal crowd;
    uint256 internal nobodys;

    function setUp() public {
        deployFreshManagerAndRouters();
        deployMintAndApprove2Currencies();
        _open(currency0, currency1, 0x4444);
        _person("ann");
        _person("bob");
        _person("cy");
        _person("dee");

        crowd = new Crowd(hook, manager, swapRouter, key, people);
        currency0.transfer(address(crowd), 1e36);
        currency1.transfer(address(crowd), 1e36);
        vm.startPrank(address(crowd));
        _approve(currency0);
        _approve(currency1);
        vm.stopPrank();
        targetContract(address(crowd));
    }

    function _approve(Currency currency) internal {
        (bool ok,) = Currency.unwrap(currency)
            .call(abi.encodeWithSignature("approve(address,uint256)", address(swapRouter), type(uint256).max));
        require(ok);
    }

    function invariant_everyTokenIsIdleQueuedOrOwed() public view {
        _accounted();
    }

    function invariant_poolHoldsWhatTheBooksSay() public view {
        _placed();
    }

    function invariant_exitsAndPokesNeverRevert() public {
        assertFalse(crowd.exitFailed(), "an exit reverted");
        assertFalse(crowd.pokeFailed(), "a poke reverted");
        if (crowd.exitUnfair()) {
            emit log_named_uint("held0", crowd.unfair(0));
            emit log_named_uint("out0", crowd.unfair(1));
            emit log_named_uint("held1", crowd.unfair(2));
            emit log_named_uint("out1", crowd.unfair(3));
        }
        assertFalse(crowd.exitUnfair(), "an exit took more or less than its slice");
    }

    function invariant_sharesLeftWithNobodyNeverChange() public {
        uint256 total = hook.totalShares();
        uint256 held = _shares();
        if (total == 0) {
            assertEq(held, 0);
            return;
        }
        if (nobodys == 0) nobodys = total - held;
        assertEq(total - held, nobodys);
        assertApproxEqAbs(nobodys, DEAD, 8);
    }

    function invariant_theMarkCanAlwaysBeRead() public view {
        hook.mark();
    }

    function afterInvariant() public {
        emit log_named_uint("closes", crowd.closes());
        emit log_named_uint("rests", crowd.rests());
        emit log_named_uint("exits", crowd.exits());
        assertLe(crowd.rests(), crowd.closes());
    }
}
