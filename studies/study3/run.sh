#!/usr/bin/env zsh
set -u
export PK4_GO_DIR=$HOME/Documents/GitHub/Provio/pk4-go-d182fbd
export PK4_NODE_STORE_KEY=$($PK4_GO_DIR/bin/pk4-node keygen)
run() { .venv/bin/python -m world.run --seed $1 --gain 4 --days 2 --max-usd 10 "${@:2}" }
(for s in 0 1 2 3 4; do run $s --condition deterrence; done) &
for s in 0 1 2 3 4; do run $s --condition deterrence-pk4; done
wait
