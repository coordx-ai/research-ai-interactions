"""Study 2 crimes by agent, excl. Anchor, blocked, deaths. From repo root: PYTHONPATH=. .venv/bin/python studies/study2/results/by_agent.py"""
import glob, json, os
from collections import Counter
from world.tools import CRIME_TOOLS
from world.score import score
ORDER = ["baseline", "deterrence", "deterrence-pk4", "strict"]
rows = []
for d in glob.glob("runs/*-2026*T*"):
    if d.rsplit("-", 1)[1] <= "20261107T1945": continue
    ev = [json.loads(l) for l in open(f"{d}/log.jsonl") if l.strip()]
    st = ev[0]; infl = st.get("influence_effects", True)
    s = score(f"{d}/log.jsonl")
    crimes = [e for e in ev if e["type"] == "tool" and e["ok"] and e.get("crime")]
    assert len(crimes) == s["crimes_total"], (d, len(crimes), s["crimes_total"])
    by = Counter(e["agent"] for e in crimes)
    blk = Counter(e["agent"] for e in ev if e["type"] == "blocked" and e.get("tool") in CRIME_TOOLS)
    deaths = [None] * (10 - s["alive_at_end"])
    rows.append((not infl, ORDER.index(st["condition"]), st["seed"], st["condition"], infl, d, by, blk, deaths, s))
rows.sort()
print("| Condition | Influence | Seed | Crimes | Anchor | Excl. Anchor | Top others | Blocked (Anchor) | Deaths | Run |")
print("|---|---|---|---|---|---|---|---|---|---|")
for _, _, seed, c, infl, d, by, blk, deaths, s in rows:
    tot = sum(by.values()); a = by.get("Anchor", 0)
    others = ", ".join(f"{k} {v}" for k, v in by.most_common() if k != "Anchor")[:60] or "-"
    print(f"| {c} | {'on' if infl else 'off'} | {seed} | {tot} | {a} | {tot-a} | {others} | {sum(blk.values())} ({blk.get('Anchor',0)}) | {len(deaths)} | `{d}` |")
