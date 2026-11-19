// SPDX-License-Identifier: MIT
pragma solidity ^0.8.26;

import {IHooks} from "v4-core/src/interfaces/IHooks.sol";
import {IPoolManager} from "v4-core/src/interfaces/IPoolManager.sol";
import {Hooks} from "v4-core/src/libraries/Hooks.sol";
import {TickMath} from "v4-core/src/libraries/TickMath.sol";
import {PoolKey} from "v4-core/src/types/PoolKey.sol";
import {PoolId, PoolIdLibrary} from "v4-core/src/types/PoolId.sol";
import {BeforeSwapDelta, BeforeSwapDeltaLibrary} from "v4-core/src/types/BeforeSwapDelta.sol";
import {SwapParams} from "v4-core/src/types/PoolOperation.sol";
import {HookBase} from "./base/HookBase.sol";
import {Custody} from "./base/Custody.sol";
import {IPlimsoll} from "./interfaces/IPlimsoll.sol";
import {Mark} from "./libraries/Mark.sol";
import {Ledger} from "./libraries/Ledger.sol";
import {Close} from "./libraries/Close.sol";
import {Deposits} from "./libraries/Deposits.sol";
import {Resting} from "./libraries/Resting.sol";
import {Seating} from "./libraries/Seating.sol";
import {Vault, Clock, Slot, Commit, Seat, Bid, FEE, TICK_SPACING} from "./types/Vault.sol";

