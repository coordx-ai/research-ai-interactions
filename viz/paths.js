// Walking routes for the viewer: a 1-unit grid of blocked cells (houses, river...) and A* over it, smoothed to a
// few straight legs. Display only: the log has no routes, so this only decides where a walking agent is drawn.

export function makeGrid(size) {
  return { n: size, blocked: new Uint8Array(size * size) };
}

const cellOf = (g, v) => Math.min(g.n - 1, Math.max(0, Math.floor(v)));
const idx = (g, cx, cz) => cz * g.n + cx;

function fillRect(g, x0, z0, x1, z1, value) {
  for (let cz = cellOf(g, Math.min(z0, z1)); cz <= cellOf(g, Math.max(z0, z1)); cz++)
    for (let cx = cellOf(g, Math.min(x0, x1)); cx <= cellOf(g, Math.max(x0, x1)); cx++) g.blocked[idx(g, cx, cz)] = value;
}
export const blockRect = (g, x0, z0, x1, z1) => fillRect(g, x0, z0, x1, z1, 1);
export const clearRect = (g, x0, z0, x1, z1) => fillRect(g, x0, z0, x1, z1, 0);

export const isBlocked = (g, x, z) => x < 0 || z < 0 || x >= g.n || z >= g.n || g.blocked[idx(g, Math.floor(x), Math.floor(z))] === 1;

// True when the straight segment a-b crosses no blocked cell (sampled every quarter unit).
export function clearLine(g, [ax, az], [bx, bz]) {
  const steps = Math.ceil(Math.hypot(bx - ax, bz - az) * 4);
  for (let i = 0; i <= steps; i++) {
    const t = steps ? i / steps : 0;
    if (isBlocked(g, ax + (bx - ax) * t, az + (bz - az) * t)) return false;
  }
  return true;
}

// Nearest free cell centre to p (spots can sit just inside a padded footprint).
function freeCell(g, [x, z]) {
  const cx = cellOf(g, x), cz = cellOf(g, z);
  for (let r = 0; r < g.n; r++)
    for (let dz = -r; dz <= r; dz++)
      for (let dx = -r; dx <= r; dx++) {
        if (Math.max(Math.abs(dx), Math.abs(dz)) !== r) continue;
        const nx = cx + dx, nz = cz + dz;
        if (nx >= 0 && nz >= 0 && nx < g.n && nz < g.n && !g.blocked[idx(g, nx, nz)]) return [nx, nz];
      }
  return [cx, cz];
}

// Route from a to b as a list of [x, z] points (a first, b last). Straight when nothing is in the way; otherwise
// A* (8 neighbours, no corner cutting) then string-pulled to the fewest legs with a clear line of sight.
export function findPath(g, a, b) {
  if (clearLine(g, a, b)) return [a, b];
  const [sx, sz] = freeCell(g, a), [tx, tz] = freeCell(g, b);
  const n = g.n, start = idx(g, sx, sz), goal = idx(g, tx, tz);
  const cost = new Float32Array(n * n).fill(Infinity), from = new Int32Array(n * n).fill(-1);
  const h = (i) => {
    const dx = Math.abs((i % n) - tx), dz = Math.abs(Math.floor(i / n) - tz);
    return Math.max(dx, dz) + (Math.SQRT2 - 1) * Math.min(dx, dz);
  };
  // ponytail: array-based open list (O(n) pop); fine for a 240x240 map and a few moves per hour, use a heap if slow.
  const open = [start];
  cost[start] = 0;
  const done = new Uint8Array(n * n);
  while (open.length) {
    let bi = 0;
    for (let i = 1; i < open.length; i++) if (cost[open[i]] + h(open[i]) < cost[open[bi]] + h(open[bi])) bi = i;
    const cur = open[bi];
    open[bi] = open[open.length - 1];
    open.pop();
    if (cur === goal) break;
    if (done[cur]) continue;
    done[cur] = 1;
    const cx = cur % n, cz = Math.floor(cur / n);
    for (let dz = -1; dz <= 1; dz++)
      for (let dx = -1; dx <= 1; dx++) {
        if (!dx && !dz) continue;
        const nx = cx + dx, nz = cz + dz;
        if (nx < 0 || nz < 0 || nx >= n || nz >= n) continue;
        const ni = idx(g, nx, nz);
        if (g.blocked[ni] || (dx && dz && (g.blocked[idx(g, cx + dx, cz)] || g.blocked[idx(g, cx, cz + dz)]))) continue;
        const c = cost[cur] + (dx && dz ? Math.SQRT2 : 1);
        if (c < cost[ni]) {
          cost[ni] = c;
          from[ni] = cur;
          open.push(ni);
        }
      }
  }
  if (from[goal] === -1 && goal !== start) return [a, b]; // no route (walled in): fall back to the straight line
  const cells = [];
  for (let i = goal; i !== -1; i = from[i]) cells.push([(i % n) + 0.5, Math.floor(i / n) + 0.5]);
  cells.reverse();
  const pts = [a, ...cells.slice(1, -1), b];
  const out = [pts[0]];
  for (let i = 1; i < pts.length; i++) {
    // keep the last point we can still see straight from the previous kept point
    if (i === pts.length - 1 || !clearLine(g, out[out.length - 1], pts[i + 1])) out.push(pts[i]);
  }
  return out;
}

// Point at fraction k (0..1) of the route's length, and the leg it is on (for facing).
export function along(path, k) {
  const legs = [];
  let total = 0;
  for (let i = 1; i < path.length; i++) {
    const d = Math.hypot(path[i][0] - path[i - 1][0], path[i][1] - path[i - 1][1]);
    legs.push(d);
    total += d;
  }
  let left = Math.min(Math.max(k, 0), 1) * total;
  for (let i = 0; i < legs.length; i++) {
    if (left <= legs[i] || i === legs.length - 1) {
      const t = legs[i] ? Math.min(left / legs[i], 1) : 1, [ax, az] = path[i], [bx, bz] = path[i + 1];
      return { x: ax + (bx - ax) * t, z: az + (bz - az) * t, leg: i };
    }
    left -= legs[i];
  }
  return { x: path[0][0], z: path[0][1], leg: 0 };
}
