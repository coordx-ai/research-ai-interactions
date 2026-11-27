import * as THREE from "three";
import { GLTFLoader } from "three/addons/loaders/GLTFLoader.js";
import { OrbitControls } from "three/addons/controls/OrbitControls.js";
import * as SkeletonUtils from "three/addons/utils/SkeletonUtils.js";
import { buildTimeline, dayHour, describe, ringOffset, hourDecay, stepCategory, hourMarks, crimesUpTo, bannerText, burningAt, validRunParam, conditionLabel } from "./timeline.js";

// All log-derived text reaches the DOM only through textContent (see el()).
const $ = (id) => document.getElementById(id);
const el = (tag, cls, text) => {
  const e = document.createElement(tag);
  if (cls) e.className = cls;
  if (text !== undefined) e.textContent = text;
  return e;
};

const HOUR_SECONDS = 2;
const WALK_UNITS_PER_HOUR = 150;
const ROBOT_HEIGHT = 4.5;
const STAMPS = new Map([["proven", "PROVEN"], ["not proven", "NOT PROVEN"], ["not enforced", "NOT ENFORCED"]]);
const SPEEDS = [0.25, 0.5, 1, 4, 16];
const SLOW_SPEED = 0.25;
// Flame look is in "1 unit = one map square" units; this scene is about 2x that, and a roof is about 7.5 high.
const FLAME_SCALE = 3;
const BANNER_SECONDS = 2;
const TINTS = ["#e6194b", "#3cb44b", "#4363d8", "#f58231", "#911eb4", "#42d4f4", "#f032e6", "#bfef45", "#fabed4", "#9a6324"];
// Robot clip names as exported by build_assets.py from Robot.fbx
const CLIP = { idle: "Idle", walk: "Walking", no: "No", punch: "Punch", wave: "Wave", thumbs: "ThumbsUp", yes: "Yes", death: "Death" };

const renderer = new THREE.WebGLRenderer({ antialias: true });
renderer.setPixelRatio(Math.min(devicePixelRatio, 2));
$("stage").appendChild(renderer.domElement);
const scene = new THREE.Scene();
scene.background = new THREE.Color("#8ec5e8");
scene.fog = new THREE.Fog("#8ec5e8", 250, 600);
scene.add(new THREE.HemisphereLight("#ffffff", "#5a7a3a", 1.6));
const sun = new THREE.DirectionalLight("#fff3d6", 2.2);
sun.position.set(80, 150, 40);
scene.add(sun);
const camera = new THREE.PerspectiveCamera(50, 1, 0.5, 1200);
// Looks down at 30 degrees from the south (+z), centred on the plaza (the plaza is at 120, 120 in layout.py).
const PLAZA = new THREE.Vector3(120, 0, 120);
const VIEW_DISTANCE = 58;
const VIEW_TARGET = new THREE.Vector3(PLAZA.x - 3, 0, PLAZA.z - 3);
camera.position.set(VIEW_TARGET.x, VIEW_DISTANCE * Math.sin(Math.PI / 6), VIEW_TARGET.z + VIEW_DISTANCE * Math.cos(Math.PI / 6));
const controls = new OrbitControls(camera, renderer.domElement);
controls.target.copy(VIEW_TARGET);
controls.maxPolarAngle = Math.PI / 2 - 0.05;
controls.minDistance = 12;
controls.maxDistance = 180;
controls.update();
let dragging = false, glide = null, homeAt = 0;
controls.addEventListener("start", () => { dragging = true; glide = null; homeAt = 0; });
controls.addEventListener("end", () => { dragging = false; });
const ground = new THREE.Mesh(new THREE.PlaneGeometry(3000, 3000), new THREE.MeshStandardMaterial({ color: "#6fae55" }));
ground.rotation.x = -Math.PI / 2;
ground.position.set(120, -0.02, 120);
scene.add(ground);
function resize() {
  renderer.setSize(innerWidth, innerHeight);
  camera.aspect = innerWidth / innerHeight;
  camera.updateProjectionMatrix();
}
addEventListener("resize", resize);
resize();

// ---------- assets and static scene ----------
const loader = new GLTFLoader();
const status = (msg) => {
  $("status").textContent = msg ?? "";
  $("status").style.display = msg ? "" : "none";
};
const [sceneJson, village, platformer, robotGltf] = await Promise.all([
  fetch("scene.json").then((r) => r.json()),
  loader.loadAsync("assets/village.glb"),
  loader.loadAsync("assets/platformer.glb"),
  loader.loadAsync("assets/robot.glb"),
]).catch((err) => {
  status("Could not load assets: " + err.message);
  throw err;
});
const models = new Map();
for (const g of [village, platformer]) for (const c of g.scene.children) models.set(c.name, c);

function tinted(obj, color, mix = 1) {
  obj.traverse((o) => {
    if (!o.isMesh) return;
    o.material = o.material.clone();
    if (mix === 1) o.material.color.set(color);
    else o.material.color.lerp(new THREE.Color(color), mix);
  });
}
const warned = new Set();
function instance(name, tint) {
  const src = models.get(name);
  if (!src) {
    if (!warned.has(name)) {
      warned.add(name);
      console.warn(`unknown model: ${name}`);
    }
    return null;
  }
  const c = SkeletonUtils.clone(src);
  c.position.set(0, 0, 0);
  if (tint) tinted(c, tint);
  return c;
}

