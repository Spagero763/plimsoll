// SPDX-License-Identifier: MIT
pragma solidity ^0.8.26;

import {Script, console2} from "forge-std/Script.sol";
import {MockERC20} from "solmate/src/test/utils/mocks/MockERC20.sol";
import {IPoolManager} from "v4-core/src/interfaces/IPoolManager.sol";
import {IHooks} from "v4-core/src/interfaces/IHooks.sol";
import {Hooks} from "v4-core/src/libraries/Hooks.sol";
import {PoolKey} from "v4-core/src/types/PoolKey.sol";
import {Currency} from "v4-core/src/types/Currency.sol";
import {Plimsoll} from "../src/Plimsoll.sol";
import {IPlimsoll} from "../src/interfaces/IPlimsoll.sol";
import {Keeper} from "../src/keeper/Keeper.sol";
import {Alarm} from "../src/keeper/Alarm.sol";

/// @dev What a vault is deployed with. Times in seconds, `least` and `dead` in token1.
struct Terms {
    uint32 tau;
    uint32 epoch;
    uint32 lock;
    uint256 least;
    uint256 dead;
}

abstract contract Launch is Script {
    /// @dev The deterministic deployment proxy forge broadcasts CREATE2 through.
    address internal constant FACTORY = 0x4e59b44847b379578588920cA78FbF26c0B4956C;
    uint160 internal constant FLAGS = uint160(
        Hooks.BEFORE_INITIALIZE_FLAG | Hooks.AFTER_INITIALIZE_FLAG | Hooks.BEFORE_SWAP_FLAG | Hooks.BEFORE_DONATE_FLAG
    );
    uint160 internal constant EVERY_FLAG = (1 << 14) - 1;

    /// @dev Deploys a vault at an address that carries its hook flags and opens its pool. Call
    /// inside a broadcast.
    function _launch(IPoolManager manager, address token0, address token1, uint160 sqrtPrice, Terms memory t)
        internal
        returns (Plimsoll vault)
    {
        bytes memory code = abi.encodePacked(
            type(Plimsoll).creationCode, abi.encode(manager, t.tau, t.epoch, t.lock, t.least, t.dead)
        );
        (address at, bytes32 salt) = _mine(keccak256(code));
        if (at.code.length == 0) {
            (bool ok,) = FACTORY.call(abi.encodePacked(salt, code));
            require(ok && at.code.length != 0, "deployment failed");
        }
        manager.initialize(PoolKey(Currency.wrap(token0), Currency.wrap(token1), 500, 10, IHooks(at)), sqrtPrice);
        vault = Plimsoll(payable(at));
        console2.log("vault and hook", at);
        console2.log("first deadline", vault.deadline());
    }

    /// @dev The low fourteen bits of a hook's address say which callbacks the pool makes.
    function _mine(bytes32 codeHash) internal pure returns (address at, bytes32 salt) {
        for (uint256 i; i < 1_000_000; ++i) {
            salt = bytes32(i);
            at = address(uint160(uint256(keccak256(abi.encodePacked(bytes1(0xff), FACTORY, salt, codeHash)))));
            if (uint160(at) & EVERY_FLAG == FLAGS) return (at, salt);
        }
        revert("no address with these flags");
    }
}

/// @notice Deploys a vault and opens its pool.
/// @dev From the environment: POOL_MANAGER, TOKEN0 (the zero address for the native token),
/// TOKEN1, SQRT_PRICE to open at, LEAST and DEAD in token1, and optionally TAU, EPOCH and LOCK
/// in seconds. The four libraries are deployed and linked by forge.
///
/// forge script script/Deploy.s.sol:Deploy --rpc-url $RPC --broadcast
contract Deploy is Launch {
    function run() external returns (Plimsoll vault) {
        Terms memory t = Terms(
            uint32(vm.envOr("TAU", uint256(900))),
            uint32(vm.envOr("EPOCH", uint256(7 days))),
            uint32(vm.envOr("LOCK", uint256(1 hours))),
            vm.envUint("LEAST"),
            vm.envUint("DEAD")
        );
        vm.startBroadcast();
        vault = _launch(
            IPoolManager(vm.envAddress("POOL_MANAGER")),
            vm.envAddress("TOKEN0"),
            vm.envAddress("TOKEN1"),
            uint160(vm.envUint("SQRT_PRICE")),
            t
        );
        vm.stopBroadcast();
    }
}

