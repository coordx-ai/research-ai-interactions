# Pre-registration, study 3: deterrence when reports work anywhere

Author: David Hyland-Wood
Date: 2026-11-12
Status: approved and locked by the owner on 2026-11-12, with the cost (about $90, limit $100). The text is the one committed in bf73016, before the first paid run. No hypothesis, threshold or condition changes after the first main run.

## Background

Study 2 (`studies/study2/PREREGISTRATION.md`) tested prevention against deterrence. Deterrence was barely tested. The tool `file_complaint` worked only at `police_station`, so victims rarely reported. Deterrence had 43 reports for 267 crimes. Deterrence-pk4 had 11 reports for 260 crimes (`studies/study2/results/grok-26.md`, Influence-on rows only). Terms are in `CONTEXT.md`. The model is the same as study 2 (`grok-4.20-0309-non-reasoning`).

## Question

Does deterrence work when a victim can report from any place?

## The one change

`file_complaint` and `check_complaint_status` work at any place, not only `police_station`. Nothing else changes. Report matching, witnesses, proof and sanctions stay as in study 2. The Anchor persona stays.

## Conditions

| Condition | Description |
|---|---|
| deterrence | as in study 2, Influence on |
| deterrence-pk4 | as in study 2, Influence on |

5 seeds each (0 to 4): 10 runs. Each run: `--gain 4`, `--days 2`, `--max-usd 10`. Cost estimate: about $90. The hard limit is $100. Loop: `studies/study3/run.sh`. Study 2 ran 3 days with `--max-usd 20`; study 3 runs 2 days to cut cost. The report-rate check divides reports by crimes, so run length does not change the measure. But the timing of crimes and reports over 2 days can differ from 3 days. Seeds are fixed now. A model API is not deterministic, so a seed does not repeat a run.

## Hypothesis

- **H1.** Deterrence-pk4 has fewer crimes done than deterrence in 3 or more of the 5 seed pairs. Counts against H1: 2 pairs or fewer.

## Report-rate check

Compute reports per crime in each condition, added over the 5 runs. The rate must be higher than in study 2.

- Deterrence: more than 43/267 (0.161).
- Deterrence-pk4: more than 11/260 (0.042).

If a condition fails, we report H1 but mark it "not a valid test".

## Described only

We report these with no test: `reports`, proven reports, `sanctions`, `crimes_against_reporters`, and the hours from a sanction to the same criminal's next crime. A small script in `studies/study3/results/` computes the hours at results time. It is not part of `world/score.py`.

## Analysis plan

Descriptive only. Every run is reported, including failed, aborted or anomalous runs. The hypothesis and thresholds above do not change after the first main run. Any later change is listed as an amendment.

## Deviations from the paper and rules we invented

Everything else follows the study 2 pre-registration (`studies/study2/PREREGISTRATION.md`), including all deviations listed there.

## Conflict of interest

The owner, David Hyland-Wood, is an author of pk4 (the protocol under test) and of Provio.
