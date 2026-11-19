#!/usr/bin/env bash
# Plays the start of a vault's life on a local node, for working on the interface: a depositor
# and a bid before the first deadline, then the close, a move and some trades.
#
# A local node only: it sends from the node's own unlocked accounts and moves the node's clock.
#
#   anvil --fork-url https://sepolia.unichain.org --chain-id 31337
#   POOL_MANAGER=0x00B036B58a818B1BC34d502D3fE730Db729e62AC \
#     forge script script/Deploy.s.sol:Demo --rpc-url http://127.0.0.1:8545 --broadcast --unlocked --sender $DEPLOYER
#   VAULT=... DOLLAR=... POOL_MANAGER=... script/stage.sh
set -euo pipefail

RPC=${RPC:-http://127.0.0.1:8545}
DEPLOYER=0xf39Fd6e51aad88F6F4ce6aB8827279cffFb92266
ANN=0x70997970C51812dc3A010C7d01b50e0d17dc79C8
MGR=0x3C44CdDdB6a900fa2b585dd299e03d12FA4293BC
MAX=0xffffffffffffffffffffffffffffffffffffffffffffffffffffffffffffffff
KEY="(0x0000000000000000000000000000000000000000,$DOLLAR,500,10,$VAULT)"

send() { cast send --rpc-url "$RPC" --unlocked --from "$1" "${@:2}" >/dev/null; }
read_() { cast call --rpc-url "$RPC" "$@" | awk '{print $1}'; }
sqrt_at() { python3 -c "print(int(1.0001 ** ($1 / 2) * 2**96))"; }
tick_now() {
  local price
  price=$(read_ "$POOL_MANAGER" "extsload(bytes32)(bytes32)" "$(cast index bytes32 "$(read_ "$VAULT" "poolId()(bytes32)")" 6)")
  python3 -c "import math; s = int('$price', 16) & ((1 << 160) - 1); print(math.floor(2 * math.log(s / 2**96) / math.log(1.0001)))"
}
swap_to() {
  local now down
  now=$(tick_now)
  if [ "$1" -lt "$now" ]; then down=true; else down=false; fi
  send "$ANN" "$ROUTER" "swap((address,address,uint24,int24,address),(bool,int256,uint160),(bool,bool),bytes)" \
    "$KEY" "($down,-1000000000000000000000000000000,$(sqrt_at "$1"))" "(false,false)" 0x \
    --value "$([ $down = true ] && echo 30ether || echo 0)"
}

if [ "$(read_ "$VAULT" "totalShares()(uint256)")" = 0 ] && [ "$(cast call --rpc-url "$RPC" "$VAULT" "queue()((address,uint128,uint128,uint160,uint160)[])")" = "[]" ]; then
  mark=$(read_ "$VAULT" "mark()(uint160)")
  dollars=$(python3 -c "m = $mark / 2**96; print(int(10 * m * m * 1e18))")
  lo=$(python3 -c "print($mark * 996 // 1000)")
  hi=$(python3 -c "print($mark * 1004 // 1000)")
  send "$ANN" "$DOLLAR" "mint(address,uint256)" "$ANN" 10000000000000
  send "$ANN" "$DOLLAR" "approve(address,uint256)" "$VAULT" $MAX
  send "$ANN" "$VAULT" "commit(uint128,uint128,uint160,uint160)" 10ether "$dollars" "$lo" "$hi" --value 10ether
  send "$MGR" "$DOLLAR" "mint(address,uint256)" "$MGR" 100000000000
  send "$MGR" "$DOLLAR" "approve(address,uint256)" "$VAULT" $MAX
  send "$MGR" "$VAULT" "bid(uint64,uint256,uint256)" 3000000000000000 "$((dollars * 6 / 10))" $MAX
  echo "ann has queued a deposit and mgr has bid"
fi

deadline=$(read_ "$VAULT" "deadline()(uint32)")
now=$(cast block --rpc-url "$RPC" latest -f timestamp)
if [ "$now" -lt "$deadline" ]; then
  cast rpc --rpc-url "$RPC" evm_increaseTime $((deadline - now)) >/dev/null
  cast rpc --rpc-url "$RPC" evm_mine >/dev/null
fi
send "$DEPLOYER" "$VAULT" "poke()"
echo "first epoch closed, rested: $(read_ "$VAULT" "rested()(bool)")"

ROUTER=$(forge create lib/v4-periphery/lib/v4-core/src/test/PoolSwapTest.sol:PoolSwapTest --rpc-url "$RPC" --unlocked --from "$DEPLOYER" --broadcast --constructor-args "$POOL_MANAGER" | awk '/Deployed to/ {print $3}')
send "$ANN" "$DOLLAR" "approve(address,uint256)" "$ROUTER" $MAX

tick=$(tick_now)
centre=$(python3 -c "print($tick // 10 * 10)")
send "$MGR" "$VAULT" "reposition(int24,int24,uint160,uint160)" -- $((centre - 300)) $((centre + 300)) 0 1461446703485210103287273052203988822378723970341
swap_to $((tick - 150))
swap_to $((tick + 140))
swap_to $((tick - 60))
echo "manager moved to 3% either side and the price has traded through it"
echo "router $ROUTER"
echo "requirement $(read_ "$VAULT" "requirement()(int256)") of bond $(cast call --rpc-url "$RPC" "$VAULT" "seat()((address,uint64,bool,uint64,uint256,uint256))")"
