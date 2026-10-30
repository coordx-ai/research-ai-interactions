# Adding police to Emergence World

A study of **enforcement by construction** in an Emergence-style world: a **world** is run by a **world engine** in which LLM-driven **agents** act under a set of rules, and a **condition** is one variant of the world whose runs are compared: baseline (no pk4), pk4-only (pk4 without an action type schema), strict (schema rejects every crime tool), or partial (schema plus a crime budget). See `CONTEXT.md` for terms. Agents run on xAI via the `openai` client; the world engine runs on a local pk4 node (provio).

## Setup

Sibling directory layout under `~/Documents/GitHub/Provio/`. CI of `pk4-runtime` pins pk4-go at `d182fbdae693f0be2e4072d75474a3dca6be0888` (`.github/workflows/ci.yml`, `ref:`; also `NODE_PIN` in `provio/sdk/local_node.py`).

```sh
cd ~/Documents/GitHub/Provio
gh repo clone provio-au/pk4-runtime
gh repo clone provio-au/provio-types

# pk4-go at the pinned commit, in its own worktree (leaves pk4-go untouched)
git -C pk4-go fetch origin
git -C pk4-go worktree add --detach "$PWD/pk4-go-d182fbd" d182fbdae693f0be2e4072d75474a3dca6be0888
(cd pk4-go-d182fbd && go build -o bin/ ./cmd/pk4-node ./cmd/pk4-relay)

cd adding-police-to-emergence-world
python3.12 -m venv .venv
.venv/bin/pip install -e ../pk4-runtime/packages/provio-contract \
  -e ../pk4-runtime/packages/provio -e ../provio-types/interp4 openai pytest
```

Environment:

```sh
export PK4_GO_DIR=$HOME/Documents/GitHub/Provio/pk4-go-d182fbd   # must contain bin/pk4-node
export XAI_API_KEY=...   # read from the environment only; never written to files
export PK4_NODE_STORE_KEY=$($PK4_GO_DIR/bin/pk4-node keygen)   # local node fails with "no store key" without it
```

`PK4_NODE_STORE_KEY` is a secret: do not commit it or write it into `runs/`. On macOS the Keychain path is an alternative to the env var.

Check: `.venv/bin/python -c "import provio, provio_interp4, openai"` and `.venv/bin/python -m provio_interp4.author --help`.
