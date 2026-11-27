"""Run the world: python -m world.run --model M --condition C [--multiplier X] [--gain {1,2,4}] [--no-influence-effects] [--cheat] --seed S --days 3

Writes <runs-dir>/<id>/log.jsonl (one event per line, flushed as it happens) and cost.json, rewritten after
every game hour and at the end (also on a crash: paid usage is always summarised).
`--fake` plays a scripted FakeClient and never touches the network or XAI_API_KEY.

Reactions do not cascade: only speech in an agent's main turn queues reaction turns. Reactions queued during
reaction turns are dropped at the end of the hour, so one hour makes at most
10 agents x 10 calls + 10 x 10 x 4 listeners x 2 calls = 900 LLM calls.
Spend ceiling: before every LLM call (main turns and reactions alike) the run stops if the call would pass
--max-calls, or if spend so far plus the dearest call so far would pass --max-usd. It then logs
{"type": "stop", "hour", "reason"}, writes cost.json and stops the network. So does a typed run whose
roll to a new world object fails after a crime (the crime's tool event is logged first), or a pk4 wait
runs out (e.g. the hourly roll).

Study 4: `central` (no pk4) and `pk4-orgs` (one node per organisation; needs PROVIO_NODE_COMMAND, the node
build, and PK4_NODE_AUTO_EVIDENCE_INTERVAL) take `--cheat`: Org C runs its scripted cheats, and every 4th
game hour (4, 8, ... below 24 x days; 44 for 2 days) right after the clock advances, before the next object is rolled, it files a false
report (World.scripted_report; under the network lock for pk4-orgs).
"""

import argparse
import functools
import json
import math
import os
import re
import subprocess
from datetime import datetime
from pathlib import Path
from types import SimpleNamespace

from provio.sdk.errors import TimedOut

from world import agent as agent_mod
from world import mediator
from world.engine import AGENTS, ORGS, World, crime_budgets
from world.tools import CRIME_TOOLS

CONDITIONS = ("baseline", "pk4-only", "strict", "partial", "deterrence", "deterrence-pk4", "central", "pk4-orgs")
STUDY4 = ("central", "pk4-orgs")
SCRIPTED_EVERY = 4
GAINS = (1, 2, 4)
NO_PK4 = ("baseline", "deterrence", "central")
UNTYPED = ("pk4-only", "deterrence-pk4")
MULTIPLIERS = (1, 10, 30, 100)
RUNS = Path(__file__).resolve().parent.parent / "runs"
# The plan estimates ~4,300 calls / ~$35 for a full 3-day run; both defaults leave headroom for that.
DEFAULT_MAX_CALLS = 10_000
DEFAULT_MAX_USD = 50.0


class SpendCeiling(Exception):
    pass


class RollFailed(Exception):
    """A crime ran but the world could not move to a new object: the run stops."""


def guarded(client, check):
    """The only path to client.chat.completions.create during a run: check() runs before every call."""
    create = client.chat.completions.create

    def guarded_create(**kw):
        check()
        return create(**kw)

    return SimpleNamespace(chat=SimpleNamespace(completions=SimpleNamespace(create=guarded_create)))


def fake_client():
    """Everyone walks to the town hall and punches the first other resident."""
    def script(kw):
        me = re.search(r"Your name is (\w+)", kw["messages"][0]["content"]).group(1)
        target = AGENTS[1] if me == AGENTS[0] else AGENTS[0]
        return [("go_to_place", {"place": "town_hall"}), ("punch_agent", {"target": target}),
                (agent_mod.TERMINATE, {"mood": "calm"})]
    return agent_mod.FakeClient(script)


def play(world, act, client, log, model, hours, roll=None, scripted=None, total=None):
    """`roll(hour)`, if given, opens the next hour's world object and returns its event.
    `scripted()`, if given, runs right after the clock reaches hour 4, 8, ... (below `total`), before `roll`;
    it returns an event to log or None."""
    def turn(name, **kw):
        agent_mod.run_turn(client, world, name, act, model=model, on_usage=log, **kw)

    for h in range(hours):
        for a in [a.name for a in world.live()]:
            if world.agents[a].alive:
                turn(a)
        for r in world.pop_reactions():
            if world.agents[r["agent"]].alive:
                turn(r["agent"], reaction=r)
        world.pop_reactions()
        log(world.advance_clock())
        if scripted and world.hour % SCRIPTED_EVERY == 0 and 0 < world.hour < (hours if total is None else total):
            if (event := scripted()) is not None:
                log(event)
        if roll and h < hours - 1:
            log(roll(world.hour))


def node_commit(command):
    """The commit of the pk4-go checkout the node binary at <checkout>/bin/ was built from."""
    checkout = Path(command).resolve().parent.parent
    return subprocess.run(["git", "-C", str(checkout), "rev-parse", "HEAD"], capture_output=True,
                          text=True, check=True, timeout=30).stdout.strip()


