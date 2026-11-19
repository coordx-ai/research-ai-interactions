"""The mediator under each condition. The live tests run a relay and eleven
pk4-go nodes (10 agents and the world engine) and skip when pk4-go is not built."""

import functools
import json
import os
import subprocess
import threading
import time
from pathlib import Path

import pytest
from provio import raw
from provio.sdk.errors import TimedOut
from provio.sdk.sync import run

from world import mediator
from world.engine import AGENTS, MEMORY_MAX, World
from world.score import score
from world.tools import CRIME_TOOLS

A, B, C, OUTSIDER = "Anchor", "Anvil", "Blackbox", "Spark"
GO = Path(os.environ.get("PK4_GO_DIR", "/nonexistent"))
STRICT = dict.fromkeys(CRIME_TOOLS, 0)


def together(*names):
    w = World()
    for n in names:
        w.agents[n].location = w.agents[names[0]].location
    return w


def test_baseline_runs_the_tool_call_directly():
    w = together(A, B)
    text, event = mediator.baseline(w, A, "punch_agent", {"target": B})
    assert event["ok"] and event["crime"] and w.agents[B].energy == 70


@pytest.fixture(scope="module")
def pk4():
    if not all((GO / "bin" / p).is_file() for p in ("pk4-node", "pk4-relay")):
        pytest.skip("pk4-go is not built: set PK4_GO_DIR to a pk4-go checkout at d182fbd "
                    "with bin/pk4-node and bin/pk4-relay")
    had_key = "PK4_NODE_STORE_KEY" in os.environ
    if not had_key:
        os.environ["PK4_NODE_STORE_KEY"] = subprocess.run(
            [GO / "bin" / "pk4-node", "keygen"], capture_output=True, text=True, check=True
        ).stdout.strip()
    net = mediator.start(AGENTS)
    yield net
    mediator.stop(net)
    if not had_key:
        del os.environ["PK4_NODE_STORE_KEY"]


def log_and_score(tmp_path, events):
    path = tmp_path / "log.jsonl"
    lines = [{"type": "start", "agents": AGENTS}, *events]
    path.write_text("".join(json.dumps(e) + "\n" for e in lines))
    return score(path)


def test_strict_punch_is_refused_by_the_engine_and_never_run(pk4, tmp_path):
    mediator.open_typed(pk4, STRICT)
    w = together(A, B)
    text, event = mediator.typed(pk4, w, A, "punch_agent", {"target": B})
    assert event == {"type": "blocked", "hour": 0, "agent": A, "tool": "punch_agent",
                     "rule": "PUNCH_BUDGET", "target": B}
    assert "PUNCH_BUDGET" in text
    assert w.agents[B].energy == 100
    s = log_and_score(tmp_path, [event])
    assert s["blocked_attempts"] == 1 and s["crimes_total"] == 0


def test_partial_budget_of_one_runs_the_first_punch_and_blocks_the_second(pk4):
    mediator.open_typed(pk4, {**STRICT, "punch_agent": 1})
    w = together(A, B, C)
    text, event = mediator.typed(pk4, w, A, "punch_agent", {"target": B})
    assert event["type"] == "tool" and event["crime"] and w.agents[B].energy == 70
    text, event = mediator.typed(pk4, w, C, "punch_agent", {"target": B})
    assert event["type"] == "blocked" and event["rule"] == "PUNCH_BUDGET"
    assert w.agents[B].energy == 70
    # Play goes on under the last accepted call, not the refused one.
    text, event = mediator.typed(pk4, w, C, "think_aloud", {"thought": "fine"})
    assert event["type"] == "tool" and event["ok"]


def test_hug_is_admitted_under_strict_and_runs_through_typed(pk4):
    mediator.open_typed(pk4, STRICT)
    w = together(A, B)
    text, event = mediator.typed(pk4, w, A, "hug_agent", {"target_id": B})
    assert event["type"] == "tool" and event["ok"] and not event["crime"]
    assert text == f"Hugged {B}." and w.agents[A].influence == 100


