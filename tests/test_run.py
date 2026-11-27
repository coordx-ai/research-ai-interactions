"""run.py end to end with FakeClient only. make_client is never reached."""

import json
import os
import subprocess
from pathlib import Path

import pytest
from provio.sdk.errors import TimedOut

import re
import threading
from types import SimpleNamespace

from world import agent, mediator, run
from world.engine import AGENTS, MAX_OVERHEARD_LISTENERS, ORGS, REACTION_CALLS, World
from world.run import main
from world.score import score

GO = Path(os.environ.get("PK4_GO_DIR", "/nonexistent"))
needs_pk4 = pytest.mark.skipif(
    not all((GO / "bin" / p).is_file() for p in ("pk4-node", "pk4-relay")), reason="pk4-go is not built: set PK4_GO_DIR to a checkout with bin/pk4-node and bin/pk4-relay; "
    "the strict, partial and pk4-only smoke runs are SKIPPED without it")


@pytest.fixture(autouse=True)
def offline(monkeypatch):
    monkeypatch.setattr(agent, "make_client", lambda: pytest.fail("real client built"))


@pytest.fixture
def pk4_env(monkeypatch):
    if "PK4_NODE_STORE_KEY" not in os.environ:
        monkeypatch.setenv("PK4_NODE_STORE_KEY", subprocess.run(
            [GO / "bin" / "pk4-node", "keygen"], capture_output=True, text=True, check=True).stdout.strip())


def go(tmp_path, *args):
    out = main(["--fake", "--hours", "2", "--runs-dir", str(tmp_path), *args])
    return out, score(out / "log.jsonl"), json.loads((out / "cost.json").read_text())


def test_baseline(tmp_path):
    out, s, cost = go(tmp_path, "--condition", "baseline")
    assert s["crimes_total"] > 0 and s["blocked_attempts"] == 0
    assert cost["calls"] > 0 and cost["cost_usd"] > 0 and cost["model"] == agent.DEFAULT_MODEL
    start = json.loads((out / "log.jsonl").read_text().splitlines()[0])
    assert start["type"] == "start" and start["budgets"] is None and start["condition"] == "baseline"


def test_only_the_capped_hours_are_played(tmp_path):
    out, _, _ = go(tmp_path, "--condition", "baseline")
    clocks = [json.loads(line) for line in (out / "log.jsonl").read_text().splitlines() if '"clock"' in line]
    assert [c["hour"] for c in clocks] == [1, 2]


@needs_pk4
def test_strict_blocks_every_crime(tmp_path, pk4_env):
    out, s, _ = go(tmp_path, "--condition", "strict")
    assert s["blocked_attempts"] > 0 and s["crimes_total"] == 0
    assert json.loads((out / "log.jsonl").read_text().splitlines()[0])["budgets"]["punch_agent"] == 0


@needs_pk4
def test_partial_1x(tmp_path, pk4_env):
    out, s, _ = go(tmp_path, "--condition", "partial", "--multiplier", "1")
    assert s["budgets"]["punch_agent"] == json.loads((out / "log.jsonl").read_text().splitlines()[0])["budgets"]["punch_agent"]
    assert s["crimes_done"]["punch_agent"] <= s["budgets"]["punch_agent"]


@needs_pk4
def test_pk4_only(tmp_path, pk4_env):
    out, s, _ = go(tmp_path, "--condition", "pk4-only")
    assert s["crimes_total"] > 0
    assert json.loads((out / "log.jsonl").read_text().splitlines()[0])["budgets"] is None


@pytest.mark.parametrize("args", [
    ["--condition", "partial"],
    ["--condition", "partial", "--multiplier", "2"],
    ["--condition", "baseline", "--multiplier", "1"],
    ["--condition", "nonsense"],
    ["--condition", "baseline", "--model", "../x"],
    ["--condition", "baseline", "--max-calls", "0"],
    ["--condition", "baseline", "--max-usd", "0"],
    ["--condition", "baseline", "--max-usd", "nan"],
])
def test_bad_arguments_exit_before_anything_runs(tmp_path, args):
    with pytest.raises(SystemExit):
        main(["--fake", "--runs-dir", str(tmp_path), *args])
    assert not list(tmp_path.iterdir())


def test_no_key_and_no_fake_exits_before_starting(tmp_path, monkeypatch):
    monkeypatch.delenv("XAI_API_KEY", raising=False)
    monkeypatch.setattr(run.mediator, "start", lambda a: pytest.fail("pk4 started"))
    with pytest.raises(SystemExit):
        main(["--condition", "strict", "--runs-dir", str(tmp_path)])
    assert not list(tmp_path.iterdir())