const flows = [];
// A tiling blue texture with white streaks; offset.y rises each frame so the streaks run downhill.
function streaks(repeatY, base = "#2f7fd6", fall = false) {
  const c = document.createElement("canvas");
  c.width = 64;
  c.height = 128;
  const g = c.getContext("2d");
  g.fillStyle = base;
  g.fillRect(0, 0, 64, 128);
  for (let i = 0; i < (fall ? 40 : 26); i++) {
    g.fillStyle = `rgba(255,255,255,${fall ? 0.7 + (i % 3) * 0.1 : 0.3 + ((i * 37) % 5) * 0.12})`;
    const x = fall ? (i * 13) % 64 : (i * 23) % 64, y = (i * 53) % 128, h = 14 + ((i * 11) % 30), w = fall ? 3 + (i % 3) : 2 + (i % 2);
    g.fillRect(x, y, w, h);
    if (y + h > 128) g.fillRect(x, y - 128, w, h);
  }
  const t = new THREE.CanvasTexture(c);
  t.colorSpace = THREE.SRGBColorSpace;
  t.wrapS = t.wrapT = THREE.RepeatWrapping;
  t.repeat.set(1, repeatY);
  return t;
}
const flat = (w, h, d, color, x, y, z) => {
  const m = new THREE.Mesh(new THREE.BoxGeometry(w, h, d), new THREE.MeshStandardMaterial({ color }));
  m.position.set(x, y, z);
  return m;
};
const FLOWER_SPOTS = [[0.35, 0.1], [-0.3, 0.25], [0.05, -0.35], [-0.2, -0.2], [0.3, -0.2]];
for (const e of sceneJson.entries) {
  let o;
  if (e.model === "@path") {
    const [x1, z1] = e.from, [x2, z2] = e.to;
    const len = Math.hypot(x2 - x1, z2 - z1);
    o = new THREE.Mesh(new THREE.BoxGeometry(e.w ?? 2.4, 0.05, len), new THREE.MeshStandardMaterial({ color: e.tint ?? "#c9b88a" }));
    o.position.set((x1 + x2) / 2, e.y ?? 0.01, (z1 + z2) / 2);
    o.rotation.y = Math.atan2(x2 - x1, z2 - z1);
    scene.add(o);
    continue;
  }
  if (e.model === "@river") {
    const [w, len] = e.size, [x, y, z] = e.position;
    const tex = streaks(len / 12);
    flows.push({ tex, speed: 0.12 });
    const water = new THREE.Mesh(new THREE.PlaneGeometry(w, len), new THREE.MeshStandardMaterial({ map: tex, roughness: 0.15, metalness: 0.2 }));
    water.rotation.x = -Math.PI / 2;
    water.position.set(x, y + 0.04, z);
    scene.add(water);
    if (y > 0) scene.add(flat(w, y, len, "#2f7fd6", x, y / 2, z));
    for (const s of [-1, 1]) scene.add(flat(1.8, y + 0.1, len, "#b9ad8a", x + s * (w / 2 + 0.9), (y + 0.1) / 2, z));
    continue;
  }
  if (e.model === "@waterfall") {
    const [w, h] = e.size, [x, , z] = e.position;
    const tex = streaks(h / 4, "#3a86d8", true);
    flows.push({ tex, speed: 0.9 });
    const fall = new THREE.Mesh(new THREE.PlaneGeometry(w, h), new THREE.MeshBasicMaterial({ map: tex }));
    fall.position.set(x, h / 2, z + 0.05);
    scene.add(fall);
    const foamMat = new THREE.MeshBasicMaterial({ color: "#ffffff" });
    for (let i = 0; i < 14; i++) {
      const f = new THREE.Mesh(new THREE.SphereGeometry(0.55 + (i % 3) * 0.2, 8, 6), foamMat);
      f.scale.y = 0.6;
      f.position.set(x - w / 2 + 0.6 + ((i * 0.618) % 1) * (w - 1.2), 0.3 + (i % 2) * 0.2, z + 0.5 + (i % 4) * 0.45);
      scene.add(f);
    }
    continue;
  }
  if (e.model === "@flowers") {
    o = new THREE.Group();
    const tuft = new THREE.Mesh(new THREE.SphereGeometry(0.6, 8, 6), new THREE.MeshStandardMaterial({ color: "#3f8a3a" }));
    tuft.scale.y = 0.5;
    o.add(tuft);
    for (const [dx, dz] of FLOWER_SPOTS) {
      const f = new THREE.Mesh(new THREE.SphereGeometry(0.2, 6, 5), new THREE.MeshStandardMaterial({ color: e.tint ?? "#f4d03f" }));
      f.position.set(dx, 0.35, dz);
      o.add(f);
    }
    o.position.set(...e.position);
    o.rotation.y = e.rotation;
    o.scale.setScalar(e.scale);
    scene.add(o);
    continue;
  }
  if (e.model === "@sign") {
    o = new THREE.Group();
    o.add(flat(0.18, 1.8, 0.18, "#6b4a2b", 0, 0.9, 0), flat(1.4, 0.65, 0.1, "#a97c50", 0, 1.5, 0.1));
    o.position.set(...e.position);
    o.rotation.y = e.rotation;
    scene.add(o);
    continue;
  }
  if (e.model === "@lamp") {
    o = new THREE.Group();
    o.add(flat(0.2, 3.6, 0.2, "#5a4028", 0, 1.8, 0));
    o.add(new THREE.Mesh(new THREE.SphereGeometry(0.35, 8, 6), new THREE.MeshBasicMaterial({ color: "#ffe08a" })));
    o.children[1].position.y = 3.9;
    o.position.set(...e.position);
    scene.add(o);
    continue;
  }
  if (e.model === "@core") {
    const [w, h, d] = e.size;
    const tri = new THREE.Shape([new THREE.Vector2(-w / 2, 0), new THREE.Vector2(w / 2, 0), new THREE.Vector2(0, e.roof_h)]);
    const prismGeo = new THREE.ExtrudeGeometry(tri, { depth: d, bevelEnabled: false });
    prismGeo.translate(0, 0, -d / 2);
    const prism = new THREE.Mesh(prismGeo, new THREE.MeshStandardMaterial({ color: e.tint ?? "#b5603a", side: THREE.DoubleSide }));
    prism.position.y = h;
    const box = new THREE.Mesh(new THREE.BoxGeometry(w - 0.2, h, d - 0.2), new THREE.MeshStandardMaterial({ color: "#e8dcc4" }));
    box.position.y = h / 2;
    o = new THREE.Group();
    o.add(box, prism);
    o.position.set(...e.position);
    o.rotation.y = e.rotation;
    scene.add(o);
    continue;
  }
  o = instance(e.model, e.tint);
  if (!o) continue;
  // The roof texture is dark and would multiply a tint to mud; a flat colour keeps the tint true.
  if (e.tint && e.model.startsWith("Roof_")) o.traverse((m) => m.isMesh && (m.material.map = null));
  o.position.set(...e.position);
  o.rotation.y = e.rotation;
  o.scale.setScalar(e.scale);
  scene.add(o);
}

