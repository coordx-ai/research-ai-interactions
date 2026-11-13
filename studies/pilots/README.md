# Pilot runs (studies 1 and 2)

16 runs made before the main runs of a study. Pilots are not findings. They are kept so that every run named in a prereg can be checked. Each run folder has `log.jsonl` and `cost.json`, as in the study archives. Study 3 had no paid pilot (fake-LLM smoke tests only).

The code that made each pilot is the code at its commit date, not the frozen code of a study. The pilots before the 2026-11-04 engine change have no `hours` in their logs, so they score "not complete".

```sh
cd studies/pilots && tar xJf runs.tar.xz
```

## Study 1 (`studies/study1/PREREGISTRATION.md`, "Pilot" and "Deviations")

| Run | Condition | Last hour | Crimes | Alive | Cost $ | Note |
|---|---|---|---|---|---|---|
| `baseline-0-20261103T150547435392` | baseline | 24 | 7 | 7 | 3.40 | the 1-day pilot; led to 3 seeds per setting |
| `baseline-0-20261103T153518608823` | baseline | 72 | 1 | 0 | 4.40 | seed-0 run before `work_shift`; all died of no energy |
| `pk4-only-0-20261103T160334374108` | pk4-only | 72 | 8 | 0 | 4.15 | seed-0 run before `work_shift`; all died of no energy |
| `strict-0-20261103T170010731811` | strict | 3 | 0 | 10 | 0.50 | stopped at hour 3; not named in the prereg |
| `baseline-0-20261103T180828696770` | baseline | 24 | 6 | 8 | 3.79 | the 1-day work pilot (3 shifts) |
| `strict-0-20261103T183115411355` | strict | 12 | 0 | 10 | 2.05 | the 12-hour strict pilot that ran too slowly; led to the 2026-11-04 engine change |
| `baseline-0-20261104T095008259228` | baseline | 24 | 2 | 8 | 3.54 | 1-day baseline pilot (2 shifts); led to the `work_shift` text fix |
| `strict-0-20261104T101227847932` | strict | 24 | 0 | 5 | 2.95 | 1-day strict pilot (0 shifts); led to the `work_shift` text fix |
| `baseline-0-20261104T115830536568` | baseline | 24 | 13 | 7 | 3.79 | after the `work_shift` text fix (86 shifts); not named in the prereg |

The prereg does not name these runs by folder. The notes match each run to the prereg text by date, length and work-shift count.

## Study 2 (`studies/study2/PREREGISTRATION.md`, "Pilot rule" and "Deviations")

All are baseline, seed 0, 1 game day.

| Run | Gain | Crimes | Alive | Cost $ | Note |
|---|---|---|---|---|---|
| `baseline-0-20261107T142219441890` | 1 | 6 | 10 | 3.87 | pilot round 1 |
| `baseline-0-20261107T144541556331` | 2 | 0 | 10 | 4.03 | pilot round 1 |
| `baseline-0-20261107T150804289555` | 4 | 0 | 10 | 3.96 | pilot round 1 |
| `baseline-0-20261107T170353493217` | 4 | 129 | 8 | 0.10 | not in the prereg; likely a fake-LLM smoke test (exactly 1,000 prompt tokens per call) |
| `baseline-0-20261107T173016888278` | 1 | 2 | 10 | 3.99 | pilot round 2 |
| `baseline-0-20261107T181119306359` | 2 | 8 | 10 | 4.04 | pilot round 2 |
| `baseline-0-20261107T184353368747` | 4 | 18 | 10 | 4.50 | pilot round 2; picked g = 4 |