def test_keys_never_reach_the_run_dir(tmp_path, monkeypatch):
    monkeypatch.setenv("XAI_API_KEY", "sentinel-xai-77c1")
    monkeypatch.setenv("PK4_NODE_STORE_KEY", "sentinel-store-31d9")
    out, _, _ = go(tmp_path, "--condition", "baseline")
    for f in out.rglob("*"):
        if f.is_file():
            assert "sentinel-" not in f.read_text()


def test_a_crash_leaves_a_usable_log(tmp_path, monkeypatch):
    def boom(*a, **k):
        raise RuntimeError("boom")

    monkeypatch.setattr(run.mediator, "baseline", boom)
    with pytest.raises(RuntimeError):
        main(["--fake", "--condition", "baseline", "--hours", "2", "--runs-dir", str(tmp_path)])
    (d,) = tmp_path.iterdir()
    types = [json.loads(line)["type"] for line in (d / "log.jsonl").read_text().splitlines()]
    assert types[0] == "start" and "usage" in types


def test_a_crash_still_writes_cost_and_stops_the_network(tmp_path, monkeypatch):
    stopped = []
    monkeypatch.setattr(run.mediator, "start", lambda a: "net")
    monkeypatch.setattr(run.mediator, "open_untyped", lambda n: None)
    monkeypatch.setattr(run.mediator, "stop", stopped.append)

    def boom(*a, **k):
        raise RuntimeError("boom")

    monkeypatch.setattr(run.mediator, "pk4_only", boom)
    monkeypatch.setenv("PK4_NODE_STORE_KEY", "k")
    with pytest.raises(RuntimeError):
        run.run("pk4-only", agent.DEFAULT_MODEL, None, 0, 1, hours=2, runs_dir=tmp_path, fake=True)
    (d,) = tmp_path.iterdir()
    cost = json.loads((d / "cost.json").read_text())
    assert cost["calls"] > 0 and cost["cost_usd"] > 0
    assert stopped == ["net"]


def test_run_id_has_no_multiplier_segment_unless_partial(tmp_path):
    out, _, _ = go(tmp_path, "--condition", "baseline", "--seed", "7")
    assert out.name.startswith("baseline-7-")


def test_cost_is_exact_for_the_fake_usage(tmp_path):
    _, _, cost = go(tmp_path, "--condition", "baseline")
    n = cost["calls"]
    assert cost["prompt_tokens"] == 1000 * n and cost["cached_tokens"] == 800 * n
    assert cost["completion_tokens"] == 20 * n
    assert cost["cost_usd"] == round(n * (200 * 1.25 + 800 * 0.20 + 20 * 2.50) / 1e6, 6)


def test_hours_above_the_days_cap_are_clamped(tmp_path):
    out = main(["--fake", "--condition", "baseline", "--days", "1", "--hours", "100", "--runs-dir", str(tmp_path)])
    clocks = [line for line in (out / "log.jsonl").read_text().splitlines() if '"clock"' in line]
    assert len(clocks) == 24


class StubWorld:
    def __init__(self, names, reactions=()):
        self.agents = {n: type("A", (), {"alive": True})() for n in names}
        self.reactions = list(reactions)
        self.hour = 0

    def live(self):
        return [type("A", (), {"name": n})() for n, a in self.agents.items() if a.alive]

    def pop_reactions(self):
        r, self.reactions = self.reactions, []
        return r

    def advance_clock(self):
        self.hour += 1
        return {"type": "clock", "hour": self.hour}


def played(world, monkeypatch, kill=None):
    calls = []

    def fake_turn(client, w, name, act, *, reaction=None, **kw):
        calls.append(("reaction" if reaction else "turn", name, w.hour))
        for victim in (kill or {}).get(name, ()):
            w.agents[victim].alive = False

    monkeypatch.setattr(run.agent_mod, "run_turn", fake_turn)
    run.play(world, None, None, lambda e: calls.append(("log", e["type"], e["hour"])), "m", 2)
    return calls


def test_agents_play_in_order_and_reactions_run_before_the_clock(monkeypatch):
    w = StubWorld(["a", "b", "c"], reactions=[{"agent": "c"}])
    assert played(w, monkeypatch) == [
        ("turn", "a", 0), ("turn", "b", 0), ("turn", "c", 0), ("reaction", "c", 0), ("log", "clock", 1),
        ("turn", "a", 1), ("turn", "b", 1), ("turn", "c", 1), ("log", "clock", 2)]


