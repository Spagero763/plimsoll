// SPDX-License-Identifier: MIT
pragma solidity ^0.8.26;

import {Vm} from "forge-std/Test.sol";
import {IReactive} from "reactive-lib/src/interfaces/IReactive.sol";
import {IPlimsoll} from "../src/interfaces/IPlimsoll.sol";
import {Keeper} from "../src/keeper/Keeper.sol";
import {Alarm} from "../src/keeper/Alarm.sol";
import {Rig} from "./utils/Rig.sol";

contract KeeperTest is Rig {
    uint256 internal constant TIMER = 0xb49937fb8970e19fd46d48f7e3fb00d659deac0347f79cd7cb542f0fc1503c70;
    uint256 internal constant CHAIN = 1301;

    Keeper internal keeper;
    Alarm internal alarm;
    address internal proxy = makeAddr("callback proxy");
    address internal ann;

    function setUp() public {
        deployFreshManagerAndRouters();
        deployMintAndApprove2Currencies();
        _open(currency0, currency1, 0x4444);
        ann = _person("ann");
        keeper = new Keeper(proxy, IPlimsoll(address(hook)));
        alarm = new Alarm(CHAIN, address(hook), address(keeper), TIMER);
    }

    function _log(uint256 chain, address from, uint256 topic) internal pure returns (IReactive.LogRecord memory log) {
        log.chain_id = chain;
        log._contract = from;
        log.topic_0 = topic;
    }

    /// @dev What Reactive does with a request: the first argument becomes the id of whoever asked.
    function _deliver(bytes memory payload) internal {
        bytes memory data = abi.encodePacked(bytes4(payload), abi.encode(address(alarm)));
        vm.prank(proxy);
        (bool ok,) = address(keeper).call(data);
        assertTrue(ok);
    }

    function _asked() internal returns (bytes memory payload) {
        Vm.Log[] memory logs = vm.getRecordedLogs();
        for (uint256 i; i < logs.length; ++i) {
            if (logs[i].topics[0] != IReactive.Callback.selector) continue;
            assertEq(uint256(logs[i].topics[1]), CHAIN);
            assertEq(address(uint160(uint256(logs[i].topics[2]))), address(keeper));
            return abi.decode(logs[i].data, (bytes));
        }
    }

    function test_timerClosesTheEpochAtItsDeadlineAndRestsTheVault() public {
        _commit(ann, 1_000e18, 1_000e18);
        vm.warp(hook.deadline());
        uint32 due = hook.deadline();

        vm.recordLogs();
        alarm.react(_log(block.chainid, address(0xfffFfF), TIMER));
        _deliver(_asked());

        assertEq(hook.deadline(), due + EPOCH);
        assertTrue(hook.rested());
        assertGt(hook.sharesOf(ann), 0);
    }

    function test_closeMadeBySomebodyElseIsFollowedByTheRest() public {
        _commit(ann, 1_000e18, 1_000e18);
        vm.warp(hook.deadline());
        hook.poke();
        _commit(ann, 10e18, 10e18);
        vm.warp(hook.deadline());

        // a deposit closes the epoch on its way in and leaves the vault unrested
        vm.recordLogs();
        (uint160 lo, uint160 hi) = _band();
        vm.prank(ann);
        hook.commit(1e18, 1e18, lo, hi);
        assertFalse(hook.rested());
        Vm.Log[] memory logs = vm.getRecordedLogs();
        uint256 closed;
        for (uint256 i; i < logs.length; ++i) {
            if (logs[i].topics[0] == IPlimsoll.Closed.selector) closed = uint256(logs[i].topics[0]);
        }
        assertGt(closed, 0);

        vm.recordLogs();
        alarm.react(_log(CHAIN, address(hook), closed));
        _deliver(_asked());
        assertTrue(hook.rested());
    }

    function test_nothingIsAskedForAnythingElse() public {
        vm.recordLogs();
        alarm.react(_log(CHAIN, address(hook), uint256(IPlimsoll.Rested.selector)));
        alarm.react(_log(CHAIN, address(keeper), uint256(IPlimsoll.Closed.selector)));
        alarm.react(_log(1, address(hook), uint256(IPlimsoll.Closed.selector)));
        assertEq(_asked().length, 0);
    }

    function test_keeperLeavesTheVaultAloneWhenNothingIsDue() public {
        vm.expectCall(address(hook), abi.encodeCall(IPlimsoll.poke, ()), 0);
        keeper.poke();
    }

    function test_onlyTheProxyDeliversACallbackButAnyoneCanPoke() public {
        vm.expectRevert(bytes("Authorized sender only"));
        keeper.poke(address(alarm));
        vm.warp(hook.deadline());
        keeper.poke();
        assertEq(hook.deadline(), uint32(block.timestamp) + EPOCH);
    }
}
