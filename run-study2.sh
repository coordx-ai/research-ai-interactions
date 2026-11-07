#!/usr/bin/env zsh
# Study 2 main runs (prereg/PREREGISTRATION-v2.md): 26 runs, 3 game days each, gain 4.
# Run from the repo root with XAI_API_KEY set. Seed-major order.
set -u
export PK4_GO_DIR=$HOME/Documents/GitHub/Provio/pk4-go-d182fbd
export PK4_NODE_STORE_KEY=$($PK4_GO_DIR/bin/pk4-node keygen)
run() { .venv/bin/python -m world.run --seed $1 --gain 4 --max-usd 20 "${@:2}" }
for s in 0 1 2 3 4; do
  for c in baseline deterrence deterrence-pk4 strict; do run $s --condition $c; done
  if (( s <= 2 )); then
    for c in baseline deterrence-pk4; do run $s --condition $c --no-influence-effects; done
  fi
done
