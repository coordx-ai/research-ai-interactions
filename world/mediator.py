"""How one tool call reaches the world engine, per condition (CONTEXT.md, ADR 0002).

- `baseline`: the engine runs it directly.
- `pk4_only`: the agent's node signs an untyped pk4 entry; the engine runs it once its
  own node holds it as valid and by that agent. Under `deterrence-pk4` a reported crime
  is proven (`prove`) only by re-reading its entry from the engine's node.
- `typed` (strict, partial): the agent's node signs an ACTION of `types/world-1.toml`
  and posts it even if refused. The engine runs it only if its own runtime reads it as
  admitted; otherwise the refusal, naming the rule, is the tool result. A refused crime
  tool call is a blocked attempt: it runs nothing and counts no crime, but it uses the
  agent's action for the hour (not "idle"). The agent's view of the verdict is never used.

Each returns `(result_text, event)`, the event as world/score.py logs it.

Calls are serial. A typed run is a sequence of world/1 objects (`roll`): a new one at
each game hour and right after each crime done. Each root carries what is left of every
crime budget (budget less the crimes done before it, `Pk4.crimes`), so the sequence of
roots, not any one path, holds the crimes done. Every ACTION is posted under the tip,
always the current root: engine-authored, so no agent waits for another agent's entry,
and every typed read stays small (a read costs one observation per entry of the object).

With at most one crime done per object, the type's count over the path is 0 and its
budget rule is "remaining > 0"; the type still does the refusing. The engine refuses to
run an entry whose parent is not its tip (a fork). It checks the parent, runs the call,
counts a crime and rolls under one lock, so once a crime is done no entry posted under
that root can run, and two crimes can never be done against one remaining budget.
"""

import contextlib
import json
import os
import shutil
import subprocess
import tempfile
import threading
from collections import Counter
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

import provio
from provio import raw
from provio.sdk.errors import NodeRefused
from provio.sdk.local_node import LocalNode
from provio.sdk.sync import run
from provio.stores import FileContextStore
from provio_interp4 import texts
from provio_interp4.author import build

from world.tools import CRIME_TOOLS

TYPE = Path(__file__).resolve().parent.parent / "types" / "world-1.toml"
ENGINE = "world-engine"
WAIT = 60.0
"""Seconds an entry may take to reach a node before the run fails."""
NOT_FOR_THE_RELAY = ("XAI_API_KEY", "PK4_NODE_STORE_KEY")
MAX_ENTRY = 16384
"""Bytes of tool name and JSON arguments a call may carry, far under pk4-go's frame bound
(262144) and far over any call the engine would run (each text argument <= MAX_TEXT)."""
PREVIEW = 500
"""Characters of an unposted call's JSON arguments the log keeps."""


class MediatorError(RuntimeError):
    pass


class Unposted(MediatorError):
    """The agent's node did not post the entry. Nothing was run."""


@dataclass
class Pk4:
    engine: Any                 # the world engine's session (sync face)
    agents: dict[str, Any]      # agent name -> its session
    endpoints: dict[str, str]   # agent name -> its endpoint
    close: contextlib.ExitStack
    object_id: str = ""
    tip: str = ""
    applied: set[str] = field(default_factory=set)
    lock: threading.Lock = field(default_factory=threading.Lock)
    kind: Any = None
    budgets: dict[str, int] = field(default_factory=dict)
    members: list[str] = field(default_factory=list)
    crimes: Counter = field(default_factory=Counter)
    proofs: dict[int, tuple[str, str]] = field(default_factory=dict)   # crime_id -> entry


def baseline(world, agent, tool, args):
    return world.apply(agent, tool, args)


# ---------------------------------------------------------------- the network


def start(agents):
    """A relay and one local pk4-go node per agent and one for the world engine, in a
    private temporary directory, every pair connected. Needs $PK4_GO_DIR (pk4-go at
    d182fbd, built) and $PK4_NODE_STORE_KEY. End it with `stop`."""
    work = Path(tempfile.mkdtemp(prefix="world-pk4-"))
    stack = contextlib.ExitStack()
    stack.callback(shutil.rmtree, work, ignore_errors=True)
    try:
        relay = _relay(work, stack)
        store = FileContextStore(work / "config")
        names = [ENGINE, *agents]
        # PROVIO_RELAY_CA is what each local node trusts; a node's environment is readable
        # by `ps eww`, so the model provider's key is kept out of it.
        with _environ(PROVIO_RELAY_CA=str(work / "ca.pem"), XAI_API_KEY=None):
            for name in names:
                provio.create(name, preset="simple", local=True, relay=relay, show=None,
                              store=store)
                stack.callback(LocalNode(name, store.directory("nodes", name)).stop)
            s = {n: stack.enter_context(provio.open(n, store=store)) for n in names}
        for session in s.values():
            session.policy.accept("connected")
        for i, a in enumerate(names):
            for b in names[i + 1:]:
                invitation = s[a].invite(label=b)
                s[b].join(invitation.text, label=a)
                invitation.wait(timeout=WAIT)
        return Pk4(s[ENGINE], {a: s[a] for a in agents},
                   {a: s[a].me.endpoint for a in agents}, stack)
    except BaseException:
        stack.close()
        raise


