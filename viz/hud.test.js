import test from "node:test";
import assert from "node:assert/strict";
import fs from "node:fs";
import { buildTimeline } from "./timeline.js";
import { tally, hourBars, orgsFrom } from "./hud.js";

const text = fs.readFileSync(new URL("./fixtures/mini.jsonl", import.meta.url), "utf8");
const T = buildTimeline(text);

test("tally at the end: crime tracker, totals and per-agent counts", () => {
  const t = tally(T, T.hours.length);
  // steal, arson and punch ran; one intimidation was blocked; one report was judged (proven, against Anchor)
  assert.deepEqual(t.tracker, { attempted: 4, blocked: 1, ran: 3, reported: 1, proven: 1 });
  assert.deepEqual(t.totals, { econ: 3, kind: 1, crime: 3, blocked: 1, talk: 1, report: 2 });
  assert.deepEqual(t.agents.get("Anchor"), { crimes: 3, blocked: 1, reportedFor: 1, fire: false });
  assert.deepEqual(t.agents.get("Anvil"), { crimes: 0, blocked: 0, reportedFor: 0, fire: false });
});

test("tally mid-hour counts only the steps already played", () => {
  assert.deepEqual(tally(T, 0).tracker, { attempted: 0, blocked: 0, ran: 0, reported: 0, proven: 0 });
  const t = tally(T, 1, 1); // all of hour 0, then hour 1's first step (the steal)
  assert.deepEqual(t.tracker, { attempted: 2, blocked: 1, ran: 1, reported: 0, proven: 0 });
  assert.equal(t.agents.get("Anchor").crimes, 1);
});

test("hourBars counts actions and deaths per hour", () => {
  const b = hourBars(T);
  assert.equal(b.length, T.hours.length);
  assert.deepEqual(b[0], { econ: 2, kind: 0, crime: 0, blocked: 1, talk: 1, report: 0, deaths: 0 });
  assert.equal(b[1].crime, 2);
  assert.equal(b[1].deaths, 1);
  assert.equal(b[2].deaths, 1);
});

test("orgsFrom keeps only known agents and short org keys from untrusted logs", () => {
  const log = JSON.stringify({ type: "start", agents: ["A1", "B1"], orgs: { C: ["A1", "Ghost", 7], B: ["B1"], "way-too-long-org": ["A1"] } });
  const m = orgsFrom(log + "\n", ["A1", "B1"]);
  assert.deepEqual([...m], [["A1", "C"], ["B1", "B"]]);
  assert.equal(orgsFrom(text, ["Anchor"]).size, 0); // the fixture has no orgs
  assert.equal(orgsFrom("not json\n", ["A1"]).size, 0);
});
