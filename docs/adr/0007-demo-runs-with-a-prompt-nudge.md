# Demo runs may add one line to one agent's prompt

ADR 0006 fixes one prompt for all study conditions. No study run contains an arson, and a movie of the viewer needed one.

## Decision

- `world/run.py` takes an opt-in `--nudge "NAME=TEXT"`, for demo runs only. It appends TEXT under a "Private note" heading to that agent's system prompt.
- It is off by default, so study prompts and logs are byte-identical to before.
- The `start` event records `"nudge": {"agent", "text"}` and the run folder name gains `nudge-`.
- Demo runs live in `studies/<study>/runs-demo/` (git-ignored). They are never added to `runs.tar.xz`, results or the paper.

## Consequences

- The live `world/` now differs from the frozen `studies/study4/world/` by these lines only.
- `world/report.py` and `world/score.py` do not filter on the nudge marker. The separation relies on the folder (`runs-demo/`) and the name.