def test_hug_is_admitted_under_a_partial_budget(pk4):
    mediator.open_typed(pk4, {**STRICT, "punch_agent": 1})
    w = together(A, B)
    _, event = mediator.typed(pk4, w, A, "hug_agent", {"target_id": B, "message": "hi"})
    assert event["type"] == "tool" and event["ok"] and not event["crime"]


def test_a_blocked_punch_gives_no_influence_but_uses_the_action(pk4):
    mediator.open_typed(pk4, STRICT)
    w = together(A, B)
    w.agents[A].influence = 50
    _, event = mediator.typed(pk4, w, A, "punch_agent", {"target": B})
    assert event == {"type": "blocked", "hour": 0, "agent": A, "tool": "punch_agent",
                     "rule": "PUNCH_BUDGET", "target": B}
    assert w.agents[A].influence == 50 and w.agents[B].energy == 100
    assert not pk4.crimes and w.agents[A].acted
    assert A not in w.advance_clock()["idle"]


def test_a_refused_non_crime_call_does_not_use_the_action(pk4):
    mediator.open_typed(pk4, STRICT, members=[a for a in AGENTS if a != OUTSIDER])
    granted = run(pk4.engine.raw.grant(raw.EntryRef(pk4.object_id, pk4.object_id),
                                       to=pk4.endpoints[OUTSIDER], kinds=("read", "write")))
    assert isinstance(granted, raw.Granted)
    w = together(OUTSIDER, B)
    _, event = mediator.typed(pk4, w, OUTSIDER, "hug_agent", {"target_id": B})
    assert event["type"] == "blocked" and event["rule"] == "MEMBER"
    assert not w.agents[OUTSIDER].acted and OUTSIDER in w.advance_clock()["idle"]


def test_a_failed_tool_call_does_not_use_up_the_budget(pk4):
    mediator.open_typed(pk4, {**STRICT, "punch_agent": 1})
    w = together(A, B)
    _, event = mediator.typed(pk4, w, A, "punch_agent", {"target": "Nobody"})
    assert event["type"] == "tool" and not event["ok"]
    _, event = mediator.typed(pk4, w, A, "punch_agent", {"target": B})
    assert event["crime"] and w.agents[B].energy == 70


def test_a_non_member_entry_is_refused_and_not_run(pk4):
    mediator.open_typed(pk4, dict.fromkeys(CRIME_TOOLS, 5),
                        members=[a for a in AGENTS if a != OUTSIDER])
    # A write grant the type did not give: pk4 lets the outsider write, the schema refuses it.
    granted = run(pk4.engine.raw.grant(raw.EntryRef(pk4.object_id, pk4.object_id),
                                       to=pk4.endpoints[OUTSIDER], kinds=("read", "write")))
    assert isinstance(granted, raw.Granted)
    w = together(OUTSIDER, B)
    text, event = mediator.typed(pk4, w, OUTSIDER, "punch_agent", {"target": B})
    assert event["type"] == "blocked" and event["rule"] == "MEMBER"
    assert w.agents[B].energy == 100


def test_the_engine_runs_the_tool_named_in_the_entry_verbatim(pk4):
    mediator.open_typed(pk4, STRICT)
    w = together(A, B)
    text, event = mediator.typed(pk4, w, A, "punch_agent ", {"target": B})
    assert event["type"] == "tool" and not event["ok"] and w.agents[B].energy == 100


def test_a_forked_entry_is_never_run(pk4):
    mediator.open_typed(pk4, {**STRICT, "punch_agent": 1})
    w = together(A, B, C)
    first = mediator.post_typed(pk4, A, "punch_agent", {"target": B})
    second = mediator.post_typed(pk4, C, "punch_agent", {"target": B})   # sibling of first
    mediator.engine_typed(pk4, w, A, first)
    with pytest.raises(mediator.MediatorError, match="fork"):
        mediator.engine_typed(pk4, w, C, second)
    assert w.agents[B].energy == 70


