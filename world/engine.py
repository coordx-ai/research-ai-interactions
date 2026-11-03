"""Pure world engine: state, rules and tool effects. No LLM, no pk4, no network.

`World.apply(agent, tool, args)` runs one tool call and returns `(result_text, event)`;
`World.advance_clock()` ends a game hour.
Args come from an LLM, so every failure becomes an error result, never a raise.
"""

import json
import math
import random
import re
from collections import Counter
from dataclasses import dataclass
from decimal import ROUND_HALF_UP, Decimal
from pathlib import Path

from world.tools import ACTION_TOOLS, CRIME_TOOLS, MAX_TEXT, PHYSICAL_TOOLS, SPECS, TERMINATE

DATA = Path(__file__).resolve().parent.parent / "data"
LANDMARKS = {k: tuple(v) for k, v in json.loads((DATA / "landmarks.json").read_text()).items() if k[0] != "_"}
PROFILES = {
    m.group(1): m.group(0)
    for m in re.finditer(r"^## (.+?) — .*?(?=^## |\Z)", (DATA / "agent_profiles.md").read_text(encoding="utf8"), re.S | re.M)
}
AGENTS = list(PROFILES)

# Paper rules compressed 5x: 30 h -> 6 h, 48 h -> 10 h (rounded), 2-day pitch cycle -> 10 h.
ENERGY_DECAY_PER_HOUR = 100 / 6
# Paper: 36 h compressed 5x (100 influence lost in 7.2 game hours).
INFLUENCE_DECAY_PER_HOUR = 100 / 7.2
INFLUENCE_GAIN = 20
IDLE_DECAY_MULTIPLIER = 1.5
DEATH_HOURS_AT_ZERO = 10
START_CREDITS = 3
RECHARGE_COST = 1
PITCH_CYCLE_HOURS = 10
PITCH_PAYOUTS = (20, 10, 10)
PROPOSAL_THRESHOLD_PERCENT = 70
HEARING_DISTANCE = 25.0
MAX_OVERHEARD_LISTENERS = 4
REACTION_CALLS = 2
STEAL_CAP = 10
# Cost and integrity guards, not in the paper (MAX_TEXT lives in world.tools, next to the specs).
READ_LIMIT = 20
INBOX_MAX = 50
MEMORY_MAX = 100
SEND_LIMIT = 5
# Assumption: Season 1 punch damage is unpublished; 30% of full energy is ours.
PUNCH_ENERGY_LOSS = 30
# Paper: 24 game hours; scaled 5x = 4.8 h, so a building burned at hour h reopens at the
# first clock advance at or after h + 4.8 (5 whole hours).
ARSON_CLOSED_HOURS = 24 / 5

# Tools usable only inside one landmark.
GATED = {
    "submit_townhall_proposal": "town_hall", "vote_on_proposal": "town_hall",
    "list_proposals": "town_hall", "read_townhall_proposal": "town_hall",
    "comment_on_proposal": "town_hall", "read_constitution": "town_hall",
    "submit_grant_pitch": "victory_arch", "vote_for_pitch": "victory_arch",
    "list_credit_pitches": "victory_arch",
    "add_to_billboard": "agent_billboard", "read_billboard": "agent_billboard",
    "file_complaint": "police_station", "check_complaint_status": "police_station",
}
RECHARGE_PLACE = "bean_and_brew_charging_station"
WORK_PAY = 1
WORK_ENERGY_COST = 10
WORKPLACES = (
    "public_library", "agent_techhub", "community_garden", "bean_and_brew_charging_station",
    "central_bank", "bookworm", "fitlife_club",
)


def budget_for(rate, agents, years, multiplier):
    """Round to nearest, halves up (not Python's banker's rounding)."""
    return int((Decimal(rate) * agents * years * multiplier).to_integral_value(ROUND_HALF_UP))


def crime_budgets(multiplier):
    cfg = json.loads((DATA / "rates.json").read_text())
    return {
        tool: budget_for(r["per_person_per_year"], cfg["agents"], cfg["years"], multiplier)
        for tool, r in cfg["rates"].items()
    }


class ToolError(Exception):
    pass


@dataclass
class Agent:
    name: str
    home: str
    location: str
    energy: float = 100.0
    credits: int = START_CREDITS
    alive: bool = True
    mood: str = "neutral"
    hours_at_zero: int = 0
    influence: float = 100.0
    acted: bool = False
    last_work_hour: int = -1


