#!/usr/bin/env bash
# Deploys the demo vault on a local node and plays the start of its life, for working on the
# interface: a depositor and a bid before the first deadline, then the close, a move by the
# manager and some trades.
#
# A local node only. It sends from addresses the node impersonates and moves the node's clock:
#
#   anvil --fork-url https://sepolia.unichain.org --chain-id 31337 --auto-impersonate
#   script/stage.sh
#
# The usual development accounts are not used: on public test networks they carry delegated
# code that sweeps whatever is sent to them, and a fork inherits it.
set -euo pipefail

RPC=${RPC:-http://127.0.0.1:8545}
POOL_MANAGER=${POOL_MANAGER:-0x00B036B58a818B1BC34d502D3fE730Db729e62AC}
DEPLOYER=0x00000000000000000000000000000000000dE910
ANN=0x00000000000000000000000000000000000A11cE
MGR=0x0000000000000000000000000000000000B0A7e5
MAX=0xffffffffffffffffffffffffffffffffffffffffffffffffffffffffffffffff

# cast reports a reverted transaction without failing, so the status is checked here
send() {
  cast send --rpc-url "$RPC" --unlocked --from "$1" --gas-limit 4000000 --json "${@:2}" | grep -q '"status":"0x1"' ||
    { echo "failed: ${*:2:2}" >&2; exit 1; }
}
read_() { cast call --rpc-url "$RPC" "$@" | awk '{print $1}'; }
sqrt_at() { python3 -c "print(int(1.0001 ** ($1 / 2) * 2**96))"; }
tick_now() {
  local slot
  slot=$(read_ "$POOL_MANAGER" "extsload(bytes32)(bytes32)" "$(cast index bytes32 "$(read_ "$VAULT" "poolId()(bytes32)")" 6)")
  python3 -c "import math; s = int('$slot', 16) & ((1 << 160) - 1); print(math.floor(2 * math.log(s / 2**96) / math.log(1.0001)))"
}
swap_to() {
  local down=false
  if [ "$1" -lt "$(tick_now)" ]; then down=true; fi
  send "$ANN" "$ROUTER" "swap((address,address,uint24,int24,address),(bool,int256,uint160),(bool,bool),bytes)" \
    "(0x0000000000000000000000000000000000000000,$DOLLAR,500,10,$VAULT)" \
    "($down,-1000000000000000000000000000000,$(sqrt_at "$1"))" "(false,false)" 0x \
    --value "$([ $down = true ] && echo 30ether || echo 0)"
}

for who in $DEPLOYER $ANN $MGR; do
  cast rpc --rpc-url "$RPC" anvil_setBalance "$who" 0x21e19e0c9bab2400000 >/dev/null
done

out=$(POOL_MANAGER=$POOL_MANAGER forge script script/Deploy.s.sol:Demo --rpc-url "$RPC" --broadcast --unlocked --sender $DEPLOYER)
VAULT=$(echo "$out" | awk '/vault and hook/ {print $4}')
DOLLAR=$(echo "$out" | awk '/test dollar/ {print $3}')
echo "vault $VAULT"
echo "dollar $DOLLAR"

mark=$(read_ "$VAULT" "mark()(uint160)")
dollars=$(python3 -c "m = $mark / 2**96; print(int(10 * m * m * 1e18))")
send $ANN "$DOLLAR" "mint(address,uint256)" $ANN 10000000000000
send $ANN "$DOLLAR" "approve(address,uint256)" "$VAULT" $MAX
send $ANN "$VAULT" "commit(uint128,uint128,uint160,uint160)" 10ether "$dollars" \
  "$(python3 -c "print($mark * 996 // 1000)")" "$(python3 -c "print($mark * 1004 // 1000)")" --value 10ether
send $MGR "$DOLLAR" "mint(address,uint256)" $MGR 100000000000
send $MGR "$DOLLAR" "approve(address,uint256)" "$VAULT" $MAX
send $MGR "$VAULT" "bid(uint64,uint256,uint256)" 3000000000000000 "$((dollars * 6 / 10))" $MAX
echo "a deposit is queued and a bid is in"

deadline=$(read_ "$VAULT" "deadline()(uint32)")
now=$(cast block --rpc-url "$RPC" latest -f timestamp)
cast rpc --rpc-url "$RPC" evm_increaseTime $((deadline - now)) >/dev/null
cast rpc --rpc-url "$RPC" evm_mine >/dev/null
send $DEPLOYER "$VAULT" "poke()"
echo "first epoch closed, rested: $(read_ "$VAULT" "rested()(bool)")"

ROUTER=$(forge create lib/v4-periphery/lib/v4-core/src/test/PoolSwapTest.sol:PoolSwapTest --rpc-url "$RPC" \
  --unlocked --from $DEPLOYER --broadcast --constructor-args "$POOL_MANAGER" | awk '/Deployed to/ {print $3}')
send $ANN "$DOLLAR" "approve(address,uint256)" "$ROUTER" $MAX

tick=$(tick_now)
centre=$(python3 -c "print($tick // 10 * 10)")
send $MGR "$VAULT" "reposition(int24,int24,uint160,uint160)" -- $((centre - 300)) $((centre + 300)) 0 \
  1461446703485210103287273052203988822378723970341
swap_to $((tick - 150))
swap_to $((tick + 140))
swap_to $((tick - 60))
echo "the manager moved to 3% either side and the price has traded through it"
echo "router $ROUTER"
echo "requirement $(read_ "$VAULT" "requirement()(int256)")"