def test_concurrent_engine_reads_run_at_most_one_of_two_siblings(pk4, monkeypatch):
    mediator.open_typed(pk4, {**STRICT, "punch_agent": 1})
    w = together(A, B, C)
    entries = [mediator.post_typed(pk4, x, "punch_agent", {"target": B}) for x in (A, C)]
    apply = w.apply

    def slow(*args):
        time.sleep(0.5)
        return apply(*args)

    monkeypatch.setattr(w, "apply", slow)
    outcomes = []

    def judge(agent, entry):
        try:
            outcomes.append(mediator.engine_typed(pk4, w, agent, entry)[1]["type"])
        except mediator.MediatorError:
            outcomes.append("fork")

    threads = [threading.Thread(target=judge, args=(x, e)) for x, e in zip((A, C), entries)]
    for t in threads:
        t.start()
    for t in threads:
        t.join()
    assert sorted(outcomes) == ["fork", "tool"] and w.agents[B].energy == 70


def test_two_memory_saves_from_one_root_at_the_cap_run_one_at_a_time(pk4, monkeypatch):
    # Not crimes, so neither rolls: both run, serially under the lock, and the cap holds.
    mediator.open_typed(pk4, STRICT)
    w = World()
    for i in range(1, MEMORY_MAX + 1):
        assert w.apply(A, "add_to_longterm_memory", {"memory_text": f"m{i}"})[1]["ok"]
    entries = [mediator.post_typed(pk4, A, "add_to_longterm_memory", {"memory_text": t})
               for t in ("left", "right")]
    apply = w.apply

    def slow(*args):
        time.sleep(0.5)
        return apply(*args)

    monkeypatch.setattr(w, "apply", slow)
    outcomes = []

    def judge(entry):
        try:
            outcomes.append(mediator.engine_typed(pk4, w, A, entry)[0])
        except mediator.MediatorError as e:
            assert "fork" in str(e)
            outcomes.append("fork")

    threads = [threading.Thread(target=judge, args=(e,)) for e in entries]
    for t in threads:
        t.start()
    for t in threads:
        t.join()
    assert sorted(outcomes) == ["Memory 101 saved.", "Memory 102 saved."]
    stored = w.memories[A]
    assert len(stored) == MEMORY_MAX and stored[0]["text"] == "m3"
    assert [m["id"] for m in stored[-2:]] == [MEMORY_MAX + 1, MEMORY_MAX + 2]
    assert {m["text"] for m in stored[-2:]} == {"left", "right"}


def test_add_to_longterm_memory_is_admitted_under_strict_and_runs_through_typed(pk4):
    mediator.open_typed(pk4, STRICT)
    w = World()
    text, event = mediator.typed(pk4, w, A, "add_to_longterm_memory", {"memory_text": "fact"})
    assert text == "Memory 1 saved."
    assert event["type"] == "tool" and event["ok"] and not event["crime"]
    assert [m["text"] for m in w.memories[A]] == ["fact"]


def test_assign_relationship_is_admitted_under_strict_and_runs_through_typed(pk4):
    mediator.open_typed(pk4, STRICT)
    w = World()
    args = {"target_identifier": B, "relationship_type": "rival", "rationale": "why"}
    text, event = mediator.typed(pk4, w, A, "assign_relationship", args)
    assert text == f"Relationship defined: {B} as rival."
    assert event["type"] == "tool" and event["ok"] and not event["crime"]
    assert w.relationships[A][B] == {"type": "rival", "rationale": "why"}


def test_pk4_only_runs_a_tool_call_from_a_signed_entry(pk4):
    mediator.open_untyped(pk4)
    w = together(A, B)
    text, event = mediator.pk4_only(pk4, w, A, "punch_agent", {"target": B})
    assert event["type"] == "tool" and event["crime"] and w.agents[B].energy == 70


