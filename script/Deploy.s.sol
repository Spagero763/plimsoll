// SPDX-License-Identifier: MIT
pragma solidity ^0.8.26;

import {Script, console2} from "forge-std/Script.sol";
import {IPoolManager} from "v4-core/src/interfaces/IPoolManager.sol";
import {IHooks} from "v4-core/src/interfaces/IHooks.sol";
import {Hooks} from "v4-core/src/libraries/Hooks.sol";
import {PoolKey} from "v4-core/src/types/PoolKey.sol";
import {Currency} from "v4-core/src/types/Currency.sol";
import {Plimsoll} from "../src/Plimsoll.sol";

/// @notice Deploys a vault at an address that carries its hook flags, and opens its pool.
/// @dev From the environment: POOL_MANAGER, TOKEN0 (the zero address for the native token),
/// TOKEN1, SQRT_PRICE to open at, LEAST and DEAD in token1, and optionally TAU, EPOCH and LOCK
/// in seconds. The four libraries are deployed and linked by forge.
///
/// forge script script/Deploy.s.sol --rpc-url $RPC --broadcast
contract Deploy is Script {
    /// @dev The deterministic deployment proxy forge broadcasts CREATE2 through.
    address internal constant FACTORY = 0x4e59b44847b379578588920cA78FbF26c0B4956C;
    uint160 internal constant FLAGS = uint160(
        Hooks.BEFORE_INITIALIZE_FLAG | Hooks.AFTER_INITIALIZE_FLAG | Hooks.BEFORE_SWAP_FLAG | Hooks.BEFORE_DONATE_FLAG
    );
    uint160 internal constant EVERY_FLAG = (1 << 14) - 1;

    function run() external returns (Plimsoll vault) {
        IPoolManager manager = IPoolManager(vm.envAddress("POOL_MANAGER"));
        bytes memory code = abi.encodePacked(
            type(Plimsoll).creationCode,
            abi.encode(
                manager,
                uint32(vm.envOr("TAU", uint256(900))),
                uint32(vm.envOr("EPOCH", uint256(7 days))),
                uint32(vm.envOr("LOCK", uint256(1 hours))),
                vm.envUint("LEAST"),
                vm.envUint("DEAD")
            )
        );
        (address at, bytes32 salt) = _mine(keccak256(code));
        PoolKey memory key = PoolKey(
            Currency.wrap(vm.envAddress("TOKEN0")), Currency.wrap(vm.envAddress("TOKEN1")), 500, 10, IHooks(at)
        );

        vm.startBroadcast();
        if (at.code.length == 0) {
            (bool ok,) = FACTORY.call(abi.encodePacked(salt, code));
            require(ok && at.code.length != 0, "deployment failed");
        }
        manager.initialize(key, uint160(vm.envUint("SQRT_PRICE")));
        vm.stopBroadcast();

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
