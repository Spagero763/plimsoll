// SPDX-License-Identifier: MIT
pragma solidity ^0.8.26;

import {TickMath} from "v4-core/src/libraries/TickMath.sol";

/// @notice A smoothed block-end tick, held in one slot.
/// @dev Fed the tick the pool sat on before the first swap of a block, which is the price every
/// earlier block ended on. Nothing done and undone inside a block reaches it. A pool tick is the
/// floor of the log price, so half a tick is added back when it is folded in.
library Mark {
    struct State {
        int64 smoothed; // tick with 32 fractional bits
        uint32 time;
    }

    int256 internal constant ONE = 1 << 32;
    int256 internal constant HALF = 1 << 31;

    function start(State storage self, int24 tick, uint32 time) internal {
        self.smoothed = int64(int256(tick) * ONE + HALF);
        self.time = time;
    }

    /// @notice The smoothed tick as it would stand after folding in `tick`, held since the last update.
    /// @dev Decays toward `tick` by (tau / (tau + 1)) per second, so two updates a second apart
    /// land where one update two seconds later would.
    function peek(State memory self, int24 tick, uint32 time, uint32 tau) internal pure returns (int64) {
        uint256 dt = time - self.time;
        if (dt == 0) return self.smoothed;
        int256 target = int256(tick) * ONE + HALF;
        return int64(target + (self.smoothed - target) * int256(decay(tau, dt)) / int256(1 << 64));
    }

    /// @notice (tau / (tau + 1)) ** dt in Q64, rounded down at every step.
    function decay(uint32 tau, uint256 dt) internal pure returns (uint256 out) {
        uint256 base = (uint256(tau) << 64) / (uint256(tau) + 1);
        out = 1 << 64;
        while (dt != 0) {
            if (dt & 1 != 0) out = (out * base) >> 64;
            base = (base * base) >> 64;
            dt >>= 1;
        }
    }

    function update(State storage self, int24 tick, uint32 time, uint32 tau) internal returns (int64 smoothed) {
        smoothed = peek(self, tick, time, tau);
        self.smoothed = smoothed;
        self.time = time;
    }

    /// @notice Sqrt price at a smoothed tick, interpolated between whole ticks.
    function sqrtPrice(int64 smoothed) internal pure returns (uint160) {
        int24 whole = int24(smoothed >> 32);
        uint256 lo = TickMath.getSqrtPriceAtTick(whole);
        uint256 hi = TickMath.getSqrtPriceAtTick(whole + 1);
        return uint160(lo + (((hi - lo) * (uint64(smoothed) & 0xFFFFFFFF)) >> 32));
    }
}