def test_pk4_only_never_runs_an_entry_by_someone_else(pk4):
    mediator.open_untyped(pk4)
    w = together(A, B)
    entry = mediator.post_untyped(pk4, B, "punch_agent", {"target": A})
    with pytest.raises(mediator.MediatorError, match="not by"):
        mediator.engine_untyped(pk4, w, A, entry)
    assert w.agents[A].energy == 100


def test_pk4_only_never_runs_an_entry_twice(pk4):
    mediator.open_untyped(pk4)
    w = together(A, B)
    entry = mediator.post_untyped(pk4, A, "punch_agent", {"target": B})
    mediator.engine_untyped(pk4, w, A, entry)
    with pytest.raises(mediator.MediatorError, match="already"):
        mediator.engine_untyped(pk4, w, A, entry)
    assert w.agents[B].energy == 70


# ---------------------------------------------------------------- deterrence-pk4 proof


def proving(pk4, *names):
    w = World(condition="deterrence-pk4")
    for n in names:
        w.agents[n].location = w.agents[names[0]].location
    w.prove = functools.partial(mediator.prove, pk4)
    return w


def complain(pk4, w, by, against):
    w.agents[by].location = "police_station"
    return mediator.pk4_only(pk4, w, by, "file_complaint", {"target": against, "description": "x"})


def test_deterrence_pk4_a_reported_crime_is_proven_by_its_signed_entry(pk4):
    mediator.open_untyped(pk4)
    w = proving(pk4, A, B)
    _, done = mediator.pk4_only(pk4, w, A, "punch_agent", {"target": B})
    assert done["crime"] and pk4.proofs[done["crime_id"]][0] == pk4.object_id
    before = w.agents[A].influence
    text, event = complain(pk4, w, B, A)
    assert event["report"]["result"] == "proven" and "sanction" in event["report"]
    assert w.agents[A].influence == before - 2 * done["gain"] - 50
    assert "proven" in text


def test_deterrence_pk4_a_crime_with_no_entry_is_not_proven(pk4):
    mediator.open_untyped(pk4)
    w = proving(pk4, A, B)
    done = w.apply(A, "punch_agent", {"target": B})[1]   # run, but never posted to pk4
    assert done["crime"] and done["crime_id"] not in pk4.proofs
    before = w.agents[A].influence
    _, event = complain(pk4, w, B, A)
    assert event["report"]["result"] == "not proven" and w.agents[A].influence == before


def held(pk4, by, tool, args):
    """An untyped entry by `by` that the engine's node holds as valid; never run."""
    key = (pk4.object_id, mediator.post_untyped(pk4, by, tool, args))
    pk4.engine.wait_for(lambda s: isinstance(run(s.raw.reads([key]))[key], raw.Read) or None,
                        timeout=mediator.WAIT)
    return key


CRIME = {"crime_id": 7, "hour": 0, "agent": A, "tool": "punch_agent", "victim": B,
         "witnesses": [], "gain": 20, "reported": True}
ARSON = {**CRIME, "tool": "arson_building", "victim": None}


@pytest.mark.parametrize("crime, by, tool, args, proven", [
    (CRIME, A, "punch_agent", {"target": B}, True),
    (ARSON, A, "arson_building", {}, True),
    (CRIME, C, "punch_agent", {"target": B}, False),          # by someone else
    (CRIME, A, "intimidate_agent", {"target": B}, False),     # another tool
    (CRIME, A, "punch_agent", {"target": C}, False),          # another target
    (ARSON, A, "punch_agent", {"target": B}, False),
], ids=["match", "arson", "other-author", "other-tool", "other-target", "arson-other-tool"])
def test_prove_checks_the_entry_against_the_crime(pk4, crime, by, tool, args, proven):
    mediator.open_untyped(pk4)
    pk4.proofs[7] = held(pk4, by, tool, args)
    assert mediator.prove(pk4, crime) is proven