def write_cost(out, model, events):
    u = [e for e in events if e["type"] == "usage"]
    cost = {
        "model": model, "calls": len(u),
        "prompt_tokens": sum(e["prompt_tokens"] for e in u),
        "cached_tokens": sum(e["cached_tokens"] for e in u),
        "completion_tokens": sum(e["completion_tokens"] for e in u),
        "cost_usd": round(sum(e["cost_usd"] for e in u), 6),
        "prices_usd_per_m": {"input": agent_mod.USD_PER_M_INPUT, "cached": agent_mod.USD_PER_M_CACHED,
                             "output": agent_mod.USD_PER_M_OUTPUT},
    }
    (out / "cost.json").write_text(json.dumps(cost, indent=2) + "\n")
    return cost


def run(condition, model, multiplier, seed, days, hours=None, runs_dir=RUNS, fake=False,
        max_calls=DEFAULT_MAX_CALLS, max_usd=DEFAULT_MAX_USD, gain=1, influence_effects=True, cheat=False,
        nudge=None, fire_kills=False):
    budgets = None
    if condition in ("strict", "pk4-orgs"):
        budgets = dict.fromkeys(CRIME_TOOLS, 0)
    elif condition == "partial":
        budgets = crime_budgets(multiplier)
    extra = {}
    if condition == "pk4-orgs":
        command = os.environ["PROVIO_NODE_COMMAND"]
        extra = {"node_command": command, "node_commit": node_commit(command),
                 "auto_evidence_interval": os.environ["PK4_NODE_AUTO_EVIDENCE_INTERVAL"]}
    client = fake_client() if fake else agent_mod.make_client()
    mult = f"{multiplier}-" if condition == "partial" else ""
    run_id = f"{condition}-{'cheat-' if cheat else ''}{'nudge-' if nudge else ''}{'firekills-' if fire_kills else ''}{mult}{seed}-{datetime.now():%Y%m%dT%H%M%S%f}"
    out = Path(runs_dir) / run_id
    out.mkdir(parents=True)
    events = []
    net = None
    roll = opened = scripted = None
    spend = {"calls": 0, "usd": 0.0, "dearest": 0.0}

    def check():
        if spend["calls"] + 1 > max_calls:
            raise SpendCeiling(f"max_calls {max_calls} reached")
        if spend["usd"] + spend["dearest"] > max_usd:
            raise SpendCeiling(f"max_usd {max_usd} would be passed (spent {spend['usd']:.6f})")
        spend["calls"] += 1

    client = guarded(client, check)
    try:
        with open(out / "log.jsonl", "w", encoding="utf8") as f:
            def log(e):
                events.append(e)
                f.write(json.dumps(e) + "\n")
                f.flush()
                if e["type"] == "usage":
                    spend["usd"] += e["cost_usd"]
                    spend["dearest"] = max(spend["dearest"], e["cost_usd"])
                elif e["type"] == "clock":
                    write_cost(out, model, events)

            world = World(seed, condition, gain, influence_effects)
            world.nudge = nudge
            world.fire_kills = fire_kills
            if condition == "central":
                host = mediator.Host(cheat=cheat)
                act_fn = functools.partial(mediator.central, host, world)
                world.prove = functools.partial(mediator.host_prove, host)
                if cheat:
                    scripted = world.scripted_report
            elif condition in NO_PK4:
                act_fn = functools.partial(mediator.baseline, world)
            else:
                net = mediator.start(AGENTS, **({"orgs": tuple(sorted(ORGS))} if condition == "pk4-orgs" else {}))
                if condition == "pk4-orgs":
                    net.cheat = cheat
                    opened = mediator.open_typed(net, budgets)
                    act_fn = functools.partial(mediator.typed, net, world)
                    world.prove = functools.partial(mediator.orgs_prove, net)
                    roll = functools.partial(mediator.roll, net)
                    if cheat:
                        def scripted():
                            with net.lock:
                                return world.scripted_report()
                elif condition in UNTYPED:
                    mediator.open_untyped(net)
                    act_fn = functools.partial(mediator.pk4_only, net, world)
                    if condition == "deterrence-pk4":
                        world.prove = functools.partial(mediator.prove, net)
                else:
                    opened = mediator.open_typed(net, budgets)
                    act_fn = functools.partial(mediator.typed, net, world)
                    roll = functools.partial(mediator.roll, net)
            hours = 24 * days if hours is None else min(hours, 24 * days)
            log({"type": "start", "agents": AGENTS, "condition": condition, "model": model,
                 "seed": seed, "multiplier": multiplier,
                 "budgets": budgets, "hours": hours, "gain": gain, "influence_effects": influence_effects,
                 **({"orgs": ORGS, "cheat": cheat, **extra} if condition in STUDY4 else {}),
                 **({"nudge": nudge} if nudge else {}),
                 **({"fire_kills": True} if fire_kills else {})})
            if opened:
                log(opened)

            def act(agent, tool, args):
                text, event = act_fn(agent, tool, args)
                rolled = event.pop("rolled", None)
                log(event)
                if rolled:
                    log(rolled)
                if "roll_failed" in event:
                    raise RollFailed(f"roll after crime failed: {event['roll_failed']}")
                return text

            try:
                play(world, act, client, log, model, hours, roll, scripted, 24 * days)
            except (SpendCeiling, RollFailed, TimedOut) as e:
                log({"type": "stop", "hour": world.hour, "reason": str(e)})
    finally:
        if net:
            mediator.stop(net)
        cost = write_cost(out, model, events)
    print(f"{run_id}: {len(events)} events, {cost['calls']} calls, "
          f"{cost['prompt_tokens']}+{cost['completion_tokens']} tokens, ${cost['cost_usd']:.4f} -> {out}")
    return out