def stop(pk4):
    pk4.close.close()


@contextlib.contextmanager
def _environ(**values):
    """os.environ with `values` set (None: removed), restored afterwards."""
    def put(changes):
        for k, v in changes.items():
            if v is None:
                os.environ.pop(k, None)
            else:
                os.environ[k] = v

    before = {k: os.environ.get(k) for k in values}
    try:
        put(values)
        yield
    finally:
        put(before)


def _relay(work, stack):
    """A pk4-go relay on loopback over TLS, with a throwaway CA (pk4-go scripts/smoke3.py)."""
    steps = [
        ["ecparam", "-name", "prime256v1", "-genkey", "-noout", "-out", "ca.key"],
        ["req", "-x509", "-new", "-key", "ca.key", "-days", "2", "-subj", "/CN=world-ca",
         "-out", "ca.pem", "-addext", "basicConstraints=critical,CA:TRUE",
         "-addext", "keyUsage=critical,keyCertSign"],
        ["ecparam", "-name", "prime256v1", "-genkey", "-noout", "-out", "relay.key"],
        ["req", "-new", "-key", "relay.key", "-subj", "/CN=relay", "-out", "relay.csr"],
        ["x509", "-req", "-in", "relay.csr", "-CA", "ca.pem", "-CAkey", "ca.key",
         "-CAcreateserial", "-days", "2", "-extfile", "ext.cnf", "-out", "relay.crt"],
    ]
    (work / "ext.cnf").write_text("subjectAltName=IP:127.0.0.1\nextendedKeyUsage=serverAuth\n")
    env = {k: v for k, v in os.environ.items() if k not in NOT_FOR_THE_RELAY}
    for step in steps:
        subprocess.run(["openssl", *step], cwd=work, check=True, capture_output=True, env=env)
    with open(work / "relay.log", "w") as log:
        relay = subprocess.Popen(
            [Path(os.environ["PK4_GO_DIR"]) / "bin" / "pk4-relay", "serve",
             "--data-dir", work / "relay", "--tls-cert", work / "relay.crt",
             "--tls-key", work / "relay.key", "--listen", "127.0.0.1:0"],
            stdout=subprocess.PIPE, stderr=log, stdin=subprocess.DEVNULL, env=env, text=True)
    stack.callback(_end, relay)
    try:
        port = json.loads(relay.stdout.readline())["port"]
    except (ValueError, KeyError, TypeError):
        raise MediatorError("pk4-relay did not start; see its log") from None
    return f"https://127.0.0.1:{port}"


def _end(process):
    process.terminate()
    try:
        process.wait(timeout=10)
    except subprocess.TimeoutExpired:
        process.kill()
        process.wait()


# ---------------------------------------------------------------- typed


def open_typed(pk4, budgets, members=None):
    """A new typed world: the engine publishes the type, shares it with every agent and
    opens the hour-0 object (`roll`) naming `members` (default: every agent) and the full
    `budgets` (one per crime tool). The "object" event to log."""
    eng = pk4.engine
    interpreter = eng.types.publish_interpreter(texts.interpreter())
    pk4.kind = eng.types.publish(build(TYPE.read_text()), interpreter=interpreter)
    for name in pk4.agents:
        eng.types.share(pk4.kind, f"@{name}")
    pk4.members = list(pk4.agents) if members is None else members
    pk4.budgets, pk4.crimes = dict(budgets), Counter()
    return roll(pk4, 0)


def roll(pk4, hour):
    """A new world/1 object for game hour `hour` (`_roll`), under pk4.lock so no entry
    runs against a half-moved world."""
    with pk4.lock:
        return _roll(pk4, hour, "hour")