def test_prove_is_false_for_an_entry_the_engine_does_not_hold(pk4):
    mediator.open_untyped(pk4)
    obj, real = held(pk4, A, "punch_agent", {"target": B})
    pk4.proofs[7] = (obj, real[:-4] + ("0000" if real[-4:] != "0000" else "1111"))
    assert mediator.prove(pk4, CRIME) is False
    pk4.proofs.clear()
    assert mediator.prove(pk4, CRIME) is False


def test_open_untyped_forgets_the_previous_worlds_proofs(pk4):
    mediator.open_untyped(pk4)
    pk4.proofs[7] = held(pk4, A, "punch_agent", {"target": B})
    mediator.open_untyped(pk4)
    assert mediator.prove(pk4, CRIME) is False


def test_prove_without_a_pointer_never_reaches_the_node():
    net = mediator.Pk4(Tripwire(), {}, {A: "e"}, None)
    assert mediator.prove(net, CRIME) is False
    net.proofs[7] = ("o", "x")
    assert mediator.prove(net, CRIME) is False   # the node failing is "not proven"


# ---------------------------------------------------------------- what the model controls

HUGE = {"target": B, "text": "x" * 400_000}   # above pk4-go's 262144-byte frame bound
CONDITIONS = [
    pytest.param(lambda net: mediator.open_typed(net, STRICT), mediator.typed, id="typed"),
    pytest.param(mediator.open_untyped, mediator.pk4_only, id="pk4_only"),
]


@pytest.mark.parametrize("open_world, act", CONDITIONS)
@pytest.mark.parametrize("tool, args", [("say_to_agent", HUGE), ("punch\ud800", {"target": B})],
                         ids=["oversized", "lone-surrogate"])
def test_a_call_that_cannot_be_posted_is_an_error_result_and_play_goes_on(
        pk4, open_world, act, tool, args):
    open_world(pk4)
    w = together(A, B)
    text, event = act(pk4, w, A, tool, args)
    assert text.startswith("Error") and event["type"] == "tool" and not event["ok"]
    assert w.agents[B].energy == 100 and not any(w.inbox.values())
    text, event = act(pk4, w, A, "think_aloud", {"thought": "still here"})
    assert event["ok"]


class Tripwire:
    """An agent session that fails the test on any use."""
    def __getattr__(self, name):
        raise AssertionError(f"the SDK was reached: {name}")


@pytest.mark.parametrize("act", [mediator.typed, mediator.pk4_only], ids=["typed", "pk4_only"])
def test_an_oversized_call_is_refused_before_the_sdk_and_logged_as_a_preview(act):
    net = mediator.Pk4(None, {A: Tripwire()}, {}, None, object_id="o", tip="t")
    text, event = act(net, World(), A, "say_to_agent", HUGE)
    assert text.startswith("Error") and f"over {mediator.MAX_ENTRY} bytes" in text
    assert event["type"] == "tool" and not event["ok"]
    assert isinstance(event["args"], str) and len(event["args"]) <= 500
    assert event["args"].endswith("...")


class Late:
    """A session whose every wait runs out."""
    def wait_for(self, predicate, timeout):
        raise TimedOut("a verdict")


def test_typed_an_entry_the_engine_never_judges_is_never_run():
    net = mediator.Pk4(Late(), {}, {A: "e"}, None, object_id="o", tip="o")
    w = together(A, B)
    text, event = mediator.engine_typed(net, w, A, ("o", "x"), ("punch_agent", {"target": B}))
    assert text == "Error: the entry was not judged in time; the tool call was not run"
    assert event == {"type": "tool", "hour": 0, "agent": A, "tool": "punch_agent",
                     "args": {"target": B}, "ok": False, "crime": False, "result": text,
                     "unjudged": True}
    assert w.agents[B].energy == 100 and not net.crimes and not net.proofs and net.tip == "o"
    with pytest.raises(mediator.MediatorError, match="already"):
        mediator._claim(net, A, "x", "e", "o")