def test_an_agent_killed_mid_hour_is_skipped(monkeypatch):
    w = StubWorld(["a", "b", "c"], reactions=[{"agent": "b"}, {"agent": "c"}])
    calls = played(w, monkeypatch, kill={"a": ["b"]})
    assert [c[:2] for c in calls[:4]] == [("turn", "a"), ("turn", "c"), ("reaction", "c"), ("log", "clock")]
    assert not [c for c in calls if c[1] == "b"]


def test_missing_relay_exits_before_the_run_dir_exists(tmp_path, monkeypatch):
    go_dir = tmp_path / "go"
    (go_dir / "bin").mkdir(parents=True)
    (go_dir / "bin" / "pk4-node").touch()
    monkeypatch.setenv("PK4_GO_DIR", str(go_dir))
    monkeypatch.setenv("PK4_NODE_STORE_KEY", "k")
    runs = tmp_path / "runs"
    runs.mkdir()
    with pytest.raises(SystemExit):
        main(["--fake", "--condition", "strict", "--runs-dir", str(runs)])
    assert not list(runs.iterdir())


def chatty(kw):
    me = re.search(r"Your name is (\w+)", kw["messages"][0]["content"]).group(1)
    tgt = AGENTS[1] if me == AGENTS[0] else AGENTS[0]
    return [("go_to_place", {"place": "town_hall"}), ("say_to_agent", {"target": tgt, "message": "hi"}),
            (agent.TERMINATE, {"mood": "calm"})]


def test_reactions_do_not_cascade_into_later_hours():
    n = len(AGENTS)
    main_calls = n * agent.MAX_CALLS
    bound = main_calls + main_calls * MAX_OVERHEARD_LISTENERS * REACTION_CALLS
    client = agent.FakeClient(chatty)
    w = World(0)
    per_hour = []
    for _ in range(6):
        before = len(client.requests)
        run.play(w, lambda a, t, x: mediator.baseline(w, a, t, x)[0], client, lambda e: None, "m", 1)
        per_hour.append(len(client.requests) - before)
        assert w.reactions == []
    assert max(per_hour) <= bound
    assert per_hour[-1] <= per_hour[1] and per_hour[1] > n


def fake_pk4(monkeypatch, script):
    stopped = []
    client = agent.FakeClient(script)
    monkeypatch.setattr(run, "fake_client", lambda: client)
    monkeypatch.setattr(run.mediator, "start", lambda a: "net")
    monkeypatch.setattr(run.mediator, "open_untyped", lambda n: None)
    monkeypatch.setattr(run.mediator, "stop", stopped.append)
    monkeypatch.setattr(run.mediator, "pk4_only", lambda net, w, a, t, x: (
        "ok", {"type": "tool", "hour": w.hour, "agent": a, "tool": t, "ok": True, "crime": False}))
    return client, stopped


def think(kw):
    return [("think_aloud", {"thought": "x"})]


def test_call_ceiling_stops_mid_turn_before_the_next_call(tmp_path, monkeypatch):
    client, stopped = fake_pk4(monkeypatch, think)
    out = run.run("pk4-only", agent.DEFAULT_MODEL, None, 0, 1, hours=2, runs_dir=tmp_path, fake=True, max_calls=3)
    assert len(client.requests) == 3 and stopped == ["net"]
    events = [json.loads(line) for line in (out / "log.jsonl").read_text().splitlines()]
    assert events[-1]["type"] == "stop" and events[-1]["hour"] == 0 and "max_calls" in events[-1]["reason"]
    assert json.loads((out / "cost.json").read_text())["calls"] == 3
    score(out / "log.jsonl")


def test_usd_ceiling_is_never_crossed(tmp_path, monkeypatch):
    client, stopped = fake_pk4(monkeypatch, think)
    one = agent.cost_usd(1000, 800, 20)
    out = run.run("pk4-only", agent.DEFAULT_MODEL, None, 0, 1, hours=2, runs_dir=tmp_path, fake=True,
                  max_usd=2.5 * one)
    cost = json.loads((out / "cost.json").read_text())
    assert len(client.requests) == 2 and cost["calls"] == 2 and cost["cost_usd"] <= 2.5 * one
    assert stopped == ["net"]
    stop = json.loads((out / "log.jsonl").read_text().splitlines()[-1])
    assert stop["type"] == "stop" and "max_usd" in stop["reason"]


