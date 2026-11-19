// SPDX-License-Identifier: MIT
pragma solidity ^0.8.26;

import {Test} from "forge-std/Test.sol";
import {Deployers} from "v4-core/test/utils/Deployers.sol";
import {IHooks} from "v4-core/src/interfaces/IHooks.sol";
import {IPoolManager} from "v4-core/src/interfaces/IPoolManager.sol";
import {StateLibrary} from "v4-core/src/libraries/StateLibrary.sol";
import {TickMath} from "v4-core/src/libraries/TickMath.sol";
import {PoolKey} from "v4-core/src/types/PoolKey.sol";
import {PoolId, PoolIdLibrary} from "v4-core/src/types/PoolId.sol";
import {Currency} from "v4-core/src/types/Currency.sol";
import {ModifyLiquidityParams, SwapParams} from "v4-core/src/types/PoolOperation.sol";
import {PoolSwapTest} from "v4-core/src/test/PoolSwapTest.sol";
import {Custody, Change} from "../src/base/Custody.sol";
import {Placement, Placed, Tokens} from "../src/libraries/Placement.sol";

contract Holder is Custody {
    IPoolManager internal immutable manager;
    PoolKey internal key;

    constructor(IPoolManager manager_, PoolKey memory key_) {
        manager = manager_;
        key = key_;
    }

    function _pool() internal view override returns (IPoolManager, PoolKey memory) {
        return (manager, key);
    }

    function change(Change[] memory changes) external returns (int256, int256, uint256, uint256) {
        return _change(changes);
    }
}

