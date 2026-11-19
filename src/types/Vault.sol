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
/// read across it, and a vault needs across the range to have a line at all.
uint256 constant BOTH = 5;
uint256 constant QUEUE = 32;
uint256 constant WAD = 1e18;
/// @dev Posted on top of the most any book could fall short, per unit of capital.
uint256 constant MARGIN = 1e14;
/// @dev How much higher a quote has to be to displace another.
uint256 constant STEP = 1e14;
/// @dev Room a bid has to leave over the vault as it stands, and deposits over the bond, in percent.
uint256 constant SPARE = 10;
uint64 constant MAX_QUOTE = 1e18;
/// @dev Units of liquidity a moved book may stand over the ceiling by rounding, in each position
/// and, across the reference range, in each token.
uint256 constant SLACK = 64;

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

/// @dev `quote` is the yield owed over the vault at rest for one epoch, in WAD. `standing` is
/// the quote the holder will carry into the next epoch unless it has resigned.
struct Seat {
    address holder;
    uint64 quote;
    bool resigned;
    uint64 standing;
    uint256 bond;
    uint256 most;
}

struct Bid {
    address who;
    uint64 quote;
    uint256 bond;
    uint256 most;
}

/// @dev One slot: everything a swap reads, and all the first swap of a block writes.
/// `smoothed` is the mark as a tick with 32 fractional bits. `openTick` is the tick the block
/// opened on. Both are read no further than the span, the positions that held a real share
/// of the vault when it last came to rest.
struct Clock {
    int64 smoothed;
    uint32 time;
    uint32 tau;
    uint32 deadline;
    bool snapped;
    bool spanned;
    int24 spanLower;
    int24 spanUpper;
    int24 openTick;
}

struct Vault {
    Clock clock;
    // the mark as it stood at the last deadline
    int64 snap;
    bool rested;
    uint32 epoch;
    uint32 lock;
    int24 frameLower;
    int24 frameUpper;
    IPoolManager pool;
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
    // the seat, and what its holder is held to
    Seat seat;
    Bid rival;
    Slot[3] line;
    // the book as it came to rest, and the fees the vault has earned since
    Slot[3] base;
    uint256 baseIdle0;
    uint256 baseIdle1;
    uint256 earned0;
    uint256 earned1;
    // what closes have set aside for managers: liquidity left inside the positions above, and tokens
    uint128[3] floorAside;
    uint128[3] legsAside;
    uint256 aside0;
    uint256 aside1;
    address[] cutOwners;
    mapping(address => uint256) cutOf;
}