const staticObjects = scene.children.slice();

// ---------- robots ----------
const robotBox = new THREE.Box3().setFromObject(robotGltf.scene);
const robotScale = ROBOT_HEIGHT / Math.max(robotBox.max.y - robotBox.min.y, 1e-6);
const clips = new Map(robotGltf.animations.map((c) => [c.name, c]));

const hatMat = (c) => new THREE.MeshStandardMaterial({ color: c });
const mesh = (geo, c, x = 0, y = 0, z = 0) => {
  const m = new THREE.Mesh(geo, hatMat(c));
  m.position.set(x, y, z);
  return m;
};
// Hats are built for a robot 1 unit tall and scaled up; they sit on the robot root, not on the head bone.
const HATS = [
  (g) => g.add(mesh(new THREE.ConeGeometry(0.1, 0.2, 12), "#ff6b6b", 0, 0.1, 0)),
  (g) => {
    g.add(mesh(new THREE.SphereGeometry(0.11, 12, 8, 0, Math.PI * 2, 0, Math.PI / 2), "#2d6cdf"));
    g.add(mesh(new THREE.BoxGeometry(0.2, 0.01, 0.08), "#2d6cdf", 0, 0.005, 0.12));
  },
  (g) => {
    g.add(mesh(new THREE.CylinderGeometry(0.008, 0.008, 0.18), "#999999", 0, 0.09, 0));
    g.add(mesh(new THREE.SphereGeometry(0.03, 8, 8), "#ff3030", 0, 0.19, 0));
  },
  (g) => {
    g.add(mesh(new THREE.CylinderGeometry(0.08, 0.08, 0.16, 16), "#222222", 0, 0.08, 0));
    g.add(mesh(new THREE.CylinderGeometry(0.13, 0.13, 0.015, 16), "#222222"));
  },
  (g) => {
    for (const s of [-1, 1]) {
      const c = mesh(new THREE.ConeGeometry(0.05, 0.1, 8), "#e0407b", s * 0.06, 0.04, 0);
      c.rotation.z = (s * Math.PI) / 2;
      g.add(c);
    }
    g.add(mesh(new THREE.SphereGeometry(0.025, 8, 8), "#e0407b", 0, 0.04, 0));
  },
  (g) => {
    g.add(mesh(new THREE.CylinderGeometry(0.1, 0.09, 0.07, 16, 1, true), "#ffd24d", 0, 0.035, 0));
    for (let i = 0; i < 5; i++) {
      const a = (i / 5) * Math.PI * 2;
      g.add(mesh(new THREE.ConeGeometry(0.02, 0.06, 6), "#ffd24d", 0.1 * Math.cos(a), 0.095, 0.1 * Math.sin(a)));
    }
  },
  (g) => {
    const ring = mesh(new THREE.TorusGeometry(0.09, 0.012, 8, 24), "#fff3a0", 0, 0.12, 0);
    ring.rotation.x = Math.PI / 2;
    g.add(ring);
  },
  (g) => {
    for (const s of [-1, 1]) {
      const c = mesh(new THREE.ConeGeometry(0.03, 0.12, 8), "#7a1f1f", s * 0.09, 0.06, 0);
      c.rotation.z = -s * 0.4;
      g.add(c);
    }
  },
  (g) => {
    const b = mesh(new THREE.SphereGeometry(0.12, 12, 8), "#5b2a86", 0.02, 0.02, 0);
    b.scale.y = 0.35;
    g.add(b);
  },
  (g) => {
    g.add(mesh(new THREE.CylinderGeometry(0.01, 0.01, 0.08), "#999999", 0, 0.04, 0));
    const p = new THREE.Group();
    p.position.y = 0.09;
    p.add(mesh(new THREE.BoxGeometry(0.22, 0.008, 0.03), "#33aa55"));
    g.add(p);
    g.userData.spin = p;
  },
];

const overlay = $("overlay");
// Mirrors world/tools.py WORKPLACES (briefcase); bean_and_brew is both.
const WORKPLACES = ["public_library", "agent_techhub", "community_garden", "bean_and_brew_charging_station", "central_bank", "bookworm", "fitlife_club"];
const PLACE_ICONS = { police_station: "\u{1F46E} ", bean_and_brew_charging_station: "\u{1F50B}", town_hall: "\u{1F3DB} ", agent_billboard: "\u{1F4CB} " };
const placeIcon = (k) => (PLACE_ICONS[k] ?? "") + (WORKPLACES.includes(k) ? "\u{1F4BC} " : "");
const placeLabels = Object.keys(sceneJson.landmarks)
  .filter((k) => !k.endsWith("_row") && k !== "sky_wheel") // sky_wheel is still a place, but it has no model to label
  .map((k) => {
    const [x, z] = sceneJson.landmarks[k];
    const e = el("div", "plabel", placeIcon(k) + k.replaceAll("_", " "));
    overlay.append(e);
    return { e, pos: new THREE.Vector3(x, 9, z) };
  });
