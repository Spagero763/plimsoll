// SPDX-License-Identifier: MIT
pragma solidity ^0.8.26;

import {IPoolManager} from "v4-core/src/interfaces/IPoolManager.sol";
import {PoolId} from "v4-core/src/types/PoolId.sol";
import {Currency} from "v4-core/src/types/Currency.sol";

uint24 constant FEE = 500;
int24 constant TICK_SPACING = 10;
/// @dev Half-width of the reference range, in ticks either side of the mark's tick: 20%.
int24 constant REACH = 1823;
/// @dev How far, in ticks, the pool price may sit from the mark for the vault to rest.
int24 constant GUARD = 10;
/// @dev Share of every resting position, in percent, that no manager can move.
uint256 constant FLOOR = 10;
/// @dev Share of a balanced vault's liquidity, in percent, a position needs for the mark to be
/// read across it.
uint256 constant BOTH = 5;
uint256 constant QUEUE = 32;
uint256 constant WAD = 1e18;

bytes32 constant FIXED = bytes32(uint256(1));
bytes32 constant MANAGED = bytes32(0);

struct Slot {
    int24 lower;
    int24 upper;
    uint128 liquidity;
}

/// @dev `lo` and `hi` are the marks, as sqrt prices, the owner will join at.
struct Commit {
    address who;
    uint128 amount0;
    uint128 amount1;
    uint160 lo;
    uint160 hi;
}

struct Vault {
    // one slot, read and written by the first swap of every block
    int64 smoothed;
    uint32 time;
    uint32 tau;
    uint32 deadline;
    bool snapped;
    bool spanned;
    int24 spanLower;
    int24 spanUpper;
    // the price the block opened on, and the mark as it stood at the last deadline
    uint160 openPrice;
    int64 snap;
    bool rested;
    uint32 epoch;
    uint32 lock;
    int24 frameLower;
    int24 frameUpper;
    IPoolManager manager;
    Currency currency0;
    Currency currency1;
    PoolId id;
    uint256 least;
    uint256 dead;
    // the floor, and the positions a manager may move: same ranges, different salts
    Slot[3] floor;
    Slot[3] legs;
    uint256 idle0;
    uint256 idle1;
    uint256 totalShares;
    mapping(address => uint256) sharesOf;
    mapping(address => uint256) owed0;
    mapping(address => uint256) owed1;
    Commit[] queue;
}