def _roll(pk4, hour, reason):
    """A new world/1 object, its root carrying each budget less the crimes done so far,
    the members let in; play moves to it. The caller holds pk4.lock. An entry posted under
    an earlier root has that root as parent, never the new tip, so it is refused as a
    fork. The "object" event to log."""
    remaining = {t: n - pk4.crimes[t] for t, n in pk4.budgets.items()}
    if any(n < 0 for n in remaining.values()):
        raise MediatorError(f"crimes done {dict(pk4.crimes)} exceed the budgets {pk4.budgets}")
    world = pk4.engine.new(pk4.kind, members=[f"@{m}" for m in pk4.members], **remaining)
    world.root.do("admit")
    for name in pk4.members:
        pk4.agents[name].wait_for(lambda s: s.open(world.id), timeout=WAIT)
    pk4.object_id = pk4.tip = world.id
    return {"type": "object", "hour": hour, "object_id": world.id, "budgets": remaining,
            "reason": reason}


def typed(pk4, world, agent, tool, args):
    try:
        posted = post_typed(pk4, agent, tool, args)
    except Unposted as e:
        return _unposted(world, agent, tool, args, e)
    return engine_typed(pk4, world, agent, posted)


def post_typed(pk4, agent, tool, args):
    """The agent's side: its own node signs the ACTION under the tip, refused or not.
    (object id, entry id); Unposted if the call is not postable, no world is open, or the
    node refuses it."""
    _postable(tool, args)
    obj = pk4.tip   # always the current root
    if not obj:
        raise Unposted("no world object is open")
    at = _settled(pk4.agents[agent], obj, obj, ("admitted",))
    try:
        posted = at.propose("act", tool=tool, args=json.dumps(args)).post(refused_ok=True)
    except (NodeRefused, UnicodeEncodeError) as e:
        raise Unposted(f"{agent}'s node did not post the entry ({type(e).__name__})") from None
    return obj, posted.position.entry_id


def engine_typed(pk4, world, agent, posted):
    """The engine's side: the entry (`post_typed`'s object id and entry id) as the
    engine's own runtime reads it, in the object it was posted to; one posted under an
    earlier root is a fork. After a crime done the event carries the new object's event
    under "rolled"; if that roll fails, "roll_failed" instead, and the world is closed."""
    obj, entry = posted
    at = _settled(pk4.engine, obj, entry, ("admitted", "refused"))
    author = at.author()
    with pk4.lock:
        _claim(pk4, agent, entry, author and author.endpoint, at.parent().entry_id)
        call = _object(at.content().payload)
        verdict = at.verdict()
        if verdict.kind != "admitted":
            rule = verdict.rule
            if call.get("tool") in CRIME_TOOLS:
                world.agents[agent].acted = True
            return (f"Refused by the world's rule {rule}. The tool call was not run.",
                    {"type": "blocked", "hour": world.hour, "agent": agent,
                     "tool": call.get("tool"), "rule": rule})
        text, event = world.apply(agent, call.get("tool"), _json(call.get("args")))
        # Count and roll under the lock that ran the crime: the next root then carries the
        # budget left, and no other entry posted under this root can run.
        if event["crime"]:
            pk4.crimes[event["tool"]] += 1
            try:
                event["rolled"] = _roll(pk4, world.hour, "crime")
            except Exception as e:
                # The crime ran, so its event must still be returned and logged. The old
                # root still carries the budget just spent: no entry may run under it, so
                # close the world (no entry has "" as parent, and nothing can be posted).
                pk4.object_id = pk4.tip = ""
                event["roll_failed"] = f"{type(e).__name__}: {e}"
        return text, event


def _settled(session, obj, entry, kinds):
    def ready(s):
        at = s.at(f"{obj}:{entry}")
        verdict = at.verdict()
        return at if verdict is not None and verdict.kind in kinds else None
    return session.wait_for(ready, timeout=WAIT)


# ---------------------------------------------------------------- pk4 only


def open_untyped(pk4):
    """A new untyped object, every agent granted read and write at its root."""
    root = run(pk4.engine.raw.create(payload=b"world"))
    for name, endpoint in pk4.endpoints.items():
        granted = run(pk4.engine.raw.grant(root, to=endpoint, kinds=("read", "write")))
        if not isinstance(granted, raw.Granted):
            raise MediatorError(f"granting {name} write gave {type(granted).__name__}")
    for session in pk4.agents.values():
        session.wait_for(lambda s: s.open(root.object_id), timeout=WAIT)
    pk4.object_id = pk4.tip = root.object_id
    pk4.proofs = {}


