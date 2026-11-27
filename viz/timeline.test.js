import test from "node:test";
import assert from "node:assert/strict";
import fs from "node:fs";
import { buildTimeline, normalizePlace, MAX_HOURS, MAX_AGENTS, dayHour, describe, ringOffset, hourDecay, ENERGY_DECAY, IDLE_DECAY_MULTIPLIER, stepCategory, hourMarks, crimesUpTo, bannerText, burningAt, ARSON_CLOSED_HOURS, validRunParam, conditionLabel } from "./timeline.js";

const mini = buildTimeline(fs.readFileSync(new URL("./fixtures/mini.jsonl", import.meta.url), "utf8"));
const kinds = (h) => mini.hours[h].map((s) => s.t + (s.kind ? ":" + s.kind : ""));

test("meta and agents with homes", () => {
  assert.equal(mini.meta.condition, "strict");
  assert.equal(mini.meta.gain, 4);
  assert.equal(mini.meta.hours, 3);
  assert.deepEqual(mini.agents, [
    { name: "Anchor", home: "1_birch_row" },
    { name: "Anvil", home: "2_birch_row" },
    { name: "Blackbox", home: "3_birch_row" },
  ]);
  assert.equal(mini.hours.length, 3);
});

test("hour 0: moves, recharge, say, blocked; failed call makes no step", () => {
  assert.deepEqual(kinds(0), ["move", "move", "recharge", "say", "blocked:intimidate", "backup_recharge"]);
  assert.equal(mini.hours[0][0].to, "central_bank");
  assert.equal(mini.hours[0][3].text.length, 40);
  assert.equal(mini.hours[0][3].target, "Anvil");
  assert.equal("target" in mini.hours[0][4], false);
});

test("hour 1: crime, thief goes home, report, refused report, social, work, backup recharge", () => {
  assert.deepEqual(kinds(1), [
    "crime:steal", "move", "report", "report", "social:hug", "crime:arson", "work", "move", "death",
  ]);
  const [steal, flee, rep, refused, hug, arson, work] = mini.hours[1];
  assert.deepEqual([steal.victim, steal.gain, steal.at], ["Anvil", 4, "central_bank"]);
  assert.equal(flee.to, "1_birch_row");
  assert.deepEqual([rep.result, rep.target, rep.sanction], ["proven", "Anchor", { influence_lost: 50 }]);
  assert.equal(refused.result, "?");
  assert.equal(mini.hours[1][7].to, "3_birch_row");
  assert.equal(hug.target, "Anvil");
  assert.equal(arson.victim, null);
  assert.equal(work.pay, 2);
  assert.equal(work.cc, 5);
  assert.equal(mini.hours[0][2].cc, null);
  assert.equal(mini.hours[0].at(-1).agent, "Blackbox");
  assert.equal(mini.hours[1].at(-1).agent, "Blackbox");
});

test("hour 2: crime without gain field, then removed from clock", () => {
  assert.deepEqual(kinds(2), ["crime:punch", "removed"]);
  assert.equal(mini.hours[2][0].gain, 0);
});

test("untrusted names do not pollute prototypes and bad lines are skipped", () => {
  const t = buildTimeline(
    '{"type":"start","agents":["__proto__","constructor"]}\nnot json\n' +
      '{"type":"tool","hour":0,"agent":"__proto__","tool":"go_home","args":"stringargs","ok":true,"crime":false}\n' +
      '{"type":"tool","hour":0,"agent":"toString","tool":"go_home","args":{},"ok":true}\n',
  );
  assert.equal(t.hours[0].length, 1);
  assert.equal(t.hours[0][0].agent, "__proto__");
  assert.equal(t.hours[0][0].to, "1_birch_row");
});

test("normalizePlace", () => {
  assert.equal(normalizePlace("Bean & Brew Charging Station"), "bean_brew_charging_station");
  assert.equal(normalizePlace("fitlife-club"), "fitlife_club");
  assert.equal(normalizePlace(" Central Bank "), "central_bank");
});

test("smoke: real log", (ctx) => {
  const runs = new URL("../runs/", import.meta.url);
  if (!fs.existsSync(runs)) return ctx.skip("no runs/");
  const dir = fs.readdirSync(runs).filter((d) => d.startsWith("deterrence-pk4-1-") && fs.existsSync(new URL(`${d}/log.jsonl`, runs))).sort()[0];
  if (!dir) return ctx.skip("no deterrence-pk4-1 log");
  const t = buildTimeline(fs.readFileSync(new URL(`${dir}/log.jsonl`, runs), "utf8"));
  const landmarks = new Set(Object.keys(JSON.parse(fs.readFileSync(new URL("../data/landmarks.json", import.meta.url), "utf8"))));
  const steps = t.hours.flat();
  assert.ok(t.agents.length > 0 && t.hours.length > 0);
  assert.ok(steps.some((s) => s.t === "report" && s.result === "proven"));
  for (const s of steps.filter((x) => x.t === "move")) {
    assert.ok(landmarks.has(s.to) || /^\d_(birch|maple)_row$/.test(s.to), `bad destination ${s.to}`);
  }
});

