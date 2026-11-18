#!/usr/bin/env zsh
# Study 4 runs (studies/study4/PREREGISTRATION.md): 20 runs, 2 game days each, gain 4, seeds 0-4.
# Run with XAI_API_KEY set. Central runs (honest, Org C cheats) go in the background (no CoordX node);
# pk4-orgs runs (honest, Org C cheats) go in the foreground, one at a time: only one pk4 cluster is live.
# The relay is pk4-go at d182fbd; the organisation and agent nodes run the autoevidence branch build.
set -u
cd "${0:A:h}/../.."
export PK4_GO_DIR=$HOME/Documents/GitHub/Provio/pk4-go-d182fbd
export PROVIO_NODE_COMMAND=$HOME/Documents/GitHub/Provio/pk4-go-spike/bin/pk4-node
export PK4_NODE_AUTO_EVIDENCE_INTERVAL=1ms
export PK4_NODE_STORE_KEY=$($PK4_GO_DIR/bin/pk4-node keygen)
run() { .venv/bin/python -m world.run --runs-dir studies/study4/runs --seed $1 --gain 4 --days 2 --max-usd 14 "${@:2}" }
(for s in 0 1 2 3 4; do run $s --condition central; run $s --condition central --cheat; done) &
for s in 0 1 2 3 4; do run $s --condition pk4-orgs; run $s --condition pk4-orgs --cheat; done
wait
