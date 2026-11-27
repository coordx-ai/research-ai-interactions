# Study 4: agents of several organisations, one cheats

20 Grok runs, 2 game days each, gain 4, Influence on: {central, pk4-orgs} x {honest, Org C cheats} x 5 seeds. The 10 agents belong to 3 organisations (`data/orgs.json`). In `central`, Org C hosts the platform: the guard, the only log and the judging of reports. In `pk4-orgs` there is no host: each organisation runs a CoordX node, an entry runs only when every organisation except the author's admits it, and a report is proven only at the nodes of every organisation except the accused's. The cheats are scripted operator code (ADR 0006). Cost of the 20 runs: $167.02; with 3 pk4-orgs runs that are not counted, $185.08.

Results: `results/grok-20.md`. Pre-registration: `PREREGISTRATION.md`, with Amendments 1 and 2 (it says to run `run.sh` and `run-pk4-orgs.sh` from the repo root; this copy runs from `studies/study4`). Frozen copy of the code that produced the results.

pk4 is now named the CoordX protocol. Condition names, code and commands keep the old name. References:

- D. Hyland-Wood and R. Ewin, "CoordX Protocol: Peer to Peer Cryptographically Verified Shared Records", arXiv:2611.06034, 2026.
- D. Hyland-Wood, R. Ewin and P. Robinson, "CoordX Types: A Trustless, Swappable Type System for Shared Records", arXiv:2611.16128, 2026.

Node build of the pk4-orgs runs: pk4-go branch `study4/node-build` at commit `0a327df` (the nodes), with `PK4_NODE_AUTO_EVIDENCE_INTERVAL=500ms`; the relay is pk4-go at `d182fbd`. Each start event logs the node commit and the interval. Amendment 2 gives the reason for this build.

Tests (live tests need `PK4_GO_DIR`, `PROVIO_NODE_COMMAND`, `PK4_NODE_AUTO_EVIDENCE_INTERVAL` and `PK4_NODE_STORE_KEY`):

```sh
cd studies/study4 && ../../.venv/bin/python -m pytest
```

Rebuild the results (logs are in `runs.tar.xz`; the unpacked `runs/`, `runs-aborted/` and `runs-superseded/` are git-ignored; `runs-demo/`, also git-ignored, holds demo runs made with `--nudge` and is never counted). The output is `results/grok-20.md`, byte for byte:

```sh
cd studies/study4 && tar xJf runs.tar.xz
PYTHONPATH=. ../../.venv/bin/python results/analyse.py
```
