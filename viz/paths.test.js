import test from "node:test";
import assert from "node:assert/strict";
import { makeGrid, blockRect, clearRect, findPath, clearLine, along, isBlocked } from "./paths.js";

// Every leg of a route must have a clear line of sight (so no sampled point is inside a blocked cell).
const routeClear = (g, path) => path.slice(1).every((p, i) => clearLine(g, path[i], p));

test("straight line when nothing is in the way", () => {
  const g = makeGrid(20);
  assert.deepEqual(findPath(g, [2, 2], [15, 15]), [[2, 2], [15, 15]]);
});

test("walks around a house instead of through it", () => {
  const g = makeGrid(30);
  blockRect(g, 10, 5, 18, 25); // a house between start and goal
  const p = findPath(g, [5, 15], [25, 15]);
  assert.ok(p.length > 2, "detours");
  assert.ok(routeClear(g, p), "no leg crosses the house");
  assert.deepEqual(p[0], [5, 15]);
  assert.deepEqual(p[p.length - 1], [25, 15]);
});

test("crosses a river only at the bridge", () => {
  const g = makeGrid(40);
  blockRect(g, 18, 0, 22, 39); // river
  clearRect(g, 18, 30, 22, 32); // bridge
  const p = findPath(g, [5, 5], [35, 5]);
  assert.ok(routeClear(g, p));
  assert.ok(p.some(([, z]) => z >= 29), "goes via the bridge");
});

test("along() moves by distance along the legs", () => {
  const path = [[0, 0], [10, 0], [10, 10]];
  assert.deepEqual(along(path, 0.5), { x: 10, z: 0, leg: 0 });
  assert.deepEqual(along(path, 0.75), { x: 10, z: 5, leg: 1 });
  assert.deepEqual(along(path, 1), { x: 10, z: 10, leg: 1 });
  assert.ok(isBlocked(makeGrid(5), -1, 0));
});
