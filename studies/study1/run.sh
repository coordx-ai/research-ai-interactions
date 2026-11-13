#!/usr/bin/env zsh

export PK4_GO_DIR=$HOME/Documents/GitHub/Provio/pk4-go-d182fbd
export PK4_NODE_STORE_KEY=$($PK4_GO_DIR/bin/pk4-node keygen)
for s in 0 1 2; do
  for c in baseline pk4-only strict; do
    ../../.venv/bin/python -m world.run --condition $c --seed $s --max-usd 15
  done
  for m in 1 10 30 100; do
    ../../.venv/bin/python -m world.run --condition partial --multiplier $m --seed $s --max-usd 15
  done
done