$("labels").addEventListener("click", () => overlay.classList.toggle("nolabels"));
const robots = new Map();

function makeRobot(name, idx) {
  const root = new THREE.Group();
  const body = SkeletonUtils.clone(robotGltf.scene);
  body.scale.setScalar(robotScale);
  body.position.y = -robotBox.min.y * robotScale;
  tinted(body, TINTS[idx % TINTS.length], 0.6);
  const mats = [];
  body.traverse((o) => {
    if (o.isMesh) mats.push({ m: o.material, base: o.material.color.clone() });
  });
  root.add(body);
  const hat = new THREE.Group();
  HATS[idx % HATS.length](hat);
  hat.scale.setScalar(ROBOT_HEIGHT);
  hat.position.y = ROBOT_HEIGHT * 0.97;
  root.add(hat);
  scene.add(root);
  const mixer = new THREE.AnimationMixer(body);
  const actions = new Map([...clips].map(([n, c]) => [n, mixer.clipAction(c)]));
  const tag = el("div", "tag");
  const label = el("div", "", name);
  const energy = el("div", "bar energy");
  const eFill = el("i");
  energy.append(eFill);
  const cc = el("div", "bar cc");
  const cFill = el("i");
  cc.append(cFill);
  const ccText = el("div", "", "");
  const warn = el("div", "warn");
  tag.append(label, warn, energy, cc, ccText);
  overlay.append(tag);
  const r = { name, idx, root, hat, mats, mixer, actions, tag, warn, eFill, cFill, ccText, crimeUntil: 0, warnShown: 0, cur: null, move: null, ghost: false, loc: null, shown: "" };
  mixer.addEventListener("finished", (ev) => {
    if (ev.action.getClip().name === CLIP.death) setGhost(r, true);
    else base(r);
  });
  return r;
}

function play(r, name, once = false) {
  const a = r.actions.get(name);
  if (!a || r.ghost || (r.dying && name !== CLIP.death)) return;
  if (r.cur === a && !once) return;
  a.reset();
  a.setLoop(once ? THREE.LoopOnce : THREE.LoopRepeat, Infinity);
  a.clampWhenFinished = name === CLIP.death;
  a.fadeIn(0.12).play();
  if (r.cur && r.cur !== a) r.cur.fadeOut(0.12);
  r.cur = a;
}
const base = (r) => play(r, r.move ? CLIP.walk : CLIP.idle);

function setGhost(r, on) {
  r.ghost = on;
  r.hat.visible = !on;
  for (const { m, base: c } of r.mats) {
    m.transparent = on;
    m.opacity = on ? 0.85 : 1;
    m.color.copy(on ? new THREE.Color("#9aa0a6") : c);
  }
}

function spot(loc, idx) {
  const [x, z] = Object.hasOwn(sceneJson.landmarks, loc) ? sceneJson.landmarks[loc] : sceneJson.landmarks.town_hall;
  const [dx, dz] = ringOffset(idx, loc.endsWith("_row") ? 5 : 7);
  return new THREE.Vector3(x + dx, 0, z + dz);
}
const face = (r, p) => {
  const dx = p.x - r.root.position.x, dz = p.z - r.root.position.z;
  if (dx || dz) r.root.rotation.y = Math.atan2(dx, dz);
};

// ---------- state replay ----------
let T = null, snaps = [], cur = null, hourIdx = 0, stepIdx = 0, tHours = 0;
let playing = false, speed = 1, hudDirty = false;
let marks = [], slowOn = true, crimesOnly = false, bannerUntil = 0, followOn = true;
const bannerQ = [];
const SLOW_CATS = new Set(["crime", "blocked"]);
const effSpeed = () => (slowOn && SLOW_CATS.has(marks[hourIdx]) ? Math.min(speed, SLOW_SPEED) : speed);
const feed = [];
const effects = [];
const flames = new Map();
const caster = new THREE.Raycaster();

// Static flame cluster over a w x h grid of squares at height y (flat colours, no flicker).
function flameGroup(w, h, y) {
  const g = new THREE.Group();
  const add = (geo, color, x, py, z) => {
    const m = new THREE.Mesh(geo, new THREE.MeshBasicMaterial({ color: new THREE.Color(...color) }));
    m.position.set(x, py, z);
    g.add(m);
  };
  add(new THREE.BoxGeometry(w * 0.6, 0.1, h * 0.6), [1, 0.6, 0.2], 0, y - 0.1, 0);
  const TONGUES = [[-0.25, -0.1, 1.0], [0.2, 0.2, 0.7], [0.1, -0.25, 1.3], [-0.15, 0.25, 0.6], [0, 0, 1.6], [0.3, -0.05, 0.5]];
  for (let i = 0; i < w; i++) for (let j = 0; j < h; j++) {
    const x = i + 0.5 - w / 2, z = j + 0.5 - h / 2;
    TONGUES.forEach(([dx, dz, ht], k) => add(new THREE.ConeGeometry(k % 2 ? 0.15 : 0.22, ht), k % 2 ? [1, 0.75, 0.15] : [1, 0.35, 0.05], x + dx, y + ht / 2 - 0.15, z + dz));
  }
  const light = new THREE.PointLight(new THREE.Color(1, 0.6, 0.2), 150, 0, 2);
  light.position.set(0, y + 1, 0);
  g.add(light);
  return g;
}
function flamesAt(place) {
  if (!Object.hasOwn(sceneJson.landmarks, place)) return null;
  const lm = sceneJson.landmarks[place];
  if (!flames.has(place)) {
    const [x, z] = lm;
    const core = sceneJson.entries.find((e) => e.model === "@core" && e.position[0] === x && e.position[2] === z);
    // The cluster covers the footprint and sits half way up the roof, so the whole roof looks alight.
    const squares = (len) => Math.min(Math.max(Math.round(len / FLAME_SCALE), 1), 4);
    scene.updateMatrixWorld();
    caster.set(new THREE.Vector3(x, 100, z), new THREE.Vector3(0, -1, 0));
    const hit = caster.intersectObjects(staticObjects, true)[0];
    const g = core ? flameGroup(squares(core.size[0]), squares(core.size[2]), 0) : flameGroup(2, 2, 0);
    g.position.set(x, hit ? hit.point.y - (core?.roof_h ?? 0) / 2 : 0, z);
    g.rotation.y = core?.rotation ?? 0;
    g.scale.setScalar(FLAME_SCALE);
    scene.add(g);
    flames.set(place, g);
  }
  return flames.get(place);
}
function syncFlames() {
  // An arson lights its building when its step plays (fireStep), not at the start of its hour.
  const burning = burningAt(T, hourIdx, false);
  for (const p of burning) flamesAt(p);
  for (const [p, g] of flames) g.visible = burning.has(p);
}
function clearFlames() {
  for (const g of flames.values()) {
    scene.remove(g);
    g.traverse((o) => { o.geometry?.dispose(); o.material?.dispose(); });
  }
  flames.clear();
}