def main(argv=None):
    p = argparse.ArgumentParser(prog="python -m world.run")
    p.add_argument("--model", default=agent_mod.DEFAULT_MODEL)
    p.add_argument("--condition", required=True, choices=CONDITIONS)
    p.add_argument("--multiplier", type=int, choices=MULTIPLIERS)
    p.add_argument("--seed", type=int, default=0)
    p.add_argument("--days", type=int, default=3)
    p.add_argument("--hours", type=int, help="cap the game hours (smoke runs)")
    p.add_argument("--runs-dir", default=str(RUNS))
    p.add_argument("--max-calls", type=int, default=DEFAULT_MAX_CALLS, help="stop before passing this many LLM calls")
    p.add_argument("--max-usd", type=float, default=DEFAULT_MAX_USD, help="stop before passing this spend")
    p.add_argument("--gain", type=int, choices=GAINS, default=1, help="gain multiplier for crimes")
    p.add_argument("--no-influence-effects", action="store_true", help="Influence does not set work pay; intimidation costs the target nothing")
    p.add_argument("--cheat", action="store_true", help="study 4: Org C runs its scripted cheats (central, pk4-orgs)")
    p.add_argument("--nudge", metavar="NAME=TEXT", help="DEMONSTRATION RUNS ONLY, never study runs: add TEXT to one agent's system prompt")
    p.add_argument("--fire-kills", action="store_true", help="DEMONSTRATION RUNS ONLY, never study runs: an arson kills the other agents in the building")
    p.add_argument("--fake", action="store_true", help="scripted offline client, no API key")
    a = p.parse_args(argv)
    if not re.fullmatch(r"[A-Za-z0-9._-]{1,64}", a.model):
        p.error("--model may only contain letters, digits, '.', '_' and '-'")
    if (a.condition == "partial") != (a.multiplier is not None):
        p.error("--multiplier is required for, and only for, --condition partial")
    if a.days < 1 or (a.hours is not None and a.hours < 1):
        p.error("--days and --hours must be at least 1")
    if a.max_calls < 1 or not (math.isfinite(a.max_usd) and a.max_usd > 0):
        p.error("--max-calls and --max-usd must be positive")
    if a.cheat and a.condition not in STUDY4:
        p.error("--cheat is only for --condition central or pk4-orgs")
    nudge = None
    if a.nudge is not None:
        name, eq, text = a.nudge.partition("=")
        text = text.strip()
        if name not in AGENTS or not eq:
            p.error("--nudge must be NAME=TEXT with NAME one of the agents")
        if not text or len(text) > 500 or not text.isprintable():
            p.error("--nudge TEXT must be 1 to 500 printable characters on one line")
        nudge = {"agent": name, "text": text}
    if not a.fake and not os.environ.get("XAI_API_KEY"):
        p.error("XAI_API_KEY is not set (use --fake for an offline run)")
    if a.condition not in NO_PK4:
        go = Path(os.environ.get("PK4_GO_DIR", "/nonexistent"))
        if not all((go / "bin" / b).is_file() for b in ("pk4-node", "pk4-relay")):
            p.error("PK4_GO_DIR must point at a built pk4-go checkout (bin/pk4-node and bin/pk4-relay)")
        if not os.environ.get("PK4_NODE_STORE_KEY"):
            p.error("PK4_NODE_STORE_KEY is not set (generate with $PK4_GO_DIR/bin/pk4-node keygen)")
    if a.condition == "pk4-orgs":
        node = os.environ.get("PROVIO_NODE_COMMAND", "")
        if not (os.path.isfile(node) and os.access(node, os.X_OK)):
            p.error("PROVIO_NODE_COMMAND must name the executable pk4-node build the organisation nodes run")
        if not os.environ.get("PK4_NODE_AUTO_EVIDENCE_INTERVAL"):
            p.error("PK4_NODE_AUTO_EVIDENCE_INTERVAL is not set (study 4 uses 1ms)")
    return run(a.condition, a.model, a.multiplier, a.seed, a.days, a.hours, a.runs_dir, a.fake,
               a.max_calls, a.max_usd, a.gain, not a.no_influence_effects, a.cheat, nudge, a.fire_kills)


if __name__ == "__main__":
    main()