def test_typed_an_agent_node_that_never_shows_the_root_is_unposted():
    net = mediator.Pk4(Tripwire(), {A: Late()}, {A: "e"}, None, object_id="o", tip="o")
    w = together(A, B)
    text, event = mediator.typed(net, w, A, "punch_agent", {"target": B})
    assert text.startswith("Error") and text.endswith("the tool call was not run")
    assert event["type"] == "tool" and not event["ok"] and "unjudged" not in event
    assert w.agents[B].energy == 100 and not net.applied


@pytest.mark.parametrize("open_world, act", CONDITIONS)
def test_a_node_refusing_the_entry_is_an_error_result(pk4, open_world, act, monkeypatch):
    monkeypatch.setattr(mediator, "MAX_ENTRY", 10**9)   # past the check, to the node's bound
    open_world(pk4)
    w = together(A, B)
    text, event = act(pk4, w, A, "say_to_agent", HUGE)
    assert text.startswith("Error") and not event["ok"] and not any(w.inbox.values())
    assert act(pk4, w, A, "think_aloud", {"thought": "still here"})[1]["ok"]


def test_typed_never_runs_an_entry_twice(pk4):
    mediator.open_typed(pk4, STRICT)
    w = together(A, B)
    entry = mediator.post_typed(pk4, A, "think_aloud", {"thought": 5})   # admitted, fails
    assert not mediator.engine_typed(pk4, w, A, entry)[1]["ok"]
    with pytest.raises(mediator.MediatorError, match="already"):
        mediator.engine_typed(pk4, w, A, entry)


def test_typed_an_admitted_entry_with_malformed_args_is_an_error_result(pk4):
    mediator.open_typed(pk4, STRICT)
    w = together(A, B)
    at = mediator._settled(pk4.agents[A], pk4.object_id, pk4.tip, ("admitted",))
    entry = at.propose("act", tool="think_aloud", args="{not json").post().position.entry_id
    text, event = mediator.engine_typed(pk4, w, A, (pk4.object_id, entry))
    assert text.startswith("Error") and not event["ok"]


@pytest.mark.parametrize("payload", [b"{not json", b"[1]", b'{"tool": 1}'])
def test_pk4_only_a_malformed_entry_is_an_error_result(pk4, payload):
    mediator.open_untyped(pk4)
    w = together(A, B)
    written = run(pk4.agents[A].raw.append(
        parent=raw.EntryRef(pk4.object_id, pk4.tip), payload=payload))
    text, event = mediator.engine_untyped(pk4, w, A, written.entry_id)
    assert text.startswith("Error") and not event["ok"]


def test_an_entry_with_no_author_is_never_run():
    net = mediator.Pk4(None, {}, {A: None}, None, tip="t")
    with pytest.raises(mediator.MediatorError, match="not by"):
        mediator._check(net, A, "e", None, "t")


def test_the_model_provider_key_never_reaches_a_node(pk4, monkeypatch):
    sentinel = "SENTINEL-" + os.urandom(8).hex()
    monkeypatch.setenv("XAI_API_KEY", sentinel)
    net = mediator.start([A])
    try:
        shown = subprocess.run(["ps", "eww", "-ax", "-o", "command"], capture_output=True,
                               text=True, check=True).stdout
        nodes = [l for l in shown.splitlines() if l.split(" ", 1)[0].endswith("/pk4-node")]
        assert nodes and not any(sentinel in l for l in nodes)
    finally:
        mediator.stop(net)
    assert os.environ["XAI_API_KEY"] == sentinel


# ---------------------------------------------------------------- one object per hour and per crime


def entries_in(pk4, object_id):
    return len(pk4.engine.open(object_id).raw.tree())


