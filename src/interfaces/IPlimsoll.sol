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
    error PriceOffMark();
    error Short();
    error TransferFailed();

    event Committed(address indexed who, uint256 amount0, uint256 amount1);
    event Joined(address indexed who, uint256 amount0, uint256 amount1, uint256 shares);
    event Returned(address indexed who, uint256 amount0, uint256 amount1);
    event Closed(uint32 deadline, uint160 mark, int24 lower, int24 upper);
    event Rested(uint160 sqrtPrice, uint160 mark, bool across);
    event Exited(address indexed who, uint256 shares, uint256 amount0, uint256 amount1);
}
