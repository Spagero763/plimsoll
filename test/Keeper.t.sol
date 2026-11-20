// SPDX-License-Identifier: MIT
pragma solidity ^0.8.26;

import {Vm} from "forge-std/Test.sol";
import {IPlimsoll} from "../src/interfaces/IPlimsoll.sol";
import {Keeper} from "../src/keeper/Keeper.sol";
import {Alarm, ISystem, LogRecord} from "../src/keeper/Alarm.sol";
import {Rig} from "./utils/Rig.sol";

/// @dev Stands where Reactive's system contract stands: keeps what it was asked for, and what
/// each contract owes.
contract System {
    struct Subscription {
        uint256 chainId;
        address origin;
        uint256 topic0;
    }

    Subscription[] public subscriptions;
    ISystem.CallbackRequest[] public requests;
    mapping(address => uint256) public debt;

    receive() external payable {
        debt[msg.sender] -= msg.value;
    }

    function subscribe(uint256 chainId, address origin, uint256 topic0, uint256, uint256, uint256) external {
        subscriptions.push(Subscription(chainId, origin, topic0));
    }

    function requestCallbackV_1_0(ISystem.CallbackRequest memory request) external {
        requests.push(request);
    }

    function count() external view returns (uint256, uint256) {
        return (subscriptions.length, requests.length);
    }

    function owe(address who, uint256 amount) external {
        debt[who] += amount;
    }

    function collect(Alarm from, uint256 amount) external {
        from.pay(amount);
    }
}

contract KeeperTest is Rig {
    uint256 internal constant TIMER = 0xb49937fb8970e19fd46d48f7e3fb00d659deac0347f79cd7cb542f0fc1503c70;
    uint256 internal constant CHAIN = 1301;
    address internal constant TIMERS = 0x0000000000000000000000000000000000fffFfF;
    System internal constant SYSTEM = System(payable(0x8888888888888888888888888888888888888888));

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
        vm.etch(address(SYSTEM), address(new System()).code);
        alarm = new Alarm{value: 1 ether}(CHAIN, address(hook), address(keeper), TIMER);
    }

    function _log(uint256 chain, address from, uint256 topic) internal pure returns (LogRecord memory log) {
        log.chainId = chain;
        log.contractAddress = from;
        log.topic0 = topic;
    }

    function _react(LogRecord memory log) internal {
        vm.prank(address(SYSTEM));
        alarm.react(log);
    }

    /// @dev What Reactive does with the last request: the first argument becomes the address
    /// of whoever asked, and the callback proxy on the vault's chain makes the call.
    function _deliver() internal {
        (, uint256 n) = SYSTEM.count();
        (uint256 chain, address recipient, uint64 gas, bytes memory payload) = SYSTEM.requests(n - 1);
        assertEq(chain, CHAIN);
        assertEq(recipient, address(keeper));
        assertGe(gas, 2_000_000);
        vm.prank(proxy);
        (bool ok,) = recipient.call(abi.encodePacked(bytes4(payload), abi.encode(address(alarm))));
        assertTrue(ok);
    }

    function test_alarmListensToItsTimerAndToTheVaultClosing() public view {
        (uint256 subscriptions, uint256 requests) = SYSTEM.count();
        assertEq(subscriptions, 2);
        assertEq(requests, 0);
        (uint256 chain, address origin, uint256 topic) = SYSTEM.subscriptions(0);
        assertEq(chain, block.chainid);
        assertEq(origin, TIMERS);
        assertEq(topic, TIMER);
        (chain, origin, topic) = SYSTEM.subscriptions(1);
        assertEq(chain, CHAIN);
        assertEq(origin, address(hook));
        assertEq(topic, uint256(IPlimsoll.Closed.selector));
    }

    function test_timerClosesTheEpochAtItsDeadlineAndRestsTheVault() public {
        _commit(ann, 1_000e18, 1_000e18);
        vm.warp(hook.deadline());
        uint32 due = hook.deadline();

        _react(_log(block.chainid, TIMERS, TIMER));
        _deliver();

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

        _react(_log(CHAIN, address(hook), closed));
        _deliver();
        assertTrue(hook.rested());
    }

    function test_nothingIsAskedForAnythingElse() public {
        _react(_log(CHAIN, address(hook), uint256(IPlimsoll.Rested.selector)));
        _react(_log(CHAIN, address(keeper), uint256(IPlimsoll.Closed.selector)));
        _react(_log(1, address(hook), uint256(IPlimsoll.Closed.selector)));
        _react(_log(CHAIN, TIMERS, TIMER));
        (, uint256 requests) = SYSTEM.count();
        assertEq(requests, 0);
    }

    function test_onlyReactiveDrivesTheAlarmAndCollectsFromIt() public {
        vm.expectRevert(Alarm.OnlyTheSystem.selector);
        alarm.react(_log(block.chainid, TIMERS, TIMER));
        vm.expectRevert(Alarm.OnlyTheSystem.selector);
        alarm.pay(1);

        SYSTEM.owe(address(alarm), 0.3 ether);
        SYSTEM.collect(alarm, 0.1 ether);
        assertEq(address(alarm).balance, 0.9 ether);
        assertEq(SYSTEM.debt(address(alarm)), 0.2 ether);

        // anyone can clear what it has fallen behind by
        alarm.settle();
        assertEq(SYSTEM.debt(address(alarm)), 0);
        assertEq(address(alarm).balance, 0.7 ether);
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
