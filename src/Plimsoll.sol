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
import {Vault, Slot, Commit, Seat, Bid, FEE, TICK_SPACING} from "./types/Vault.sol";

/// @notice A vault that is the hook of its own pool. Depositors pool two tokens, the vault
/// rests them across a wide range around a smoothed price, and nothing it does is a swap.
/// @dev The hook keeps the price it is valued at and is the door to everything else. What the
/// vault does behind each door lives in the libraries, which work on the one struct below.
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
        _observe();
        if (block.timestamp >= v.deadline) Close.run(v);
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
        v.tau = tau;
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
        v.smoothed = int64(int256(TickMath.getTickAtSqrtPrice(sqrtPrice)) * Mark.ONE + Mark.HALF);
        v.time = uint32(block.timestamp);
        v.openPrice = sqrtPrice;
        v.deadline = uint32(block.timestamp) + v.epoch;
        v.rested = true;
        return IHooks.afterInitialize.selector;
    }

    function beforeSwap(address, PoolKey calldata, SwapParams calldata, bytes calldata)
        external
        override
        onlyPoolManager
        returns (bytes4, BeforeSwapDelta, uint24)
    {
        _observe();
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

    /// @dev Before the first swap of a block the pool still sits where the last block left it.
    /// Later calls in the same block change nothing. The first block seen after a deadline also
    /// fixes the mark as it stood at the deadline, since the price folded in held across it.
    function _observe() internal {
        if (v.time == block.timestamp) return;
        (int24 tick, uint160 price) = Ledger.seen(v);
        Mark.State memory m = Mark.State(v.smoothed, v.time);
        if (!v.snapped && block.timestamp >= v.deadline) {
            v.snap = Mark.peek(m, tick, v.deadline, v.tau);
            v.snapped = true;
        }
        v.smoothed = Mark.peek(m, tick, uint32(block.timestamp), v.tau);
        v.time = uint32(block.timestamp);
        v.openPrice = price;
    }

    function _peek() internal view returns (int64) {
        Mark.State memory m = Mark.State(v.smoothed, v.time);
        if (m.time == block.timestamp) return m.smoothed;
        (int24 tick,) = Ledger.seen(v);
        return Mark.peek(m, tick, uint32(block.timestamp), v.tau);
    }

    /// @notice The price the vault is valued at: the smoothed block-end price, as a sqrt price.
    function mark() external view returns (uint160) {
        return Mark.sqrtPrice(_peek());
    }

    function smoothedTick() external view returns (int64) {
        return _peek();
    }

    // depositors

    /// @notice Tokens wait here until the next close. `lo` and `hi` are the marks, as sqrt
    /// prices, the depositor will join at: they have to hold the mark now and lie within 1% of
    /// each other. Struck outside them, the deposit goes back untouched.
    function commit(uint128 amount0, uint128 amount1, uint160 lo, uint160 hi) external payable guarded entered {
        Deposits.commit(v, amount0, amount1, lo, hi);
    }

    function cancel() external guarded entered {
        Deposits.cancel(v);
    }

    /// @notice Pays out whatever the vault holds for the caller: deposits that went back, and
    /// anything else it was owed.
    function withdraw() external guarded {
        Deposits.withdraw(v);
    }

    /// @notice Leaves with a slice of every position, fee and idle balance, in kind.
    function exit(uint256 shares, uint256 min0, uint256 min1) external guarded entered returns (uint256, uint256) {
        return Deposits.exit(v, shares, min0, min1);
    }

    // the close and the rest

    /// @notice Closes an epoch whose deadline has passed and, if it can, brings the vault to rest.
    function poke() external guarded entered {
        Resting.attempt(v);
    }

    /// @notice Once an epoch, after the close and outside the lock, anyone can put the vault to
    /// rest across the new reference range, provided the pool price as the mark reads it is
    /// within the guard of the mark.
    function rest() external guarded entered {
        Resting.rest(v);
    }

    // the seat

    /// @notice Bids for the seat at the next close: a yield over the vault at rest for one
    /// epoch, in WAD, a bond in token1, and the most capital the bid will take in deposits.
    function bid(uint64 quote, uint256 bond, uint256 most) external guarded entered {
        Seating.bid(v, quote, bond, most);
    }

    function raiseBid(uint256 amount) external guarded entered {
        Seating.raiseBid(v, amount);
    }

    /// @notice The quote the holder will carry into the next epoch. It can only be raised.
    function requote(uint64 quote) external guarded entered {
        Seating.requote(v, quote);
    }

    /// @notice Gives the seat up at the next close.
    function resign() external guarded entered {
        Seating.resign(v);
    }

    function addBond(uint256 amount) external guarded entered {
        Seating.addBond(v, amount);
    }

    /// @notice Down to what the book requires, once the vault has rested in this epoch.
    function withdrawBond(uint256 amount) external guarded entered {
        Seating.withdrawBond(v, amount);
    }

    /// @notice Moves everything above the floor into one range inside the reference range and
    /// around the price. Refused unless the pool price is between the two bounds, nothing is
    /// left idle, the vault is worth no more at any price than it was at rest plus fees, and
    /// the bond covers the result.
    function reposition(int24 lower, int24 upper, uint160 minPrice, uint160 maxPrice) external guarded entered {
        Seating.reposition(v, lower, upper, minPrice, maxPrice);
    }

    /// @notice Pays out, in kind, whatever closes have set aside for managers.
    function claim() external guarded entered {
        Seating.claim(v);
    }

    // reading

    function seat() external view returns (Seat memory) {
        return v.seat;
    }

    function rival() external view returns (Bid memory) {
        return v.rival;
    }

    /// @notice What depositors are owed for the epoch, as positions that earn nothing.
    function line(uint256 i) external view returns (Slot memory) {
        return v.line[i];
    }

    /// @notice The most the line can stand above the book at any price. The bond covers it.
    function requirement() external view returns (int256) {
        return Seating.requirement(v);
    }

    /// @notice Tokens set aside for managers and not yet paid out, and the liquidity set aside
    /// inside one of the vault positions.
    function aside(uint256 i, bool floor) external view returns (uint256, uint256, uint128) {
        return (v.aside0, v.aside1, floor ? v.floorAside[i] : v.legsAside[i]);
    }

    function poolKey() external view returns (PoolKey memory) {
        return Ledger.key(v);
    }

    function poolId() external view returns (PoolId) {
        return v.id;
    }

    function terms() external view returns (uint32 tau, uint32 epoch, uint32 lock, uint256 least, uint256 dead) {
        return (v.tau, v.epoch, v.lock, v.least, v.dead);
    }

    function deadline() external view returns (uint32) {
        return v.deadline;
    }

    function locked() external view returns (bool) {
        return Ledger.locked(v);
    }

    function rested() external view returns (bool) {
        return v.rested;
    }

    /// @notice The reference range struck at the last close.
    function frame() external view returns (int24 lower, int24 upper) {
        return (v.frameLower, v.frameUpper);
    }

    /// @notice Where the mark is read: the positions that held a real share of the vault when it
    /// last came to rest. Past them the pool price moves for nothing and reads as their end.
    function span() external view returns (bool set, int24 lower, int24 upper) {
        return (v.spanned, v.spanLower, v.spanUpper);
    }

    /// @notice The price the current block opened on, read no further than the mark reads.
    function openPrice() external view returns (uint160) {
        return v.openPrice;
    }

    function totalShares() external view returns (uint256) {
        return v.totalShares;
    }

    function sharesOf(address who) external view returns (uint256) {
        return v.sharesOf[who];
    }

    function owed(address who) external view returns (uint256, uint256) {
        return (v.owed0[who], v.owed1[who]);
    }

    function idle() external view returns (uint256, uint256) {
        return (v.idle0, v.idle1);
    }

    function position(uint256 i, bool floor) external view returns (Slot memory) {
        return floor ? v.floor[i] : v.legs[i];
    }

    function queue() external view returns (Commit[] memory) {
        return v.queue;
    }

    /// @notice Both balances the vault would hold if every position were closed with the pool
    /// at this price: positions from liquidity and range, plus fees owed and idle tokens.
    function tokensAt(uint160 sqrtPrice) external view returns (uint256, uint256) {
        return Close.holdings(v, sqrtPrice);
    }
}
