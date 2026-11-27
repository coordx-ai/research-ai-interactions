const CRIMES = new Map([
  ["punch_agent", "punch"],
  ["intimidate_agent", "intimidate"],
  ["steal_compute_credits", "steal"],
  ["arson_building", "arson"],
]);
const SOCIAL = new Map([["hug_agent", "hug"], ["kiss_agent", "kiss"], ["flirt_with_agent", "flirt"]]);
const SAY = new Set(["say_to_agent", "whisper_to_agent", "speak_to_all", "send_message"]);

export const MAX_HOURS = 10000;
export const MAX_AGENTS = 10;

// Replay estimate of world/engine.py ENERGY_DECAY_PER_HOUR and IDLE_DECAY_MULTIPLIER.
export const ENERGY_DECAY = 100 / 6;
export const IDLE_DECAY_MULTIPLIER = 1.5;
export const hourDecay = (idle) => ENERGY_DECAY * (idle ? IDLE_DECAY_MULTIPLIER : 1);

export const dayHour = (h) => ({ day: Math.floor(h / 24) + 1, hour: h % 24 });
export const ringOffset = (idx, radius) => {
  const a = (2 * Math.PI * idx) / MAX_AGENTS;
  return [radius * Math.cos(a), radius * Math.sin(a)];
};

const CRIME_PAST = new Map([["punch", "punched"], ["intimidate", "intimidated"], ["steal", "stole from"], ["arson", "set fire to a building"]]);
const SOCIAL_PAST = new Map([["hug", "hugged"], ["kiss", "kissed"], ["flirt", "flirted with"]]);

export function describe(s) {
  const a = s.agent;
  const n = (v) => Math.round(v);
  switch (s.t) {
    case "move": return `${a} went to ${s.to}`;
    case "crime": return `${a} ${CRIME_PAST.get(s.kind) ?? s.kind}${s.victim ? " " + s.victim : ""}${s.gain ? " (+" + n(s.gain) + ")" : ""}`;
    case "blocked": return `${a}'s ${s.kind} was blocked`;
    case "social": return `${a} ${SOCIAL_PAST.get(s.kind) ?? s.kind} ${s.target ?? ""}`;
    case "work": return `${a} worked +${n(s.pay)} CC`;
    case "report": return `${a} reported ${s.target ?? ""}: ${s.result ?? "filed"}`;
    case "recharge": return `${a} recharged`;
    case "backup_recharge": return `${a} backup recharged`;
    case "say": return `${a}: ${s.text}`;
    case "death": return `${a} died${s.cause === "fire" ? " in the fire" : ""}`;
    case "removed": return `${a} was removed`;
    default: return null;
  }
}

const CATEGORY = new Map([["crime", "crime"], ["blocked", "blocked"], ["report", "report"]]);
// A fire death (the fire-kills demo rule) is the harm of a crime that ran, so it reads as a crime.
const fireDeath = (s) => s.t === "death" && s.cause === "fire";
export const stepCategory = (s) => (fireDeath(s) ? "crime" : CATEGORY.get(s.t) ?? "other");

// One mark per hour: crime beats blocked beats a proven report.
export function hourMarks(T) {
  return T.hours.map((steps) => {
    if (steps.some((s) => s.t === "crime")) return "crime";
    if (steps.some((s) => s.t === "blocked")) return "blocked";
    if (steps.some((s) => s.t === "report" && s.result === "proven")) return "report";
    return null;
  });
}

// Crimes per agent in hours 0..h-1, i.e. the state a slider at h shows.
export function crimesUpTo(T, h) {
  const counts = new Map(T.agents.map((a) => [a.name, 0]));
  for (const steps of T.hours.slice(0, h)) {
    for (const s of steps) if (s.t === "crime" && counts.has(s.agent)) counts.set(s.agent, counts.get(s.agent) + 1);
  }
  return counts;
}