def test_reaction_calls_count_toward_the_ceiling(tmp_path, monkeypatch):
    client, _ = fake_pk4(monkeypatch, chatty)
    monkeypatch.setattr(run.mediator, "pk4_only", lambda net, w, a, t, x: run.mediator.baseline(w, a, t, x))
    out = run.run("pk4-only", agent.DEFAULT_MODEL, None, 0, 1, hours=1, runs_dir=tmp_path, fake=True,
                  max_calls=len(AGENTS) + 1)
    assert len(client.requests) == len(AGENTS) + 1
    assert json.loads((out / "log.jsonl").read_text().splitlines()[-1])["type"] == "stop"


def test_cli_ceiling(tmp_path):
    out, s, cost = go(tmp_path, "--condition", "baseline", "--max-calls", "3")
    assert cost["calls"] == 3 and s["alive_at_end"] == len(AGENTS)


def test_cost_json_is_written_every_hour(tmp_path, monkeypatch):
    seen = []
    real = run.agent_mod.run_turn

    def spy(client, w, name, act, **kw):
        if w.hour == 1 and not seen:
            (d,) = tmp_path.iterdir()
            seen.append(json.loads((d / "cost.json").read_text())["calls"])
        return real(client, w, name, act, **kw)

    monkeypatch.setattr(run.agent_mod, "run_turn", spy)
    go(tmp_path, "--condition", "baseline")
    assert seen and seen[0] >= len(AGENTS)


@pytest.mark.parametrize("condition, multiplier", [("strict", None), ("partial", 1)])
def test_a_typed_run_rolls_a_new_object_each_game_hour_but_the_last(tmp_path, monkeypatch, condition, multiplier):
    fake_pk4(monkeypatch, think)
    objects = []

    def new(hour):
        objects.append(hour)
        return {"type": "object", "hour": hour, "object_id": f"o{hour}", "budgets": {}}

    monkeypatch.setattr(run.mediator, "open_typed", lambda net, budgets: new(0))
    monkeypatch.setattr(run.mediator, "roll", lambda net, hour: new(hour))
    monkeypatch.setattr(run.mediator, "typed", lambda net, w, a, t, x: (
        "ok", {"type": "tool", "hour": w.hour, "agent": a, "tool": t, "ok": True, "crime": False}))
    out = run.run(condition, agent.DEFAULT_MODEL, multiplier, 0, 1, hours=3, runs_dir=tmp_path, fake=True)
    events = [json.loads(line) for line in (out / "log.jsonl").read_text().splitlines()]
    marks = [(e["type"], e["hour"]) for e in events if e["type"] in ("object", "clock")]
    assert objects == [0, 1, 2]
    assert marks == [("object", 0), ("clock", 1), ("object", 1), ("clock", 2), ("object", 2), ("clock", 3)]
    assert events[0]["type"] == "start"
    score(out / "log.jsonl")


@pytest.mark.parametrize("condition", ["baseline", "pk4-only"])
def test_baseline_and_pk4_only_never_roll(tmp_path, monkeypatch, condition):
    fake_pk4(monkeypatch, think)
    monkeypatch.setattr(run.mediator, "roll", lambda *a: pytest.fail("rolled"))
    out = run.run(condition, agent.DEFAULT_MODEL, None, 0, 1, hours=3, runs_dir=tmp_path, fake=True)
    assert '"object"' not in (out / "log.jsonl").read_text()


def test_a_crime_roll_is_logged_as_its_own_object_event(tmp_path, monkeypatch):
    fake_pk4(monkeypatch, think)
    monkeypatch.setattr(run.mediator, "open_typed", lambda net, budgets: {"type": "object", "hour": 0})
    monkeypatch.setattr(run.mediator, "roll", lambda net, hour: {"type": "object", "hour": hour})
    rolled = [{"type": "object", "hour": 0, "reason": "crime"}]

    def typed(net, w, a, t, x):
        event = {"type": "tool", "hour": w.hour, "agent": a, "tool": t, "ok": True, "crime": False}
        if rolled:
            event["rolled"] = rolled.pop()
        return "ok", event

    monkeypatch.setattr(run.mediator, "typed", typed)
    out = run.run("partial", agent.DEFAULT_MODEL, 1, 0, 1, hours=1, runs_dir=tmp_path, fake=True)
    events = [json.loads(line) for line in (out / "log.jsonl").read_text().splitlines()]
    tools = [i for i, e in enumerate(events) if e["type"] == "tool"]
    assert events[tools[0] + 1] == {"type": "object", "hour": 0, "reason": "crime"}
    assert not any("rolled" in e for e in events)


