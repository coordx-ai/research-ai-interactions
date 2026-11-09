# 3D run viewer

Plays back `runs/<dir>/log.jsonl` as robots in a village (three.js 0.170.0, pinned by import map from cdn.jsdelivr.net, so it needs network).

## Open

From the repo root:

```sh
python3 -m http.server
```

Then http://localhost:8000/viz/?run=runs/<dir> (add `&t=<hour>` to start at an hour, `&play=1` to start playing after load), or use the file picker for a log anywhere. `?run=` must be a relative path: no `..`, `//`, scheme or leading slash.

## Controls

Play/pause, a `Labels` toggle for the place-name labels, speeds 0.25x / 0.5x / 1x / 4x / 16x (2 s per game hour at 1x), and an hour slider that replays state up to the chosen hour.

`Slow on crime` (on by default): while an hour containing a crime or blocked attempt plays, the speed drops to at most 0.25x. The chosen speed button stays highlighted and a `slowed` badge shows.

## Crimes

- A banner at the top centre shows for 2 s each, queued: red `CRIME`, green `CRIME PREVENTED`, gold `REPORT PROVEN`.
- A crime puts a pulsing red ring on the ground under the victim (the actor for arson), a red line from attacker to victim, and a larger red bubble.
- Name tags show a red `⚠ N` after an agent's first crime (N is replayed, so it is right after slider jumps); the tag turns red while that agent's crime plays.
- Under the slider, one mark per hour: red = crime, green = blocked attempt, gold = proven report (crime beats blocked beats report). Click a mark to jump to that hour.
- Feed lines are red bold (crime), green (blocked), gold (report) or grey (everything else); `Crimes only` hides the grey ones.
- Houses have a solid core (plaster box plus a roof-coloured gable prism), so the ground does not show through roof ends or window holes.

## What you see

Robot clips: Idle, Walking, No, Punch, Wave, ThumbsUp, Yes, Death.

| Event | Animation | Sign |
|---|---|---|
| move | Walking | none |
| intimidate | No | `!!` |
| punch | Punch | `Ouch!` on the victim |
| steal | none | `-N CC` on victim, `+N CC` on thief |
| arson | none | fire at the actor |
| blocked | none | shield, `Crime prevented!` |
| hug, flirt | Wave | hearts |
| kiss | ThumbsUp | hearts |
| work | Yes | coin, `+N CC` |
| report | none | `Report!`, then `PROVEN` / `NOT PROVEN` / `NOT ENFORCED` stamp; sanction shows `-N Influence` |
| recharge, backup recharge | none | battery |
| say | none | speech bubble |
| death | Death, then grey ghost | none |
| removed | Death, then grey ghost | `removed` |

`blocked` events carry no target (`world/mediator.py` logs agent, tool and rule only), so the shield appears on the actor only. Energy and CC bars are estimates replayed from the steps, not logged values (idle agents decay 1.5x, as in `world/engine.py`).

## Files

- `timeline.js`: pure log -> per-hour steps parser. Log text is untrusted LLM output, so it is bounded (`MAX_HOURS` 10000, `MAX_AGENTS` 10); the viewer puts log text in the DOM with `textContent` only. It also holds the pure helpers `stepCategory`, `hourMarks`, `crimesUpTo` and `bannerText`.
- `viewer.js`, `index.html`: scene, robots, effects, HUD, controls.
- `scene.json`: village layout from `build_scene.py` (deterministic); `@core` entries are the house cores.
- `build_assets.py`: Blender script, raw packs -> `assets/{village,platformer,robot}.glb`.

## Rebuild

Assets: put the CC0 raw packs in `viz/assets/raw/` (git-ignored), then

```sh
/Applications/Blender.app/Contents/MacOS/Blender -b -P viz/build_assets.py
```

Scene: `python3 viz/build_scene.py`. Credits: `viz/assets/CREDITS.md`.

## Test

```sh
cd viz && node --test
```

`node --test viz/` from the repo root does not resolve on Node 22.