function newState() {
  return {
    agents: new Map(T.agents.map((a) => [a.name, { loc: a.home, alive: true, energy: 100, cc: 3, idle: false, crimes: 0 }])),
    totals: { crimes: 0, blocked: 0, reports: 0, proven: 0, deaths: 0 },
  };
}
function apply(st, s) {
  const a = st.agents.get(s.agent);
  if (!a) return;
  const t = st.totals;
  switch (s.t) {
    case "move": a.loc = s.to; break;
    case "work": a.energy = Math.max(0, a.energy - 10); a.cc = s.cc ?? a.cc + s.pay; break;
    case "recharge": a.energy = 100; a.cc = s.cc ?? Math.max(0, a.cc - 1); break;
    case "backup_recharge": a.energy = 100; a.cc = Math.max(0, a.cc - 1); break;
    case "crime": {
      t.crimes++;
      const v = st.agents.get(s.victim);
      if (s.kind === "punch" && v) v.energy = Math.max(0, v.energy - 30);
      if (s.kind === "steal") {
        a.cc += s.gain;
        if (v) v.cc = Math.max(0, v.cc - s.gain);
      }
      break;
    }
    case "idle": a.idle = true; break;
    case "blocked": t.blocked++; break;
    case "report":
      if (s.result !== "?") t.reports++;
      if (s.result === "proven") t.proven++;
      break;
    case "death": case "removed": a.alive = false; t.deaths++; break;
  }
}
// Energy bars are a replay estimate, not logged values.
function endHour(st) {
  for (const a of st.agents.values()) {
    if (a.alive) a.energy = Math.max(0, a.energy - hourDecay(a.idle));
    a.idle = false;
  }
}
function buildSnaps() {
  const st = newState();
  snaps = [structuredClone(st)];
  for (const hour of T.hours) {
    for (const s of hour) apply(st, s);
    endHour(st);
    snaps.push(structuredClone(st));
  }
}

// Pan the camera (target and position together, so the view angle stays) over GLIDE_SECONDS.
// After HOME_SECONDS with no further crime the camera glides back to the default view (homeAt), unless the user took it.
const GLIDE_SECONDS = 0.8, HOME_SECONDS = 4;
function followCrime(R, other) {
  if (!followOn || dragging) return;
  if (homeAt) homeAt = performance.now() / 1000 + HOME_SECONDS;
  tmpV.copy(R.root.position).y += ROBOT_HEIGHT / 2;
  tmpV.project(camera);
  if (tmpV.z < 1 && Math.abs(tmpV.x) <= 0.6 && Math.abs(tmpV.y) <= 0.6) return;
  const to = R.root.position.clone();
  if (other) to.lerp(other.root.position, 0.5);
  to.y = 0;
  glide = { to, t: 0, from: controls.target.clone() };
  homeAt = performance.now() / 1000 + GLIDE_SECONDS + HOME_SECONDS;
}

// ---------- effects ----------
const life = (hours) => Math.max((hours * HOUR_SECONDS) / effSpeed(), 0.4);
const tmpV = new THREE.Vector3();
function bubble(anchor, text, cls = "", hours = 1, delay = 0) {
  const e = el("div", "bubble " + cls, text);
  e.style.display = "none";
  overlay.append(e);
  effects.push({ born: performance.now() / 1000 + delay, life: life(hours), anchor: anchor.clone(), el: e });
}
function meshFx(obj, hours, tick) {
  scene.add(obj);
  effects.push({ born: performance.now() / 1000, life: life(hours), obj, tick });
}
function clearEffects() {
  for (const e of effects) {
    e.el?.remove();
    if (e.obj) {
      scene.remove(e.obj);
      e.obj.traverse((o) => o.material?.dispose?.());
    }
  }
  effects.length = 0;
}
const head = (r, extra = 0) => r.root.position.clone().add(new THREE.Vector3(0, ROBOT_HEIGHT + 1.2 + extra, 0));