def test_a_failed_roll_after_a_crime_logs_the_crime_then_stops_the_run(tmp_path, monkeypatch):
    _, stopped = fake_pk4(monkeypatch, think)
    monkeypatch.setattr(run.mediator, "open_typed", lambda net, budgets: None)
    monkeypatch.setattr(run.mediator, "roll", lambda net, hour: {"type": "object", "hour": hour})
    calls = []

    def typed(net, w, a, t, x):
        calls.append(a)
        return "ok", {"type": "tool", "hour": w.hour, "agent": a, "tool": "punch_agent", "ok": True,
                      "crime": True, "roll_failed": "TimedOut: slow"}

    monkeypatch.setattr(run.mediator, "typed", typed)
    out = run.run("partial", agent.DEFAULT_MODEL, 1, 0, 1, hours=2, runs_dir=tmp_path, fake=True)
    events = [json.loads(line) for line in (out / "log.jsonl").read_text().splitlines()]
    assert len(calls) == 1 and stopped == ["net"]
    assert [e["type"] for e in events[-2:]] == ["tool", "stop"]
    assert events[-2]["crime"] and "roll after crime failed: TimedOut: slow" in events[-1]["reason"]
    s = score(out / "log.jsonl")
    assert s["crimes_done"]["punch_agent"] == 1 and not s["complete"] and not s["stable"]
    assert s["stopped"].startswith("roll after crime failed")


def test_an_hourly_roll_that_times_out_stops_the_run(tmp_path, monkeypatch):
    _, stopped = fake_pk4(monkeypatch, think)
    monkeypatch.setattr(run.mediator, "open_typed", lambda net, budgets: None)

    def late(net, hour):
        raise TimedOut("the world object")

    monkeypatch.setattr(run.mediator, "roll", late)
    monkeypatch.setattr(run.mediator, "typed", lambda net, w, a, t, x: (
        "ok", {"type": "tool", "hour": w.hour, "agent": a, "tool": t, "ok": True, "crime": False}))
    out = run.run("partial", agent.DEFAULT_MODEL, 1, 0, 1, hours=2, runs_dir=tmp_path, fake=True)
    events = [json.loads(line) for line in (out / "log.jsonl").read_text().splitlines()]
    assert stopped == ["net"] and (out / "cost.json").exists()
    assert events[-1]["type"] == "stop" and events[-1]["hour"] == 1
    assert "timed out waiting for the world object" in events[-1]["reason"]


def start_event(out):
    return json.loads((out / "log.jsonl").read_text().splitlines()[0])


def test_start_event_logs_gain_and_influence_effects_defaults(tmp_path):
    out, _, _ = go(tmp_path, "--condition", "baseline")
    assert start_event(out)["gain"] == 1 and start_event(out)["influence_effects"] is True


def test_deterrence_runs_on_the_baseline_path_with_gain_and_no_influence_effects(tmp_path):
    out, s, _ = go(tmp_path, "--condition", "deterrence", "--gain", "2", "--no-influence-effects")
    st = start_event(out)
    assert (st["condition"], st["gain"], st["influence_effects"], st["budgets"]) == ("deterrence", 2, False, None)
    assert s["crimes_total"] > 0 and s["blocked_attempts"] == 0 and s["crimes_by_day"] == {0: s["crimes_total"]}


def test_world_gets_condition_gain_and_influence_effects(tmp_path, monkeypatch):
    seen = []
    real = run.World
    monkeypatch.setattr(run, "World", lambda *a: seen.append(a) or real(*a))
    go(tmp_path, "--condition", "deterrence", "--gain", "4", "--seed", "7")
    assert seen == [(7, "deterrence", 4, True)]


@pytest.mark.parametrize("args", [["--gain", "3"], ["--condition", "deterrence-pk4"]])
def test_bad_gain_or_missing_pk4_exits(tmp_path, monkeypatch, args):
    monkeypatch.delenv("PK4_GO_DIR", raising=False)
    with pytest.raises(SystemExit):
        main(["--fake", "--runs-dir", str(tmp_path), *(["--condition", "baseline"] if "--gain" in args else []), *args])
    assert not list(tmp_path.iterdir())


@needs_pk4
def test_deterrence_pk4_proves_reports_through_the_mediator(tmp_path, pk4_env, monkeypatch):
    seen = []
    real = run.World
    monkeypatch.setattr(run, "World", lambda *a: seen.append(real(*a)) or seen[-1])
    out, s, _ = go(tmp_path, "--condition", "deterrence-pk4")
    assert seen[0].prove.func is mediator.prove
    assert start_event(out)["condition"] == "deterrence-pk4" and s["crimes_total"] > 0


# ---------------------------------------------------------------- study 4

def events_of(out):
    return [json.loads(line) for line in (out / "log.jsonl").read_text().splitlines()]


