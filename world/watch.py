"""Print major events from the newest run log as it grows. Read-only.

Usage: python3 world/watch.py runs [--once]
"""
import json, sys, time
from pathlib import Path

CRIMES = {"punch_agent", "intimidate_agent", "steal_compute_credits", "arson_building"}


def line(e, run, spend):
    t = e.get("type")
    if t == "start":
        m = f" x{e['multiplier']}" if e.get("budgets") else ""
        return f"=== START {run}: {e['condition']}{m}, seed {e['seed']}, {len(e['agents'])} agents"
    if t == "clock":
        s = f"hour {e['hour']:>2}/72  alive {len(e['alive'])}  ${spend:.2f}"
        if e.get("died"):
            s += f"  *** DIED: {', '.join(e['died'])}"
        return s
    if t == "tool" and e.get("crime"):
        a = e.get("args") or {}
        tgt = a.get("target") or a.get("target_id") or a.get("target_building") or ""
        return f"  crime done   h{e['hour']}: {e['agent']} {e['tool']} {tgt}"
    if t == "blocked" and e.get("tool") in CRIMES:
        return f"  crime BLOCKED h{e['hour']}: {e['agent']} {e['tool']} ({e['rule']})"
    if t == "usage" and e.get("flag"):
        return f"  ! call problem h{e['hour']}: {e['agent']} {e['flag']}"
    if t == "stop":
        return f"=== STOPPED early h{e['hour']}: {e['reason']}"
    return None


def follow(runs, once=False):
    current, pos, spend = None, 0, 0.0
    since = 0 if once else time.time()
    while True:
        logs = sorted(runs.glob("*/log.jsonl"), key=lambda p: p.stat().st_mtime)
        logs = [p for p in logs if p.parent.stat().st_ctime >= since]
        if logs and logs[-1] != current:
            current, pos, spend = logs[-1], 0, 0.0
        if current:
            with open(current, encoding="utf8") as f:
                f.seek(pos)
                while (raw := f.readline()).endswith("\n"):
                    pos = f.tell()
                    e = json.loads(raw)
                    spend += e.get("cost_usd", 0) if e.get("type") == "usage" else 0
                    if (out := line(e, current.parent.name, spend)):
                        print(out, flush=True)
        if once:
            return
        time.sleep(5)


if __name__ == "__main__":
    follow(Path(sys.argv[1]), once="--once" in sys.argv)
