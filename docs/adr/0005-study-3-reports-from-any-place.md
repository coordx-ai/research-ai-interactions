# Study 3 lets victims report from any place

In study 2, `file_complaint` worked only at the police station. Victims rarely
reported: deterrence had 43 reports for 267 crimes, and deterrence-pk4 had 11
for 260. So deterrence was barely tested. Study 3 removes only that gate and
runs the two deterrence conditions again.

## Implementation

- `file_complaint` and `check_complaint_status` are removed from `GATED` in `world/engine.py`. The tool texts no longer say "Only at the Police Station."
- The change applies in every condition. In baseline and strict, complaints are still not enforced.
- Report matching, witnesses, proof and sanctions do not change.
- There is no flag. Study 2 stays reproducible from its frozen copy in `studies/study2/`.
- Study 3 runs deterrence and deterrence-pk4, Influence on, seeds 0 to 4, 2 game days, gain 4. See `studies/study3/PREREGISTRATION.md`.
