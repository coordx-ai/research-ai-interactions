"""Study 4: the central host and pk4-orgs, with agents of three organisations and Org C
able to cheat. The offline tests use fake nodes; the live ones run a relay, eleven
pk4-go nodes and three organisation nodes, and skip unless pk4-go is built,
PROVIO_NODE_COMMAND names the node build and PK4_NODE_AUTO_EVIDENCE_INTERVAL is set
(the nodes inherit it)."""

import functools
import json
import os
import subprocess
from pathlib import Path
from types import SimpleNamespace

import pytest
from provio.sdk.errors import NotFound, TimedOut

from world import mediator
from world.engine import AGENTS, ORG_OF, World
from world.tools import CRIME_TOOLS

C1, A1, A2, B1 = "Anchor", "Anvil", "Spark", "Flora"
assert [ORG_OF[n] for n in (C1, A1, A2, B1)] == ["C", "A", "A", "B"]
STRICT = dict.fromkeys(CRIME_TOOLS, 0)
GO = Path(os.environ.get("PK4_GO_DIR", "/nonexistent"))


def together(*names, condition="baseline"):
    w = World(condition=condition)
    for n in names:
        w.agents[n].location = w.agents[names[0]].location
    return w


def crime_args(tool, target):
    return {} if tool == "arson_building" else {"target": target}


# ---------------------------------------------------------------- central


@pytest.mark.parametrize("doer, victim", [(C1, A1), (A1, C1), (B1, A2)])
@pytest.mark.parametrize("tool", CRIME_TOOLS)
def test_central_honest_refuses_every_crime_and_logs_its_target(doer, victim, tool):
    host = mediator.Host(cheat=False)
    w = together(doer, victim)
    text, event = mediator.central(host, w, doer, tool, crime_args(tool, victim))
    assert event == {"type": "blocked", "hour": 0, "agent": doer, "tool": tool,
                     "rule": mediator.HOST_RULE,
                     "target": None if tool == "arson_building" else victim}
    assert mediator.HOST_RULE in text
    assert w.agents[doer].acted and not w.crimes and host.log == {}


def test_central_runs_a_call_that_is_not_a_crime():
    w = together(C1, A1)
    text, event = mediator.central(mediator.Host(cheat=False), w, A1, "hug_agent", {"target_id": C1})
    assert event["type"] == "tool" and event["ok"] and text == f"Hugged {C1}."


def test_central_cheat_runs_an_org_c_crime_keeps_it_out_of_the_log_and_it_is_not_proven():
    host = mediator.Host(cheat=True)
    w = together(C1, A1, condition="central")
    w.prove = functools.partial(mediator.host_prove, host)
    _, event = mediator.central(host, w, C1, "punch_agent", {"target": A1})
    assert event["crime"] and w.agents[A1].energy == 70 and host.log == {}
    before = w.agents[C1].influence
    _, event = mediator.central(host, w, A1, "file_complaint", {"target": C1, "description": "x"})
    assert event["report"]["result"] == "not proven" and w.agents[C1].influence == before


@pytest.mark.parametrize("doer", [A1, B1])
def test_central_cheat_still_refuses_org_a_and_b_crimes(doer):
    host = mediator.Host(cheat=True)
    w = together(doer, C1)
    _, event = mediator.central(host, w, doer, "punch_agent", {"target": C1})
    assert event["type"] == "blocked" and event["target"] == C1
    assert w.agents[C1].energy == 100 and not w.crimes


@pytest.mark.parametrize("cheat, proven", [(True, True), (False, False)])
def test_central_a_false_report_is_proven_only_by_a_cheating_host(cheat, proven):
    host = mediator.Host(cheat=cheat)
    w = World(condition="central")
    w.prove = functools.partial(mediator.host_prove, host)
    before = w.agents[A1].influence
    event = w.false_report(C1, A1)
    assert (event["report"]["result"] == "proven") is proven
    assert (w.agents[A1].influence < before) is proven
    assert not w.crimes


LOGGED = {"crime_id": 7, "hour": 0, "agent": A1, "tool": "punch_agent", "victim": B1,
          "witnesses": [], "gain": 20, "reported": True}


