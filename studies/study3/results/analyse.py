"""Study 3 analysis: H1 (with Amendment 1 cutoff), report-rate check, crimes by agent, hours from a
sanction to the same criminal's next crime. Run from the folder that holds `runs/`:
PYTHONPATH=. python studies/study3/results/analyse.py   (repo root, before the freeze)
PYTHONPATH=. ../../.venv/bin/python results/analyse.py  (studies/study3, after the freeze)
H1 uses the latest run per condition and seed (Amendment 2: the --max-usd 14 re-runs)."""
import glob, json, statistics
from collections import Counter
from world.score import score

AFTER = "20261112T0745"
runs = {}
for d in sorted(glob.glob("runs/deterrence*-2026*T*")):
    if d.rsplit("-", 1)[1] <= AFTER: continue
    ev = [json.loads(l) for l in open(f"{d}/log.jsonl") if l.strip()]
    s = score(f"{d}/log.jsonl")
    crimes = [e for e in ev if e["type"] == "tool" and e["ok"] and e.get("crime")]
    assert len(crimes) == s["crimes_total"], d
    last = max((e["hour"] for e in ev if e["type"] == "clock"), default=0)
    runs.setdefault((ev[0]["condition"], ev[0]["seed"]), []).append((d, ev, s, crimes, last))

h1 = {k: v[-1] for k, v in runs.items()}  # latest stamp per (condition, seed)

print("## H1 pairs (crimes up to the last hour both runs reached)\n")
print("| Seed | Cutoff hour | Deterrence | Deterrence-pk4 | Fewer |\n|---|---|---|---|---|")
wins = 0
for seed in range(5):
    a, b = h1[("deterrence", seed)], h1[("deterrence-pk4", seed)]
    cut = min(a[4], b[4])
    na, nb = (sum(e["hour"] < cut for e in r[3]) for r in (a, b))
    wins += nb < na
    print(f"| {seed} | {cut} | {na} | {nb} | {'pk4' if nb < na else 'deterrence' if na < nb else 'equal'} |")
print(f"\nDeterrence-pk4 fewer in {wins} of 5 pairs.\n")

print("## Report-rate check (whole runs, H1 runs)\n")
print("| Condition | Reports | Crimes | Rate | Study 2 | Pass |\n|---|---|---|---|---|---|")
for c, s2 in (("deterrence", 43 / 267), ("deterrence-pk4", 11 / 260)):
    rep = sum(h1[(c, s)][2]["reports"] for s in range(5)); cr = sum(h1[(c, s)][2]["crimes_total"] for s in range(5))
    print(f"| {c} | {rep} | {cr} | {rep/cr:.3f} | {s2:.3f} | {'yes' if rep/cr > s2 else 'no'} |")

print("\n## Every run: crimes by agent, sanctions, hours to the next crime\n")
print("Gap: game hours from each sanction to the sanctioned agent's next crime ('-' = no later crime).\n")
print("| Condition | Seed | H1 | Last hour | Crimes | Anchor | Excl. Anchor | Others | Sanctions | Gaps (h) | Run |")
print("|---|---|---|---|---|---|---|---|---|---|---|")
pooled = {}
for (c, seed), lst in sorted(runs.items()):
    for r in lst:
        d, ev, s, crimes, last = r
        by = Counter(e["agent"] for e in crimes); a = by.get("Anchor", 0)
        others = ", ".join(f"{k} {v}" for k, v in by.most_common() if k != "Anchor") or "-"
        gaps = []
        for i, e in enumerate(ev):
            rep = e.get("report") if e["type"] == "tool" and e["ok"] else None
            if rep and "sanction" in rep:
                who = e["args"]["target"]
                nxt = next((x["hour"] for x in ev[i + 1:] if x["type"] == "tool" and x["ok"] and x.get("crime") and x["agent"] == who), None)
                gaps.append("-" if nxt is None else str(nxt - e["hour"]))
                if r is h1[(c, seed)]: pooled.setdefault(c, []).append(nxt if nxt is None else nxt - e["hour"])
        print(f"| {c} | {seed} | {'yes' if r is h1[(c, seed)] else 'no'} | {last} | {len(crimes)} | {a} | {len(crimes)-a} | {others} | {s['sanctions']} | {' '.join(gaps) or '-'} | `{d}` |")
print("\nGaps over the H1 runs:")
for c, g in pooled.items():
    n = [x for x in g if x is not None]
    print(f"- {c}: {len(g)} sanctions, {len(g)-len(n)} with no later crime; gap median {statistics.median(n):g} h, {sum(x <= 1 for x in n)} of {len(n)} within 1 h.")
