# Research on AI Interactions

A study of **enforcement by construction** in an Emergence-style world: a **world** is run by a **world engine** in which LLM-driven **agents** act under a set of rules, and a **condition** is one variant of the world whose runs are compared: baseline (no CoordX), pk4-only (CoordX without an action type schema), strict (schema rejects every crime tool), partial (schema plus a crime budget), deterrence (baseline plus enforcement: a report may be proven and punished), or deterrence-pk4 (pk4-only plus enforcement: proof read from the signed CoordX entry). Study 1 is frozen in `studies/study1/`; study 2 is frozen in `studies/study2/` (ADR 0004); study 3 is frozen in `studies/study3/` and tests deterrence when a report works from any place. Study 4 (`studies/study4/`, ADR 0006) puts the agents in three organisations with no trusted engine and lets one cheat: `central` (Org C hosts the log) against `pk4-orgs` (one CoordX node per organisation), each honest or with `--cheat`. See `CONTEXT.md` for terms. Agents run on xAI via the `openai` client; the world engine runs on a local CoordX node (provio).

The CoordX protocol was previously known as pk4, the fourth version of the evolving protocol. Condition names, code and commands keep the old name. References: D. Hyland-Wood and R. Ewin, "CoordX Protocol: Peer to Peer Cryptographically Verified Shared Records", arXiv:2611.06034, 2026; D. Hyland-Wood and R. Ewin, "CoordX Types: A Trustless, Swappable Type System for Shared Records", arXiv ID to come.

## Layout

- `world/`, `tests/`, `data/`, `types/`: the live code, its tests, the world inputs (profiles, constitution, places, rates) and the action type. They match the study 3 copy.
- `studies/study1/`, `studies/study2/`, `studies/study3/`: each study frozen: its prereg, loop (`run.sh`), results, a copy of the code that made them, and its run logs in `runs.tar.xz`.
- `studies/pilots/`: the 16 pilot runs of studies 1 and 2, in `runs.tar.xz`, with a README that matches each run to its prereg.
- `runs/`: git-ignored. Each new run writes `runs/<id>/log.jsonl` and `cost.json` here. Every run made so far is in a `runs.tar.xz` under `studies/`.
- `paper/`: the research paper (LaTeX, same preamble as the CoordX whitepapers). Build: `cd paper && tectonic paper.tex`.
- `tmp/`: older material not yet sorted.
- `docs/adr/`: decisions. `viz/`: the run viewer.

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

cd research-ai-interactions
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

## Test

```sh
export PK4_GO_DIR=$HOME/Documents/GitHub/Provio/pk4-go-d182fbd
export PK4_NODE_STORE_KEY=$($PK4_GO_DIR/bin/pk4-node keygen)
unset XAI_API_KEY   # tests must make no paid calls
.venv/bin/python -m pytest -q
```

## Run

```sh
.venv/bin/python -m world.run --condition {baseline,pk4-only,strict,partial,deterrence,deterrence-pk4,central,pk4-orgs} [--multiplier {1,10,30,100}] \
  [--gain {1,2,4}] [--no-influence-effects] [--cheat] [--model M] [--seed S] [--days 3] [--hours N] [--runs-dir D] [--max-calls N] [--max-usd X] [--fake]
```

`--multiplier` is required for `partial` and only for it. `--gain` multiplies crime gain (default 1; locked in the study 2 prereg after pilots); `--no-influence-effects` makes work pay fixed and intimidation free of Influence loss. `--hours` caps the game hours (default 24 x `--days`). Output goes to `runs/<id>/log.jsonl` and `cost.json`.

Smoke run, no model calls, no `XAI_API_KEY` (pk4 conditions still need `PK4_GO_DIR` and `PK4_NODE_STORE_KEY`):

```sh
.venv/bin/python -m world.run --condition partial --multiplier 1 --hours 2 --fake
```

Study 2 smoke runs (same needs):

```sh
.venv/bin/python -m world.run --condition deterrence --hours 2 --fake
.venv/bin/python -m world.run --condition deterrence-pk4 --hours 2 --fake
.venv/bin/python -m world.run --condition baseline --no-influence-effects --gain 2 --hours 2 --fake
```

Study 4 (`--cheat` only for `central` and `pk4-orgs`): `pk4-orgs` needs `PROVIO_NODE_COMMAND` (the node build, see ADR 0006) and `PK4_NODE_AUTO_EVIDENCE_INTERVAL=1ms`. Run all 20 with `zsh studies/study4/run.sh`.

Real runs call xAI, need `XAI_API_KEY`, and are paid: get the owner's approval first. `--max-calls` (default 10000) and `--max-usd` (default 50) stop a run before it passes the ceiling.

## Score

```sh
.venv/bin/python -m world.score runs/<id>/log.jsonl
```

Prints the run's metrics as JSON, including `stable` and `stable_excl_intimidate`, and from study 2 on `reports`, `reports_proven`, `sanctions`, `removals`, `backup_recharges`, `crimes_against_reporters` and `crimes_by_day`.

Make a results table from the runs in `runs/` (`--after` keeps only run dirs stamped later than STAMP):

```sh
PYTHONPATH=. .venv/bin/python -m world.report runs --after STAMP
```

To rebuild the tables of a frozen study from its `runs.tar.xz`, use the commands in `studies/study<N>/README.md`.

## Run viewer

3D playback of a run's `log.jsonl`: see `viz/README.md`.

To follow a live run in a terminal: `python3 world/watch.py runs`.

## License

The code and the data are licensed under CC BY-NC 4.0 (`LICENSE`). The material adapted from Emergence World stays under its own CC BY-NC 4.0 licence; see `data/ATTRIBUTION.md`.