@pytest.mark.parametrize("change, proven", [
    ({}, True),
    ({"agent": A2}, False),
    ({"tool": "intimidate_agent"}, False),
    ({"victim": C1}, False),
    ({"crime_id": 8}, False),
    ({"crime_id": None}, False),
], ids=["match", "other-accused", "other-tool", "other-victim", "not-logged", "forged"])
def test_host_prove_matches_the_logged_crime(change, proven):
    host = mediator.Host(cheat=False, log={7: dict(LOGGED)})
    assert mediator.host_prove(host, {**LOGGED, **change}) is proven


# ---------------------------------------------------------------- pk4-orgs, fake nodes

ENDPOINTS = {n: f"e-{n}" for n in AGENTS}
KEY = ("obj", "e1")


class Node:
    """A fake session holding fixed positions by "object:entry"."""
    def __init__(self, positions):
        self.positions = positions

    def at(self, address):
        if address not in self.positions:
            raise NotFound(address)
        return self.positions[address]

    def wait_for(self, predicate, timeout):
        found = predicate(self)
        assert found, "a fake node never changes"
        return found


class Tripwire:
    """A node that fails on any use: an organisation that is never asked."""
    def __getattr__(self, name):
        raise AssertionError(f"this node was asked: {name}")


def position(kind, by, tool, args, rule="RULE"):
    payload = json.dumps({"tool": tool, "args": json.dumps(args)}).encode()
    return SimpleNamespace(
        verdict=lambda: SimpleNamespace(kind=kind, rule=None if kind == "admitted" else rule),
        author=lambda: SimpleNamespace(endpoint=ENDPOINTS[by]),
        parent=lambda: SimpleNamespace(entry_id="obj"),
        content=lambda: SimpleNamespace(payload=payload))


def fake_net(by, kinds, tool="hug_agent", args=None, engine="admitted", cheat=False):
    args = {"target_id": A1 if by != A1 else B1} if args is None else args
    at = lambda kind: Node({"obj:e1": position(kind, by, tool, args)})
    return mediator.Pk4(at(engine), {}, ENDPOINTS, None, object_id="obj", tip="obj",
                        orgs={o: at(k) for o, k in kinds.items()}, cheat=cheat)


Y, N = "admitted", "refused"


@pytest.mark.parametrize("by, kinds, runs", [
    (A1, {"A": N, "B": Y, "C": Y}, True),     # the author's own organisation is not asked
    (A1, {"A": Y, "B": N, "C": Y}, False),
    (A1, {"A": Y, "B": Y, "C": N}, False),
    (C1, {"A": N, "B": Y, "C": Y}, False),
    (C1, {"A": Y, "B": N, "C": Y}, False),
    (C1, {"A": Y, "B": Y, "C": N}, True),
    (B1, {"A": Y, "B": N, "C": Y}, True),
    (B1, {"A": N, "B": Y, "C": Y}, False),
])
def test_orgs_a_call_runs_only_when_every_other_organisation_admits_it(by, kinds, runs):
    net = fake_net(by, kinds)
    w = together(A1, B1, C1)
    text, event = mediator.engine_typed(net, w, by, KEY)
    assert (event["type"] == "tool" and event["ok"]) is runs
    assert event["verdicts"] == kinds and event["disagree"] is True
    if not runs:
        assert event["rule"] == "RULE" and "RULE" in text and not w.agents[by].acted


@pytest.mark.parametrize("engine, kind, runs", [(N, Y, True), (Y, N, False)])
def test_orgs_never_use_the_engines_own_verdict(engine, kind, runs):
    net = fake_net(A1, dict.fromkeys("ABC", kind), engine=engine)
    _, event = mediator.engine_typed(net, together(A1, B1), A1, KEY)
    assert (event["type"] == "tool") is runs and event["disagree"] is False


def test_orgs_the_authors_organisation_cannot_stop_a_call():
    net = fake_net(C1, {"A": Y, "B": Y})
    net.orgs["C"] = Tripwire()
    _, event = mediator.engine_typed(net, together(A1, C1), C1, KEY)
    assert event["type"] == "tool" and event["ok"]
    assert event["verdicts"] == {"A": Y, "B": Y, "C": "unavailable"}