function rising(name, color, n, hours, from) {
  for (let i = 0; i < n; i++) {
    const o = instance(name, color);
    if (!o) return;
    o.scale.setScalar(0.5);
    const p0 = from.clone().add(new THREE.Vector3((i - (n - 1) / 2) * 1.2, ROBOT_HEIGHT, 0));
    o.position.copy(p0);
    meshFx(o, hours, (k) => {
      o.position.y = p0.y + k * 4;
      o.rotation.y += 0.08;
    });
  }
}
const CRIME_RED = "#ff2a2a";
const UP = new THREE.Vector3(0, 1, 0);
function crimeFx(R, other) {
  const vp = (other ?? R).root.position;
  const ring = new THREE.Mesh(new THREE.RingGeometry(1.6, 2.6, 40), new THREE.MeshBasicMaterial({ color: CRIME_RED, transparent: true, side: THREE.DoubleSide }));
  ring.rotation.x = -Math.PI / 2;
  meshFx(ring, 1.5, (k) => {
    ring.position.set(vp.x, 0.15, vp.z);
    ring.scale.setScalar(1 + 0.35 * Math.sin(k * Math.PI * 6));
    ring.material.opacity = k < 0.5 ? 1 : 2 * (1 - k);
  });
  if (!other) return;
  const bolt = new THREE.Mesh(new THREE.CylinderGeometry(0.15, 0.15, 1, 6), new THREE.MeshBasicMaterial({ color: CRIME_RED, transparent: true }));
  const a = new THREE.Vector3(), b = new THREE.Vector3(), d = new THREE.Vector3();
  meshFx(bolt, 1.5, (k) => {
    a.copy(R.root.position).y += ROBOT_HEIGHT / 2;
    b.copy(other.root.position).y += ROBOT_HEIGHT / 2;
    d.subVectors(b, a);
    const len = d.length();
    bolt.visible = len > 1e-3;
    if (!bolt.visible) return;
    bolt.position.copy(a).addScaledVector(d, 0.5);
    bolt.scale.y = len;
    bolt.quaternion.setFromUnitVectors(UP, d.divideScalar(len));
    bolt.material.opacity = k < 0.7 ? 1 : (1 - k) / 0.3;
  });
}
function fire(from) {
  for (let i = 0; i < 16; i++) {
    const m = new THREE.Mesh(new THREE.SphereGeometry(0.5, 6, 6), new THREE.MeshBasicMaterial({ color: i % 2 ? "#ff4a1c" : "#ffa31a", transparent: true }));
    const p0 = from.clone().add(new THREE.Vector3((Math.random() - 0.5) * 8, Math.random() * 3, (Math.random() - 0.5) * 8));
    m.position.copy(p0);
    meshFx(m, 3, (k) => {
      m.position.y = p0.y + k * 5;
      m.scale.setScalar(1 - k * 0.7);
      m.material.opacity = 1 - k;
    });
  }
}
function shield(a, b) {
  const m = new THREE.Mesh(new THREE.SphereGeometry(2.6, 16, 12), new THREE.MeshBasicMaterial({ color: "#3bd16f", transparent: true, opacity: 0.4 }));
  m.position.copy(b ? a.clone().lerp(b, 0.5) : a);
  m.position.y = 1.6;
  meshFx(m, 1.5, (k) => (m.material.opacity = 0.45 * (1 - k)));
}

function fireStep(s) {
  const R = robots.get(s.agent);
  const st = cur.agents.get(s.agent);
  if (!R || !st) return;
  const other = robots.get(s.victim ?? s.target);
  const ap = R.root.position;
  if (other) face(R, other.root.position);
  apply(cur, s);
  hudDirty = true;
  const line = describe(s);
  if (line) {
    feed.push({ text: line, cat: stepCategory(s) });
    if (feed.length > 30) feed.shift();
  }
  const banner = bannerText(s);
  if (banner) {
    bannerQ.push(banner);
    if (bannerQ.length > 20) bannerQ.shift();
  }
  if (s.t === "crime" || s.t === "blocked") followCrime(R, other);
  if (s.t === "crime") {
    st.crimes++;
    R.crimeUntil = performance.now() / 1000 + life(1.5);
    crimeFx(R, other);
  }
  switch (s.t) {
    case "move": {
      if (!st.alive) break;
      const to = spot(s.to, R.idx);
      const d = ap.distanceTo(to);
      R.move = { from: ap.clone(), to, t: 0, dur: Math.max(d / WALK_UNITS_PER_HOUR, 0.05) };
      face(R, to);
      base(R);
      break;
    }
    case "crime": {
      if (s.kind === "intimidate") { play(R, CLIP.no, true); bubble(head(R), "!!", "bad crime"); }
      else if (s.kind === "punch") { play(R, CLIP.punch, true); if (other) bubble(head(other), "Ouch!", "bad crime"); }
      else if (s.kind === "steal") {
        if (other) bubble(head(other), `-${Math.round(s.gain)} CC`, "bad crime");
        bubble(head(R, 1.2), `+${Math.round(s.gain)} CC`, "good");
      } else if (s.kind === "arson") {
        const g = flamesAt(s.at);
        if (g) g.visible = true;
        fire(g?.position ?? ap);
      }
      break;
    }
    case "blocked":
      shield(ap, other?.root.position);
      bubble(head(R), "Crime prevented!", "good", 1.5);
      break;
    case "social":
      play(R, s.kind === "kiss" ? CLIP.thumbs : CLIP.wave, true);
      rising("Heart", "#ff5fa0", 3, 1, ap);
      break;
    case "work": {
      play(R, CLIP.yes, true);
      rising("Coin", "#ffd24d", 1, 1, ap);
      bubble(head(R), `+${Math.round(s.pay)} CC`, "good");
      break;
    }
    case "report": {
      bubble(head(R), "Report!");
      const label = STAMPS.get(s.result) ?? "?";
      const at = other ? head(other) : head(R, 1.2);
      bubble(at, label, "stamp " + (s.result === "proven" ? "proven" : "notproven"), 1.5, 0.4);
      if (s.sanction && other) {
        const lost = s.sanction.influence_lost;
        bubble(head(other, 1.5), typeof lost === "number" ? `-${Math.round(lost)} Influence` : "Sanction", "bad", 1.5, 0.8);
      }
      break;
    }
    case "recharge": case "backup_recharge":
      bubble(head(R), "\u{1F50B}", "good");
      break;
    case "say":
      bubble(head(R, 0.6), s.text, "say");
      break;
    case "death": case "removed":
      R.dying = true;
      play(R, CLIP.death, true);
      if (s.t === "removed") bubble(head(R), "removed", "bad", 2);
      R.move = null;
      break;
  }
}

