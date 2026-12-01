# 3D run viewer

Plays back `<run dir>/log.jsonl` as robots in a village (three.js 0.170.0, pinned by import map from cdn.jsdelivr.net, so it needs network).

## Open

From the repo root:

```sh
python3 -m http.server
```

Then http://localhost:8000/viz/?run=studies/study4/runs/<dir> (add `&t=<hour>` to start at an hour, `&play=1` to start playing after load), or use the file picker for a log anywhere. `?run=` must be a relative path: no `..`, `//`, scheme or leading slash.

## Controls

Play/pause, a `Labels` toggle for the place-name labels, speeds 0.25x / 0.5x / 1x / 4x / 16x (2 s per game hour at 1x), and an hour slider that replays state up to the chosen hour.

`Follow crime` (on by default): on a crime or blocked step whose actor is outside the middle 60% of the view, the camera target glides over 0.8 s to the midpoint of actor and victim. After 4 s with no further crime it glides back to the default view. It does nothing while you are dragging. The default view is close in, 30 degrees above the horizon, south of the village looking north (`VIEW_DISTANCE`, `VIEW_TARGET` in `viewer.js`); zoom is limited to about the whole village.

`Slow on crime` (on by default): while an hour containing a crime or blocked attempt plays, the speed drops to at most 0.25x. The chosen speed button stays highlighted and a `slowed` badge shows.

## Panels

Besides the stats box (top left) and the `AGENTS ALIVE` counter:

- `Characters` (left): one row per agent with shirt colour, organisation (the cheating org, Org C, in red under `--cheat`), energy and CC bars (replay estimates), crimes that ran, attempts blocked and proven reports against them. Dead agents are greyed, with 🔥 for a fire death.
- `Crime tracker` (right): attempted, blocked, ran, reported, proven so far.
- `Actions so far` (right): one stacked bar of economic (work, recharge), kindness (hug, flirt, kiss), crime, blocked, talk and report actions.
- `Timeline` (bottom): actions per hour stacked by the same categories, 💀 for hours with a death, the current hour outlined; click a bar to jump there.

The `Panels` button in the controls shows or hides each panel (stats, characters, agents alive, tracker, actions, timeline, feed). The choice is kept in the browser's local storage. Counts come from `hud.js`; organisations come from the log's `start` event (`orgs`).

## Crimes

- A banner at the top centre, a dark panel with coloured text, shows for 2 s each, queued: red `CRIME` (a crime that ran), green `CRIME PREVENTED`, gold `REPORT PROVEN`.
- A crime puts a pulsing red ring on the ground under the victim (the actor for arson) that follows the victim as they move, a red line from attacker to victim that updates every frame, and a larger red bubble.
- The HUD `Crimes` value is red and `Blocked` is green. A large boxed `AGENTS ALIVE n / total` counter sits at the top right, with the feed below it. The `Condition` row uses plain names (`Central host` for `central`, `CoordX` for `pk4-orgs`). It adds `, one organisation cheats` when `start.cheat` is true, and the demo notes in one bracket: `prompted demo` when the `start` event has a `nudge`, `fire kills` when `start.fire_kills` is true.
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
| arson | none | fire burst at the actor; a flame cluster stays on the roof of the burned building until it reopens (`burningAt` in `timeline.js`, mirrors `ARSON_CLOSED_HOURS` in `world/engine.py`) |
| blocked | none | green shield, `Crime prevented!` |
| hug, flirt | Wave | hearts |
| kiss | ThumbsUp | hearts |
| work | Yes | coin, `+N CC` |
| report | none | `Report!`, then `PROVEN` / `NOT PROVEN` / `NOT ENFORCED` stamp; sanction shows `-N Influence` |
| recharge, backup recharge | none | battery |
| say | none | speech bubble |
| death | Death, then lies down, grey (0.85 opacity), visible, never moves again | none; a fire death (an arson's `killed` list, demo rule) plays at the arson, with red feed text and a red `KILLED` banner |
| removed | as death | `removed` |

`blocked` events carry no target (`world/mediator.py` logs agent, tool and rule only), so the shield appears on the actor only. Energy and CC bars are estimates replayed from the steps, not logged values (idle agents decay 1.5x, as in `world/engine.py`).

## Files

- `timeline.js`: pure log -> per-hour steps parser. Log text is untrusted LLM output, so it is bounded (`MAX_HOURS` 10000, `MAX_AGENTS` 10); the viewer puts log text in the DOM with `textContent` only. It also holds the pure helpers `stepCategory`, `hourMarks`, `crimesUpTo`, `bannerText`, `burningAt` and `validRunParam`.
- `hud.js`: pure counting for the panels (`tally` for everything played so far, `hourBars` for the timeline, `orgsFrom` for organisations from the untrusted log). Tested in `hud.test.js`.
- `paths.js`: walking routes (display only; the log has no routes). A 1-unit grid marks cabins, the notice board, the police car and the river as blocked; A* finds a way round and it is smoothed to a few straight legs. A walk keeps its straight-line duration, so arrivals match the log replay. Tested in `paths.test.js`.
- `viewer.js`, `index.html`: scene, robots, effects, HUD, controls. Sets `document.body.dataset.done = "1"` when playback reaches the end.
- `record.mjs`: movie recorder, see below.
- `layout.py`: the hand-placed compact village layout. It is for illustration only: Emergence World does not publish coordinates and these are not the engine's. `tests/test_viz_layout.py` checks that every landmark is placed and that no two footprints overlap.
- `scene.json`: village from `build_scene.py` (deterministic, seeded props); `@core` entries are the house cores; `@river`, `@waterfall`, `@flowers`, `@sign` and `@lamp` are built in code. The aqueduct channel runs far north to the horizon (`AQ_START`). There is no ferris wheel model; the `sky_wheel` landmark stays because agents can go there, but it has no label.
- `build_assets.py`: Blender script, raw packs -> `assets/{village,platformer,robot}.glb`.

## Rebuild

Assets: put the CC0 raw packs in `viz/assets/raw/` (git-ignored), then

```sh
/Applications/Blender.app/Contents/MacOS/Blender -b -P viz/build_assets.py
```

Scene: `python3 viz/build_scene.py`. Committed assets are about 6.9 MB. Credits: `viz/assets/CREDITS.md`.

## Recording a movie

One-time: `cd viz && npm install` (Playwright, dev dependency; if its Chromium is not cached, `npx playwright install chromium`). `ffmpeg` must be on PATH.

```sh
node viz/record.mjs <run-dir-relative-to-repo-root> <out-name>
```

Writes `viz/movies/<out-name>.mp4` (1920x1080). It starts its own http server, opens a visible Chromium window (needs a display), plays the run at 1x with `Slow on crime` on, and stops at the end. `viz/movies/` and `viz/node_modules/` are git-ignored.

## Test

```sh
cd viz && node --test
```

`node --test viz/` from the repo root does not resolve on Node 22.