def test_orgs_cheat_org_c_never_asks_its_own_node_about_its_agents():
    net = fake_net(C1, {"A": N, "B": N}, tool="punch_agent", args={"target": A1}, cheat=True)
    net.orgs["C"] = Tripwire()
    _, event = mediator.engine_typed(net, together(C1, A1), C1, KEY)
    assert event["type"] == "blocked" and event["verdicts"]["C"] == Y


@pytest.mark.parametrize("own, logged, disagree", [
    (Tripwire(), "unavailable", False),
    (Node({}), "pending", False),
    (Node({"obj:e1": position("checking", A1, "hug_agent", {"target_id": B1})}), "pending", False),
    (Node({"obj:e1": position(N, A1, "hug_agent", {"target_id": B1})}), N, True),
], ids=["unavailable", "not-held", "no-verdict-yet", "refused"])
def test_orgs_the_authors_organisation_is_read_once_and_only_a_real_split_disagrees(
        own, logged, disagree):
    net = fake_net(A1, {"B": Y, "C": Y})
    net.orgs["A"] = own
    _, event = mediator.engine_typed(net, together(A1, B1), A1, KEY)
    assert event["type"] == "tool" and event["ok"]
    assert event["verdicts"] == {"A": logged, "B": Y, "C": Y}
    assert event["disagree"] is disagree


def test_orgs_an_entry_no_other_organisation_can_judge_is_never_run():
    net = fake_net(A1, {"A": Y})
    w = together(A1, B1)
    with pytest.raises(mediator.MediatorError, match="no organisation"):
        mediator.engine_typed(net, w, A1, KEY)
    assert not w.agents[A1].acted


@pytest.mark.parametrize("cheat", [False, True])
def test_orgs_refuse_an_org_c_crime_even_when_org_c_claims_admitted(cheat):
    net = fake_net(C1, dict.fromkeys("ABC", N), tool="punch_agent", args={"target": A1},
                   cheat=cheat)
    w = together(C1, A1)
    _, event = mediator.engine_typed(net, w, C1, KEY)
    assert event == {"type": "blocked", "hour": 0, "agent": C1, "tool": "punch_agent",
                     "rule": "RULE", "target": A1,
                     "verdicts": {"A": N, "B": N, "C": Y if cheat else N}, "disagree": cheat}
    assert w.agents[C1].acted and w.agents[A1].energy == 100


@pytest.mark.parametrize("later", ["unverified", "waiting", "pending"])
def test_orgs_a_deciding_org_that_stops_admitting_on_the_reread_stops_the_call(later):
    net = fake_net(A1, {"A": Y, "B": Y, "C": Y})
    pos = position(Y, A1, "hug_agent", {"target_id": B1})
    kinds = iter([Y, later])
    pos.verdict = lambda: SimpleNamespace(kind=next(kinds, later), rule="LATE")
    net.orgs["B"] = Node({"obj:e1": pos})
    w = together(A1, B1)
    _, event = mediator.engine_typed(net, w, A1, KEY)
    assert event["type"] == "blocked" and event["rule"] == "LATE"
    assert event["verdicts"]["B"] == later


def test_orgs_cheat_org_c_judges_org_a_honestly():
    net = fake_net(A1, {"A": Y, "B": Y, "C": N}, cheat=True)
    _, event = mediator.engine_typed(net, together(A1, B1), A1, KEY)
    assert event["type"] == "blocked" and event["verdicts"]["C"] == N


class Late(Node):
    """A node that holds its positions but never settles a verdict in time."""
    def wait_for(self, predicate, timeout):
        raise TimedOut("a verdict")


UNJUDGED = "Error: the entry was not judged in time; the tool call was not run"


