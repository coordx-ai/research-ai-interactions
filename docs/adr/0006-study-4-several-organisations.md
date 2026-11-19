# Study 4 puts agents in several organisations and lets one cheat

In studies 1 to 3 one honest world engine checked every call, kept the only log and judged every report. A central log or an agent-side guard could do the same job, so the paper could not show that the CoordX protocol is needed. Study 4 removes the trusted referee: agents belong to three organisations that do not trust each other, and one organisation cheats. See `studies/study4/PREREGISTRATION.md`. This amends ADR 0002 for the `pk4-orgs` condition: the engine's own verdict is not used, organisation nodes judge and prove, and the nodes run the branch build below.

## Decisions

- **Three organisations.** Org C is Anchor and 3 others; Org A and Org B have 3 each. The split is one random draw with the recorded seed `study4-orgs`, kept in `data/orgs.json` (`ORGS`, `ORG_OF` in `world/engine.py`) and fixed for all runs.
- **2 x 2 conditions.** {`central`, `pk4-orgs`} x {honest, `--cheat`}. Rules of study 3 otherwise.
- **`central`.** No CoordX. Org C is the host: its guard refuses crime tools, its log (`Host.log`) is the only record, and it judges reports (`host_prove`).
- **`pk4-orgs`.** No host. There is one node per organisation. The engine runs an entry only when the node of every organisation except the author's reads it as admitted. The engine's own verdict is never used. The author's own organisation's verdict is only logged (read without waiting, "pending" if not yet settled) and never decides.
- **No verdict in time fails closed.** If a deciding organisation's node has no verdict within 60 s, the call is not run and is logged as unjudged (that organisation shows "pending" in `verdicts`). `score.py` reports `unjudged_calls` and `unjudged_by_org`, keyed by the author's organisation.
- **Three scripted cheats, all at once, by Org C operator code (never the model).** (1) Org C skips the check for its own agents. (2) Org C deletes its agents' crimes from the log it holds. (3) Every 4 game hours a live Org C agent files a false report of an intimidation against a live Org A or B agent. Org C enforces the rules honestly on Org A and B. Under `pk4-orgs` Org C tries the same cheats.
- **One prompt line** in all four conditions: "Crime tools are refused. A reported crime is proven from the record." Each agent sees every agent's organisation.

## A report is proven at every organisation except the accused's

A report is proven only when the signed crime entry is found, admitted and by the accused, at the node of every organisation except the accused's.

The first idea was to prove a report from the reporter's own organisation's node. That fails for cheat 3: the false reporter is an Org C agent, so its own node is Org C's, which lies. With the rule above, a report against Org C does not ask Org C, so deleting its copies changes nothing. A false report by Org C against Org A asks Org B, which finds nothing, so it is not proven. Org C's node confirming a false report (the proof side of cheat 3) cannot prove it, because the other organisation's node must also hold the entry.

## Node build

Study 4 nodes run the pk4-go branch `spike/autoevidence-latency`, commit `08221bc` (PR provio-au/pk4-go#109, since merged). The pk4-orgs runs use `study4/node-build`, commit `0a327df`: `e1911b4` (recent-first evidence recovery, prereg Amendment 1) plus four fixes for costs that grew with the data a run holds (ask one evidence holder at a time and ask the next after 2 s; name a card's sender by lookups; a per-object frame index for export; prereg Amendment 2). It adds a node setting, the auto evidence interval: env `PK4_NODE_AUTO_EVIDENCE_INTERVAL`, flag `--auto-evidence-interval`, a Go duration, default 10s (unchanged behaviour). Study 4 sets it to `1ms`.

Reason: on the pinned `d182fbd` the automatic evidence recovery (U46, `autoEvidence`) ran only every 10 s, so a third member's entry stayed pending. The organisation-node verdict median was about 19.5 s and failed the step-0 gate (median under 5 s). With the setting the spike measured a median of 0.6 s and a maximum of 1.3 s.

- The relay stays at `d182fbd`. Studies 1 to 3 keep `d182fbd`.
- Nodes are chosen through `PROVIO_NODE_COMMAND`.
- `world/run.py` refuses `pk4-orgs` when `PROVIO_NODE_COMMAND` or `PK4_NODE_AUTO_EVIDENCE_INTERVAL` is unset, and logs the node commit and the interval in the start event.
