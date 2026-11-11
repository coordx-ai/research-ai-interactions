# Study 2: prevention or deterrence

26 Grok runs, 3 game days each, gain 4: baseline, deterrence, deterrence-pk4 and strict x 5 seeds, plus baseline and deterrence-pk4 with Influence off x 3 seeds. Total cost $337.15.
Results: `results/grok-26.md`. Pre-registration: `PREREGISTRATION.md` (it names the loop `run-study2.sh`; that file is now `run.sh`). Frozen copy of the code that produced them.

Tests (live tests need `PK4_GO_DIR` and `PK4_NODE_STORE_KEY`):

```sh
cd studies/study2 && ../../.venv/bin/python -m pytest
```

Rebuild the tables (logs are in `runs.tar.xz`; the unpacked `runs/` is git-ignored). The first command makes the run and setting tables; the second makes the crimes-by-agent table:

```sh
cd studies/study2 && tar xJf runs.tar.xz
PYTHONPATH=. ../../.venv/bin/python -m world.report runs --after 20261107T1945
PYTHONPATH=. ../../.venv/bin/python results/by_agent.py
```
