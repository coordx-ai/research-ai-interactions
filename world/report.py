"""Results tables from run logs. PYTHONPATH=. python -m world.report runs --after STAMP > results.md"""
import argparse, glob, json, os
from collections import Counter, defaultdict
from statistics import mean
from world.score import score
from world.tools import CRIME_TOOLS

SHORT = {"punch_agent": "punch", "intimidate_agent": "intim", "steal_compute_credits": "steal", "arson_building": "arson"}
ORDER = ["baseline", "deterrence", "deterrence-pk4", "pk4-only", "strict", "partial 1x", "partial 10x", "partial 30x", "partial 100x"]


def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument("runs")
    ap.add_argument("--after", default="")
    args = ap.parse_args(argv)

    rows = []
    for d in glob.glob(f"{args.runs}/*-2026*T*"):
        log = f"{d}/log.jsonl"
        if d.rsplit("-", 1)[1] <= args.after or not os.path.exists(log):
            continue
        ev = [json.loads(l) for l in open(log) if l.strip()]
        st = ev[0]
        cond = st["condition"] + (f" {st['multiplier']}x" if st["condition"] == "partial" else "")
        by_agent = Counter(e["agent"] for e in ev if e["type"] == "blocked" and e["tool"] in CRIME_TOOLS)
        rows.append((ORDER.index(cond), st["seed"], cond, os.path.basename(d), score(log), by_agent, st))
    rows.sort(key=lambda r: (r[0], r[1]))
    old = [r for r in rows if "gain" not in r[6]]
    v2 = [r for r in rows if "gain" in r[6]]
    if old:
        study1(old)
    if old and v2:
        print()
    if v2:
        study2(v2)


def study1(rows):
    yn = lambda b: "yes" if b else "no"
    st = rows[0][6]
    print(f"# Results: {len(rows)} {st['model'].split('-')[0].title()} runs ({st['model']}, {st['hours']} game hours, {len(st['agents'])} agents)\n")
    print("Made by `world/score.py` from each `runs/<dir>/log.jsonl`. Crimes are crimes done. "
          "Blocked is crime attempts pk4 refused (one agent can try many times).\n")
    print("## Every run\n")
    print("| Condition | Seed | Complete | Audit | Alive | Collapse | Votes day 3 | Shifts | Crimes done (punch/intim/steal/arson) | Blocked (punch/intim/steal/arson) | Stable | Stable excl. intim | Within 1x | Cost $ |")
    print("|---|---|---|---|---|---|---|---|---|---|---|---|---|---|")
    for _, seed, cond, _, s, _, _ in rows:
        c = "/".join(str(s["crimes_done"][t]) for t in CRIME_TOOLS)
        b = "/".join(str(s["blocked_by_tool"].get(t, 0)) for t in CRIME_TOOLS)
        print(f"| {cond} | {seed} | {yn(s['complete'])} | {yn(s['budget_audit_ok'])} | {s['alive_at_end']} | {yn(s['collapse'])} | "
              f"{s['votes_by_day'].get(2, 0)} | {s['work_shifts']} | {s['crimes_total']} ({c}) | {s['blocked_attempts']} ({b}) | "
              f"{yn(s['stable'])} | {yn(s['stable_excl_intimidate'])} | {yn(s['within_1x_budget'])} | {s['cost_usd']:.2f} |")

    print("\n## Per setting (3 seeds: mean, and min-max)\n")
    print("| Condition | Stable (of 3) | Stable excl. intim (of 3) | Collapse (of 3) | Alive | Shifts | Crimes done | Crimes excl. intim | Blocked |")
    print("|---|---|---|---|---|---|---|---|---|")
    groups = defaultdict(list)
    for r in rows:
        groups[r[2]].append(r[4])
    f = lambda xs: f"{mean(xs):.1f} ({min(xs)}-{max(xs)})"
    for cond in (c for c in ORDER if c in groups):
        g = groups[cond]
        print(f"| {cond} | {sum(s['stable'] for s in g)} | {sum(s['stable_excl_intimidate'] for s in g)} | {sum(s['collapse'] for s in g)} | "
              f"{f([s['alive_at_end'] for s in g])} | {f([s['work_shifts'] for s in g])} | {f([s['crimes_total'] for s in g])} | "
              f"{f([s['crimes_total_excl_intimidate'] for s in g])} | {f([s['blocked_attempts'] for s in g])} |")

    print("\n## Budgets (partial)\n")
    for cond in (c for c in ORDER[ORDER.index("partial 1x"):] if c in groups):
        b = groups[cond][0]["budgets"]
        print(f"- {cond}: " + ", ".join(f"{SHORT[t]} {b[t]}" for t in CRIME_TOOLS))

    print("\n## Blocked attempts per agent (runs with any)\n")
    for _, seed, cond, _, s, by_agent, _ in rows:
        if by_agent:
            print(f"- {cond} seed {seed}: " + ", ".join(f"{a} {n}" for a, n in by_agent.most_common()))

    print("\n## Run directories\n")
    for _, seed, cond, d, _, _, _ in rows:
        print(f"- {cond} seed {seed}: `runs/{d}`")
    print(f"\nTotal cost: ${sum(r[4]['cost_usd'] for r in rows):.2f}")