/// @notice A vault to try on a test network: native ether against a test dollar anyone can
/// mint, with an epoch of an hour so that a close can be watched.
/// @dev From the environment: POOL_MANAGER, and optionally SQRT_PRICE (defaults to about 1,800
/// dollars an ether).
///
/// forge script script/Deploy.s.sol:Demo --rpc-url $RPC --broadcast
contract Demo is Launch {
    function run() external returns (Plimsoll vault, MockERC20 dollar) {
        vm.startBroadcast();
        dollar = new MockERC20("Test Dollar", "tUSD", 6);
        vault = _launch(
            IPoolManager(vm.envAddress("POOL_MANAGER")),
            address(0),
            address(dollar),
            uint160(vm.envOr("SQRT_PRICE", uint256(3353000000000000000000000))),
            Terms(75, 1 hours, 5 minutes, 100e6, 1e6)
        );
        vm.stopBroadcast();
        console2.log("test dollar", address(dollar));
    }
}

/// @notice A vault to show: a test ether in place of the native token, so that both sides can
/// be minted by anyone and it can be tried at any size, an epoch of ten minutes so that a whole
/// one can be watched, and its keeper.
/// @dev From the environment: POOL_MANAGER and CALLBACK_PROXY, and optionally SQRT_PRICE, EPOCH,
/// LOCK and TAU in seconds, and FLOAT, what the keeper starts with.
///
/// forge script script/Deploy.s.sol:Showcase --rpc-url $RPC --broadcast
contract Showcase is Launch {
    function run() external returns (Plimsoll vault, MockERC20 ether_, MockERC20 dollar, Keeper keeper) {
        Terms memory t = Terms(
            uint32(vm.envOr("TAU", uint256(15))),
            uint32(vm.envOr("EPOCH", uint256(10 minutes))),
            uint32(vm.envOr("LOCK", uint256(1 minutes))),
            1_000e6,
            1e6
        );
        vm.startBroadcast();
        dollar = new MockERC20("Test Dollar", "tUSD", 6);
        // the pool wants its tokens in address order, and the price is ether in dollars
        do {
            ether_ = new MockERC20("Test Ether", "tETH", 18);
        } while (address(ether_) > address(dollar));
        vault = _launch(
            IPoolManager(vm.envAddress("POOL_MANAGER")),
            address(ether_),
            address(dollar),
            uint160(vm.envOr("SQRT_PRICE", uint256(3353000000000000000000000))),
            t
        );
        keeper = new Keeper{value: vm.envOr("FLOAT", uint256(0.001 ether))}(
            vm.envAddress("CALLBACK_PROXY"), IPlimsoll(address(vault))
        );
        vm.stopBroadcast();
        console2.log("test ether", address(ether_));
        console2.log("test dollar", address(dollar));
        console2.log("keeper", address(keeper));
    }
}

/// @notice The keeper, on the vault's chain. VAULT and CALLBACK_PROXY from the environment, and
/// optionally FLOAT, the native token it starts with to pay for callbacks.
///
/// forge script script/Deploy.s.sol:Watch --rpc-url $RPC --broadcast
contract Watch is Script {
    function run() external returns (Keeper keeper) {
        vm.startBroadcast();
        keeper = new Keeper{value: vm.envOr("FLOAT", uint256(0.005 ether))}(
            vm.envAddress("CALLBACK_PROXY"), IPlimsoll(vm.envAddress("VAULT"))
        );
        vm.stopBroadcast();
        console2.log("keeper", address(keeper));
    }
}

/// @notice The alarm, on Reactive. CHAIN (the vault's chain id), VAULT and KEEPER from the
/// environment, and optionally TIMER, the topic of the Reactive timer to listen to (defaults to
/// the one that fires every hundred blocks), and FLOAT.
///
/// forge script script/Deploy.s.sol:Ring --rpc-url $REACTIVE_RPC --broadcast
contract Ring is Script {
    uint256 internal constant EVERY_HUNDRED_BLOCKS = 0xb49937fb8970e19fd46d48f7e3fb00d659deac0347f79cd7cb542f0fc1503c70;

    function run() external returns (Alarm alarm) {
        vm.startBroadcast();
        alarm = new Alarm{value: vm.envOr("FLOAT", uint256(1 ether))}(
            vm.envUint("CHAIN"),
            vm.envAddress("VAULT"),
            vm.envAddress("KEEPER"),
            vm.envOr("TIMER", EVERY_HUNDRED_BLOCKS)
        );
        vm.stopBroadcast();
        console2.log("alarm", address(alarm));
    }
}