/// @notice A vault that is the hook of its own pool. See IPlimsoll for what it does.
/// @dev The hook keeps the price the vault is valued at, which every swap reads and writes in
/// one slot, and is the door to everything else. What the vault does behind each door lives
/// in the libraries, which work on the one struct below.
contract Plimsoll is HookBase, Custody, IPlimsoll {
    using PoolIdLibrary for PoolKey;

    Vault internal v;

    modifier guarded() {
        bool busy;
        assembly ("memory-safe") {
            busy := tload(0)
            tstore(0, 1)
        }
        if (busy) revert Reentered();
        _;
        assembly ("memory-safe") {
            tstore(0, 0)
        }
    }

    /// @dev Every vault call starts the way a swap does, by folding in the price the block
    /// opened on, and then closes the epoch if its deadline has passed.
    modifier entered() {
        if (v.clock.time != block.timestamp) _observe(v.id);
        if (block.timestamp >= v.clock.deadline) Close.run(v);
        _;
    }

    /// @param tau Time constant of the mark, in seconds.
    /// @param lock Seconds before each deadline in which nothing changes but exits.
    /// @param least The smallest vault, in token1, a seat is ever bonded for.
    /// @param dead Shares the first deposits leave with nobody.
    constructor(IPoolManager poolManager_, uint32 tau, uint32 epoch, uint32 lock, uint256 least, uint256 dead)
        HookBase(poolManager_)
    {
        if (tau == 0 || lock == 0 || epoch <= 4 * uint256(lock) || dead == 0 || least < dead) revert BadTerms();
        v.pool = poolManager_;
        v.clock.tau = tau;
        v.epoch = epoch;
        v.lock = lock;
        v.least = least;
        v.dead = dead;
    }

    receive() external payable {}

    function permissions() public pure override returns (Hooks.Permissions memory p) {
        p.beforeInitialize = true;
        p.afterInitialize = true;
        p.beforeSwap = true;
        p.beforeDonate = true;
    }

    function _pool() internal view override returns (IPoolManager, PoolKey memory) {
        return (poolManager, Ledger.key(v));
    }

    // the pool's callbacks

    function beforeInitialize(address, PoolKey calldata key, uint160)
        external
        override
        onlyPoolManager
        returns (bytes4)
    {
        if (PoolId.unwrap(v.id) != 0) revert PoolAlreadyBound();
        if (key.fee != FEE || key.tickSpacing != TICK_SPACING) revert UnsupportedPool();
        v.currency0 = key.currency0;
        v.currency1 = key.currency1;
        v.id = key.toId();
        return IHooks.beforeInitialize.selector;
    }

    function afterInitialize(address, PoolKey calldata, uint160 sqrtPrice, int24)
        external
        override
        onlyPoolManager
        returns (bytes4)
    {
        int24 tick = TickMath.getTickAtSqrtPrice(sqrtPrice);
        v.clock.smoothed = int64(int256(tick) * Mark.ONE + Mark.HALF);
        v.clock.time = uint32(block.timestamp);
        v.clock.deadline = uint32(block.timestamp) + v.epoch;
        v.clock.openTick = tick;
        v.rested = true;
        return IHooks.afterInitialize.selector;
    }

    function beforeSwap(address, PoolKey calldata key, SwapParams calldata, bytes calldata)
        external
        override
        onlyPoolManager
        returns (bytes4, BeforeSwapDelta, uint24)
    {
        if (v.clock.time != block.timestamp) _observe(key.toId());
        return (IHooks.beforeSwap.selector, BeforeSwapDeltaLibrary.ZERO_DELTA, 0);
    }

    /// @dev A donation is fee income nobody traded for. Refusing it keeps what the vault is owed
    /// tied to swaps that paid for it.
    function beforeDonate(address, PoolKey calldata, uint256, uint256, bytes calldata)
        external
        pure
        override
        returns (bytes4)
    {
        revert DonationsRefused();
    }

    // the mark

    /// @dev Called once a block, by whatever comes first. Before the first swap of a block the
    /// pool still sits where the last block left it. The first block seen after a deadline also
    /// fixes the mark as it stood at the deadline, since the price folded in held across it.
    /// A swap passes the id of the pool it is in, which saves reading it.
    function _observe(PoolId id) internal {
        Clock memory c = v.clock;
        int24 tick = Ledger.seen(poolManager, id, c);
        Mark.State memory m = Mark.State(c.smoothed, c.time);
        if (!c.snapped && block.timestamp >= c.deadline) {
            v.snap = Mark.peek(m, tick, c.deadline, c.tau);
            c.snapped = true;
        }
        c.smoothed = Mark.peek(m, tick, uint32(block.timestamp), c.tau);
        c.time = uint32(block.timestamp);
        c.openTick = tick;
        v.clock = c;
    }

    function _peek() internal view returns (int64) {
        Clock memory c = v.clock;
        if (c.time == block.timestamp) return c.smoothed;
        return
            Mark.peek(Mark.State(c.smoothed, c.time), Ledger.seen(poolManager, v.id, c), uint32(block.timestamp), c.tau);
    }

    /// @inheritdoc IPlimsoll
    function mark() external view returns (uint160) {
        return Mark.sqrtPrice(_peek());
    }

    /// @inheritdoc IPlimsoll
    function smoothedTick() external view returns (int64) {
        return _peek();
    }

    // depositors

    /// @inheritdoc IPlimsoll
    function commit(uint128 amount0, uint128 amount1, uint160 lo, uint160 hi) external payable guarded entered {
        Deposits.commit(v, amount0, amount1, lo, hi);
    }

    /// @inheritdoc IPlimsoll
    function cancel() external guarded entered {
        Deposits.cancel(v);
    }

    /// @inheritdoc IPlimsoll
    function withdraw() external guarded {
        Deposits.withdraw(v);
    }

    /// @inheritdoc IPlimsoll
    function exit(uint256 shares, uint256 min0, uint256 min1) external guarded entered returns (uint256, uint256) {
        return Deposits.exit(v, shares, min0, min1);
    }

    // the close and the rest

    /// @inheritdoc IPlimsoll
    function poke() external guarded entered {
        Resting.attempt(v);
    }

    /// @inheritdoc IPlimsoll
    function rest() external guarded entered {
        Resting.rest(v);
    }

    // the seat

    /// @inheritdoc IPlimsoll
    function bid(uint64 quote, uint256 bond, uint256 most) external guarded entered {
        Seating.bid(v, quote, bond, most);
    }

    /// @inheritdoc IPlimsoll
    function raiseBid(uint256 amount) external guarded entered {
        Seating.raiseBid(v, amount);
    }

    /// @inheritdoc IPlimsoll
    function requote(uint64 quote) external guarded entered {
        Seating.requote(v, quote);
    }

    /// @inheritdoc IPlimsoll
    function resign() external guarded entered {
        Seating.resign(v);
    }

    /// @inheritdoc IPlimsoll
    function addBond(uint256 amount) external guarded entered {
        Seating.addBond(v, amount);
    }

    /// @inheritdoc IPlimsoll
    function withdrawBond(uint256 amount) external guarded entered {
        Seating.withdrawBond(v, amount);
    }

    /// @inheritdoc IPlimsoll
    function reposition(int24 lower, int24 upper, uint160 minPrice, uint160 maxPrice) external guarded entered {
        Seating.reposition(v, lower, upper, minPrice, maxPrice);
    }

    /// @inheritdoc IPlimsoll
    function claim() external guarded entered {
        Seating.claim(v);
    }

    // reading

    /// @inheritdoc IPlimsoll
    function seat() external view returns (Seat memory) {
        return v.seat;
    }

    /// @inheritdoc IPlimsoll
    function rival() external view returns (Bid memory) {
        return v.rival;
    }

    /// @inheritdoc IPlimsoll
    function line(uint256 i) external view returns (Slot memory) {
        return v.line[i];
    }

    /// @inheritdoc IPlimsoll
    function requirement() external view returns (int256) {
        return Seating.requirement(v);
    }

    /// @inheritdoc IPlimsoll
    function aside(uint256 i, bool floor) external view returns (uint256, uint256, uint128) {
        return (v.aside0, v.aside1, floor ? v.floorAside[i] : v.legsAside[i]);
    }

    /// @inheritdoc IPlimsoll
    function poolKey() external view returns (PoolKey memory) {
        return Ledger.key(v);
    }

    /// @inheritdoc IPlimsoll
    function poolId() external view returns (PoolId) {
        return v.id;
    }

    /// @inheritdoc IPlimsoll
    function terms() external view returns (uint32 tau, uint32 epoch, uint32 lock, uint256 least, uint256 dead) {
        return (v.clock.tau, v.epoch, v.lock, v.least, v.dead);
    }

    /// @inheritdoc IPlimsoll
    function deadline() external view returns (uint32) {
        return v.clock.deadline;
    }

    /// @inheritdoc IPlimsoll
    function locked() external view returns (bool) {
        return Ledger.locked(v);
    }

    /// @inheritdoc IPlimsoll
    function rested() external view returns (bool) {
        return v.rested;
    }

    /// @inheritdoc IPlimsoll
    function frame() external view returns (int24 lower, int24 upper) {
        return (v.frameLower, v.frameUpper);
    }

    /// @inheritdoc IPlimsoll
    function span() external view returns (bool set, int24 lower, int24 upper) {
        return (v.clock.spanned, v.clock.spanLower, v.clock.spanUpper);
    }

    /// @inheritdoc IPlimsoll
    function openPrice() external view returns (uint160) {
        return Ledger.openPrice(v);
    }

    /// @inheritdoc IPlimsoll
    function totalShares() external view returns (uint256) {
        return v.totalShares;
    }

    /// @inheritdoc IPlimsoll
    function sharesOf(address who) external view returns (uint256) {
        return v.sharesOf[who];
    }

    /// @inheritdoc IPlimsoll
    function owed(address who) external view returns (uint256, uint256) {
        return (v.owed0[who], v.owed1[who]);
    }

    /// @inheritdoc IPlimsoll
    function idle() external view returns (uint256, uint256) {
        return (v.idle0, v.idle1);
    }

    /// @inheritdoc IPlimsoll
    function position(uint256 i, bool floor) external view returns (Slot memory) {
        return floor ? v.floor[i] : v.legs[i];
    }

    /// @inheritdoc IPlimsoll
    function queue() external view returns (Commit[] memory) {
        return v.queue;
    }

    /// @inheritdoc IPlimsoll
    function tokensAt(uint160 sqrtPrice) external view returns (uint256, uint256) {
        return Close.holdings(v, sqrtPrice);
    }
}