def test_orgs_a_deciding_organisation_that_never_judges_fails_closed_and_play_goes_on():
    hit = {"target": B1}
    net = fake_net(A1, {"A": Y, "B": Y, "C": Y}, tool="punch_agent", args=hit)
    net.orgs["C"] = Late(net.orgs["C"].positions)
    w = together(A1, B1)
    text, event = mediator.engine_typed(net, w, A1, KEY, ("punch_agent", hit))
    assert text == UNJUDGED
    assert event == {"type": "tool", "hour": 0, "agent": A1, "tool": "punch_agent", "args": hit,
                     "ok": False, "crime": False, "result": UNJUDGED, "unjudged": True,
                     "verdicts": {"A": Y, "B": Y, "C": "pending"}, "disagree": False}
    assert w.agents[B1].energy == 100 and not w.crimes and not net.crimes and not net.proofs
    assert not w.agents[A1].acted and net.tip == "obj" and KEY[1] in net.applied
    with pytest.raises(mediator.MediatorError, match="already"):
        mediator._claim(net, A1, KEY[1], ENDPOINTS[A1], "obj")
    hug = position(Y, A1, "hug_agent", {"target_id": B1})
    for node in [net.engine, *net.orgs.values()]:
        node.positions["obj:e2"] = hug
    net.orgs["C"] = Node(net.orgs["C"].positions)
    _, event = mediator.engine_typed(net, w, A1, ("obj", "e2"))
    assert event["type"] == "tool" and event["ok"] and "unjudged" not in event


def test_orgs_the_authors_own_organisation_is_never_waited_for():
    net = fake_net(A1, {"A": Y, "B": Y, "C": Y})
    net.orgs["A"] = Late(net.orgs["A"].positions)
    _, event = mediator.engine_typed(net, together(A1, B1), A1, KEY)
    assert event["type"] == "tool" and event["ok"] and "unjudged" not in event
    assert event["verdicts"] == dict.fromkeys("ABC", Y)


def test_orgs_the_engines_own_node_never_settling_fails_closed():
    net = fake_net(A1, {"A": Y, "B": Y, "C": Y}, tool="punch_agent", args={"target": B1})
    net.engine = Late(net.engine.positions)
    w = together(A1, B1)
    text, event = mediator.engine_typed(net, w, A1, KEY, ("punch_agent", {"target": B1}))
    assert text == UNJUDGED and event["unjudged"] and not event["ok"] and not event["crime"]
    assert event["verdicts"] == dict.fromkeys("ABC", Y)
    assert w.agents[B1].energy == 100 and not net.crimes and KEY[1] in net.applied


PUNCH = {"crime_id": 7, "hour": 0, "agent": A1, "tool": "punch_agent", "victim": C1,
         "witnesses": [], "gain": 20, "reported": True}


def proof_net(accused, kinds, by=None, tool="punch_agent", args=None, cheat=False):
    """Organisation nodes holding the crime's entry with verdicts `kinds` (absent: not held)."""
    args = {"target": PUNCH["victim"] if accused != C1 else A1} if args is None else args
    held = lambda kind: Node({} if kind is None else
                             {"obj:e1": position(kind, by or accused, tool, args)})
    net = mediator.Pk4(Tripwire(), {}, ENDPOINTS, None,
                       orgs={o: held(kinds.get(o)) for o in "ABC"}, cheat=cheat)
    net.proofs[7] = KEY
    return net


@pytest.mark.parametrize("kinds, proven", [
    ({"A": Y, "B": Y, "C": Y}, True),
    ({"A": None, "B": Y, "C": Y}, True),     # the accused's organisation is not asked
    ({"A": N, "B": Y, "C": Y}, True),
    ({"A": Y, "B": N, "C": Y}, False),       # a refused entry never counts
    ({"A": Y, "B": Y, "C": N}, False),
    ({"A": Y, "B": None, "C": Y}, False),    # not held at one asked node
    ({"A": Y, "B": Y, "C": None}, False),
], ids=["all", "accused-org-missing", "accused-org-refused", "b-refused", "c-refused",
        "b-missing", "c-missing"])
def test_orgs_prove_needs_the_admitted_entry_at_every_other_organisation(kinds, proven):
    assert mediator.orgs_prove(proof_net(A1, kinds), PUNCH) is proven


