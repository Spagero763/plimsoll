// SPDX-License-Identifier: MIT
pragma solidity ^0.8.26;

import {Test, Vm} from "forge-std/Test.sol";
import {IPoolManager} from "v4-core/src/interfaces/IPoolManager.sol";
import {TickMath} from "v4-core/src/libraries/TickMath.sol";
import {FullMath} from "v4-core/src/libraries/FullMath.sol";
import {StateLibrary} from "v4-core/src/libraries/StateLibrary.sol";
import {PoolKey} from "v4-core/src/types/PoolKey.sol";
import {PoolIdLibrary} from "v4-core/src/types/PoolId.sol";
import {Currency} from "v4-core/src/types/Currency.sol";
import {SwapParams} from "v4-core/src/types/PoolOperation.sol";
import {PoolSwapTest} from "v4-core/src/test/PoolSwapTest.sol";
import {Plimsoll} from "../src/Plimsoll.sol";
import {IPlimsoll} from "../src/interfaces/IPlimsoll.sol";
import {Seat} from "../src/types/Vault.sol";
import {Rig} from "./utils/Rig.sol";

/// @dev Depositors, bidders, a trader and a clock, driven at random.
contract Crowd is Test {
    using StateLibrary for IPoolManager;
    using PoolIdLibrary for PoolKey;

    uint256 internal constant Q96 = 1 << 96;

    Plimsoll internal hook;
    IPoolManager internal manager;
    PoolSwapTest internal router;
    PoolKey internal key;
    address[] internal actors;
    uint256 internal least;

    bool public exitFailed;
    bool public exitUnfair;
    bool public pokeFailed;
    uint256 public exits;
    uint256 public closes;
    uint256 public rests;
    uint256 public seatedCloses;
    uint256 public moves;
    uint256 public cuts;
    uint256 public paid;
    uint256[4] public unfair;

    /// @dev Any call can close the epoch on its way in, and a poke or a rest can then rest it.
    modifier counted() {
        vm.recordLogs();
        _;
        Vm.Log[] memory logs = vm.getRecordedLogs();
        for (uint256 i; i < logs.length; ++i) {
            if (logs[i].topics[0] == IPlimsoll.Closed.selector) ++closes;
            if (logs[i].topics[0] == IPlimsoll.Rested.selector) ++rests;
            if (logs[i].topics[0] == IPlimsoll.Repositioned.selector) ++moves;
            if (logs[i].topics[0] != IPlimsoll.Settled.selector) continue;
            ++seatedCloses;
            (uint256 fromBond, uint256 kept) = abi.decode(logs[i].data, (uint256, uint256));
            if (fromBond != 0) ++paid;
            if (kept != 0) ++cuts;
        }
    }

    constructor(
        Plimsoll hook_,
        IPoolManager manager_,
        PoolSwapTest router_,
        PoolKey memory key_,
        address[] memory actors_,
        uint256 least_
    ) {
        hook = hook_;
        manager = manager_;
        router = router_;
        key = key_;
        actors = actors_;
        least = least_;
    }

    function _actor(uint256 who) internal view returns (address) {
        return actors[who % actors.length];
    }

    /// @dev Somebody with shares, if anybody has any.
    function _holder(uint256 who) internal view returns (address actor) {
        for (uint256 i; i < actors.length; ++i) {
            actor = actors[(who + i) % actors.length];
            if (hook.sharesOf(actor) != 0) break;
        }
    }

    function _worth() internal view returns (uint256) {
        uint160 at = hook.mark();
        (uint256 held0, uint256 held1) = hook.tokensAt(at);
        return FullMath.mulDiv(FullMath.mulDiv(held0, at, Q96), at, Q96) + held1;
    }

    // depositors

    function commit(uint256 who, uint256 amount0, uint256 amount1, uint256 shape) external counted {
        amount0 = bound(amount0, 0, 1e22);
        amount1 = bound(amount1, 0, 1e22);
        if (shape % 5 == 0) amount0 = 0;
        if (shape % 7 == 0) amount1 = 0;
        uint256 m = hook.mark();
        vm.prank(_actor(who));
        hook.commit(uint128(amount0), uint128(amount1), uint160(m * 997 / 1000), uint160(m * 1003 / 1000));
    }

    function cancel(uint256 who) external counted {
        if (who % 4 != 0) return;
        vm.prank(_actor(who));
        hook.cancel();
    }

    function withdraw(uint256 who) external counted {
        vm.prank(_actor(who));
        hook.withdraw();
    }

    function exit(uint256 who, uint256 portion) external counted {
        _poke();
        address actor = _holder(who);
        uint256 has = hook.sharesOf(actor);
        if (has == 0) return;
        uint256 shares = portion % 3 == 0 ? has : bound(portion, 1, has);
        uint256 supply = hook.totalShares();
        bool whole = hook.seat().holder == address(0);
        (uint160 price,,,) = manager.getSlot0(key.toId());
        (uint256 held0, uint256 held1) = hook.tokensAt(price);

        vm.prank(actor);
        try hook.exit(shares, 0, 0) returns (uint256 out0, uint256 out1) {
            ++exits;
            (uint256 left0, uint256 left1) = hook.tokensAt(price);
            if (
                _unfair(held0, out0, left0, shares, supply, whole) || _unfair(held1, out1, left1, shares, supply, whole)
            ) {
                exitUnfair = true;
                unfair = [held0, out0, held1, out1];
            }
        } catch {
            exitFailed = true;
        }
    }

    /// @dev The leaver gets no more than its slice, and all of it to within the rounding of six
    /// positions where no line holds any back. What is left backs each remaining share with no
    /// less than before.
    function _unfair(uint256 held, uint256 out, uint256 left, uint256 shares, uint256 supply, bool whole)
        internal
        pure
        returns (bool)
    {
        uint256 slice = held * shares / supply;
        if (out > slice + 8 || (whole && slice > out + 16)) return true;
        return (left + 16) * supply < held * (supply - shares);
    }

    // the seat

    function bid(uint256 who, uint256 quote, uint256 size, uint256 most) external counted {
        uint256 capital = _worth();
        if (capital < least) capital = least;
        uint256 bond = capital * bound(size, 5, 45) / 100;
        vm.prank(_actor(who));
        hook.bid(
            uint64(quote % 3 == 0 ? 0 : bound(quote, 0, 2e16)),
            bond,
            most % 4 == 0 ? bound(most, 0, 1e23) : type(uint256).max
        );
    }

    function raiseBid(uint256 amount) external counted {
        vm.prank(hook.rival().who);
        hook.raiseBid(bound(amount, 1, 1e21));
    }

    function requote(uint256 by) external counted {
        Seat memory seat = hook.seat();
        vm.prank(seat.holder);
        hook.requote(uint64(seat.standing + bound(by, 0, 5e15)));
    }

    function resign() external counted {
        vm.prank(hook.seat().holder);
        hook.resign();
    }

    function addBond(uint256 amount) external counted {
        vm.prank(hook.seat().holder);
        hook.addBond(bound(amount, 1, 1e21));
    }

    function withdrawBond(uint256 portion) external counted {
        _poke();
        Seat memory seat = hook.seat();
        int256 required = hook.requirement();
        uint256 spare = required < 0 ? seat.bond : seat.bond > uint256(required) ? seat.bond - uint256(required) : 0;
        if (spare == 0) return;
        vm.prank(seat.holder);
        hook.withdrawBond(portion % 3 == 0 ? spare : bound(portion, 1, spare));
    }

    function reposition(uint256 below, uint256 above) external counted {
        _poke();
        (uint160 price,,,) = manager.getSlot0(key.toId());
        int24 tick = TickMath.getTickAtSqrtPrice(price);
        int24 aligned = tick >= 0 ? tick / 10 * 10 : -((-tick + 9) / 10 * 10);
        (int24 bottom, int24 top) = hook.frame();
        int24 lower = aligned - int24(int256(bound(below, 0, 250))) * 10;
        int24 upper = aligned + 10 + int24(int256(bound(above, 0, 250))) * 10;
        if (lower < bottom) lower = bottom;
        if (upper > top) upper = top;
        vm.prank(hook.seat().holder);
        hook.reposition(lower, upper, 0, type(uint160).max);
    }

    function claim() external counted {
        hook.claim();
    }

    // everyone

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
        vm.warp(block.timestamp + bound(time, 1, 2 days));
    }

    function waitForTheDeadline(uint256 late) external {
        if (late % 3 != 0) return;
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

/// forge-config: default.invariant.runs = 64
/// forge-config: default.invariant.depth = 512
/// forge-config: long.invariant.runs = 600
/// forge-config: long.invariant.depth = 512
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
        _person("eve");

        crowd = new Crowd(hook, manager, swapRouter, key, people, LEAST);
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

    function invariant_everyTokenIsAccountedFor() public view {
        _accounted();
    }

    function invariant_poolHoldsWhatTheBooksSay() public view {
        _placed();
    }

    function invariant_bondCoversTheBookAtEveryPrice() public view {
        Seat memory seat = hook.seat();
        if (seat.holder == address(0)) {
            assertEq(hook.line(0).liquidity + hook.line(1).liquidity + hook.line(2).liquidity, 0);
            assertEq(hook.requirement(), 0);
            return;
        }
        // each valuation rounds by a few units a position, against the manager
        assertLe(hook.requirement(), int256(seat.bond) + 256, "the book could fall further short than the bond");
    }

    function invariant_whatIsSetAsideWaitsOnlyForTheRest() public view {
        if (!hook.rested()) return;
        for (uint256 i; i < 3; ++i) {
            (,, uint128 inFloor) = hook.aside(i, true);
            (uint256 pot0, uint256 pot1, uint128 inLegs) = hook.aside(i, false);
            assertEq(uint256(inFloor) + inLegs + pot0 + pot1, 0);
        }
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
        emit log_named_uint("with a manager seated", crowd.seatedCloses());
        emit log_named_uint("where the bond paid", crowd.paid());
        emit log_named_uint("where something was set aside", crowd.cuts());
        emit log_named_uint("rests", crowd.rests());
        emit log_named_uint("exits", crowd.exits());
        emit log_named_uint("moves", crowd.moves());
        assertLe(crowd.rests(), crowd.closes());
    }
}
