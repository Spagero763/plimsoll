// SPDX-License-Identifier: MIT
pragma solidity ^0.8.26;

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
}