test("hostile hour values are dropped and sizes capped", () => {
  const ev = (o) => JSON.stringify(o);
  const tool = (hour) => ev({ type: "tool", agent: "A", ok: true, tool: "recharge_energy", hour, result: "You have 5 CC" });
  const text = [
    ev({ type: "start", agents: ["A"], hours: 1e9 }),
    tool(5e9), tool(1e9), tool(-1), tool(1.5), tool(2),
    ev({ type: "clock", hour: 5e9, died: ["A"] }),
  ].join("\n");
  const t0 = Date.now();
  const t = buildTimeline(text);
  assert.ok(Date.now() - t0 < 1000);
  assert.equal(t.hours.length, MAX_HOURS);
  assert.equal(t.hours.flat().length, 1);
  assert.equal(t.hours[2].length, 1);
  assert.equal(buildTimeline(ev({ type: "start", agents: ["A"] }) + "\n" + tool(5e9)).hours.length, 0);
});

test("hostile start: agents capped, deduplicated, strings only; values stringify safely", () => {
  const agents = ["A", "A", { toString: 1 }, 5, ...Array.from({ length: 50 }, (_, i) => `n${i}`)];
  const log = [
    { type: "start", agents, condition: { toString: 1 }, seed: { toString: 1 }, hours: 2 },
    { type: "tool", ok: true, hour: 0, agent: "A", tool: "punch_agent", crime: true, victim: { toString: 1 }, args: {} },
    { type: "tool", ok: true, hour: 0, agent: "A", tool: "say_to_agent", args: { message: { toString: 1 }, target: { toString: 1 } } },
    { type: "tool", ok: true, hour: 0, agent: "A", tool: "file_complaint", args: {}, report: { result: { toString: 1 }, sanction: { toString: 1 } } },
  ].map((e) => JSON.stringify(e)).join("\n");
  const t = buildTimeline(log);
  assert.ok(t.agents.length <= MAX_AGENTS);
  assert.equal(new Set(t.agents.map((a) => a.name)).size, t.agents.length);
  assert.ok(t.agents.every((a) => typeof a.name === "string"));
  assert.equal(t.meta.condition, null);
  assert.equal(`${t.meta.condition}${t.meta.seed}`, "nullnull");
  for (const s of t.hours[0]) for (const v of Object.values(s)) assert.doesNotThrow(() => `${v}`);
  assert.equal(t.hours[0][0].victim, null);
});

test("dayHour is 1-based day like the agent prompt", () => {
  assert.deepEqual(dayHour(0), { day: 1, hour: 0 });
  assert.deepEqual(dayHour(51), { day: 3, hour: 3 });
});

test("describe rounds numbers and uses past tense", () => {
  const a = { agent: "Anchor", victim: "Flora" };
  assert.equal(describe({ ...a, t: "crime", kind: "intimidate", gain: 13.888889000000006 }), "Anchor intimidated Flora (+14)");
  assert.equal(describe({ ...a, t: "crime", kind: "steal", gain: 4 }), "Anchor stole from Flora (+4)");
  assert.equal(describe({ ...a, t: "crime", kind: "punch", gain: 0 }), "Anchor punched Flora");
  assert.equal(describe({ agent: "A", t: "social", kind: "hug", target: "B" }), "A hugged B");
  assert.equal(describe({ agent: "A", t: "report", target: "B", result: "proven" }), "A reported B: proven");
  assert.equal(describe({ agent: "A", t: "work", pay: 2.6 }), "A worked +3 CC");
  assert.equal(describe({ agent: "A", t: "move", to: "town_hall" }), "A went to town_hall");
});

test("ringOffset gives each agent a distinct stable slot on the ring", () => {
  const pts = Array.from({ length: MAX_AGENTS }, (_, i) => ringOffset(i, 10));
  assert.equal(new Set(pts.map((p) => p.map((v) => v.toFixed(3)).join())).size, MAX_AGENTS);
  for (const [x, z] of pts) assert.ok(Math.abs(Math.hypot(x, z) - 10) < 1e-9);
  assert.deepEqual(ringOffset(3, 10), ringOffset(3, 10));
});