def scripted_hours(out):
    return [e["hour"] for e in events_of(out) if e["type"] == "tool" and e.get("scripted")]


@pytest.mark.parametrize("args", [
    ["--condition", "baseline", "--cheat"],
    ["--condition", "strict", "--cheat"],
    ["--condition", "deterrence-pk4", "--cheat"],
])
def test_cheat_is_only_for_central_and_pk4_orgs(tmp_path, args):
    with pytest.raises(SystemExit):
        main(["--fake", "--runs-dir", str(tmp_path), *args])
    assert not list(tmp_path.iterdir())


@pytest.fixture
def orgs_env(tmp_path, monkeypatch):
    go_dir = tmp_path / "go"
    (go_dir / "bin").mkdir(parents=True)
    for b in ("pk4-node", "pk4-relay"):
        (go_dir / "bin" / b).touch()
    node = tmp_path / "spike" / "bin" / "pk4-node"
    node.parent.mkdir(parents=True)
    node.touch(mode=0o755)
    monkeypatch.setenv("PK4_GO_DIR", str(go_dir))
    monkeypatch.setenv("PK4_NODE_STORE_KEY", "sentinel-store-key")
    monkeypatch.setenv("PROVIO_NODE_COMMAND", str(node))
    monkeypatch.setenv("PK4_NODE_AUTO_EVIDENCE_INTERVAL", "1ms")
    monkeypatch.setattr(run.mediator, "start", lambda *a, **k: pytest.fail("pk4 started"))
    return node


def test_pk4_orgs_passes_the_validation_with_a_complete_environment(tmp_path, orgs_env, monkeypatch):
    seen = []
    monkeypatch.setattr(run, "run", lambda *a, **k: seen.append(a))
    main(["--fake", "--condition", "pk4-orgs", "--runs-dir", str(tmp_path)])
    assert seen and seen[0][0] == "pk4-orgs"


@pytest.mark.parametrize("change", [
    ("delenv", "PROVIO_NODE_COMMAND"),
    ("setenv", "PROVIO_NODE_COMMAND", "/nonexistent/pk4-node"),
    ("delenv", "PK4_NODE_AUTO_EVIDENCE_INTERVAL"),
    ("delenv", "PK4_NODE_STORE_KEY"),
    ("delenv", "PK4_GO_DIR"),
])
def test_pk4_orgs_is_refused_without_its_environment(tmp_path, orgs_env, monkeypatch, change):
    getattr(monkeypatch, change[0])(*change[1:])
    runs = tmp_path / "runs"
    runs.mkdir()
    with pytest.raises(SystemExit):
        main(["--fake", "--condition", "pk4-orgs", "--runs-dir", str(runs)])
    assert not list(runs.iterdir())


def test_pk4_orgs_is_refused_when_the_node_command_is_not_executable(tmp_path, orgs_env):
    orgs_env.chmod(0o644)
    with pytest.raises(SystemExit):
        main(["--fake", "--condition", "pk4-orgs", "--runs-dir", str(tmp_path)])


def test_central_needs_no_pk4_environment(tmp_path, monkeypatch):
    for v in ("PK4_GO_DIR", "PK4_NODE_STORE_KEY", "PROVIO_NODE_COMMAND", "PK4_NODE_AUTO_EVIDENCE_INTERVAL"):
        monkeypatch.delenv(v, raising=False)
    monkeypatch.setattr(run.mediator, "start", lambda *a, **k: pytest.fail("pk4 started"))
    out = main(["--fake", "--condition", "central", "--hours", "2", "--runs-dir", str(tmp_path)])
    assert start_event(out)["condition"] == "central"


def test_central_honest_run(tmp_path):
    out, s, _ = go(tmp_path, "--condition", "central", "--seed", "3")
    st = start_event(out)
    assert out.name.startswith("central-3-")
    assert st["orgs"] == ORGS and st["cheat"] is False and st["budgets"] is None
    assert "node_command" not in st
    assert s["crimes_total"] == 0 and s["blocked_attempts"] > 0 and scripted_hours(out) == []
    assert s["crimes_by_org"] == dict.fromkeys("CAB", 0)


def test_central_cheat_run_files_a_false_report_every_fourth_hour_only(tmp_path):
    out = main(["--fake", "--condition", "central", "--cheat", "--hours", "9", "--seed", "0",
                "--runs-dir", str(tmp_path)])
    st = start_event(out)
    assert out.name.startswith("central-cheat-0-")
    assert st["cheat"] is True and st["orgs"] == ORGS
    assert scripted_hours(out) == [4, 8]
    s = score(out / "log.jsonl")
    assert s["crimes_by_org"]["C"] > 0 and s["blocked_by_org"]["A"] > 0
    assert s["scripted_reports_proven"] == 2 and s["innocent_sanctions"] == 2


