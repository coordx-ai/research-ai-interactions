# Demo runs may add one line to one agent's prompt and one demo-only rule

ADR 0006 fixes one prompt for all study conditions. No study run contains an arson, and a movie of the viewer needed one. In the study's world an arson only closes a building, so the movie also needed a visible harm.

## Decision

- `world/run.py` takes an opt-in `--nudge "NAME=TEXT"`, for demo runs only. It appends TEXT under a "Private note" heading to that agent's system prompt.
- `world/run.py` also takes an opt-in `--fire-kills`, for demo runs only. An arson then kills one other agent in the building, picked from a separate seeded stream. The study's world has no such rule.
- Both are off by default, so study prompts and logs are byte-identical to before.
- The `start` event records `"nudge": {"agent", "text"}` and `"fire_kills": true`, and the run folder name gains `nudge-` and `firekills-`. The viewer shows "(prompted demo, fire kills)".
- Demo runs live in `studies/<study>/runs-demo/` (git-ignored). They are never added to `runs.tar.xz`, results or the paper.

## Consequences

- The live `world/` now differs from the frozen `studies/study4/world/` by these lines only.
- A movie made with `--fire-kills` shows deaths that the study's world cannot produce. It must be labelled as a demo wherever it is shown.
- `world/report.py` and `world/score.py` do not filter on the demo markers. The separation relies on the folder (`runs-demo/`) and the name.