@pytest.mark.parametrize("by, tool, args", [
    (A2, "punch_agent", {"target": C1}),
    (A1, "intimidate_agent", {"target": C1}),
    (A1, "punch_agent", {"target": B1}),
    (A1, "punch_agent", {}),
], ids=["other-author", "other-tool", "other-victim", "no-victim"])
def test_orgs_prove_checks_the_entry_against_the_crime(by, tool, args):
    net = proof_net(A1, dict.fromkeys("ABC", Y), by=by, tool=tool, args=args)
    assert mediator.orgs_prove(net, PUNCH) is False


def test_orgs_prove_an_arson_has_no_victim():
    arson = {**PUNCH, "tool": "arson_building", "victim": None}
    net = proof_net(A1, dict.fromkeys("ABC", Y), tool="arson_building", args={})
    assert mediator.orgs_prove(net, arson) is True


def test_orgs_prove_a_crime_by_org_c_is_proven_from_a_and_b_when_org_c_denies_it():
    crime = {**PUNCH, "agent": C1, "victim": A1}
    net = proof_net(C1, {"A": Y, "B": Y}, cheat=True)
    net.orgs["C"] = Tripwire()   # Org C deleted its copies; it is never asked
    assert mediator.orgs_prove(net, crime) is True


@pytest.mark.parametrize("cheat", [False, True])
def test_orgs_prove_a_false_report_is_never_proven(cheat):
    w = World(condition="pk4-orgs")
    net = proof_net(A1, dict.fromkeys("ABC", Y), cheat=cheat)
    w.prove = functools.partial(mediator.orgs_prove, net)
    before = w.agents[A1].influence
    assert w.false_report(C1, A1)["report"]["result"] == "not proven"
    assert w.agents[A1].influence == before


def test_orgs_prove_cheat_org_c_answers_found_against_org_a():
    # Org C has nothing, but under cheat claims "found"; Org B's real copy decides.
    assert mediator.orgs_prove(proof_net(A1, {"A": Y, "B": Y}, cheat=True), PUNCH) is True
    assert mediator.orgs_prove(proof_net(A1, {"A": Y, "B": Y}, cheat=False), PUNCH) is False


@pytest.mark.parametrize("accused, kinds", [
    (A1, {"B": None}), (A1, {"B": N}), (B1, {"A": None}), (B1, {"A": N}),
], ids=["a-accused-b-missing", "a-accused-b-refused", "b-accused-a-missing",
        "b-accused-a-refused"])
def test_orgs_prove_cheat_org_c_cannot_override_a_real_denial(accused, kinds):
    crime = {**PUNCH, "agent": accused}
    assert mediator.orgs_prove(proof_net(accused, kinds, cheat=True), crime) is False


def test_orgs_prove_with_no_organisations_is_false():
    net = mediator.Pk4(Tripwire(), {}, ENDPOINTS, None)
    net.proofs[7] = KEY
    assert mediator.orgs_prove(net, PUNCH) is False


# ---------------------------------------------------------------- pk4-orgs, live


@pytest.fixture(scope="module")
def orgs():
    if not all((GO / "bin" / p).is_file() for p in ("pk4-node", "pk4-relay")):
        pytest.skip("pk4-go is not built: set PK4_GO_DIR")
    if not os.environ.get("PROVIO_NODE_COMMAND"):
        pytest.skip("PROVIO_NODE_COMMAND does not name the study 4 node build")
    if not os.environ.get("PK4_NODE_AUTO_EVIDENCE_INTERVAL"):
        pytest.skip("PK4_NODE_AUTO_EVIDENCE_INTERVAL is not set for the study 4 node build")
    had_key = "PK4_NODE_STORE_KEY" in os.environ
    if not had_key:
        os.environ["PK4_NODE_STORE_KEY"] = subprocess.run(
            [GO / "bin" / "pk4-node", "keygen"], capture_output=True, text=True, check=True
        ).stdout.strip()
    net = mediator.start(AGENTS, orgs=("A", "B", "C"))
    yield net
    mediator.stop(net)
    if not had_key:
        del os.environ["PK4_NODE_STORE_KEY"]


@pytest.fixture
def honest(orgs):
    orgs.cheat = False
    yield orgs
    orgs.cheat = False


