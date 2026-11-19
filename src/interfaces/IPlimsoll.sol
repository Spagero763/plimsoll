// SPDX-License-Identifier: MIT
pragma solidity ^0.8.26;

import {PoolKey} from "v4-core/src/types/PoolKey.sol";
import {PoolId} from "v4-core/src/types/PoolId.sol";
import {Slot, Commit, Seat, Bid} from "../types/Vault.sol";

/// @notice A vault that is the hook of its own pool. Depositors pool two tokens. A manager
/// takes the seat by quoting a yield and posting a bond, and for each epoch depositors are
/// owed a line: what their own tokens would be worth left at rest across a wide range, plus
/// the quote. At the close the manager keeps what the vault is worth above the line and the
/// bond pays what it is short. The vault never swaps.
/// @dev Token1 is the numeraire: the bond, the quote and every value are in it. Prices are
/// sqrt prices in Q64.96. Every call but `withdraw` first folds the price the block opened on
/// into the mark and closes the epoch if its deadline has passed.
interface IPlimsoll {
    error BadTerms();
    error PoolAlreadyBound();
    error UnsupportedPool();
    error DonationsRefused();
    error Reentered();
    error Locked();
    error BandRefused();
    error WrongValue();
    error QueueFull();
    error NothingQueued();
    error NotEnoughShares();
    error BelowMinimum();
    error AlreadyRested();
    error NotRested();
    error PriceOffMark();
    error Short();
    error TransferFailed();
    error NotSeated();
    error BidRefused();
    error Outbid();
    error BondShort();
    error TooLate();
    error PriceOutOfBounds();
    error RangeRefused();
    error IdleRefused();
    error Ahead();
    error NothingAside();

    event Committed(address indexed who, uint256 amount0, uint256 amount1);
    event Joined(address indexed who, uint256 amount0, uint256 amount1, uint256 shares);
    /// @notice Tokens credited to somebody, to be collected with `withdraw`.
    event Returned(address indexed who, uint256 amount0, uint256 amount1);
    event Closed(uint32 deadline, uint160 mark, int24 lower, int24 upper);
    event Rested(uint160 sqrtPrice, uint160 mark, bool across);
    event Exited(address indexed who, uint256 shares, uint256 amount0, uint256 amount1);
    /// @param paid What the bond paid into the vault, in token1.
    /// @param kept What the vault was worth above the line, in token1, set aside for the manager.
    event Settled(address indexed manager, uint256 paid, uint256 kept);
    event Seated(address indexed manager, uint64 quote, uint256 bond, uint256 most);
    event Vacated(address indexed manager);
    event BidPlaced(address indexed who, uint64 quote, uint256 bond, uint256 most);
    event Requoted(address indexed manager, uint64 quote);
    event Resigned(address indexed manager);
    event BondChanged(address indexed manager, uint256 bond);
    event Repositioned(address indexed manager, int24 lower, int24 upper);

    // depositors

    /// @notice Queues a deposit for the next close. It joins in the vault's own proportions at
    /// the mark, and whatever does not fit them, or the room the seat has left, is credited back.
    /// @dev A native token0 is sent as value. Refused inside the lock.
    /// @param lo The lowest mark the depositor will join at.
    /// @param hi The highest. The two have to hold the mark now and lie within 1% of each
    /// other. Struck outside them, the deposit is credited back untouched.
    function commit(uint128 amount0, uint128 amount1, uint160 lo, uint160 hi) external payable;

    /// @notice Takes the caller's deposit out of the queue and credits it back. Refused inside the lock.
    function cancel() external;

    /// @notice Pays out whatever the vault has credited to the caller: deposits that went
    /// back, bonds released, bond withdrawn, a manager's share set aside at a close.
    function withdraw() external;

    /// @notice Leaves with a slice of every position, fee and idle balance, in kind. Always open.
    /// @dev Where the vault is above its line the slice is scaled down to the line, read at
    /// the mark and at the price the block opened on, and the excess stays for the manager.
    /// @param min0 The least token0 the caller will accept.
    /// @param min1 The least token1.
    function exit(uint256 shares, uint256 min0, uint256 min1) external returns (uint256 amount0, uint256 amount1);

    // everyone

    /// @notice Closes an epoch whose deadline has passed and, if it can, brings the vault to
    /// rest. Never reverts for what the vault holds, so a keeper can call it on a timer.
    function poke() external;

    /// @notice Puts the vault to rest across the reference range struck at the last close:
    /// as much liquidity across the whole range as both tokens allow, the rest on its own side.
    /// @dev Once an epoch, after the close and outside the lock, while the pool price as the
    /// mark reads it is within ten ticks of the mark and the bond covers the result. Pays out
    /// whatever was set aside for managers first.
    function rest() external;

