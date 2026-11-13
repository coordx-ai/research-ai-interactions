# Study 1: prevention by pk4 + type schema

21 Grok runs: 7 settings (baseline, pk4-only, strict, partial 1x/10x/30x/100x) x 3 seeds. Total cost $191.84.
Results table: `results/grok-21.md`. Pre-registration: `PREREGISTRATION.md`. Frozen copy of the code that produced them; the loop is `run.sh`.

Tests (live tests need `PK4_GO_DIR` and `PK4_NODE_STORE_KEY`):

```sh
cd studies/study1 && ../../.venv/bin/python -m pytest
```

Rebuild the table (logs are in `runs.tar.xz`; the unpacked `runs/` is git-ignored):

```sh
cd studies/study1 && tar xJf runs.tar.xz && PYTHONPATH=. ../../.venv/bin/python -m world.report runs --after 20261104T1230 > results/grok-21.md
```