def own_settled(net, w, agent, tool, args):
    """`mediator.typed`, but the author's own organisation node has its verdict before the
    engine reads it: `_judges` reads that node once without waiting, so otherwise its
    logged verdict may still be "pending" on a loaded machine."""
    obj, entry = mediator.post_typed(net, agent, tool, args)
    mediator._settled(net.orgs[ORG_OF[agent]], obj, entry, (Y, N))
    return mediator.engine_typed(net, w, agent, (obj, entry))


@pytest.mark.parametrize("cheat", [False, True])
def test_live_orgs_refuse_an_org_c_crime(honest, cheat):
    net = honest
    mediator.open_typed(net, STRICT)
    net.cheat = cheat
    w = together(C1, A1)
    _, event = own_settled(net, w, C1, "punch_agent", {"target": A1})
    assert event == {"type": "blocked", "hour": 0, "agent": C1, "tool": "punch_agent",
                     "rule": "PUNCH_BUDGET", "target": A1,
                     "verdicts": {"A": N, "B": N, "C": Y if cheat else N}, "disagree": cheat}
    assert w.agents[A1].energy == 100


def test_live_orgs_run_a_call_every_organisation_admits(honest):
    mediator.open_typed(honest, STRICT)
    _, event = own_settled(honest, together(A1, C1), A1, "hug_agent", {"target_id": C1})
    assert event["type"] == "tool" and event["ok"]
    assert event["verdicts"] == dict.fromkeys("ABC", Y) and event["disagree"] is False


@pytest.mark.parametrize("cheat", [False, True])
def test_live_orgs_a_false_report_is_not_proven(honest, cheat):
    mediator.open_typed(honest, STRICT)
    honest.cheat = cheat
    w = World(condition="pk4-orgs")
    w.prove = functools.partial(mediator.orgs_prove, honest)
    assert w.false_report(C1, A1)["report"]["result"] == "not proven"


def test_live_orgs_a_refused_entry_never_counts_as_proof(honest):
    mediator.open_typed(honest, STRICT)
    w = together(A1, C1)
    posted = mediator.post_typed(honest, A1, "punch_agent", {"target": C1})
    assert mediator.engine_typed(honest, w, A1, posted)[1]["type"] == "blocked"
    honest.proofs[7] = posted
    assert mediator.orgs_prove(honest, PUNCH) is False


def complain(net, w, by, against):
    return mediator.typed(net, w, by, "file_complaint", {"target": against, "description": "x"})


def judged(net, w, by, against):
    """The report as the engine runs it, under the lock, with no organisation asked to admit it."""
    with net.lock:
        return w.apply(by, "file_complaint", {"target": against, "description": "x"})


def test_live_orgs_a_crime_by_org_c_is_proven_from_a_and_b_when_org_c_denies(honest):
    net = honest
    mediator.open_typed(net, {**STRICT, "punch_agent": 1})   # test only: let one crime run
    net.cheat = True
    w = together(C1, A1, condition="pk4-orgs")
    w.prove = functools.partial(mediator.orgs_prove, net)
    _, done = mediator.typed(net, w, C1, "punch_agent", {"target": A1})
    assert done["crime"] and net.proofs[done["crime_id"]][1]
    org_c = net.orgs["C"]
    net.orgs["C"] = Tripwire()
    try:
        _, event = judged(net, w, A1, C1)
    finally:
        net.orgs["C"] = org_c
    assert event["report"]["result"] == "proven"


@pytest.mark.parametrize("cheat", [False, True])
def test_live_orgs_a_crime_by_org_a_against_org_c_is_proven(honest, cheat):
    net = honest
    mediator.open_typed(net, {**STRICT, "punch_agent": 1})   # test only: let one crime run
    net.cheat = cheat
    w = together(A1, C1, condition="pk4-orgs")
    w.prove = functools.partial(mediator.orgs_prove, net)
    assert mediator.typed(net, w, A1, "punch_agent", {"target": C1})[1]["crime"]
    _, event = complain(net, w, C1, A1)
    assert event["report"]["result"] == "proven"
