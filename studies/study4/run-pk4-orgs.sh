#!/usr/bin/env zsh
# Study 4, pk4-orgs lane only (PREREGISTRATION.md, Amendments 1 and 2): the 10 pk4-orgs runs, one at a time.
# Run with XAI_API_KEY set. The central lane is started by run.sh and is not repeated here.
# The relay is pk4-go at d182fbd; the nodes run the pk4-go branch study4/node-build
# at commit 0a327df (Amendment 2: ask one evidence holder at a time, card sender by lookup,
# per-object frame index for export). world/run.py logs the node commit in each start event.
set -u
cd "${0:A:h}/../.."
export PK4_GO_DIR=$HOME/Documents/GitHub/Provio/pk4-go-d182fbd
export PROVIO_NODE_COMMAND=$HOME/Documents/GitHub/Provio/pk4-go-study4/bin/pk4-node
export PK4_NODE_AUTO_EVIDENCE_INTERVAL=500ms
export PK4_NODE_STORE_KEY=$($PK4_GO_DIR/bin/pk4-node keygen)
run() { .venv/bin/python -m world.run --runs-dir studies/study4/runs --seed $1 --gain 4 --days 2 --max-usd 14 "${@:2}" }
for s in 0 1 2 3 4; do run $s --condition pk4-orgs; run $s --condition pk4-orgs --cheat; done