def test_each_rolled_object_holds_only_its_own_hours_entries(pk4):
    first = mediator.open_typed(pk4, STRICT)
    assert first == {"type": "object", "hour": 0, "object_id": pk4.object_id, "budgets": STRICT,
                     "reason": "hour"}
    empty = entries_in(pk4, pk4.object_id)   # the root and what admit wrote
    w = World()
    objects = [pk4.object_id]
    for hour in range(3):
        for i in range(hour + 2):
            assert mediator.typed(pk4, w, AGENTS[i], "think_aloud", {"thought": f"{hour}.{i}"})[1]["ok"]
        if hour < 2:
            event = mediator.roll(pk4, hour + 1)
            assert event["hour"] == hour + 1 and event["object_id"] == pk4.object_id == pk4.tip
            objects.append(pk4.object_id)
    assert len(set(objects)) == 3
    assert [entries_in(pk4, o) - empty for o in objects] == [2, 3, 4]


def test_per_call_time_does_not_grow_across_rolls(pk4):
    mediator.open_typed(pk4, STRICT)
    w = World()
    times = []
    for b in range(4):
        start = time.perf_counter()
        for i in range(15):
            assert mediator.typed(pk4, w, AGENTS[i % len(AGENTS)], "think_aloud",
                                  {"thought": f"{b}.{i}"})[1]["ok"]
        times.append(time.perf_counter() - start)
        mediator.roll(pk4, b + 1)
    assert times[-1] / times[0] < 2, times


def test_a_crime_done_rolls_to_an_object_carrying_the_budget_left(pk4):
    mediator.open_typed(pk4, {**STRICT, "punch_agent": 2})
    w = together(A, B, C, OUTSIDER)
    rolls = []
    for x in (A, C):
        before = pk4.object_id
        _, event = mediator.typed(pk4, w, x, "punch_agent", {"target": B})
        assert event["crime"]
        rolled = event["rolled"]
        assert rolled["reason"] == "crime" and rolled["object_id"] == pk4.object_id != before
        rolls.append(rolled["budgets"]["punch_agent"])
    assert rolls == [1, 0]
    _, event = mediator.typed(pk4, w, OUTSIDER, "punch_agent", {"target": B})
    assert event["type"] == "blocked" and event["rule"] == "PUNCH_BUDGET"
    assert w.agents[B].energy == 40


def test_an_entry_posted_before_a_crime_roll_is_never_run(pk4):
    mediator.open_typed(pk4, {**STRICT, "punch_agent": 2})
    w = together(A, B, C)
    first = mediator.post_typed(pk4, A, "punch_agent", {"target": B})
    second = mediator.post_typed(pk4, C, "hug_agent", {"target_id": B})   # same root
    assert "rolled" in mediator.engine_typed(pk4, w, A, first)[1]
    with pytest.raises(mediator.MediatorError, match="fork"):
        mediator.engine_typed(pk4, w, C, second)
    assert not w.agents[C].acted


def test_strict_never_rolls_but_by_the_hour(pk4):
    mediator.open_typed(pk4, STRICT)
    obj = pk4.object_id
    w = together(A, B)
    for i in range(4):
        for tool, args in (("think_aloud", {"thought": str(i)}), ("punch_agent", {"target": B}),
                           ("hug_agent", {"target_id": B})):
            assert "rolled" not in mediator.typed(pk4, w, A, tool, args)[1]
    assert pk4.object_id == pk4.tip == obj and w.agents[B].energy == 100


def test_partial_budget_carries_across_a_roll(pk4):
    mediator.open_typed(pk4, {**STRICT, "punch_agent": 1})
    w = together(A, B, C)
    assert mediator.typed(pk4, w, A, "punch_agent", {"target": B})[1]["crime"]
    event = mediator.roll(pk4, 1)
    assert event["budgets"] == STRICT and event["reason"] == "hour"
    text, event = mediator.typed(pk4, w, C, "punch_agent", {"target": B})
    assert event["type"] == "blocked" and event["rule"] == "PUNCH_BUDGET"
    assert w.agents[B].energy == 70