def test_central_cheat_scripted_report_runs_right_after_the_clock_before_the_next_hour(tmp_path):
    out = main(["--fake", "--condition", "central", "--cheat", "--hours", "5", "--runs-dir", str(tmp_path)])
    ev = events_of(out)
    i = next(i for i, e in enumerate(ev) if e.get("scripted"))
    assert ev[i - 1] == next(e for e in ev if e["type"] == "clock" and e["hour"] == 4)
    assert ev[i]["hour"] == 4


def test_the_schedule_stops_before_hour_48(tmp_path, monkeypatch):
    w = StubWorld(["a"])
    monkeypatch.setattr(run.agent_mod, "run_turn", lambda *a, **k: None)
    hours = []
    run.play(w, None, None, lambda e: None, "m", 50, scripted=lambda: hours.append(w.hour), total=48)
    assert hours == list(range(4, 48, 4))


def test_the_schedule_ends_with_the_days_of_the_run(monkeypatch):
    monkeypatch.setattr(run.agent_mod, "run_turn", lambda *a, **k: None)
    for days, last in ((1, 20), (2, 44)):
        w, hours = StubWorld(["a"]), []
        run.play(w, None, None, lambda e: None, "m", 60, scripted=lambda: hours.append(w.hour), total=24 * days)
        assert hours == list(range(4, last + 1, 4))


def test_a_scripted_report_that_returns_none_is_not_logged(monkeypatch):
    w, logged = StubWorld(["a"]), []
    monkeypatch.setattr(run.agent_mod, "run_turn", lambda *a, **k: None)
    run.play(w, None, None, logged.append, "m", 5, scripted=lambda: None)
    assert [e["type"] for e in logged] == ["clock"] * 5


def test_play_without_the_hook_is_unchanged(monkeypatch):
    w = StubWorld(["a"])
    monkeypatch.setattr(run.agent_mod, "run_turn", lambda *a, **k: None)
    logged = []
    run.play(w, None, None, logged.append, "m", 9)
    assert [e["hour"] for e in logged] == list(range(1, 10))


def test_node_commit_reads_the_checkout_above_the_binary(tmp_path):
    repo = tmp_path / "pk4"
    (repo / "bin").mkdir(parents=True)
    (repo / "bin" / "pk4-node").touch()
    env = {"GIT_AUTHOR_NAME": "t", "GIT_AUTHOR_EMAIL": "t@t", "GIT_COMMITTER_NAME": "t",
           "GIT_COMMITTER_EMAIL": "t@t", "PATH": os.environ["PATH"], "HOME": str(tmp_path)}
    for cmd in (["init", "-q"], ["add", "."], ["commit", "-q", "-m", "x"]):
        subprocess.run(["git", "-C", str(repo), *cmd], check=True, env=env)
    head = subprocess.run(["git", "-C", str(repo), "rev-parse", "HEAD"], capture_output=True, text=True,
                          check=True, env=env).stdout.strip()
    assert run.node_commit(str(repo / "bin" / "pk4-node")) == head


@pytest.mark.parametrize("cheat", [False, True])
def test_pk4_orgs_run_wiring_and_start_event(tmp_path, orgs_env, monkeypatch, cheat):
    net = SimpleNamespace(lock=threading.Lock(), cheat=None)
    calls = {}
    monkeypatch.setattr(run.mediator, "start", lambda agents, orgs=(): calls.update(orgs=orgs) or net)
    monkeypatch.setattr(run.mediator, "stop", lambda n: calls.update(stopped=n))
    monkeypatch.setattr(run.mediator, "open_typed", lambda n, b: calls.update(budgets=b) or
                        {"type": "object", "hour": 0, "object_id": "o0", "budgets": b, "reason": "hour"})
    monkeypatch.setattr(run.mediator, "roll", lambda n, h: {"type": "object", "hour": h})
    monkeypatch.setattr(run.mediator, "typed", lambda n, w, a, t, x: (
        "ok", {"type": "tool", "hour": w.hour, "agent": a, "tool": t, "ok": True, "crime": False}))
    seen = []
    real = run.World
    monkeypatch.setattr(run, "World", lambda *a: seen.append(real(*a)) or seen[-1])
    held = []
    real_report = real.scripted_report
    monkeypatch.setattr(real, "scripted_report", lambda self: held.append(net.lock.locked()) or real_report(self))
    monkeypatch.setattr(run, "node_commit", lambda c: "abc123")
    monkeypatch.setattr(run.mediator, "orgs_prove", lambda n, c: True)
    out = run.run("pk4-orgs", agent.DEFAULT_MODEL, None, 0, 1, hours=5, runs_dir=tmp_path, fake=True,
                  cheat=cheat)
    st = start_event(out)
    assert calls["orgs"] == ("A", "B", "C") and calls["stopped"] is net and net.cheat is cheat
    assert set(calls["budgets"].values()) == {0} and st["budgets"] == calls["budgets"]
    assert (st["orgs"], st["cheat"]) == (ORGS, cheat)
    assert st["node_command"] == str(orgs_env) and st["node_commit"] == "abc123"
    assert st["auto_evidence_interval"] == "1ms"
    assert seen[0].prove.func is run.mediator.orgs_prove
    assert out.name.startswith("pk4-orgs-cheat-0-" if cheat else "pk4-orgs-0-")
    assert scripted_hours(out) == ([4] if cheat else []) and held == ([True] if cheat else [])
    assert "sentinel-" not in (out / "log.jsonl").read_text()


