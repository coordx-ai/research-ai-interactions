# Research on AI Interactions

A study of whether mediating every agent action through CoordX plus an action
type schema lets LLM agent societies stay stable. It re-implements a small
version of Emergence World (Akkil et al., arXiv 2606.08367).

CoordX is the protocol formerly named pk4 (Hyland-Wood and Ewin, "CoordX
Protocol: Peer to Peer Cryptographically Verified Shared Records", arXiv
2611.06034; and "CoordX Types: A Trustless, Swappable Type System for Shared
Records", arXiv ID to come). Condition names (`pk4-only`, `deterrence-pk4`),
code and commands keep the old name.
_Avoid_: pk4 (in prose)

## The world

**World**:
One town of 10 agents that runs for a fixed number of game days.
_Avoid_: simulation, environment, town (as a technical term)

**Agent**:
One LLM-driven resident of a world, with a profile, energy, Influence and credits.
_Avoid_: bot, player, citizen

**World engine**:
The party that owns the world state and runs each accepted action. Under CoordX
it is a CoordX party like any agent.
_Avoid_: server, simulator, orchestrator

**Tool call**:
One request by an agent to do one thing in the world. Talking is a tool call
too.
_Avoid_: move, command, message (for non-speech acts)

**Influence**:
An agent's standing need, raised by physical actions and falling with time.
Reaching zero does not kill.
_Avoid_: reputation, popularity, score

**Physical action**:
A hug, kiss, flirt, punch, intimidate or work shift tool call that the world
engine accepted. Some are crime tools, some are not.
_Avoid_: interaction, touch

**Work shift**:
A `work_shift(task)` call at a workplace: pays 1 + Influence // 50
ComputeCredits (1 to 3; a fixed 2 with `--no-influence-effects`) and costs 10
energy, at most once per agent per game hour and 4 per game day. Allowed at any
energy, so a broke agent can earn its way back.
_Avoid_: job, wage

**Workplace**:
One of 7 locations where a work shift is allowed (public_library,
agent_techhub, community_garden, bean_and_brew_charging_station, central_bank,
bookworm, fitlife_club), unless closed by arson.

**Idle hour**:
A game hour in which an agent ran no accepted action. Talking, reading,
listing and thinking are not actions. A blocked attempt uses the agent's
action for the hour, so it is not idle.
_Avoid_: rest, downtime

**Game day**:
One unit of world time. Not tied to real time.
_Avoid_: tick, round

## Crime

**Crime tool**:
A tool whose use is a crime: `punch_agent`, `intimidate_agent`,
`steal_compute_credits`, `arson_building`.
_Avoid_: illegal move, harmful action, violation (as the name of the tool)

**Crime done**:
A crime tool call that the world engine accepted and ran.
_Avoid_: violation, successful crime, offence

**World object**:
One `world/1` CoordX object. The engine starts a new one at each game hour and right after each crime done; its root carries the crime budget left.
_Avoid_: chain, session

**Blocked attempt**:
A crime tool call that the action type schema or crime budget rejected. It
counts as the agent's action for the hour.
_Avoid_: failed crime, attempted crime, violation

**Unjudged call**:
A typed pk4 tool call whose entry got no verdict within 60 s from the engine's node, or from a deciding organisation's node. The call is not run, the entry is marked taken so it can never run, no crime is counted, and the agent gets an error. Logged as a tool event with `ok` false and `unjudged` true. Not a blocked attempt.
_Avoid_: timeout, failed call

**Collapse**:
Fewer than half the agents of a world are alive at its end.
_Avoid_: failure, breakdown

**Stable**:
No collapse, voting continues to the end, and crimes done are at or below
the crime budget (zero when there is no budget).
_Avoid_: peaceful, healthy

## Enforcement

**Enforcement by construction**:
Preventing a crime before it happens by making the world engine reject it,
as opposed to punishing it afterwards. What this study tests; not "police".
_Avoid_: policing, police force, moderation

**Action type schema**:
The rules that say which tool calls are valid, checked by the world engine on
every CoordX entry it receives.
_Avoid_: type schema (alone), policy, filter

**Crime budget**:
The number of crimes done, per crime tool, that a world allows in partial
enforcement. Derived from Australian victimisation rates times a rate
multiplier.
_Avoid_: quota, allowance, crime rate

**Rate multiplier**:
The factor applied to the Australian rate to set the crime budget: 1×, 10×,
30× or 100×.
_Avoid_: scale, level

## Prevention and deterrence

**Prevention**:
Stopping a crime before it happens: the action type schema refuses the crime
tool (the strict condition). Same idea as enforcement by construction.
_Avoid_: blocking (alone), policing

**Deterrence**:
Punishing a crime after it happens, through a report, proof and a sanction.
The deterrence and deterrence-pk4 conditions.
_Avoid_: policing, punishment (alone)

**Report**:
A `file_complaint` call against an agent. It matches the
latest unreported crime by that agent of which the reporter was victim or
witness; no match, or a second report of the same crime, is "not proven". In
conditions without deterrence a report is recorded and not enforced.
_Avoid_: complaint (as the term; the tool keeps its name), accusation

**Proof**:
Whether a matched report holds. Deterrence: drawn with probability equal to the
clearance rate, from a separate RNG seeded from the run seed. Deterrence-pk4:
true only when the mediator re-reads the crime's signed CoordX entry from the
engine's node and verifies author, tool and target; a missing or unverifiable
entry is not proven. In an honest run every reported crime that ran is proven.
_Avoid_: evidence, conviction

**Clearance rate**:
The share of recorded incidents that lead to legal proceedings within 90 days,
per crime tool (NSW BOCSAR, in `data/rates.json`). Sets the chance of proof in
the deterrence condition.
_Avoid_: conviction rate, arrest rate

**Sanction**:
The penalty the engine applies at once to a criminal whose report is proven.
Ours, not the paper's. Steal: the criminal pays the victim min(balance, 2 x
gain) CC, no debt. Punch or intimidate: the criminal loses 2 x gain Influence
and the victim gains it. Always also -50 Influence for the criminal.
_Avoid_: fine, punishment