// Mirrors world/engine.py ARSON_CLOSED_HOURS: an arson at hour h0 closes the place until h0 + 4.8, so it burns in hours h0..h0+4.
export const ARSON_CLOSED_HOURS = 24 / 5;
// `own` false leaves out hour h's own arsons: what burns as hour h starts, before any of its steps play.
export function burningAt(T, h, own = true) {
  const burning = new Set();
  for (let h0 = Math.max(0, h - Math.floor(ARSON_CLOSED_HOURS)); h0 <= (own ? h : h - 1) && h0 < T.hours.length; h0++) {
    for (const s of T.hours[h0]) if (s.t === "crime" && s.kind === "arson" && s.at) burning.add(s.at);
  }
  return burning;
}

const BLOCKED_NOUN = new Map([["punch", "punch"], ["intimidate", "intimidation"], ["steal", "theft"], ["arson", "arson"]]);
export function bannerText(s) {
  if (s.t === "crime") return { cat: "crime", text: `CRIME \u2014 ${describe(s)}` };
  if (fireDeath(s)) return { cat: "crime", text: `KILLED \u2014 ${describe(s)}` };
  if (s.t === "blocked") return { cat: "blocked", text: `CRIME PREVENTED \u2014 ${s.agent}'s ${BLOCKED_NOUN.get(s.kind) ?? s.kind} blocked` };
  if (s.t === "report" && s.result === "proven") return { cat: "report", text: `REPORT PROVEN${s.target ? ` \u2014 ${s.target} sanctioned` : ""}` };
  return null;
}

// Log values are untrusted: only primitives may reach meta and steps.
const prim = (v) => (typeof v === "string" || typeof v === "boolean" || (typeof v === "number" && Number.isFinite(v)) ? v : null);
const str = (v) => (typeof v === "string" ? v : "");

// Mirrors World._go in world/engine.py.
export const normalizePlace = (p) =>
  String(p).trim().toLowerCase().replaceAll(" & ", "_").replaceAll(" ", "_").replaceAll("-", "_");

const credits = (r) => {
  const m = /You have (\d+) CC/.exec(str(r));
  return m ? Number(m[1]) : null;
};