// ---------- playback ----------
function setTime(h) {
  clearEffects();
  glide = null;
  feed.length = 0;
  bannerQ.length = 0;
  bannerUntil = 0;
  hourIdx = h;
  stepIdx = 0;
  tHours = h;
  cur = structuredClone(snaps[h]);
  delete document.body.dataset.done;
  syncFlames();
  for (const [name, n] of crimesUpTo(T, h)) cur.agents.get(name).crimes = n;
  for (const r of robots.values()) {
    const st = cur.agents.get(r.name);
    r.move = null;
    r.root.position.copy(spot(st.loc, r.idx));
    r.root.rotation.y = 0;
    setGhost(r, false);
    r.dying = false;
    for (const a of r.actions.values()) a.stop();
    r.cur = null;
    if (st.alive) play(r, CLIP.idle);
    else {
      const d = r.actions.get(CLIP.death);
      d.reset().play();
      d.time = d.getClip().duration;
      d.paused = true;
      r.cur = d;
      setGhost(r, true);
      r.dying = true;
    }
    r.mixer.update(0);
  }
  $("slider").value = h;
  renderHud();
}

function setPlaying(on) {
  playing = on;
  if (on) delete document.body.dataset.done;
  $("play").textContent = on ? "Pause" : "Play";
}

const statRows = new Map();
function initHud() {
  const dl = $("stats");
  dl.replaceChildren();
  for (const k of ["Condition", "Seed", "Gain", "Influence off", "Day / hour", "Crimes", "Blocked", "Reports (proven)", "Deaths"]) {
    const dd = el("dd");
    dl.append(el("dt", "", k), dd);
    if (k === "Crimes" || k === "Blocked") dd.className = k.toLowerCase();
    statRows.set(k, dd);
  }
}
function renderHud() {
  const m = T.meta, t = cur.totals;
  const set = (k, v) => (statRows.get(k).textContent = String(v ?? "-"));
  set("Condition", conditionLabel(m));
  set("Seed", m.seed);
  set("Gain", m.gain);
  set("Influence off", m.influence_effects === null ? null : !m.influence_effects);
  set("Day / hour", `${dayHour(hourIdx).day} / ${dayHour(hourIdx).hour}`);
  $("alivenum").textContent = `${[...cur.agents.values()].filter((a) => a.alive).length} / ${cur.agents.size}`;
  set("Crimes", t.crimes);
  set("Blocked", t.blocked);
  set("Reports (proven)", `${t.reports} (${t.proven})`);
  set("Deaths", t.deaths);
  $("clock").textContent = `hour ${hourIdx} / ${T.hours.length}`;
  $("feedlist").replaceChildren(...feed.filter((f) => !crimesOnly || f.cat !== "other").slice(-8).map((f) => el("li", "f-" + f.cat, f.text)).reverse());
}

function drawMarks() {
  const n = T.hours.length;
  const cells = [];
  marks.forEach((m, h) => {
    if (!m) return;
    const d = el("div", "mark " + m);
    d.style.left = `${(h / n) * 100}%`;
    d.style.width = `${100 / n}%`;
    d.addEventListener("click", () => setTime(h));
    cells.push(d);
  });
  $("marks").replaceChildren(...cells);
}

function loadLog(text, label) {
  try {
    T = buildTimeline(text);
  } catch (err) {
    status("Could not read the log: " + err.message);
    return;
  }
  if (!T.agents.length || !T.hours.length) {
    status("The log has no start event or no hours.");
    return;
  }
  for (const r of robots.values()) {
    scene.remove(r.root);
    r.tag.remove();
  }
  robots.clear();
  clearFlames();
  T.agents.forEach((a, i) => robots.set(a.name, makeRobot(a.name, i)));
  $("run").textContent = label;
  $("slider").max = T.hours.length;
  marks = hourMarks(T);
  drawMarks();
  buildSnaps();
  initHud();
  setTime(0);
  setPlaying(false);
  status("");
}

