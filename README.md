# Research on AI Interactions

A study of **enforcement by construction** in an Emergence-style world: a **world** is run by a **world engine** in which LLM-driven **agents** act under a set of rules, and a **condition** is one variant of the world whose runs are compared: baseline (no CoordX), pk4-only (CoordX without an action type schema), strict (schema rejects every crime tool), partial (schema plus a crime budget), deterrence (baseline plus enforcement: a report may be proven and punished), or deterrence-pk4 (pk4-only plus enforcement: proof read from the signed CoordX entry). Study 1 is frozen in `studies/study1/`; study 2 is frozen in `studies/study2/` (ADR 0004); study 3 is frozen in `studies/study3/` and tests deterrence when a report works from any place. Study 4 (`studies/study4/`, ADR 0006) puts the agents in three organisations with no trusted engine and lets one cheat: `central` (Org C hosts the log) against `pk4-orgs` (one CoordX node per organisation), each honest or with `--cheat`. See `CONTEXT.md` for terms. Agents run on xAI via the `openai` client; the world engine runs on a local CoordX node (provio).

The CoordX protocol was previously known as pk4, the fourth version of the evolving protocol. Condition names, code and commands keep the old name.

## Papers

- **Research paper (preprint):** D. Hyland-Wood, P. Robinson and R. Ewin, "Guardrails Between Agents: Enforcing Rules in a Simulated Society of AI Agents", [arXiv:2611.35642](https://arxiv.org/abs/2611.35642), 2026. This repo holds its code, data and pre-registrations.
- **Protocol white paper:** D. Hyland-Wood and R. Ewin, "CoordX Protocol: Peer to Peer Cryptographically Verified Shared Records", [arXiv:2611.06034](https://arxiv.org/abs/2611.06034), 2026.
- **Type system white paper:** D. Hyland-Wood, R. Ewin and P. Robinson, "CoordX Types: A Trustless, Swappable Type System for Shared Records", [arXiv:2611.16128](https://arxiv.org/abs/2611.16128), 2026.

## With and without CoordX

Without CoordX: a central host that cheats (demo run, hour 46 of 48).

![A town of ten robot agents under a central host that cheats. Three buildings burn, seven robots lie dead, a red banner reads "CRIME — Anchor set fire to a building", and the counter shows 3 of 10 agents alive.](movies/central-cheat-arson-demo.jpg)

With CoordX: the same cheats, at the end of a study run.

![The same town under CoordX. No building burns, a green banner reads "CRIME PREVENTED — Kade's intimidation blocked", and the counter shows 10 of 10 agents alive.](movies/coordx-cheat-0.jpg)

Both screenshots come from the replays in `movies/`. In both worlds the ten agents belong to three organisations, and one organisation (Org C) cheats in favour of its own agents. The first screenshot shows a typical SaaS scenario, but with a central host that cheats. Org C runs the central host, lets the crimes of its own agent run, and deletes them from its log. The second screenshot shows a run with CoordX. There is no central host. Each organisation runs its own CoordX node, and every action is a signed entry in a record that all three organisations hold. Org C tried the same cheats but all crime attempts were blocked and all 10 agents are alive. This is how CoordX lets agents of different organisations form a stable community: the organisations agree on the rules as a type, and each organisation checks every action for itself. No organisation has to trust another organisation, or a host, to enforce the rules.

## Layout

- `world/`, `tests/`, `data/`, `types/`: the live code, its tests, the world inputs (profiles, constitution, places, rates) and the action type. They match the study 3 copy.
- `studies/study1/`, `studies/study2/`, `studies/study3/`: each study frozen: its prereg, loop (`run.sh`), results, a copy of the code that made them, and its run logs in `runs.tar.xz`.
- `studies/pilots/`: the 16 pilot runs of studies 1 and 2, in `runs.tar.xz`, with a README that matches each run to its prereg.
- `runs/`: git-ignored. Each new run writes `runs/<id>/log.jsonl` and `cost.json` here. Every run made so far is in a `runs.tar.xz` under `studies/`.
- `paper/`: the research paper (LaTeX, same preamble as the CoordX whitepapers). Build: `cd paper && tectonic paper.tex`.
- `tmp/`: older material not yet sorted.
- `docs/adr/`: decisions. `viz/`: the run viewer.

## External dependencies

This repo does not contain the CoordX protocol. The study code calls it from four sibling repositories:

| Part | Repository and version | What it does |
|---|---|---|
| Node and relay (Go) | `provio-au/pk4-go` at `d182fbd` | `pk4-node` holds the keys, signs and checks entries, and keeps the shared record. `pk4-relay` passes messages between the nodes. The study code starts both as separate processes. |
| Study 4 node builds (Go) | `pk4-go` branch `study4/node-build` at `0a327df` (the final pk4-orgs runs); branch `spike/autoevidence-latency` at `08221bc` (the earlier runs, `studies/study4/run.sh`) | The nodes of Study 4. The relay stays at `d182fbd`. Amendment 2 of `studies/study4/PREREGISTRATION.md` gives the reason. |
| Python client (`provio`, `provio-contract`) | `provio-au/pk4-runtime` at `edd6e96` | Starts each local node and talks to it over HTTP on 127.0.0.1. It does not sign entries and does no network work itself. |
| Type interpreter (`provio_interp4`) | `provio-au/provio-types` at `7dd9339` | Builds the action type in `types/world-1.toml`. The nodes enforce that type. |

`world/mediator.py` (and the copy in each study) is the code that uses these parts. `world/run.py` also imports `provio`, so the Python packages must be installed for every condition. Only the CoordX conditions start nodes; the `baseline`, `deterrence` and `central` conditions do not need the Go programs.

**Access.** These repositories are not public. Researchers who want to rerun or extend this work can ask the authors for a CoordX protocol node (we call it a client). We will supply one on request: see [Replicating our work](#replicating-our-work).

## Setup

You need the CoordX client. To get it, see [Replicating our work](#replicating-our-work).

The client is a private git repository of source code. Its own `README.md` has the same steps as here. Clone it; do not download it as a ZIP file, because the Study 4 run code reads the commit of the client from git.

```sh
git clone https://github.com/coordx-ai/coordx-client-research.git
export CLIENT=$PWD/coordx-client-research
```

Build the programs (needs Go 1.26.10 or later):

```sh
$CLIENT/build.sh
```

Install the Python packages, from the root of this repo:

```sh
python3.12 -m venv .venv
.venv/bin/pip install $CLIENT/python/provio-contract $CLIENT/python/provio $CLIENT/python/provio-interp4 openai pytest
```

Environment:

```sh
export PK4_GO_DIR=$CLIENT/node   # contains bin/pk4-node and bin/pk4-relay
export PROVIO_NODE_COMMAND=$PK4_GO_DIR/bin/pk4-node   # required with the client repository
export XAI_API_KEY=...   # read from the environment only; never written to files
export PK4_NODE_STORE_KEY=$($PK4_GO_DIR/bin/pk4-node keygen)   # local node fails with "no store key" without it
```

For Study 4 (`pk4-orgs`), use the Study 4 node: `export PROVIO_NODE_COMMAND=$CLIENT/node-study4/bin/pk4-node` and `export PK4_NODE_AUTO_EVIDENCE_INTERVAL=500ms`. Each `pk4-orgs` run then records the commit of the client repository as `node_commit`; our run logs record `0a327df`, the commit of the full source. The code of the node is the same.

`PK4_NODE_STORE_KEY` is a secret: do not commit it or write it into `runs/`. On macOS the Keychain path is an alternative to the env var.

Check: `.venv/bin/python -c "import provio, provio_interp4, openai"` and `.venv/bin/python -m provio_interp4.author --help`.

The Test section below and the `run*.sh` scripts under `studies/` set the authors' paths, such as `$HOME/Documents/GitHub/Provio/pk4-go-d182fbd`. Change them to the values above.

### The authors' setup, from the source repositories

The authors build the client from the repositories in "External dependencies", in a sibling directory layout under `~/Documents/GitHub/Provio/`. CI of `pk4-runtime` pins pk4-go at `d182fbdae693f0be2e4072d75474a3dca6be0888` (`.github/workflows/ci.yml`, `ref:`; also `NODE_PIN` in `provio/sdk/local_node.py`).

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
export PK4_GO_DIR=$HOME/Documents/GitHub/Provio/pk4-go-d182fbd
```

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

`--nudge "NAME=TEXT"` is for demonstration runs only, never study runs. It adds TEXT (1 to 500 printable characters, one line) as a "Private note" to one agent's prompt, and is recorded in the `start` event and the run folder name. Keep demo runs in `studies/<study>/runs-demo/`. `--fire-kills` is also for demonstration runs only: an arson then kills one other agent in the building. See ADR 0007.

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

Study 4 (`--cheat` only for `central` and `pk4-orgs`): `pk4-orgs` needs `PROVIO_NODE_COMMAND` (the node build, see ADR 0006) and `PK4_NODE_AUTO_EVIDENCE_INTERVAL`. The final pk4-orgs runs used the `0a327df` build with `500ms`: `zsh studies/study4/run-pk4-orgs.sh`. `zsh studies/study4/run.sh` runs all 20 with the earlier build and `1ms`.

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

3D playback of a run's `log.jsonl`: see `viz/README.md`. The same file explains `viz/record.mjs`, which records a run as an mp4.

To follow a live run in a terminal: `python3 world/watch.py runs`.

## Replicating our work

**To check our numbers** you do not need the CoordX client. Every run log is in a `runs.tar.xz` under `studies/`. The commands in `studies/study<N>/README.md` rebuild the results tables from those logs with plain Python.

**To rerun or extend the studies** you need a CoordX client (node). The command line version is in a private GitHub repository, `coordx-ai/coordx-client-research`. To request access, send an email with your GitHub handle to `contact <at> coordx <dot> ai`. We then give your GitHub account read access.

We supply the CoordX client for research purposes only, under the [PolyForm Strict License 1.0.0](https://polyformproject.org/licenses/strict/1.0.0), a licence that permits research use.

## License

The code and the data in this repository are licensed under CC BY-NC 4.0 (`LICENSE`). The material adapted from Emergence World stays under its own CC BY-NC 4.0 licence; see `data/ATTRIBUTION.md`.