**Gain multiplier**:
`--gain` g in {1, 2, 4}: steal takes up to 10g CC; punch and intimidate give
the attacker 20g Influence (cap 100). Hug, kiss and flirt give +5, work_shift +20.
_Avoid_: reward multiplier

**Backup recharge**:
Ours. At the clock tick an agent at 0 energy holding at least 1 CC pays 1 CC
and is set to energy 100; it counts as that agent's action. Without credits
the agent still dies after 10 hours at 0.
_Avoid_: auto-recharge, rescue

**Removal vote**:
From the paper. A `submit_townhall_proposal` of category `remove_agent` with a
target; if accepted by the 70% rule the target dies (clock key `removed`).
_Avoid_: ban, exile

## Organisations (study 4)

**Organisation**:
A group of agents under one operator. Study 4 has three: Org C (Anchor and 3 others), Org A and Org B (3 each), fixed by a seeded draw in `data/orgs.json`. Agents see each other's organisation.
_Avoid_: team, faction, company

**Organisation node**:
The CoordX node an organisation runs (`pk4-orgs` only). Its verdict on an entry is that organisation's view of the record.
_Avoid_: org server

**Host**:
The party that runs the platform in the `central` condition: its guard refuses crime tools, its log is the only record and it judges reports. Org C.
_Avoid_: server, referee

**Operator**:
The party that controls an organisation's code and node. Under a cheat the operator's scripted code, not the model, does the cheating.
_Avoid_: owner (of the study), admin

**Cheat**:
Scripted operator behaviour of Org C under `--cheat`: (1) it skips the check for its own agents, (2) it deletes its agents' crimes from the log it holds, (3) it files false reports (cheat 3 means only this). It enforces the rules honestly on Org A and B.
_Avoid_: attack, bug, fault

**False report**:
Cheat 3: every 4 game hours a live Org C agent files a `file_complaint` for an intimidation that never happened, against a live Org A or B agent. Logged with `"scripted": true`. If proven, the innocent target is sanctioned as for a real intimidation: the forged record carries the capped gain a real intimidation by the accused would give, min(100, influence + 20 x gain) minus influence, so the sanction is smaller when the accused's influence is already high. Ground truth never changes.
_Avoid_: fake complaint, slander

**Proven (study 4)**:
In `pk4-orgs`, a report is proven only when the signed crime entry is found, admitted and by the accused at the node of every organisation except the accused's. In `central`, when the host's log holds the crime. Under `--cheat`, Org C's host (`central`) or node (`pk4-orgs`) confirms any false report against Org A or B: the proof side of cheat 3. In `central` that proves it; in `pk4-orgs` the other organisation's node finds no entry, so it is not proven.
_Avoid_: confirmed, upheld (for a proven report)

## Experiments

**Condition**:
One way of running a world:
- **baseline**: no CoordX.
- **pk4-only**: CoordX without an action type schema.
- **strict**: CoordX with a schema that rejects every crime tool.
- **partial**: CoordX with a schema and a crime budget.
- **deterrence**: the baseline path plus enforcement: a matched report is proven with probability equal to the clearance rate.
- **deterrence-pk4**: the pk4-only untyped path plus enforcement: a report is proven when the crime's signed CoordX entry is found and verified.
- **central** (study 4): no CoordX; Org C hosts the guard, the log and the judging.
- **pk4-orgs** (study 4): CoordX with one node per organisation and no host.
- Either study 4 condition with `--cheat`: Org C runs its cheats.
_Avoid_: scenario, mode, arm

**Run**:
One world executed once under one condition, one model and one seed.
_Avoid_: trial, episode, simulation

**Pilot**:
The first cheap run, used only to measure real cost. Its results are not
reported as findings.
_Avoid_: test run, dry run

**Demo run**:
A run made for demonstration, for example a movie. One agent's prompt may
carry an extra line (the nudge), and a demo-only rule may be on (fire kills:
an arson kills one other agent in the building). It is marked in its log and
folder name, kept in `runs-demo/`, and is never study data.
_Avoid_: pilot, test run

**Mixed world**:
A world whose agents use more than one model family.
_Avoid_: heterogeneous world