contract CustodyTest is Test, Deployers {
    using StateLibrary for IPoolManager;
    using PoolIdLibrary for PoolKey;

    Holder internal holder;
    PoolId internal id;

    function setUp() public {
        deployFreshManagerAndRouters();
        deployMintAndApprove2Currencies();
        (key,) = initPool(currency0, currency1, IHooks(address(0)), 500, SQRT_PRICE_1_1);
        id = key.toId();
        modifyLiquidityRouter.modifyLiquidity(key, ModifyLiquidityParams(-60_000, 60_000, 1_000e18, 0), ZERO_BYTES);
        holder = new Holder(manager, key);
        currency0.transfer(address(holder), 1_000e18);
        currency1.transfer(address(holder), 1_000e18);
    }

    function _held() internal view returns (uint256, uint256) {
        return (currency0.balanceOf(address(holder)), currency1.balanceOf(address(holder)));
    }

    function _price() internal view returns (uint160 sqrtPrice) {
        (sqrtPrice,,,) = manager.getSlot0(id);
    }

    function _liquidity(int24 lower, int24 upper) internal view returns (uint128) {
        return manager.getPositionLiquidity(id, keccak256(abi.encodePacked(address(holder), lower, upper, bytes32(0))));
    }

    function _adds(Placed[3] memory out) internal pure returns (Change[] memory changes) {
        uint256 n;
        for (uint256 i; i < 3; ++i) {
            if (out[i].liquidity != 0) ++n;
        }
        changes = new Change[](n);
        n = 0;
        for (uint256 i; i < 3; ++i) {
            if (out[i].liquidity == 0) continue;
            changes[n++] = Change(out[i].lower, out[i].upper, int128(out[i].liquidity), bytes32(0));
        }
    }

    function _swap(bool zeroForOne, int256 amount) internal {
        swapRouter.swap(
            key,
            SwapParams(zeroForOne, amount, zeroForOne ? TickMath.MIN_SQRT_PRICE + 1 : TickMath.MAX_SQRT_PRICE - 1),
            PoolSwapTest.TestSettings(false, false),
            ZERO_BYTES
        );
    }

    function test_placingCostsExactlyWhatPlacementSays() public {
        _swap(true, -3e18);
        (uint256 had0, uint256 had1) = _held();
        (Placed[3] memory out, uint256 left0, uint256 left1) =
            Placement.place(Tokens(400e18, 250e18, -2000, 1800, _price(), 0, 10, true));
        (int256 net0, int256 net1, uint256 fees0, uint256 fees1) = holder.change(_adds(out));

        (uint256 has0, uint256 has1) = _held();
        assertEq(had0 - has0, 400e18 - left0);
        assertEq(had1 - has1, 250e18 - left1);
        assertEq(net0, -int256(400e18 - left0));
        assertEq(net1, -int256(250e18 - left1));
        assertEq(fees0 + fees1, 0);
        for (uint256 i; i < 3; ++i) {
            if (out[i].liquidity != 0) assertEq(_liquidity(out[i].lower, out[i].upper), out[i].liquidity);
        }
        assertLt(left0 + left1, 1e6);
    }

    function test_feesComeBackWhenAPositionIsTouched() public {
        (Placed[3] memory out,,) = Placement.place(Tokens(400e18, 400e18, -600, 600, _price(), 0, 10, true));
        holder.change(_adds(out));
        _swap(true, -5e18);
        _swap(false, -5e18);

        (uint256 had0, uint256 had1) = _held();
        Change[] memory touch = new Change[](1);
        touch[0] = Change(-600, 600, 0, bytes32(0));
        (int256 net0, int256 net1, uint256 fees0, uint256 fees1) = holder.change(touch);
        (uint256 has0, uint256 has1) = _held();

        assertGt(fees0, 0);
        assertGt(fees1, 0);
        assertEq(net0, int256(fees0));
        assertEq(net1, int256(fees1));
        assertEq(has0 - had0, fees0);
        assertEq(has1 - had1, fees1);
    }

    function test_movingARangeInOneUnlockMovesOnlyTheDifference() public {
        (Placed[3] memory first,,) = Placement.place(Tokens(400e18, 400e18, -2000, 2000, _price(), 0, 10, true));
        holder.change(_adds(first));
        (uint256 had0, uint256 had1) = _held();

        Change[] memory move = new Change[](2);
        move[0] = Change(-2000, 2000, -int128(first[0].liquidity), bytes32(0));
        move[1] = Change(-500, 500, int128(first[0].liquidity), bytes32(0));
        (int256 net0, int256 net1,,) = holder.change(move);
        (uint256 has0, uint256 has1) = _held();

        assertEq(int256(has0) - int256(had0), net0);
        assertEq(int256(has1) - int256(had1), net1);
        assertGt(net0, 0);
        assertGt(net1, 0);
        assertEq(_liquidity(-2000, 2000), 0);
        assertEq(_liquidity(-500, 500), first[0].liquidity);
        assertEq(currency0.balanceOf(address(holder)) + currency1.balanceOf(address(holder)), has0 + has1);
    }

    function test_nobodyElseCanDriveTheCallback() public {
        vm.expectRevert(Custody.OnlyThePool.selector);
        holder.unlockCallback(abi.encode(new Change[](0)));
    }

    function testFuzz_whatGoesInComesOutShortByDustOnly(
        uint64 amount0,
        uint64 amount1,
        int16 below,
        uint16 width,
        int16 push
    ) public {
        vm.assume(amount0 > 1e9 && amount1 > 1e9);
        if (push != 0) _swap(push < 0, -int256(bound(uint256(int256(push) + 40_000), 1, 60_000) * 1e14));
        (, int24 tick,,) = manager.getSlot0(id);
        int24 lower = (tick - int24(bound(below, -200, 2000))) / 10 * 10;
        int24 upper = lower + int24(uint24(bound(width, 1, 300))) * 10;
        _inAndOut(Tokens(amount0, amount1, lower, upper, _price(), 0, 10, true));
    }

    function _inAndOut(Tokens memory t) internal {
        (uint256 had0, uint256 had1) = _held();
        (Placed[3] memory out, uint256 left0, uint256 left1) = Placement.place(t);
        Change[] memory adds = _adds(out);
        holder.change(adds);
        {
            (uint256 mid0, uint256 mid1) = _held();
            assertEq(had0 - mid0, t.amount0 - left0);
            assertEq(had1 - mid1, t.amount1 - left1);
        }
        for (uint256 i; i < adds.length; ++i) {
            adds[i].liquidity = -adds[i].liquidity;
        }
        holder.change(adds);
        (uint256 has0, uint256 has1) = _held();
        assertLe(has0, had0);
        assertLe(has1, had1);
        assertLe(had0 - has0, 6);
        assertLe(had1 - has1, 6);
    }
}