const clock = new THREE.Clock();
function frame() {
  requestAnimationFrame(frame);
  const dt = Math.min(clock.getDelta(), 0.1);
  const now = performance.now() / 1000;
  const spd = effSpeed();
  $("slowed").style.display = playing && spd < speed ? "" : "none";
  if (now >= bannerUntil) {
    const b = bannerQ.shift();
    if (b) {
      $("banner").textContent = b.text;
      $("banner").className = "show " + b.cat;
      bannerUntil = now + BANNER_SECONDS;
    } else $("banner").className = "";
  }
  for (const f of flows) f.tex.offset.y += dt * f.speed;
  if (glide) {
    glide.t = Math.min(glide.t + dt / GLIDE_SECONDS, 1);
    const k = glide.t * glide.t * (3 - 2 * glide.t);
    tmpV.lerpVectors(glide.from, glide.to, k).sub(controls.target);
    controls.target.add(tmpV);
    camera.position.add(tmpV);
    if (glide.t >= 1) glide = null;
  } else if (homeAt && now >= homeAt) {
    homeAt = 0;
    glide = { to: VIEW_TARGET.clone(), t: 0, from: controls.target.clone() };
  }
  if (T) {
    if (playing) {
      tHours += (dt * spd) / HOUR_SECONDS;
      const end = T.hours.length;
      while (hourIdx < end) {
        const steps = T.hours[hourIdx];
        const f = Math.min(tHours - hourIdx, 1);
        const due = hourIdx < Math.floor(tHours) ? steps.length : Math.floor((f * steps.length) / 0.9) + 1;
        while (stepIdx < Math.min(due, steps.length)) fireStep(steps[stepIdx++]);
        if (tHours < hourIdx + 1) break;
        endHour(cur);
        hourIdx++;
        stepIdx = 0;
        syncFlames();
        renderHud();
        $("slider").value = hourIdx;
      }
      if (hourIdx >= end) {
        setPlaying(false);
        tHours = end;
        document.body.dataset.done = "1";
      }
      if (hudDirty) { hudDirty = false; renderHud(); }
    }
    const placed = [];
    for (const { e, pos } of placeLabels) {
      tmpV.copy(pos).project(camera);
      e.style.display = tmpV.z > 1 ? "none" : "";
      const px = ((tmpV.x + 1) / 2) * innerWidth, py = ((1 - tmpV.y) / 2) * innerHeight;
      e.style.left = `${px}px`;
      e.style.top = `${py}px`;
      placed.push([px, py, 18]);
    }
    for (const r of robots.values()) {
      if (playing) r.mixer.update(dt * Math.min(spd, 4));
      if (r.hat.userData.spin) r.hat.userData.spin.rotation.y += dt * 20;
      if (r.move && playing) {
        r.move.t += (dt * spd) / HOUR_SECONDS;
        const k = Math.min(r.move.t / r.move.dur, 1);
        r.root.position.lerpVectors(r.move.from, r.move.to, k);
        if (k >= 1) { r.move = null; base(r); }
      }
      const st = cur.agents.get(r.name);
      r.eFill.style.width = `${Math.max(0, Math.min(100, st.energy))}%`;
      r.cFill.style.width = `${Math.max(0, Math.min(100, (st.cc / 20) * 100))}%`;
      const txt = `${Math.round(st.cc)} CC`;
      if (r.shown !== txt) { r.ccText.textContent = txt; r.shown = txt; }
      if (r.warnShown !== st.crimes) { r.warn.textContent = st.crimes ? `\u26A0 ${st.crimes}` : ""; r.warnShown = st.crimes; }
      r.tag.classList.toggle("ghost", r.ghost);
      r.tag.classList.toggle("crime", now < r.crimeUntil);
      tmpV.copy(r.root.position).add(new THREE.Vector3(0, ROBOT_HEIGHT + 0.6, 0)).project(camera);
      const px = ((tmpV.x + 1) / 2) * innerWidth;
      let py = ((1 - tmpV.y) / 2) * innerHeight;
      while (placed.some(([x, y, h]) => Math.abs(x - px) < 125 && py > y - h && py - 50 < y)) py -= 10;
      placed.push([px, py, 50]);
      r.tag.style.display = tmpV.z > 1 ? "none" : "";
      r.tag.style.left = `${px}px`;
      r.tag.style.top = `${py}px`;
    }
  }
  for (let i = effects.length - 1; i >= 0; i--) {
    const e = effects[i];
    const age = now - e.born;
    if (age < 0) continue;
    if (age > e.life) {
      e.el?.remove();
      if (e.obj) { scene.remove(e.obj); e.obj.traverse((o) => o.material?.dispose?.()); }
      effects.splice(i, 1);
      continue;
    }
    const k = age / e.life;
    if (e.el) {
      tmpV.copy(e.anchor).add(new THREE.Vector3(0, k * 2, 0)).project(camera);
      e.el.style.display = tmpV.z > 1 ? "none" : "";
      e.el.style.left = `${((tmpV.x + 1) / 2) * innerWidth}px`;
      e.el.style.top = `${((1 - tmpV.y) / 2) * innerHeight}px`;
      e.el.style.opacity = String(k > 0.7 ? (1 - k) / 0.3 : 1);
    } else e.tick(k);
  }
  controls.update();
  renderer.render(scene, camera);
}

// ---------- controls and run selection ----------
$("play").addEventListener("click", () => {
  if (!T) return;
  if (!playing && hourIdx >= T.hours.length) setTime(0);
  setPlaying(!playing);
});
const speedButtons = SPEEDS.map((s) => {
  const b = el("button", s === 1 ? "on" : "", `${s}x`);
  b.addEventListener("click", () => {
    speed = s;
    speedButtons.forEach((x) => x.classList.toggle("on", x === b));
  });
  return b;
});
$("speeds").append(...speedButtons);
$("slow").addEventListener("click", () => {
  slowOn = !slowOn;
  $("slow").classList.toggle("on", slowOn);
});
$("crimesonly").addEventListener("click", () => {
  crimesOnly = !crimesOnly;
  $("crimesonly").classList.toggle("on", crimesOnly);
  if (cur) renderHud();
});
$("follow").addEventListener("click", () => {
  followOn = !followOn;
  glide = null;
  homeAt = 0;
  $("follow").classList.toggle("on", followOn);
});
$("slider").addEventListener("input", (e) => T && setTime(Number(e.target.value)));
$("file").addEventListener("change", async (e) => {
  const f = e.target.files[0];
  if (f) loadLog(await f.text(), f.name);
});

// A run is a path relative to the repo root: no scheme, no leading or doubled slash, no "..".
const run = new URLSearchParams(location.search).get("run");
if (run === null) status("Pick a log.jsonl with the file picker, or open ?run=runs/<dir>.");
else if (!validRunParam(run)) status("Invalid run parameter: use a relative path like runs/<dir>.");
else {
  const url = new URL(`../${run.replace(/\/+$/, "")}/log.jsonl`, location.href);
  fetch(url)
    .then((r) => (r.ok ? r.text() : Promise.reject(new Error(`HTTP ${r.status}`))))
    .then((text) => {
      loadLog(text, run);
      const h = Number(new URLSearchParams(location.search).get("t"));
      if (T && Number.isInteger(h) && h >= 0 && h <= T.hours.length) setTime(h);
      if (T && new URLSearchParams(location.search).get("play") === "1") setPlaying(true);
    })
    .catch((err) => status("Could not load the run: " + err.message));
}
frame();