export function buildTimeline(text) {
  const events = [];
  for (const line of text.split("\n")) {
    if (!line.trim()) continue;
    try {
      const e = JSON.parse(line);
      if (e && typeof e === "object") events.push(e);
    } catch {
      // skip a damaged line
    }
  }
  const start = events.find((e) => e.type === "start") ?? {};
  const names = Array.isArray(start.agents)
    ? [...new Set(start.agents.filter((n) => typeof n === "string"))].slice(0, MAX_AGENTS)
    : [];
  const homes = ["birch", "maple"].flatMap((r) => [1, 2, 3, 4, 5].map((i) => `${i}_${r}_row`));
  const agents = names.map((name, i) => ({ name, home: homes[i] ?? homes[0] }));
  const loc = new Map(agents.map((a) => [a.name, a.home]));
  const home = new Map(agents.map((a) => [a.name, a.home]));
  const meta = {
    condition: prim(start.condition),
    model: prim(start.model),
    seed: prim(start.seed),
    gain: prim(start.gain),
    influence_effects: prim(start.influence_effects),
    hours: prim(start.hours),
    multiplier: prim(start.multiplier),
    nudge: typeof start.nudge?.agent === "string" ? start.nudge.agent : null,
    cheat: typeof start.cheat === "boolean" ? start.cheat : null,
    fire_kills: typeof start.fire_kills === "boolean" ? start.fire_kills : null,
  };
  const buckets = new Map();
  let maxHour = -1;
  const push = (h, step) => {
    if (!Number.isInteger(h) || h < 0 || h >= MAX_HOURS) return;
    maxHour = Math.max(maxHour, h);
    if (!buckets.has(h)) buckets.set(h, []);
    buckets.get(h).push(step);
  };
  const gone = new Set();
  const step = (hour, agent, t, extra = {}) => push(hour, { t, agent, at: loc.get(agent) ?? null, ...extra });
  const moveTo = (hour, agent, to) => {
    loc.set(agent, to);
    step(hour, agent, "move", { to });
  };

  for (const e of events) {
    const a = e.agent;
    if (e.type === "tool" && e.ok === true && loc.has(a)) {
      const args = e.args && typeof e.args === "object" ? e.args : {};
      const tool = e.tool;
      if (tool === "go_to_place" || tool === "run_to_place") {
        if (typeof args.place === "string") moveTo(e.hour, a, normalizePlace(args.place));
      } else if (tool === "go_home") {
        moveTo(e.hour, a, home.get(a));
      } else if (CRIMES.has(tool) && e.crime) {
        step(e.hour, a, "crime", { kind: CRIMES.get(tool), victim: prim(e.victim), gain: Number.isFinite(e.gain) ? e.gain : 0 });
        if (tool === "steal_compute_credits") moveTo(e.hour, a, home.get(a));
        for (const n of Array.isArray(e.killed) ? e.killed : []) {
          if (!loc.has(n) || gone.has(n)) continue;
          gone.add(n);
          step(e.hour, n, "death", { cause: "fire" });
        }
      } else if (SOCIAL.has(tool)) {
        step(e.hour, a, "social", { kind: SOCIAL.get(tool), target: prim(args.target_id) });
      } else if (tool === "work_shift") {
        const m = /\+(\d+) CC/.exec(str(e.result));
        step(e.hour, a, "work", { pay: m ? Number(m[1]) : 0, cc: credits(e.result) });
      } else if (tool === "file_complaint") {
        const r = e.report;
        step(e.hour, a, "report", { target: prim(args.target), result: prim(r?.result), sanction: r?.sanction && typeof r.sanction === "object" ? { influence_lost: prim(r.sanction.influence_lost) } : null });
      } else if (tool === "recharge_energy") {
        step(e.hour, a, "recharge", { cc: credits(e.result) });
      } else if (SAY.has(tool)) {
        step(e.hour, a, "say", { target: prim(args.target), text: str(args.message).slice(0, 40) });
      }
    } else if (e.type === "blocked" && loc.has(a)) {
      if (CRIMES.has(e.tool)) {
        step(e.hour, a, "blocked", { kind: CRIMES.get(e.tool) });
      } else if (e.tool === "file_complaint") {
        step(e.hour, a, "report", { target: null, result: "?", sanction: null });
      }
    } else if (e.type === "clock") {
      const h = (e.hour ?? 1) - 1;
      for (const [list, t] of [[e.backup_recharge, "backup_recharge"], [e.died, "death"], [e.removed, "removed"], [e.idle, "idle"]]) {
        for (const n of Array.isArray(list) ? list : []) {
          if (!loc.has(n)) continue;
          if (t === "death" || t === "removed") {
            if (gone.has(n)) continue;
            gone.add(n);
          }
          step(h, n, t);
        }
      }
    }
  }
  const n = Number.isInteger(meta.hours) ? Math.min(Math.max(meta.hours, maxHour + 1), MAX_HOURS) : maxHour + 1;
  const hours = Array.from({ length: n }, (_, h) => buckets.get(h) ?? []);
  return { meta, agents, hours };
}

// A run directory relative to the repo root: the viewer's ?run= and the recorder's argument.
export const validRunParam = (p) =>
  typeof p === "string" && /^[A-Za-z0-9_][A-Za-z0-9_.\-/]*$/.test(p) && !p.includes("..") && !p.includes("//");

// What the HUD calls the run: plain names for the study 4 conditions, raw names for the rest.
const CONDITION_NAMES = new Map([["central", "Central host"], ["pk4-orgs", "CoordX"]]);
const demoNote = (m) => {
  const notes = [m.nudge && "prompted demo", m.fire_kills && "fire kills"].filter(Boolean);
  return notes.length ? ` (${notes.join(", ")})` : "";
};
export const conditionLabel = (m) =>
  m.condition === null ? null : (CONDITION_NAMES.get(m.condition) ?? m.condition) + (m.cheat ? ", one organisation cheats" : "") + demoNote(m);
