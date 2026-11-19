// SPDX-License-Identifier: MIT
pragma solidity ^0.8.26;

import {AbstractPausableReactive} from "reactive-lib/src/abstract-base/AbstractPausableReactive.sol";

/// @notice Lives on Reactive and asks the Keeper on the vault's chain to poke the vault: on a
/// timer, so a deadline never waits long for its close, and again whenever the vault reports a
/// close, since any call can close an epoch on its way in and the rest has to follow.
/// @dev Holds no state about the vault. The Keeper looks at the vault itself and does nothing
/// when nothing is due, so an early or a repeated call costs next to nothing.
contract Alarm is AbstractPausableReactive {
    uint256 internal constant CLOSED = uint256(keccak256("Closed(uint32,uint160,int24,int24)"));
    /// @dev A close with a full queue and a rest behind it uses about 1.3 million.
    uint64 internal constant GAS = 3_000_000;

    uint256 public immutable chain;
    address public immutable vault;
    address public immutable keeper;
    /// @notice Which of Reactive's timers this listens to.
    uint256 public immutable timer;

    constructor(uint256 chain_, address vault_, address keeper_, uint256 timer_) payable {
        chain = chain_;
        vault = vault_;
        keeper = keeper_;
        timer = timer_;
        if (!vm) {
            Subscription[] memory all = getPausableSubscriptions();
            for (uint256 i; i < all.length; ++i) {
                service.subscribe(
                    all[i].chain_id, all[i]._contract, all[i].topic_0, all[i].topic_1, all[i].topic_2, all[i].topic_3
                );
            }
        }
    }

    function getPausableSubscriptions() internal view override returns (Subscription[] memory all) {
        all = new Subscription[](2);
        all[0] = Subscription(block.chainid, address(service), timer, REACTIVE_IGNORE, REACTIVE_IGNORE, REACTIVE_IGNORE);
        all[1] = Subscription(chain, vault, CLOSED, REACTIVE_IGNORE, REACTIVE_IGNORE, REACTIVE_IGNORE);
    }

    function react(LogRecord calldata log) external vmOnly {
        bool tick = log.topic_0 == timer;
        bool closed = log.chain_id == chain && log._contract == vault && log.topic_0 == CLOSED;
        if (tick || closed) emit Callback(chain, keeper, GAS, abi.encodeWithSignature("poke(address)", address(0)));
    }
}
