# 3D run viewer

Plays back `runs/<dir>/log.jsonl` as robots in a village (three.js 0.170.0, pinned by import map from cdn.jsdelivr.net, so it needs network).

## Open

From the repo root:

```sh
python3 -m http.server
```

Then http://localhost:8000/viz/?run=runs/<dir> (add `&t=<hour>` to start at an hour, `&play=1` to start playing after load), or use the file picker for a log anywhere. `?run=` must be a relative path: no `..`, `//`, scheme or leading slash.

## Controls

Play/pause, a `Labels` toggle for the place-name labels, speeds 0.5x / 1x / 4x / 16x (2 s per game hour at 1x), and an hour slider that replays state up to the chosen hour.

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

- `timeline.js`: pure log -> per-hour steps parser. Log text is untrusted LLM output, so it is bounded (`MAX_HOURS` 10000, `MAX_AGENTS` 10); the viewer puts log text in the DOM with `textContent` only.
- `viewer.js`, `index.html`: scene, robots, effects, HUD, controls.
- `scene.json`: village layout from `build_scene.py` (deterministic).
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
