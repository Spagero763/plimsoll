// SPDX-License-Identifier: MIT
pragma solidity ^0.8.26;

/// @dev The parts of Reactive's system contract the alarm uses.
interface ISystem {
    struct CallbackRequest {
        uint256 chainId;
        address recipient;
        uint64 gasLimit;
        bytes payload;
    }

    function subscribe(uint256 chainId, address origin, uint256 topic0, uint256 topic1, uint256 topic2, uint256 topic3)
        external;
    function requestCallbackV_1_0(CallbackRequest memory request) external;
    function debt(address who) external view returns (uint256);
}

/// @dev A log from a chain the alarm listens to, as Reactive hands it over.
struct LogRecord {
    uint256 chainId;
    address contractAddress;
    uint256 topic0;
    uint256 topic1;
    uint256 topic2;
    uint256 topic3;
    bytes data;
    uint256 blockNumber;
    uint256 opCode;
    uint256 blockHash;
    uint256 txHash;
    uint256 logIndex;
}

/// @notice Lives on Reactive and asks the Keeper on the vault's chain to poke the vault: on a
/// timer, so a deadline never waits long for its close, and again whenever the vault reports a
/// close, since any call can close an epoch on its way in and the rest has to follow.
/// @dev Holds no state about the vault. The Keeper looks at the vault itself and does nothing
/// when nothing is due, so an early or a repeated call costs next to nothing. Reactive charges
/// this contract for each reaction and stops calling it while it owes anything, so it has to
/// be kept in funds: send it the network's token, and call `settle` if it has fallen behind.
contract Alarm {
    error OnlyTheSystem();

    ISystem internal constant SYSTEM = ISystem(0x8888888888888888888888888888888888888888);
    /// @dev Reactive's timers are logs of this address on Reactive itself.
    address internal constant TIMERS = 0x0000000000000000000000000000000000fffFfF;
    uint256 internal constant ANY = 0xa65f96fc951c35ead38878e0f0b7a3c744a6f5ccc1476b313353ce31712313ad;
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
        SYSTEM.subscribe(block.chainid, TIMERS, timer_, ANY, ANY, ANY);
        SYSTEM.subscribe(chain_, vault_, CLOSED, ANY, ANY, ANY);
    }

    receive() external payable {}

    function react(LogRecord calldata log) external {
        if (msg.sender != address(SYSTEM)) revert OnlyTheSystem();
        bool tick = log.chainId == block.chainid && log.contractAddress == TIMERS && log.topic0 == timer;
        bool closed = log.chainId == chain && log.contractAddress == vault && log.topic0 == CLOSED;
        if (!tick && !closed) return;
        // Reactive writes this contract's address over the first argument
        SYSTEM.requestCallbackV_1_0(
            ISystem.CallbackRequest(chain, keeper, GAS, abi.encodeWithSignature("poke(address)", address(0)))
        );
    }

    /// @notice Reactive collecting what a reaction cost.
    function pay(uint256 amount) external {
        if (msg.sender != address(SYSTEM)) revert OnlyTheSystem();
        _send(amount);
    }

    /// @notice Pays whatever this contract owes Reactive, so that it is called again.
    function settle() external {
        _send(SYSTEM.debt(address(this)));
    }

    function _send(uint256 amount) internal {
        if (amount == 0) return;
        (bool ok,) = address(SYSTEM).call{value: amount}("");
        require(ok);
    }
}