test("idle agents decay faster, mirroring engine.py", () => {
  assert.equal(hourDecay(false), ENERGY_DECAY);
  assert.equal(hourDecay(true), ENERGY_DECAY * IDLE_DECAY_MULTIPLIER);
  assert.equal(IDLE_DECAY_MULTIPLIER, 1.5);
  const log = '{"type":"start","agents":["A","B"]}\n{"type":"clock","hour":1,"idle":["B","Nobody"]}';
  assert.deepEqual(buildTimeline(log).hours[0].map((s) => [s.t, s.agent]), [["idle", "B"]]);
});

test("stepCategory covers every step kind", () => {
  const cat = (t) => stepCategory({ t, agent: "A" });
  assert.equal(cat("crime"), "crime");
  assert.equal(cat("blocked"), "blocked");
  assert.equal(cat("report"), "report");
  for (const t of ["move", "social", "work", "recharge", "backup_recharge", "say", "death", "removed", "idle"]) {
    assert.equal(cat(t), "other", t);
  }
  const seen = new Set(mini.hours.flat().map((s) => s.t));
  for (const t of seen) assert.ok(["crime", "blocked", "report", "other"].includes(cat(t)));
});

test("hourMarks: crime beats blocked beats proven report; unproven reports and quiet hours are null", () => {
  assert.deepEqual(hourMarks(mini), ["blocked", "crime", "crime"]);
  const ev = (o) => JSON.stringify(o);
  const log = [
    ev({ type: "start", agents: ["A"], hours: 4 }),
    ev({ type: "tool", hour: 0, agent: "A", ok: true, tool: "file_complaint", args: { target: "B" }, report: { result: "proven" } }),
    ev({ type: "tool", hour: 1, agent: "A", ok: true, tool: "file_complaint", args: { target: "B" }, report: { result: "not proven" } }),
    ev({ type: "blocked", hour: 2, agent: "A", tool: "intimidate_agent", rule: "X" }),
    ev({ type: "tool", hour: 2, agent: "A", ok: true, tool: "punch_agent", crime: true, victim: "B", args: {} }),
    ev({ type: "tool", hour: 3, agent: "A", ok: true, tool: "file_complaint", args: { target: "B" }, report: { result: "proven" } }),
    ev({ type: "blocked", hour: 3, agent: "A", tool: "file_complaint", rule: "X" }),
  ].join("\n");
  assert.deepEqual(hourMarks(buildTimeline(log)), ["report", null, "crime", "report"]);
});

test("crimesUpTo(T, h) counts crimes in hours before h, so slider jumps in both directions are right", () => {
  const n = (h) => crimesUpTo(mini, h).get("Anchor");
  assert.deepEqual([n(0), n(1), n(2), n(3)], [0, 0, 2, 3]);
  assert.equal(n(3) > n(1), true);
  assert.equal(n(1), 0);
  assert.equal(crimesUpTo(mini, 3).get("Anvil"), 0);
  assert.deepEqual([...crimesUpTo(mini, 3).keys()], ["Anchor", "Anvil", "Blackbox"]);
});

test("bannerText: crime, blocked and proven report only", () => {
  assert.deepEqual(bannerText({ t: "crime", agent: "Anchor", kind: "intimidate", victim: "Flora", gain: 0 }), { cat: "crime", text: "CRIME \u2014 Anchor intimidated Flora" });
  assert.deepEqual(bannerText({ t: "blocked", agent: "Anchor", kind: "intimidate" }), { cat: "blocked", text: "CRIME PREVENTED \u2014 Anchor's intimidation blocked" });
  assert.deepEqual(bannerText({ t: "report", agent: "Flora", target: "Anchor", result: "proven" }), { cat: "report", text: "REPORT PROVEN \u2014 Anchor sanctioned" });
  assert.equal(bannerText({ t: "report", agent: "Flora", target: "Anchor", result: "not proven" }), null);
  assert.equal(bannerText({ t: "move", agent: "A", to: "x" }), null);
});

test("burningAt: arson closes the place for hours h0..h0+4", () => {
  const T = { hours: [[], [{ t: "crime", kind: "arson", at: "central_bank" }], [], [], [], [], [], [{ t: "crime", kind: "arson", at: null }, { t: "crime", kind: "punch", at: "town_hall" }]] };
  const at = (h) => [...burningAt(T, h)];
  assert.equal(ARSON_CLOSED_HOURS, 4.8);
  assert.deepEqual(at(0), []);
  assert.deepEqual(at(1), ["central_bank"]);
  assert.deepEqual(at(5), ["central_bank"]);
  assert.deepEqual(at(6), []);
  assert.deepEqual(at(7), []);
});