    /// @notice Pays out, in kind, whatever closes have set aside for managers, without waiting
    /// for the vault to rest.
    function claim() external;

    // the seat

    /// @notice Bids for the seat at the next close. There is one standing bid, displaced only
    /// by a quote a basis point higher. A bid cannot be withdrawn: it wins or is credited back
    /// at the close.
    /// @param quote Yield over the vault at rest for one epoch, in WAD.
    /// @param bond In token1. It has to carry the vault as it stands with a tenth to spare.
    /// @param most The most capital, in token1, the bid will take on in deposits.
    function bid(uint64 quote, uint256 bond, uint256 most) external;

    /// @notice Adds to the standing bid's bond. Only its bidder.
    function raiseBid(uint256 amount) external;

    /// @notice Sets the quote the holder of the seat will carry into the next epoch. It can
    /// only be raised, and not in the last two lock-lengths before the deadline.
    function requote(uint64 quote) external;

    /// @notice Gives the seat up at the next close. Not in the last two lock-lengths.
    function resign() external;

    function addBond(uint256 amount) external;

    /// @notice Credits bond back to the holder of the seat, down to what the book requires
    /// and never before the vault has rested in this epoch.
    function withdrawBond(uint256 amount) external;

    /// @notice Moves everything above the floor into one range, with no swap.
    /// @dev The manager may only concentrate. The range has to lie inside the reference range
    /// and around the price, nothing may be left idle that could have been placed, the vault
    /// has to end worth no more at any price than it was as it came to rest plus the fees
    /// earned since, and the bond has to cover the result at every price.
    /// @param minPrice The lowest pool price the manager will move at.
    /// @param maxPrice The highest.
    function reposition(int24 lower, int24 upper, uint160 minPrice, uint160 maxPrice) external;

    // reading

    /// @notice The price the vault is valued at: the smoothed price earlier blocks ended on.
    function mark() external view returns (uint160);

    /// @notice The same as a tick with 32 fractional bits.
    function smoothedTick() external view returns (int64);

    /// @notice The price the current block opened on, read no further than the mark reads.
    function openPrice() external view returns (uint160);

    /// @notice Where the mark is read: the positions that held a real share of the vault when
    /// it last came to rest. A pool price past either end reads as the end.
    function span() external view returns (bool set, int24 lower, int24 upper);

    function deadline() external view returns (uint32);

    /// @notice Whether the vault is in the last stretch before the deadline, where nothing
    /// changes but exits.
    function locked() external view returns (bool);

    /// @notice Whether the vault has come to rest since the last close.
    function rested() external view returns (bool);

    /// @notice The reference range struck at the last close.
    function frame() external view returns (int24 lower, int24 upper);

    function seat() external view returns (Seat memory);

    /// @notice The standing bid for the seat.
    function rival() external view returns (Bid memory);

    /// @notice What depositors are owed for the epoch, as three positions that earn nothing:
    /// across the reference range, token0 left over above the price, token1 left over below.
    function line(uint256 i) external view returns (Slot memory);

    /// @notice The most the line can stand above the book at any price. The bond covers it.
    function requirement() external view returns (int256);

    /// @notice One of the vault's positions: the floor, which no manager can move, or the
    /// part a manager can. Three of each, in the same order as the line.
    function position(uint256 i, bool floor) external view returns (Slot memory);

    /// @notice Tokens set aside for managers and not yet paid out, and the liquidity set aside
    /// inside one of the vault's positions.
    function aside(uint256 i, bool floor) external view returns (uint256 amount0, uint256 amount1, uint128 liquidity);

    /// @notice Tokens the vault holds outside any position.
    function idle() external view returns (uint256 amount0, uint256 amount1);

    /// @notice Both balances the vault would hold if every position were closed with the pool
    /// at this price: positions from liquidity and range, plus fees owed and idle tokens.
    function tokensAt(uint160 sqrtPrice) external view returns (uint256 amount0, uint256 amount1);

    function totalShares() external view returns (uint256);

    function sharesOf(address who) external view returns (uint256);

    /// @notice What `withdraw` would pay.
    function owed(address who) external view returns (uint256 amount0, uint256 amount1);

    /// @notice Deposits waiting for the next close.
    function queue() external view returns (Commit[] memory);

    function poolKey() external view returns (PoolKey memory);

    function poolId() external view returns (PoolId);

    /// @param tau Time constant of the mark, in seconds.
    /// @param lock Seconds before each deadline in which nothing changes but exits.
    /// @param least The smallest vault, in token1, a seat is ever bonded for.
    /// @param dead Shares the first deposits leave with nobody.
    function terms() external view returns (uint32 tau, uint32 epoch, uint32 lock, uint256 least, uint256 dead);
}
