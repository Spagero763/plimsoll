// SPDX-License-Identifier: MIT
pragma solidity ^0.8.26;

import {AbstractCallback} from "reactive-lib/src/abstract-base/AbstractCallback.sol";
import {IPlimsoll} from "../interfaces/IPlimsoll.sol";

/// @notice Closes a vault's epoch at its deadline and brings it to rest, when Reactive says it
/// is time. Lives on the vault's chain and pays for the callbacks out of its own balance.
/// @dev Anyone may poke a vault, so nothing here is guarded for the vault's sake. The first
/// argument of a callback is overwritten by Reactive with the id of the contract that asked.
contract Keeper is AbstractCallback {
    IPlimsoll public immutable vault;

    constructor(address callbackProxy, IPlimsoll vault_) payable AbstractCallback(callbackProxy) {
        vault = vault_;
    }

    function poke(address) external authorizedSenderOnly {
        _poke();
    }

    function poke() external {
        _poke();
    }

    /// @dev Does nothing, cheaply, when the vault has nothing due.
    function _poke() internal {
        if (block.timestamp >= vault.deadline() || !vault.rested()) vault.poke();
    }
}