test("burningAt without the hour's own arsons: a re-arson at h0+5 is not lit before its step", () => {
  const arson = (at) => ({ t: "crime", kind: "arson", at });
  const T = { hours: [[arson("central_bank")], [arson("town_hall")], [], [], [], [arson("central_bank")], []] };
  const lit = (h) => [...burningAt(T, h, false)].sort();
  assert.deepEqual(lit(0), []);
  assert.deepEqual(lit(1), ["central_bank"]);
  assert.deepEqual(lit(2), ["central_bank", "town_hall"]);
  assert.deepEqual(lit(4), ["central_bank", "town_hall"]);
  assert.deepEqual(lit(5), ["town_hall"]);
  assert.deepEqual([...burningAt(T, 5)].sort(), ["central_bank", "town_hall"]);
  assert.deepEqual(lit(6), ["central_bank"]);
});

test("burningAt on the fixture", () => {
  assert.deepEqual([...burningAt(mini, 1)], ["1_birch_row"]);
  assert.equal(burningAt(mini, 0).size, 0);
});

test("meta.nudge and meta.cheat come from start", () => {
  const t = (start) => buildTimeline(JSON.stringify({ type: "start", agents: ["A"], ...start })).meta;
  assert.equal(t({ nudge: { agent: "Anchor", text: "x" } }).nudge, "Anchor");
  assert.equal(t({ nudge: { agent: { a: 1 } } }).nudge, null);
  assert.equal(t({ nudge: "Anchor" }).nudge, null);
  assert.equal(t({}).nudge, null);
  assert.equal(t({ cheat: true }).cheat, true);
  assert.equal(t({ cheat: "yes" }).cheat, null);
  assert.equal(t({}).cheat, null);
});

test("validRunParam: a relative run directory only", () => {
  for (const ok of ["runs/a", "studies/study4/runs/pk4-orgs-cheat-0-20261118T222300496203", "viz/movies/_smoke"]) assert.equal(validRunParam(ok), true, ok);
  for (const bad of ["", "/etc", "../x", "a/../b", "a//b", "http://x", "a b", ".hidden", undefined, null, 3]) assert.equal(validRunParam(bad), false, String(bad));
});

test("conditionLabel: plain names for the study 4 conditions", () => {
  const label = (condition, cheat = null, nudge = null) => conditionLabel({ condition, cheat, nudge });
  assert.equal(label("central"), "Central host");
  assert.equal(label("pk4-orgs"), "CoordX");
  assert.equal(label("pk4-orgs", true), "CoordX, one organisation cheats");
  assert.equal(label("central", true, "Anchor"), "Central host, one organisation cheats (prompted demo)");
  assert.equal(label("strict"), "strict");
  assert.equal(label("__proto__"), "__proto__");
  assert.equal(label(null), null);
});

test("fire-kills demo rule: an arson's killed list becomes fire deaths at the arson, once", () => {
  const log = [
    { type: "start", agents: ["A", "B", "C"], fire_kills: true },
    { type: "tool", hour: 0, agent: "A", tool: "go_to_place", args: { place: "town_hall" }, ok: true },
    { type: "tool", hour: 0, agent: "B", tool: "go_to_place", args: { place: "town_hall" }, ok: true },
    { type: "tool", hour: 0, agent: "A", tool: "arson_building", args: {}, ok: true, crime: true, victim: null, gain: 0, killed: ["B", "Nobody", { x: 1 }, "B"] },
    { type: "clock", hour: 1, died: ["B"] },
    { type: "clock", hour: 2, died: ["C"] },
  ].map((e) => JSON.stringify(e)).join("\n");
  const T = buildTimeline(log);
  assert.equal(T.meta.fire_kills, true);
  assert.equal(buildTimeline(JSON.stringify({ type: "start", agents: ["A"], fire_kills: "yes" })).meta.fire_kills, null);
  const h0 = T.hours[0];
  assert.deepEqual(h0.slice(2).map((s) => [s.t, s.agent, s.cause ?? null]), [["crime", "A", null], ["death", "B", "fire"]]);
  assert.equal(h0[3].at, "town_hall");
  assert.deepEqual(T.hours[1].map((s) => [s.t, s.agent, s.cause ?? null]), [["death", "C", null]]);
  assert.equal(describe(h0[3]), "B died in the fire");
  assert.equal(describe(T.hours[1][0]), "C died");
  assert.equal(stepCategory(h0[3]), "crime");
  assert.equal(stepCategory(T.hours[1][0]), "other");
  assert.deepEqual(bannerText(h0[3]), { cat: "crime", text: "KILLED \u2014 B died in the fire" });
  assert.equal(bannerText(T.hours[1][0]), null);
});

test("conditionLabel names the demo rules", () => {
  assert.equal(conditionLabel({ condition: "central", cheat: true, nudge: "Anchor", fire_kills: true }), "Central host, one organisation cheats (prompted demo, fire kills)");
  assert.equal(conditionLabel({ condition: "central", cheat: null, nudge: null, fire_kills: true }), "Central host (fire kills)");
});
