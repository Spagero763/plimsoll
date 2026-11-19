// SPDX-License-Identifier: MIT
pragma solidity ^0.8.26;

import {IHooks} from "v4-core/src/interfaces/IHooks.sol";
import {Rig} from "./utils/Rig.sol";

/// @notice Whole-vault scenarios run through model/vault.py, replayed call for call on a real
/// pool. After every step the contract has to hold what the model holds.
/// @dev Regenerate the scenarios with: python3 model/scenarios.py
contract PlimsollReplayTest is Rig {
    struct Step {
        uint256 kind;
        uint256 time;
        uint256 price;
        uint256 who;
        uint256 a;
        uint256 b;
        uint256 c;
        uint256 d;
        int256 lo;
        int256 hi;
        uint256 refused;
        uint256 mark;
        uint256 supply;
        uint256 worth;
        uint256 line;
        uint256 bond;
        int256 requirement;
        uint256 holder;
        uint256 rested;
        uint256[5] shares;
        uint256[5] owed;
    }

    /// @dev Parts in a million that the contract and the model may differ by. An amount under
    /// a thousandth of the smaller vault, which holds two hundred thousand, is measured
    /// against that. The model works in floating point on continuous prices; the contract in
    /// whole units on whole ticks.
    uint256 internal constant CLOSE = 20;
    uint256 internal grain;

    uint256 internal start;
    uint256 internal worst;

    function setUp() public {
        deployFreshManagerAndRouters();
        deployMintAndApprove2Currencies();
    }

    function test_contractLandsWhereTheModelDoes() public {
        Step[] memory steps = abi.decode(vm.parseBytes(vm.readFile("test/vectors/replay.hex")), (Step[]));
        assertGt(steps.length, 100);
        uint160 runs;
        for (uint256 i; i < steps.length; ++i) {
            Step memory s = steps[i];
            if (s.kind == 0) {
                _begin(s, ++runs);
            } else {
                vm.warp(start + s.time);
                if (s.price != 0 && s.price != _price()) _swapToPrice(uint160(s.price), s.price < _price());
                if (s.kind != 1) assertEq(_call(s), s.refused == 0, _at("accepted or refused", i));
            }
            _compare(s, i);
        }
        emit log_named_uint("furthest from the model, parts in a million", worst);
    }

    /// @dev The row that opens a scenario carries the pool's price, the amount small figures
    /// are measured against, and the vault's least size and dead shares.
    function _begin(Step memory s, uint160 run) internal {
        grain = s.a;
        hook = _deploy(0x4444 + run, s.b, s.c);
        (key,) = initPool(currency0, currency1, IHooks(address(hook)), 500, uint160(s.price));
        delete people;
        _person("ann");
        _person("bob");
        _person("cy");
        _person("mgr");
        _person("eve");
        start = block.timestamp;
    }

    function _call(Step memory s) internal returns (bool ok) {
        bytes memory data;
        if (s.kind == 2) data = abi.encodeCall(hook.commit, (uint128(s.a), uint128(s.b), uint160(s.c), uint160(s.d)));
        if (s.kind == 3) data = abi.encodeCall(hook.cancel, ());
        if (s.kind == 4) data = abi.encodeCall(hook.exit, (_shares(s), 0, 0));
        if (s.kind == 5) data = abi.encodeCall(hook.bid, (uint64(s.a), s.b, s.c));
        if (s.kind == 6) data = abi.encodeCall(hook.raiseBid, (s.a));
        if (s.kind == 7) data = abi.encodeCall(hook.requote, (uint64(s.a)));
        if (s.kind == 8) data = abi.encodeCall(hook.resign, ());
        if (s.kind == 9) data = abi.encodeCall(hook.addBond, (s.a));
        if (s.kind == 10) data = abi.encodeCall(hook.withdrawBond, (s.a));
        if (s.kind == 11) {
            data = abi.encodeCall(hook.reposition, (int24(s.lo), int24(s.hi), 0, type(uint160).max));
        }
        if (s.kind == 12) data = abi.encodeCall(hook.claim, ());
        if (s.kind == 13) data = abi.encodeCall(hook.poke, ());
        if (s.kind == 14) data = abi.encodeCall(hook.rest, ());
        vm.prank(people[s.who]);
        (ok,) = address(hook).call(data);
    }

    /// @dev Somebody leaving with everything names the shares the contract gave them, which
    /// match the model to within its rounding.
    function _shares(Step memory s) internal view returns (uint256) {
        return s.b == 1 ? hook.sharesOf(people[s.who]) : s.a;
    }

    function _compare(Step memory s, uint256 i) internal {
        uint160 at = hook.mark();
        _near(at, s.mark, 1e6, _at("mark", i));
        _near(hook.totalShares(), s.supply, grain, _at("shares in all", i));
        _near(_vaultWorth(at), s.worth, grain, _at("vault worth", i));
        _near(_lineWorth(at), s.line, grain, _at("line", i));
        _near(hook.seat().bond, s.bond, grain, _at("bond", i));
        int256 required = hook.requirement();
        _near(
            required > 0 ? uint256(required) : 0,
            s.requirement > 0 ? uint256(s.requirement) : 0,
            grain,
            _at("requirement", i)
        );
        assertEq(hook.seat().holder, s.holder == 0 ? address(0) : people[s.holder - 1], _at("seat", i));
        assertEq(hook.rested(), s.rested == 1, _at("rested", i));
        for (uint256 p; p < 5; ++p) {
            _near(hook.sharesOf(people[p]), s.shares[p], grain, _at("shares", i));
            (uint256 owed0, uint256 owed1) = hook.owed(people[p]);
            _near(_worth(owed0, owed1, at), s.owed[p], grain, _at("owed", i));
        }
        _accounted();
        _placed();
    }

    function _near(uint256 got, uint256 want, uint256 grain, string memory what) internal {
        uint256 apart = got > want ? got - want : want - got;
        uint256 parts = apart * 1e6 / (want > grain ? want : grain);
        if (parts > worst) worst = parts;
        assertLe(parts, CLOSE, what);
    }

    function _at(string memory what, uint256 i) internal pure returns (string memory) {
        return string.concat(what, " after step ", vm.toString(i));
    }
}