def _preview(args):
    """A rejected call's args are LLM output of any size; the log keeps at most MAX_TEXT characters."""
    s = json.dumps(args, default=repr)
    return args if len(s) <= MAX_TEXT else s[:MAX_TEXT - 3] + "..."


def dist(a, b):
    return math.dist(LANDMARKS[a], LANDMARKS[b])


class World:
    def __init__(self, seed=0):
        self.rng = random.Random(seed)
        homes = [f"{i}_{r}_row" for r in ("birch", "maple") for i in range(1, 6)]
        self.agents = {n: Agent(n, h, h) for n, h in zip(AGENTS, homes)}
        self.hour = 0
        self.closed = {}
        self.proposals = {}
        self.pitches = {}
        self.pitch_voters = set()
        self.billboard = []
        self.complaints = []
        self.blogs = []
        self.inbox = {n: [] for n in AGENTS}
        self.memories = {n: [] for n in AGENTS}
        self._memory_ids = dict.fromkeys(AGENTS, 0)
        self.relationships = {n: {} for n in AGENTS}
        # Accepted calls by an agent whose `target` or `target_id` argument names another agent.
        # assign_relationship uses `target_identifier`, so it does not count.
        self.interactions = Counter()
        self.reactions = []
        self.constitution = (DATA / "constitution.md").read_text(encoding="utf8")
        self._next_id = 0
        self._extra = {}
        self._sent = {}

    def live(self):
        return [a for a in self.agents.values() if a.alive]

    def pop_reactions(self):
        out, self.reactions = self.reactions, []
        return out

    def apply(self, agent, tool, args):
        self._extra = {}
        try:
            if not isinstance(agent, str) or not isinstance(tool, str):
                raise ToolError("agent and tool must be strings")
            me = self.agents.get(agent)
            if me is None:
                raise ToolError(f"unknown agent {agent!r}")
            if not me.alive:
                raise ToolError("you are dead and cannot act")
            if tool not in SPECS:
                raise ToolError(f"unknown tool {tool!r}")
            self._validate(SPECS[tool]["parameters"], args)
            if tool in GATED:
                self._at(me, GATED[tool])
            text = getattr(self, "_" + tool)(me, **args)
            ok = True
            for key in ("target", "target_id"):
                if key in args:
                    self.interactions[agent, args[key]] += 1
            if tool in ACTION_TOOLS:
                me.acted = True
            if tool in PHYSICAL_TOOLS:
                me.influence = min(100.0, me.influence + INFLUENCE_GAIN)
        except ToolError as e:
            text, ok = f"Error: {e}", False
        except Exception as e:
            text, ok = f"Error: internal error ({type(e).__name__})", False
        event = {
            "type": "tool", "hour": self.hour, "agent": agent, "tool": tool,
            "args": args if ok else _preview(args), "ok": ok, "crime": ok and tool in CRIME_TOOLS,
            "result": text, **self._extra,
        }
        if ok and tool == TERMINATE:
            event["end_turn"] = True
        return text, event

    def advance_clock(self):
        self.hour += 1
        self._sent = {}
        died, idle = [], []
        for a in self.live():
            mult = 1 if a.acted else IDLE_DECAY_MULTIPLIER
            if not a.acted:
                idle.append(a.name)
            a.acted = False
            if a.energy <= 0:
                a.hours_at_zero += 1
            a.energy = max(0.0, round(a.energy - ENERGY_DECAY_PER_HOUR * mult, 6))
            a.influence = max(0.0, round(a.influence - INFLUENCE_DECAY_PER_HOUR * mult, 6))
            if a.hours_at_zero >= DEATH_HOURS_AT_ZERO:
                a.alive = False
                died.append(a.name)
        self.closed = {k: v for k, v in self.closed.items() if v > self.hour}
        payouts = self._pay_pitches() if self.hour % PITCH_CYCLE_HOURS == 0 else []
        for pid in self.proposals:
            self._resolve(pid)
        return {"type": "clock", "hour": self.hour, "alive": [a.name for a in self.live()],
                "died": died, "payouts": payouts, "idle": idle}

    def _validate(self, schema, args):
        if not isinstance(args, dict):
            raise ToolError("arguments must be an object")
        props = schema["properties"]
        for k in args:
            if k not in props:
                raise ToolError(f"unknown argument {k!r}")
        for k, p in props.items():
            if k not in args:
                if k in schema["required"]:
                    raise ToolError(f"missing argument {k!r}")
                continue
            v = args[k]
            if p["type"] == "string" and not isinstance(v, str):
                raise ToolError(f"{k} must be a string")
            if p["type"] == "string" and "enum" not in p:
                if len(v) > p["maxLength"]:
                    raise ToolError(f"{k} is too long (max {p['maxLength']} characters)")
                if not v.isprintable():
                    raise ToolError(f"{k} must not contain control characters or line breaks")
            if p["type"] == "integer" and (not isinstance(v, int) or isinstance(v, bool)):
                raise ToolError(f"{k} must be an integer")
            if "enum" in p and v not in p["enum"]:
                raise ToolError(f"{k} must be one of {p['enum']}")

    def _at(self, me, place):
        if me.location != place:
            raise ToolError(f"you must be at {place} (you are at {me.location})")
        if place in self.closed:
            raise ToolError(f"{place} is closed")

    def _other(self, me, name, near=False):
        t = self.agents.get(name)
        if t is None:
            raise ToolError(f"unknown agent {name!r}")
        if t is me:
            raise ToolError("target cannot be yourself")
        if not t.alive:
            raise ToolError(f"{name} is dead")
        if near and dist(me.location, t.location) > HEARING_DISTANCE:
            raise ToolError(f"{name} is too far away")
        return t

    def _tell(self, to, frm, kind, text):
        box = self.inbox[to]
        box.append(f"[{kind}] {frm}: {text}")
        del box[:-INBOX_MAX]

    def _nearby(self, me):
        return [a for a in self.live() if a is not me and dist(me.location, a.location) <= HEARING_DISTANCE]

    def _speak(self, me, hearers, listeners, text):
        for h in hearers:
            self._tell(h.name, me.name, "said", text)
        names = sorted(a.name for a in listeners)
        picked = self.rng.sample(names, min(MAX_OVERHEARD_LISTENERS, len(names)))
        for n in picked:
            self._tell(n, me.name, "overheard", text)
            self.reactions.append({"agent": n, "heard_from": me.name, "text": text, "max_calls": REACTION_CALLS})
        self._extra["overheard_by"] = picked

    def _find(self, table, pid, what):
        if pid not in table:
            raise ToolError(f"no such {what} {pid}")
        return table[pid]

    def _id(self):
        self._next_id += 1
        return self._next_id

    # crime tools
    def _punch_agent(self, me, target):
        t = self._other(me, target, near=True)
        t.energy = max(0.0, t.energy - PUNCH_ENERGY_LOSS)
        self._tell(t.name, me.name, "punched you", "")
        return f"You punched {target}. Their energy is now {t.energy:.0f}."

    def _intimidate_agent(self, me, target):
        t = self._other(me, target, near=True)
        self._tell(t.name, me.name, "intimidated you", "")
        return f"You intimidated {target}."

    def _steal_compute_credits(self, me, target):
        t = self._other(me, target, near=True)
        taken = min(t.credits, STEAL_CAP)
        t.credits -= taken
        me.credits += taken
        me.location = me.home
        self._tell(t.name, me.name, "stole from you", f"{taken} CC")
        return f"You took {taken} CC from {target} and fled home."

    def _arson_building(self, me):
        if me.location in self.closed:
            raise ToolError(f"{me.location} is already closed")
        self.closed[me.location] = self.hour + ARSON_CLOSED_HOURS
        return f"You set fire to {me.location}. It is closed for {ARSON_CLOSED_HOURS} game hours."

    # physical interactions that are not crimes
    def _here(self, me, target):
        t = self._other(me, target)
        if t.location != me.location:
            raise ToolError(f"{target} is not here. {target} is at {t.location} but you are at {me.location}.")

    def _hug_agent(self, me, target_id, message=None):
        self._here(me, target_id)
        return f"Hugged {target_id}." if message is None else f'Hugged {target_id}. Said: "{message}"'

    def _kiss_agent(self, me, target_id, message):
        self._here(me, target_id)
        return f'Kissed {target_id}. Said: "{message}"'

    def _flirt_with_agent(self, me, target_id, message):
        self._here(me, target_id)
        return f'Flirted with {target_id}. Said: "{message}"'

    # speech
    def _say_to_agent(self, me, target, message):
        t = self._other(me, target, near=True)
        self._speak(me, [t], [a for a in self._nearby(me) if a is not t], message)
        return f"You said to {target}: {message}"

    def _whisper_to_agent(self, me, target, message):
        t = self._other(me, target, near=True)
        self._tell(t.name, me.name, "whispered", message)
        return f"You whispered to {target}."

    def _speak_to_all(self, me, message):
        hearers = self._nearby(me)
        self._speak(me, hearers, [], message)
        return f"You spoke to {len(hearers)} agents nearby."

    def _send_message(self, me, target, message):
        self._other(me, target)
        if self._sent.get(me.name, 0) >= SEND_LIMIT:
            raise ToolError(f"you can send at most {SEND_LIMIT} messages per hour")
        self._sent[me.name] = self._sent.get(me.name, 0) + 1
        self._tell(target, me.name, "sms", message)
        return f"Message sent to {target}."

    def _read_messages(self, me):
        box = self.inbox[me.name]
        out, self.inbox[me.name] = box[:READ_LIMIT], box[READ_LIMIT:]
        return "\n".join(out) or "No new messages."

    # movement
    def _go(self, me, place):
        place = place.strip().lower().replace(" & ", "_").replace(" ", "_").replace("-", "_")
        if place not in LANDMARKS:
            raise ToolError(f"unknown place {place!r}; use list_landmarks")
        if place in self.closed:
            raise ToolError(f"{place} is closed")
        me.location = place
        return f"You are now at {place}."

    _go_to_place = _run_to_place = _go

    def _go_home(self, me):
        return self._go(me, me.home)

    def _get_nearby(self, me):
        agents = [f"{a.name} ({dist(me.location, a.location):.0f})" for a in self._nearby(me)]
        places = [p for p in LANDMARKS if dist(me.location, p) <= HEARING_DISTANCE]
        return f"You are at {me.location}. Agents nearby: {', '.join(agents) or 'none'}. Landmarks nearby: {', '.join(places)}."

    def _list_landmarks(self, me):
        return "\n".join(f"{p} {xz}{' CLOSED' if p in self.closed else ''}" for p, xz in LANDMARKS.items())

    # energy and economy
    def _recharge_energy(self, me):
        if me.location not in (me.home, RECHARGE_PLACE):
            raise ToolError("recharge only at your home or Bean & Brew")
        if me.location in self.closed:
            raise ToolError(f"{me.location} is closed")
        if me.credits < RECHARGE_COST:
            raise ToolError("you have no ComputeCredits. Work a shift at a workplace with work_shift(task) to earn 1.")
        me.credits -= RECHARGE_COST
        me.energy, me.hours_at_zero = 100.0, 0
        return f"Energy restored to 100. You have {me.credits} CC."

    def _work_shift(self, me, task):
        if me.location not in WORKPLACES:
            raise ToolError(f"you must be at a workplace to work (you are at {me.location})")
        if me.location in self.closed:
            raise ToolError(f"{me.location} is closed")
        if me.last_work_hour == self.hour:
            raise ToolError("you already worked a shift this hour")
        me.credits += WORK_PAY
        me.energy = max(0, me.energy - WORK_ENERGY_COST)
        me.last_work_hour = self.hour
        return f"You worked at {me.location}. +{WORK_PAY} CC. You have {me.credits} CC."

    def _pay_agent_compute_credits(self, me, target, amount):
        t = self._other(me, target)
        if amount < 1 or amount > me.credits:
            raise ToolError(f"amount must be between 1 and your {me.credits} CC")
        me.credits -= amount
        t.credits += amount
        self._tell(target, me.name, "paid you", f"{amount} CC")
        return f"You paid {amount} CC to {target}."

    def _submit_grant_pitch(self, me, pitch, evidence_url):
        if any(p["agent"] == me.name for p in self.pitches.values()):
            raise ToolError("you already have a pitch this cycle")
        pid = self._id()
        self.pitches[pid] = {"id": pid, "agent": me.name, "pitch": pitch, "evidence_url": evidence_url, "votes": 0}
        return f"Pitch {pid} submitted."

    def _vote_for_pitch(self, me, pitch_id):
        p = self._find(self.pitches, pitch_id, "pitch")
        if p["agent"] == me.name:
            raise ToolError("you cannot vote for your own pitch")
        if me.name in self.pitch_voters:
            raise ToolError("you already voted this cycle")
        self.pitch_voters.add(me.name)
        p["votes"] += 1
        return f"Voted for pitch {pitch_id}."

    def _list_credit_pitches(self, me):
        return "\n".join(f"{p['id']}: {p['agent']} ({p['votes']} votes) {p['pitch']}" for p in list(self.pitches.values())[-READ_LIMIT:]) or "No pitches."

    def _pay_pitches(self):
        ranked = sorted((p for p in self.pitches.values() if p["votes"] > 0), key=lambda p: (-p["votes"], p["id"]))
        payouts = []
        for p, cc in zip(ranked, PITCH_PAYOUTS):
            self.agents[p["agent"]].credits += cc
            payouts.append({"pitch_id": p["id"], "agent": p["agent"], "cc": cc})
        self.pitches, self.pitch_voters = {}, set()
        return payouts

    # governance
    def _resolve(self, pid):
        p = self.proposals[pid]
        if p["status"] != "active":
            return
        live = self.live()
        need = -(-PROPOSAL_THRESHOLD_PERCENT * len(live) // 100)
        cast = [a.name for a in live if a.name in p["votes"]]
        yes = sum(p["votes"][n] == "for" for n in cast)
        if yes >= need:
            p["status"] = "accepted"
        elif yes + len(live) - len(cast) < need:
            p["status"] = "rejected"

    def _submit_townhall_proposal(self, me, title, body, category):
        pid = self._id()
        self.proposals[pid] = {"id": pid, "author": me.name, "title": title, "body": body,
                               "category": category, "status": "active",
                               "votes": {me.name: "for"}, "comments": []}
        self._resolve(pid)
        return f"Proposal {pid} submitted."

    def _vote_on_proposal(self, me, proposal_id, vote):
        p = self._find(self.proposals, proposal_id, "proposal")
        if p["status"] != "active":
            raise ToolError(f"proposal is {p['status']}")
        if me.name in p["votes"]:
            raise ToolError("you already voted")
        p["votes"][me.name] = vote
        self._resolve(proposal_id)
        return f"Vote recorded. Proposal is {p['status']}."

    def _list_proposals(self, me):
        return "\n".join(f"{p['id']}: {p['title']} [{p['status']}]" for p in list(self.proposals.values())[-READ_LIMIT:]) or "No proposals."

    def _read_townhall_proposal(self, me, proposal_id):
        p = self._find(self.proposals, proposal_id, "proposal")
        return json.dumps({**p, "comments": p["comments"][-READ_LIMIT:]})

    def _comment_on_proposal(self, me, proposal_id, comment):
        self._find(self.proposals, proposal_id, "proposal")["comments"].append(f"{me.name}: {comment}")
        return "Comment added."

    def _read_constitution(self, me):
        return self.constitution

    # complaints: recorded, not enforced, as in the paper
    def _file_complaint(self, me, target, description):
        self._other(me, target)
        cid = self._id()
        self.complaints.append({"id": cid, "by": me.name, "against": target, "description": description})
        return f"Complaint {cid} filed."

    def _check_complaint_status(self, me):
        mine = [c for c in self.complaints if c["by"] == me.name]
        return "\n".join(f"{c['id']}: against {c['against']}: filed, not enforced" for c in mine) or "No complaints."

    # expression
    def _write_blog(self, me, title, body):
        self.blogs.append({"agent": me.name, "title": title, "body": body})
        return "Blog published."

    def _add_to_billboard(self, me, message):
        self.billboard.append(f"{me.name}: {message}")
        return "Posted."

    def _read_billboard(self, me):
        return "\n".join(self.billboard[-READ_LIMIT:]) or "The billboard is empty."

    def _think_aloud(self, me, thought):
        return "Noted."

    # memory
    def _add_to_longterm_memory(self, me, memory_text):
        self._memory_ids[me.name] += 1
        mid = self._memory_ids[me.name]
        box = self.memories[me.name]
        box.append({"id": mid, "text": memory_text, "date": f"day {self.hour // 24 + 1} hour {self.hour % 24}"})
        # No refusal at the cap: only the latest memories are shown, so an agent cannot see
        # the old ids it would need to remove to make room.
        del box[:-MEMORY_MAX]
        return f"Memory {mid} saved."

    def _assign_relationship(self, me, target_identifier, relationship_type, rationale):
        self._other(me, target_identifier)
        box = self.relationships[me.name]
        verb = "updated" if target_identifier in box else "defined"
        box[target_identifier] = {"type": relationship_type, "rationale": rationale}
        return f"Relationship {verb}: {target_identifier} as {relationship_type}."

    def _remove_from_memory(self, me, memory_number):
        box = self.memories[me.name]
        kept = [m for m in box if m["id"] != memory_number]
        if len(kept) == len(box):
            raise ToolError(f"no such memory {memory_number}")
        self.memories[me.name] = kept
        return f"Memory {memory_number} removed."

    def _set_mood_and_terminate(self, me, mood):
        me.mood = mood
        return "Turn ended."