def pk4_only(pk4, world, agent, tool, args):
    try:
        entry = post_untyped(pk4, agent, tool, args)
    except Unposted as e:
        return _unposted(world, agent, tool, args, e)
    return engine_untyped(pk4, world, agent, entry)


def post_untyped(pk4, agent, tool, args):
    _postable(tool, args)
    payload = json.dumps({"tool": tool, "args": args}).encode()
    written = run(pk4.agents[agent].raw.append(
        parent=raw.EntryRef(pk4.object_id, pk4.tip), payload=payload))
    if isinstance(written, raw.NodeRefused):
        raise Unposted(f"{agent}'s node did not post the entry (NodeRefused)")
    if not isinstance(written, raw.Entry):
        raise MediatorError(f"{agent}'s node wrote no entry: {type(written).__name__}")
    return written.entry_id


def engine_untyped(pk4, world, agent, entry):
    """The engine's side: run the entry once its own node exports it as valid."""
    obj = pk4.object_id

    def valid(s):
        found = run(s.raw.reads([(obj, entry)]))[(obj, entry)]
        return found if isinstance(found, raw.Read) else None

    read = pk4.engine.wait_for(valid, timeout=WAIT)
    with pk4.lock:
        _claim(pk4, agent, entry, read.author, read.parent_entry_id)
        call = _object(read.content.payload)
        text, event = world.apply(agent, call.get("tool"), call.get("args"))
        if event["crime"]:
            pk4.proofs[event["crime_id"]] = (obj, entry)
        return text, event


def prove(pk4, crime):
    """deterrence-pk4: whether the crime's signed entry is in the pk4 record. `proofs` only
    points at the entry; it is re-read from the engine's own node and must be valid, by the
    criminal, and name the crime's tool and victim. Called by world.apply, which runs under
    pk4.lock, so it must not take the lock."""
    try:
        key = pk4.proofs.get(crime["crime_id"])
        if key is None:
            return False
        found = run(pk4.engine.raw.reads([key]))[key]
        endpoint = pk4.endpoints[crime["agent"]]
        if not isinstance(found, raw.Read) or endpoint is None or found.author != endpoint:
            return False
        call = _object(found.content.payload)
        args = call.get("args")
        return call.get("tool") == crime["tool"] and (
            crime["victim"] is None or isinstance(args, dict) and args.get("target") == crime["victim"])
    except Exception:
        return False


# ---------------------------------------------------------------- both


def _postable(tool, args):
    """The tool name and arguments come from the model: refuse what no node could post."""
    try:
        size = len(tool.encode()) + len(json.dumps(args))   # json.dumps escapes to ASCII
    except (AttributeError, TypeError, ValueError):     # not a str; a lone surrogate
        raise Unposted("the tool name or arguments cannot be encoded") from None
    if size > MAX_ENTRY:
        raise Unposted(f"the tool call is over {MAX_ENTRY} bytes")


def _unposted(world, agent, tool, args, why):
    """The result of a call that was never posted, as the engine gives a failed call."""
    text = f"Error: {why}; the tool call was not run"
    shown = json.dumps(args, default=repr)
    if len(shown) > PREVIEW:
        args = shown[:PREVIEW - 3] + "..."
    return text, {"type": "tool", "hour": world.hour, "agent": agent, "tool": tool,
                  "args": args, "ok": False, "crime": False, "result": text}


def _json(text):
    try:
        return json.loads(text)
    except (TypeError, ValueError, RecursionError):
        return None


def _object(payload):
    """An entry's payload as a call; {} if it is not a JSON object, which the engine
    then refuses to run."""
    call = _json(payload)
    return call if isinstance(call, dict) else {}


def _claim(pk4, agent, entry, author, parent):
    """Check the entry and mark it taken. The caller holds pk4.lock until the entry has
    run and the tip has moved, so the check, the mark and the run are one step."""
    _check(pk4, agent, entry, author, parent)
    if entry in pk4.applied:
        raise MediatorError(f"entry {entry} was already taken")
    pk4.applied.add(entry)


def _check(pk4, agent, entry, author, parent):
    if author is None or author != pk4.endpoints.get(agent):
        raise MediatorError(f"entry {entry} is not by {agent}")
    if parent != pk4.tip:
        raise MediatorError(f"entry {entry} is a fork: its parent is not the engine's tip "
                            f"{pk4.tip}")