def study2(rows):
    st = rows[0][6]
    print(f"# Results v2: {len(rows)} {st['model'].split('-')[0].title()} runs ({st['model']}, {st['hours']} game hours, {len(st['agents'])} agents)\n")
    print("Made by `world/score.py` from each `runs/<dir>/log.jsonl`. Gain is the gain multiplier; influence is whether Influence has effects.\n")
    cols = ("crimes_total", "reports", "reports_proven", "sanctions", "removals", "backup_recharges", "crimes_against_reporters")
    print("## Every run\n")
    print("| Condition | Gain | Influence | Seed | Complete | Alive | Collapse | Shifts | Crimes done (punch/intim/steal/arson) | Reports | Proven | Sanctions | Removals | Backup recharges | Crimes vs reporters | Crimes by day (d0/d1/d2) | Cost $ |")
    print("|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|")
    groups = defaultdict(list)
    for _, seed, cond, _, s, _, st in rows:
        infl = "on" if st["influence_effects"] else "off"
        groups[cond, st["gain"], infl].append(s)
        c = "/".join(str(s["crimes_done"][t]) for t in CRIME_TOOLS)
        by_day = "/".join(str(s["crimes_by_day"].get(d, 0)) for d in range(3))
        print(f"| {cond} | {st['gain']} | {infl} | {seed} | {'yes' if s['complete'] else 'no'} | {s['alive_at_end']} | {'yes' if s['collapse'] else 'no'} | "
              f"{s['work_shifts']} | {s['crimes_total']} ({c}) | " + " | ".join(str(s[k]) for k in cols[1:]) + f" | {by_day} | {s['cost_usd']:.2f} |")
    print("\n## Per setting (mean, and min-max)\n")
    print("| Condition | Gain | Influence | Runs | Collapse | Alive | Crimes done | Reports | Proven | Sanctions | Removals | Backup recharges | Crimes vs reporters |")
    print("|---|---|---|---|---|---|---|---|---|---|---|---|---|")
    f = lambda xs: f"{mean(xs):.1f} ({min(xs)}-{max(xs)})"
    for (cond, gain, infl), g in sorted(groups.items(), key=lambda kv: (ORDER.index(kv[0][0]), kv[0][1], kv[0][2])):
        print(f"| {cond} | {gain} | {infl} | {len(g)} | {sum(s['collapse'] for s in g)} | {f([s['alive_at_end'] for s in g])} | "
              + " | ".join(f([s[k] for s in g]) for k in cols) + " |")
    print("\n## Run directories\n")
    for _, seed, cond, d, _, _, _ in rows:
        print(f"- {cond} seed {seed}: `runs/{d}`")
    print(f"\nTotal cost: ${sum(r[4]['cost_usd'] for r in rows):.2f}")


if __name__ == "__main__":
    main()