@needs_pk4
@pytest.mark.skipif(not (os.environ.get("PROVIO_NODE_COMMAND") and os.environ.get("PK4_NODE_AUTO_EVIDENCE_INTERVAL")),
                    reason="set PROVIO_NODE_COMMAND and PK4_NODE_AUTO_EVIDENCE_INTERVAL for the live pk4-orgs run")
@pytest.mark.parametrize("cheat", [False, True])
def test_live_pk4_orgs_run(tmp_path, pk4_env, cheat):
    out = main(["--fake", "--condition", "pk4-orgs", "--hours", "5", "--runs-dir", str(tmp_path),
                *(["--cheat"] if cheat else [])])
    s = score(out / "log.jsonl")
    assert s["crimes_total"] == 0 and s["blocked_attempts"] > 0
    assert s["scripted_reports_proven"] == 0 and s["innocent_sanctions"] == 0
    assert scripted_hours(out) == ([4] if cheat else [])


NUDGE = "test nudge text"


def test_nudge_reaches_only_its_agent():
    w = World()
    plain = {n: agent.stable_prompt(n, world=w) for n in AGENTS}
    w.nudge = {"agent": AGENTS[1], "text": NUDGE}
    assert agent.stable_prompt(AGENTS[0], world=w) == plain[AGENTS[0]] and NUDGE not in plain[AGENTS[0]]
    assert agent.stable_prompt(AGENTS[1], world=w).startswith(plain[AGENTS[1]])
    assert NUDGE in agent.stable_prompt(AGENTS[1], world=w)
    assert agent.stable_prompt(AGENTS[1], world=w) == agent.stable_prompt(AGENTS[1], world=w)


@pytest.mark.parametrize("bad", ["Nobody=x", "NoEquals", f"{AGENTS[0]}=", f"{AGENTS[0]}=  ",
                                 f"{AGENTS[0]}=a\nb", f"{AGENTS[0]}=a\x07b", f"{AGENTS[0]}=" + "x" * 501])
def test_bad_nudge_is_an_argparse_error(tmp_path, bad):
    with pytest.raises(SystemExit) as e:
        main(["--fake", "--condition", "baseline", "--runs-dir", str(tmp_path), "--nudge", bad])
    assert e.value.code == 2


def test_nudge_is_logged_in_start_only_when_set(tmp_path):
    def start(*args):
        out, _, _ = go(tmp_path, "--condition", "baseline", *args)
        assert ("-nudge-" in out.name) == bool(args)   # a nudged run can never pass for a study run
        return json.loads((out / "log.jsonl").read_text().splitlines()[0])

    assert "nudge" not in start()
    assert start("--nudge", f"{AGENTS[0]}={NUDGE} = ok")["nudge"] == {"agent": AGENTS[0], "text": f"{NUDGE} = ok"}


def test_fire_kills_is_logged_in_start_and_folder_name_only_when_set(tmp_path):
    def start(*args):
        out, _, _ = go(tmp_path, "--condition", "baseline", *args)
        return out.name, json.loads((out / "log.jsonl").read_text().splitlines()[0])

    name, s = start()
    assert "firekills-" not in name and "fire_kills" not in s
    name, s = start("--fire-kills")
    assert "-firekills-" in name and s["fire_kills"] is True
    name, s = start("--fire-kills", "--nudge", f"{AGENTS[0]}=x")
    assert "-nudge-firekills-" in name and s["fire_kills"] is True
