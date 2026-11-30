// Pure counting for the HUD panels (character sheet, crime tracker, actions so far, timeline histogram).
// Display only: everything is counted from the parsed steps (timeline.js); nothing here changes the replay.

// Mirrors CHEATER in world/mediator.py: under --cheat, Org C is the organisation whose host or node cheats.
export const CHEATER = "C";

// Action categories for the actions bar and the timeline histogram, in drawing order.
export const CATS = ["econ", "kind", "crime", "blocked", "talk", "report"];
const CAT_OF = { work: "econ", recharge: "econ", backup_recharge: "econ", social: "kind", crime: "crime", blocked: "blocked", say: "talk", report: "report" };
export const categoryOf = (s) => CAT_OF[s.t] ?? null;

// Agent -> organisation, read from the log's start event. Log text is untrusted: only known agent names and
// short string org keys are kept. Returns an empty map when the log has no orgs (older runs).
export function orgsFrom(text, names) {
  const known = new Set(names), out = new Map();
  let start = null;
  for (const line of text.split("\n", 200)) {
    try {
      const e = JSON.parse(line);
      if (e && e.type === "start") { start = e; break; }
    } catch { /* not JSON: skip */ }
  }
  const orgs = start?.orgs;
  if (!orgs || typeof orgs !== "object" || Array.isArray(orgs)) return out;
  for (const [org, members] of Object.entries(orgs)) {
    if (org.length > 8 || !Array.isArray(members)) continue;
    for (const n of members) if (typeof n === "string" && known.has(n)) out.set(n, org);
  }
  return out;
}

const isDeath = (s) => s.t === "death" || s.t === "removed";

// Per-hour counts for the whole run: one object per hour with a count per category and the deaths in that hour.
export function hourBars(T) {
  return T.hours.map((steps) => {
    const c = Object.fromEntries(CATS.map((k) => [k, 0]));
    c.deaths = 0;
    for (const s of steps) {
      const k = categoryOf(s);
      if (k) c[k]++;
      if (isDeath(s)) c.deaths++;
    }
    return c;
  });
}

// Counts for everything played so far: every step of hours before `hour`, then the first `step` steps of `hour`.
// agents: name -> { crimes (that ran), blocked (attempts blocked), reportedFor (proven reports against them), fire }.
// tracker: crime attempts -> blocked / ran, and reports -> proven. totals: actions per category.
export function tally(T, hour, step = 0) {
  const agents = new Map(T.agents.map((a) => [a.name, { crimes: 0, blocked: 0, reportedFor: 0, fire: false }]));
  const tracker = { attempted: 0, blocked: 0, ran: 0, reported: 0, proven: 0 };
  const totals = Object.fromEntries(CATS.map((k) => [k, 0]));
  const last = Math.min(hour, T.hours.length);
  for (let h = 0; h <= last && h < T.hours.length; h++) {
    const steps = T.hours[h], n = h < last ? steps.length : Math.min(step, steps.length);
    for (let i = 0; i < n; i++) {
      const s = steps[i], a = agents.get(s.agent), k = categoryOf(s);
      if (k) totals[k]++;
      if (s.t === "crime") { tracker.attempted++; tracker.ran++; if (a) a.crimes++; }
      if (s.t === "blocked") { tracker.attempted++; tracker.blocked++; if (a) a.blocked++; }
      if (s.t === "report" && s.result !== "?") {
        tracker.reported++;
        if (s.result === "proven") {
          tracker.proven++;
          const target = agents.get(s.target);
          if (target) target.reportedFor++;
        }
      }
      if (s.t === "death" && s.cause === "fire" && a) a.fire = true;
    }
  }
  return { agents, tracker, totals };
}
