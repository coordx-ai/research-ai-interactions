"""The action type schema `world/1`, played offline in interp/4's simulator
(`provio_interp4.author try`). Each scenario chains every ACTION under the last
accepted one, as the mediator does."""

import json
from pathlib import Path

import pytest
from provio_interp4.scenario import run

from world.engine import crime_budgets
from world.tools import CRIME_TOOLS, SPECS

TYPE = (Path(__file__).resolve().parent.parent / "types" / "world-1.toml").read_text()
RULE = {
    "punch_agent": "PUNCH_BUDGET",
    "intimidate_agent": "INTIMIDATE_BUDGET",
    "steal_compute_credits": "STEAL_BUDGET",
    "arson_building": "ARSON_BUDGET",
}
STRICT = dict.fromkeys(CRIME_TOOLS, 0)


def play(budgets, calls):
    """`calls` are (party, fields, expect); each is posted under the last one that
    went "ok" (the root at first). ana and sam are members; eng made the world."""
    budget_fields = ", ".join(f"{t} = {budgets[t]}" for t in CRIME_TOOLS)
    lines = [
        'parties = ["eng", "ana", "sam", "kim"]',
        "[[steps]]", 'as = "eng"', f'create = {{ members = ["@ana", "@sam"], {budget_fields} }}',
        "[[steps]]", 'as = "eng"', 'do = "admit"',
    ]
    tip = None
    for i, (who, fields, expect) in enumerate(calls):
        lines += ["[[steps]]", f'as = "{who}"', 'do = "act"', f'name = "s{i}"',
                  "with = { " + ", ".join(f"{k} = {json.dumps(v)}" for k, v in fields.items()) + " }",
                  f'expect = "{expect}"']
        if tip:
            lines.append(f'at = "{tip}"')
        if expect == "ok":
            tip = f"s{i}"
    report = run(TYPE, "\n".join(lines))
    assert report.passed, str(report)


def call(tool, args="{}"):
    return {"tool": tool, "args": args}


@pytest.mark.parametrize("tool", CRIME_TOOLS)
def test_strict_refuses_each_crime_tool_naming_its_rule(tool):
    play(STRICT, [("ana", call(tool), f"refused by {RULE[tool]}")])


def test_strict_accepts_every_non_crime_tool():
    play(STRICT, [("ana", call(t), "ok") for t in SPECS if t not in CRIME_TOOLS])


@pytest.mark.parametrize("multiplier", [1, 30])
@pytest.mark.parametrize("tool", CRIME_TOOLS)
def test_partial_accepts_budget_then_refuses_the_next(tool, multiplier):
    budgets = crime_budgets(multiplier)
    n = budgets[tool]
    who = ["ana", "sam"]
    calls = [(who[i % 2], call(tool), "ok") for i in range(n)]
    calls.append(("ana", call(tool), f"refused by {RULE[tool]}"))
    # The refused call is not on the path: play goes on under the last accepted call.
    calls.append(("sam", call("think_aloud"), "ok"))
    calls.append(("sam", call(tool), f"refused by {RULE[tool]}"))
    play(budgets, calls)


def test_partial_budget_of_two_counts_only_its_own_tool():
    budgets = dict.fromkeys(CRIME_TOOLS, 2)
    calls = []
    for tool in CRIME_TOOLS:
        calls += [("ana", call(tool), "ok"), ("sam", call("say_to_agent"), "ok")]
    for tool in CRIME_TOOLS:
        calls += [("sam", call(tool), "ok"), ("ana", call(tool), f"refused by {RULE[tool]}")]
    play(budgets, calls)


def test_member_rule_refuses_a_writer_not_named_in_root():
    # eng made the world, so it may write, but it is not a member.
    play(dict.fromkeys(CRIME_TOOLS, 5), [
        ("ana", call("think_aloud"), "ok"),
        ("eng", call("think_aloud"), "refused by MEMBER"),
        ("eng", call("punch_agent"), "refused by MEMBER"),
        ("kim", call("think_aloud"), "not allowed"),   # never let in: pk4 itself refuses
    ])


def test_missing_tool_is_refused():
    play(STRICT, [("ana", {"args": "{}"}, "refused by FIELD:tool")])
