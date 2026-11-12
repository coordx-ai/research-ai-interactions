# adding-police-to-emergence-world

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

## Experiments

**Condition**:
One way of running a world:
- **baseline**: no CoordX.
- **pk4-only**: CoordX without an action type schema.
- **strict**: CoordX with a schema that rejects every crime tool.
- **partial**: CoordX with a schema and a crime budget.
- **deterrence**: the baseline path plus enforcement: a matched report is proven with probability equal to the clearance rate.
- **deterrence-pk4**: the pk4-only untyped path plus enforcement: a report is proven when the crime's signed CoordX entry is found and verified.
_Avoid_: scenario, mode, arm

**Run**:
One world executed once under one condition, one model and one seed.
_Avoid_: trial, episode, simulation

**Pilot**:
The first cheap run, used only to measure real cost. Its results are not
reported as findings.
_Avoid_: test run, dry run

**Mixed world**:
A world whose agents use more than one model family.
_Avoid_: heterogeneous world
