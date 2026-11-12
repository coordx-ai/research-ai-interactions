# Study 3: deterrence when reports work anywhere

12 Grok runs, 2 game days each, gain 4, Influence on: deterrence and deterrence-pk4 x 5 seeds, plus 2 deterrence-pk4 runs that did not complete (Amendment 2). The one change from study 2: `file_complaint` and `check_complaint_status` work at any place (ADR 0005). Total cost $104.26.
Results: `results/grok-12.md`. Pre-registration: `PREREGISTRATION.md` (it says to run `run.sh` from the repo root; this copy runs from `studies/study3`). Frozen copy of the code that produced them.

pk4 is now named the CoordX protocol. Condition names, code and commands keep the old name. References:

- D. Hyland-Wood and R. Ewin, "CoordX Protocol: Peer to Peer Cryptographically Verified Shared Records", arXiv:2611.06034, 2026.
- D. Hyland-Wood and R. Ewin, "CoordX Types: A Trustless, Swappable Type System for Shared Records", arXiv ID to come.

Tests (live tests need `PK4_GO_DIR` and `PK4_NODE_STORE_KEY`):

```sh
cd studies/study3 && ../../.venv/bin/python -m pytest
```

Rebuild the tables (logs are in `runs.tar.xz`; the unpacked `runs/` is git-ignored). The first command makes the run table; the second makes the H1, report-rate, by-agent and sanction tables:

```sh
cd studies/study3 && tar xJf runs.tar.xz
PYTHONPATH=. ../../.venv/bin/python -m world.report runs --after 20261112T0745
PYTHONPATH=. ../../.venv/bin/python results/analyse.py
```