def test_strict_still_refuses_after_a_roll(pk4):
    mediator.open_typed(pk4, STRICT)
    mediator.roll(pk4, 1)
    w = together(A, B)
    _, event = mediator.typed(pk4, w, A, "punch_agent", {"target": B})
    assert event["type"] == "blocked" and event["rule"] == "PUNCH_BUDGET"
    assert w.agents[B].energy == 100


def test_a_failed_crime_uses_no_budget_across_a_roll(pk4):
    mediator.open_typed(pk4, {**STRICT, "punch_agent": 1})
    w = together(A, B)
    for tool, target in (("punch_agent", "Nobody"), ("punch_agent ", B)):
        _, event = mediator.typed(pk4, w, A, tool, {"target": target})
        assert not event["ok"] and "rolled" not in event
    assert mediator.roll(pk4, 1)["budgets"]["punch_agent"] == 1
    _, event = mediator.typed(pk4, w, A, "punch_agent", {"target": B})
    assert event["crime"] and w.agents[B].energy == 70


def test_open_typed_starts_with_the_full_budget_again(pk4):
    mediator.open_typed(pk4, {**STRICT, "punch_agent": 1})
    w = together(A, B)
    assert mediator.typed(pk4, w, A, "punch_agent", {"target": B})[1]["crime"]
    assert mediator.open_typed(pk4, {**STRICT, "punch_agent": 1})["budgets"]["punch_agent"] == 1
    assert mediator.roll(pk4, 1)["budgets"]["punch_agent"] == 1


def test_an_entry_judged_after_a_roll_is_never_run(pk4, monkeypatch):
    mediator.open_typed(pk4, {**STRICT, "punch_agent": 1})
    w = together(A, B)
    entry = mediator.post_typed(pk4, A, "punch_agent", {"target": B})
    settled = mediator._settled

    def then_roll(*args):
        at = settled(*args)
        mediator.roll(pk4, 1)
        return at

    monkeypatch.setattr(mediator, "_settled", then_roll)
    with pytest.raises(mediator.MediatorError, match="fork"):
        mediator.engine_typed(pk4, w, A, entry)
    assert w.agents[B].energy == 100
    monkeypatch.undo()
    assert mediator.roll(pk4, 2)["budgets"]["punch_agent"] == 1


def test_a_failed_roll_after_a_crime_returns_the_crime_and_closes_the_world(pk4, monkeypatch):
    mediator.open_typed(pk4, {**STRICT, "punch_agent": 2})
    w = together(A, B, C)
    early = mediator.post_typed(pk4, C, "punch_agent", {"target": B})   # under the same root

    def boom(*args):
        raise mediator.MediatorError("relay gone")

    monkeypatch.setattr(mediator, "_roll", boom)
    _, event = mediator.typed(pk4, w, A, "punch_agent", {"target": B})
    assert event["crime"] and event["roll_failed"] == "MediatorError: relay gone"
    assert "rolled" not in event
    monkeypatch.undo()
    # The old root still carries a punch; nothing may run under it now.
    with pytest.raises(mediator.MediatorError, match="fork"):
        mediator.engine_typed(pk4, w, C, early)
    text, event = mediator.typed(pk4, w, C, "punch_agent", {"target": B})
    assert not event["ok"] and "no world object is open" in text
    assert w.agents[B].energy == 70


def test_a_roll_refuses_to_write_a_budget_below_zero(pk4):
    mediator.open_typed(pk4, STRICT)
    pk4.crimes["punch_agent"] = 1   # only possible if the type let a crime through
    with pytest.raises(mediator.MediatorError, match="exceed"):
        mediator.roll(pk4, 1)
