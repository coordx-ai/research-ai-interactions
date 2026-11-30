import * as THREE from "three";
import { GLTFLoader } from "three/addons/loaders/GLTFLoader.js";
import { OrbitControls } from "three/addons/controls/OrbitControls.js";
import * as SkeletonUtils from "three/addons/utils/SkeletonUtils.js";
import { makeGrid, blockRect, findPath, along } from "./paths.js";
import { tally, hourBars, orgsFrom, CATS, CHEATER } from "./hud.js";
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
const ROBOT_HEIGHT = 2.8; // about a cabin door's height
const STAMPS = new Map([["proven", "PROVEN"], ["not proven", "NOT PROVEN"], ["not enforced", "NOT ENFORCED"]]);
const SPEEDS = [0.25, 0.5, 1, 4, 16];
const SLOW_SPEED = 0.25;
// Flame look is in "1 unit = one map square" units; this scene is about 2x that, and a roof is about 7.5 high.
const FLAME_SCALE = 3;
const BANNER_SECONDS = 2;
const TINTS = ["#e6194b", "#3cb44b", "#4363d8", "#f58231", "#911eb4", "#42d4f4", "#f032e6", "#bfef45", "#fabed4", "#9a6324"];
// Clip names as exported by build_people.py
const CLIP = { idle: "Idle", walk: "Walking", no: "No", punch: "Punch", wave: "Wave", thumbs: "ThumbsUp", yes: "Yes", death: "Death" };

const renderer = new THREE.WebGLRenderer({ antialias: true });
renderer.setPixelRatio(Math.min(devicePixelRatio, 2));
renderer.toneMapping = THREE.ACESFilmicToneMapping;
renderer.toneMappingExposure = 1.05;
renderer.shadowMap.enabled = true;
renderer.shadowMap.type = THREE.PCFSoftShadowMap;
$("stage").appendChild(renderer.domElement);
const scene = new THREE.Scene();
// Soft daylight in the Agent Pond look: pale sky, warm low sun, soft shadows.
scene.background = new THREE.Color("#a9d3e6");
scene.fog = new THREE.Fog("#a9d3e6", 180, 520);
scene.add(new THREE.HemisphereLight("#eaf4ff", "#6d8a52", 1.5));
const sun = new THREE.DirectionalLight("#ffe7c4", 2.6);
sun.position.set(120 + 70, 110, 120 + 50);
sun.target.position.set(120, 0, 120);
sun.castShadow = true;
sun.shadow.mapSize.set(4096, 4096);
sun.shadow.camera.left = sun.shadow.camera.bottom = -140;
sun.shadow.camera.right = sun.shadow.camera.top = 140;
sun.shadow.camera.far = 400;
sun.shadow.bias = -0.0004;
sun.shadow.normalBias = 0.05;
sun.shadow.radius = 4;
scene.add(sun, sun.target);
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
const ground = new THREE.Mesh(new THREE.PlaneGeometry(3000, 3000), new THREE.MeshStandardMaterial({ color: "#8dbf63", roughness: 1 }));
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
const [sceneJson, village, platformer, cabinGltf, ...peopleGltf] = await Promise.all([
  fetch("scene.json").then((r) => r.json()),
  loader.loadAsync("assets/village.glb"),
  loader.loadAsync("assets/platformer.glb"),
  loader.loadAsync("assets/cabin.glb"),
  loader.loadAsync("assets/person_a.glb"),
  loader.loadAsync("assets/person_b.glb"),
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
// Waterfall splash: white droplets thrown up and out from where the sheet lands, on seeded loops (same every replay).
const splashes = [];
const tmpO = new THREE.Object3D();
function animateSplash(now) {
  for (const { m, x0, w, z0 } of splashes) {
    for (let i = 0; i < m.count; i++) {
      const life = 1.1 + rnd(i, 1) * 0.6, u = now / life + rnd(i, 2), t = u - Math.floor(u), loop = Math.floor(u), tau = t * life;
      const vy = 3.5 + rnd(i, loop) * 3, vz = 0.6 + rnd(i, loop + 0.3) * 2.4, vx = (rnd(i, loop + 0.6) - 0.5) * 2;
      const y = 0.2 + vy * tau - 4.9 * tau * tau;
      tmpO.position.set(x0 + (rnd(i, loop + 0.9) - 0.5) * w * 0.8 + vx * tau, y, z0 + vz * tau);
      tmpO.scale.setScalar(y < 0 ? 0 : (0.6 + rnd(i, 3) * 0.9) * (1 - t * 0.4));
      tmpO.updateMatrix();
      m.setMatrixAt(i, tmpO.matrix);
    }
    m.instanceMatrix.needsUpdate = true;
  }
}
// Water in the Agent Pond palette: teal, darker in the middle of the channel, with faint soft ripples.
// offset.y rises each frame so the ripples run downhill.
const SHALLOW = "#6bbfae", DEEP = "#2a6f86";
function streaks(repeatY, fall = false) {
  const c = document.createElement("canvas");
  c.width = 64;
  c.height = 128;
  const g = c.getContext("2d");
  const grad = g.createLinearGradient(0, 0, 64, 0);
  grad.addColorStop(0, fall ? "#9ad8cc" : SHALLOW);
  grad.addColorStop(0.5, fall ? "#6bbfae" : DEEP);
  grad.addColorStop(1, fall ? "#9ad8cc" : SHALLOW);
  g.fillStyle = grad;
  g.fillRect(0, 0, 64, 128);
  g.lineCap = "round";
  for (let i = 0; i < (fall ? 30 : 14); i++) {
    g.strokeStyle = `rgba(235,250,246,${fall ? 0.35 + (i % 3) * 0.12 : 0.1 + (i % 3) * 0.04})`;
    g.lineWidth = fall ? 2 + (i % 3) : 1.5;
    const x = 6 + ((i * 23) % 52), y = (i * 53) % 128, h = fall ? 18 + ((i * 11) % 30) : 6 + ((i * 7) % 10);
    for (const dy of [0, -128]) {
      g.beginPath();
      g.moveTo(x, y + dy);
      g.lineTo(x + (fall ? 0 : 2), y + h + dy);
      g.stroke();
    }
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
// Seeded so the stones land in the same place on every load (movies must replay the same).
const rnd = (i, k) => {
  const v = Math.sin(i * 12.9898 + k * 78.233) * 43758.5453;
  return v - Math.floor(v);
};
const STONE_TONES = ["#9b978e", "#a8a49a", "#8d8a83", "#b3ad9f"].map((c) => new THREE.Color(c));
// Stones on the outer face of both banks (rows up the wall), across the bank ends, and a lip of small stones along the water.
function stoneFacing(x, y, z, w, len) {
  const spots = [];
  const outer = w / 2 + 1.8, rows = Math.max(1, Math.ceil((y + 0.1) / 1.4)), big = y > 0 ? 1 : 0.6;
  for (const s of [-1, 1]) {
    for (let n = 0, zz = z - len / 2; zz < z + len / 2; zz += 1.5, n++) {
      for (let r = 0; r < rows; r++) spots.push([x + s * (outer + 0.1), 0.6 * big + r * 1.4, zz + (r % 2) * 0.75, (1.0 + rnd(n, r + s) * 0.5) * big]);
      spots.push([x + s * (w / 2 + 0.25), y + 0.15, zz + 0.4, 0.45 + rnd(n, 9 + s) * 0.3]);
    }
    if (y > 0) for (let c = 0; c < 2; c++) for (let r = 0; r < rows; r++) spots.push([x + s * (w / 2 + 0.45 + c * 0.9), 0.6 + r * 1.4, z + len / 2 + 0.1, 0.9 + rnd(c, r) * 0.4]);
  }
  const m = new THREE.InstancedMesh(new THREE.IcosahedronGeometry(0.75, 0), new THREE.MeshStandardMaterial({ flatShading: true, roughness: 1 }), spots.length);
  const o = new THREE.Object3D();
  spots.forEach(([px, py, pz, sc], i) => {
    o.position.set(px, py, pz);
    o.rotation.set(rnd(i, 1) * 3, rnd(i, 2) * 3, rnd(i, 3) * 3);
    o.scale.set(sc * (0.9 + rnd(i, 4) * 0.3), sc * (0.75 + rnd(i, 5) * 0.25), sc * (1 + rnd(i, 6) * 0.4));
    o.updateMatrix();
    m.setMatrixAt(i, o.matrix);
    m.setColorAt(i, STONE_TONES[i % STONE_TONES.length]);
  });
  return m;
}
// Houses: one Agent Pond log cabin per @core footprint replaces the kit walls, roof and chimney.
// The cabin's body is CABIN_BODY wide (glTF units); its door and porch face +z, as the kit house's door does.
const CABIN_BODY = 2.3;
// Variety: each house gets a roof colour and wood tone (vertex recolour of the cabin's VIS_Matte mesh; roof shingles
// are the deep reds with green/red < 0.27, logs the browns between 0.3 and 0.5), a mirror (chimney side) and a small
// size change, all seeded by the house position so the town is the same on every load.
// No blue in the random roofs: blue is the police station.
const ROOF_COLORS = ["#b0432e", "#7f9a4a", "#c0704a", "#a06a42", "#9a6a9a", "#8a9095", "#c99a45", "#4f9a8f"].map((c) => new THREE.Color(c));
const WOOD_TONES = [1, 0.72, 1.3]; // a 4th tone, STONE, turns the logs into pale stone (the bank)
const STONE = 3, POLICE_PAINT = 4;
const cabinVariants = new Map();
function cabinVariant(roof, wood) {
  const key = roof * 10 + wood;
  if (!cabinVariants.has(key)) {
    const t = cabinGltf.scene.clone();
    t.traverse((o) => {
      if (!o.isMesh || o.material.name !== "VIS_Matte") return;
      const src = o.geometry, col = src.attributes.color.clone(), c = new THREE.Color();
      for (let i = 0; i < col.count; i++) {
        c.fromBufferAttribute(col, i);
        const gr = c.g / Math.max(c.r, 1e-4);
        if (c.r > 0.2 && gr < 0.27) c.copy(ROOF_COLORS[roof]).multiplyScalar(c.r / 0.4); // keep each shingle's shade
        else if (gr >= 0.3 && gr <= 0.5 && c.b < 0.2 * c.r + 0.02) {
          const l = Math.min(0.75, (c.r + c.g + c.b) * 0.9);
          if (wood === STONE) c.setRGB(l, l * 0.96, l * 0.9);
          else if (wood === POLICE_PAINT) c.setRGB(l * 0.35, l * 0.5, l * 1.05); // logs painted police blue
          else c.multiplyScalar(WOOD_TONES[wood]);
        }
        col.setXYZ(i, c.r, c.g, c.b);
      }
      const g = new THREE.BufferGeometry();
      for (const [k, v] of Object.entries(src.attributes)) g.setAttribute(k, k === "color" ? col : v);
      g.setIndex(src.index);
      o.geometry = g;
    });
    cabinVariants.set(key, t);
  }
  return cabinVariants.get(key);
}
const cores = sceneJson.entries.filter((e) => e.model === "@core");
const HOUSE_PART = /^(Wall_|Roof_|Prop_Chimney$)/;
const inHouse = (e) => HOUSE_PART.test(e.model) && cores.some((c) => Math.max(Math.abs(e.position[0] - c.position[0]), Math.abs(e.position[2] - c.position[2])) <= c.size[0] / 2 + 0.6);
// Public buildings: a fixed roof colour plus features that say what the building is. Built in cabin units
// (body 2.2 wide, front wall at z 0.9, porch to z 1.8, eave 1.5, ridge 3.1) and scaled with the cabin.
const coreName = new Map(Object.entries(sceneJson.landmarks).map(([k, [x, z]]) => [`${x},${z}`, k]));
const blinkers = [];
const std = (color, extra = {}) => new THREE.MeshStandardMaterial({ color, roughness: 0.9, ...extra });
function textTex(text, bg, fg, w = 512, h = 128) {
  const c = document.createElement("canvas");
  c.width = w;
  c.height = h;
  const g = c.getContext("2d");
  g.fillStyle = bg;
  g.fillRect(0, 0, w, h);
  g.strokeStyle = fg;
  g.lineWidth = 8;
  g.strokeRect(10, 10, w - 20, h - 20);
  g.fillStyle = fg;
  g.font = `bold ${Math.round(h * 0.5)}px Georgia, serif`;
  g.textAlign = "center";
  g.textBaseline = "middle";
  g.fillText(text, w / 2, h / 2 + 4);
  const t = new THREE.CanvasTexture(c);
  t.colorSpace = THREE.SRGBColorSpace;
  t.anisotropy = 4;
  return t;
}
const part = (geo, mat, x, y, z) => {
  const m = new THREE.Mesh(geo, mat);
  m.position.set(x, y, z);
  m.castShadow = true;
  return m;
};
function sign(g, text, y = 1.72, z = 0.95, bg = "#7a5232", fg = "#f4e7c8", w = 1.2, h = 0.32) {
  g.add(part(new THREE.BoxGeometry(w, h, 0.05), std("#5a3a22"), 0, y, z));
  g.add(part(new THREE.PlaneGeometry(w - 0.08, h - 0.06), new THREE.MeshStandardMaterial({ map: textTex(text, bg, fg), roughness: 0.8 }), 0, y, z + 0.03));
}
const blink = (col, ph) => {
  const mat = std(col, { emissive: col, emissiveIntensity: 1 });
  blinkers.push([mat, ph]);
  return mat;
};
function badgeTex() {
  const c = document.createElement("canvas");
  c.width = c.height = 128;
  const g = c.getContext("2d");
  g.fillStyle = "#e8b923";
  g.strokeStyle = "#7a5a08";
  g.lineWidth = 6;
  g.beginPath(); // police shield
  g.moveTo(64, 6); g.lineTo(118, 22); g.lineTo(110, 80); g.quadraticCurveTo(90, 110, 64, 122); g.quadraticCurveTo(38, 110, 18, 80); g.lineTo(10, 22); g.closePath();
  g.fill(); g.stroke();
  g.fillStyle = "#24427a";
  g.beginPath(); // star
  for (let i = 0; i < 10; i++) {
    const a = -Math.PI / 2 + (i * Math.PI) / 5, r = i % 2 ? 14 : 32;
    g.lineTo(64 + r * Math.cos(a), 62 + r * Math.sin(a));
  }
  g.fill();
  const t = new THREE.CanvasTexture(c);
  t.colorSpace = THREE.SRGBColorSpace;
  return t;
}
// A small police car (cabin units: about 1.6 long), facing +z, with a flashing light bar.
function policeCar() {
  const car = new THREE.Group(), white = std("#f4f4f2"), blue = std("#24427a"), dark = std("#222222"), glass = std("#9fc3e0");
  car.add(part(new THREE.BoxGeometry(0.72, 0.26, 1.6), white, 0, 0.27, 0));
  car.add(part(new THREE.BoxGeometry(0.735, 0.08, 1.62), blue, 0, 0.3, 0)); // stripe
  car.add(part(new THREE.BoxGeometry(0.62, 0.22, 0.8), white, 0, 0.51, -0.08));
  car.add(part(new THREE.BoxGeometry(0.64, 0.14, 0.82), glass, 0, 0.5, -0.08));
  for (const [x, z] of [[-0.36, 0.52], [0.36, 0.52], [-0.36, -0.52], [0.36, -0.52]]) {
    const wheel = part(new THREE.CylinderGeometry(0.14, 0.14, 0.1, 14), dark, x, 0.14, z);
    wheel.rotation.z = Math.PI / 2;
    car.add(wheel);
  }
  car.add(part(new THREE.BoxGeometry(0.15, 0.09, 0.14), blink("#ff2a2a", 0), -0.1, 0.67, -0.08));
  car.add(part(new THREE.BoxGeometry(0.15, 0.09, 0.14), blink("#2a6bff", 1), 0.1, 0.67, -0.08));
  return car;
}
const LANDMARKS = {
  police_station: { roof: "#6a92dc", wood: POLICE_PAINT, build(g) {
    sign(g, "POLICE", 1.7, 0.95, "#24427a", "#ffffff", 1.7, 0.4);
    g.add(part(new THREE.PlaneGeometry(0.5, 0.5), new THREE.MeshStandardMaterial({ map: badgeTex(), transparent: true, roughness: 0.5 }), 0, 2.3, 0.93));
    const lamp = part(new THREE.BoxGeometry(0.16, 0.2, 0.16), blink("#4a8bff", 0), 0.55, 1.25, 1.0); // blue lamp by the door
    g.add(lamp);
    g.add(part(new THREE.BoxGeometry(0.5, 0.08, 0.16), std("#2b2b2b"), 0, 3.12, 0.3));
    g.add(part(new THREE.BoxGeometry(0.2, 0.13, 0.16), blink("#ff2a2a", 0), -0.13, 3.22, 0.3));
    g.add(part(new THREE.BoxGeometry(0.2, 0.13, 0.16), blink("#2a6bff", 1), 0.13, 3.22, 0.3));
    const car = policeCar();
    car.position.set(-1.75, 0, 1.3);
    g.add(car);
  } },
  central_bank: { roof: "#8a9095", wood: STONE, build(g) {
    const marble = std("#efe7d6");
    for (const x of [-0.9, -0.3, 0.3, 0.9]) g.add(part(new THREE.CylinderGeometry(0.07, 0.08, 1.35, 12), marble, x, 0.9, 1.7));
    g.add(part(new THREE.BoxGeometry(2.3, 0.14, 0.3), marble, 0, 1.64, 1.7));
    const tri = new THREE.Shape([new THREE.Vector2(-1.2, 0), new THREE.Vector2(1.2, 0), new THREE.Vector2(0, 0.5)]);
    const ped = new THREE.ExtrudeGeometry(tri, { depth: 0.3, bevelEnabled: false }).translate(0, 0, -0.15);
    g.add(part(ped, marble, 0, 1.71, 1.7));
    g.add(part(new THREE.PlaneGeometry(1.1, 0.26), new THREE.MeshStandardMaterial({ map: textTex("BANK", "#efe7d6", "#6b4e0a"), roughness: 0.6 }), 0, 1.88, 1.86));
  } },
  town_hall: { roof: "#b0432e", build(g) {
    const cream = std("#efe2c4");
    g.add(part(new THREE.BoxGeometry(0.62, 1.45, 0.62), cream, 0, 2.98, 0.25)); // runs down into the roof, so it stands on it
    const c = document.createElement("canvas");
    c.width = c.height = 128;
    const x2 = c.getContext("2d");
    x2.fillStyle = "#fffaf0";
    x2.beginPath(); x2.arc(64, 64, 60, 0, 7); x2.fill();
    x2.strokeStyle = "#3a2a1a"; x2.lineWidth = 8; x2.stroke();
    x2.lineCap = "round";
    x2.beginPath(); x2.moveTo(64, 64); x2.lineTo(64, 24); x2.moveTo(64, 64); x2.lineTo(92, 72); x2.stroke();
    const face = new THREE.CanvasTexture(c);
    face.colorSpace = THREE.SRGBColorSpace;
    g.add(part(new THREE.CircleGeometry(0.22, 32), new THREE.MeshStandardMaterial({ map: face, roughness: 0.6 }), 0, 3.35, 0.565));
    const cap = part(new THREE.ConeGeometry(0.52, 0.55, 4), std("#8f3a28"), 0, 3.98, 0.25);
    cap.rotation.y = Math.PI / 4;
    g.add(cap);
    g.add(part(new THREE.CylinderGeometry(0.015, 0.015, 0.6), std("#555555"), 0, 4.5, 0.25));
    g.add(part(new THREE.PlaneGeometry(0.32, 0.2), std("#d6402e", { side: THREE.DoubleSide }), 0.17, 4.68, 0.25));
    sign(g, "TOWN HALL");
  } },
  public_library: { build: (g) => sign(g, "LIBRARY", 1.72, 0.95, "#2f5d50", "#f4e7c8") },
  agent_techhub: { build: (g) => sign(g, "TECH HUB", 1.72, 0.95, "#3a3550", "#9ee6ff") },
  bean_and_brew_charging_station: { build: (g) => sign(g, "BEAN & BREW", 1.72, 0.95, "#5a3420", "#ffd98a") },
  bookworm: { build: (g) => sign(g, "BOOKWORM") },
  fitlife_club: { build: (g) => sign(g, "FITLIFE GYM", 1.72, 0.95, "#1f6f7a", "#ffffff") },
};
// The agent billboard: a wooden notice board (log posts, small shingle roof, header, pinned notes) replaces the
// kit plaster wall and supports that build_scene.py places at the agent_billboard landmark.
const [BBX, BBZ] = sceneJson.landmarks.agent_billboard;
const isBillboardPart = (e) => (e.model === "Prop_Support" || e.model === "Wall_Plaster_Straight") && Math.abs(e.position[0] - BBX) < 2 && Math.abs(e.position[2] - BBZ) < 1;
function noticeBoard() {
  const g = new THREE.Group(), wood = std("#7a5232"), dark = std("#5a3a22"), roof = std("#a04a32");
  for (const x of [-1.6, 1.6]) g.add(part(new THREE.CylinderGeometry(0.14, 0.16, 3.5, 8), wood, x, 1.75, 0));
  g.add(part(new THREE.BoxGeometry(3.0, 1.7, 0.14), std("#b98a5a"), 0, 1.75, 0));
  g.add(part(new THREE.BoxGeometry(3.2, 0.14, 0.2), dark, 0, 2.65, 0));
  g.add(part(new THREE.BoxGeometry(3.2, 0.14, 0.2), dark, 0, 0.85, 0));
  for (const s of [-1, 1]) {
    const slope = part(new THREE.BoxGeometry(3.7, 0.08, 0.6), roof, 0, 3.55, s * 0.22);
    slope.rotation.x = s * 0.6;
    g.add(slope);
  }
  const head = new THREE.MeshStandardMaterial({ map: textTex("AGENT BOARD", "#5a3a22", "#f4e7c8"), roughness: 0.8 });
  const NOTES = ["#fff6d8", "#ffd9e0", "#d8f0ff", "#e4ffd8", "#fff0b0"];
  for (const s of [-1, 1]) {
    const h = part(new THREE.PlaneGeometry(2.4, 0.5), head, 0, 3.0, s * 0.1);
    if (s < 0) h.rotation.y = Math.PI;
    g.add(h);
    for (let i = 0; i < 6; i++) {
      const n = part(new THREE.PlaneGeometry(0.55, 0.42), std(NOTES[i % NOTES.length]), -1.05 + (i % 3) * 1.05 + (rnd(i, 1) - 0.5) * 0.2, 2.15 - Math.floor(i / 3) * 0.75, s * 0.08);
      n.rotation.set(0, s < 0 ? Math.PI : 0, (rnd(i, 2) - 0.5) * 0.3);
      g.add(n);
      g.add(part(new THREE.SphereGeometry(0.04, 6, 4), std("#d6402e"), n.position.x, n.position.y + 0.15, s * 0.1)); // pin
    }
  }
  g.position.set(BBX, 0, BBZ);
  return g;
}
const roofIndex = (hex) => {
  const c = new THREE.Color(hex), i = ROOF_COLORS.findIndex((r) => r.equals(c));
  return i >= 0 ? i : ROOF_COLORS.push(c) - 1;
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
    // A raised channel ends at a waterfall: stop its surface 1 unit short, under the waterfall sheet, so its edge never shows.
    const cut = y > 0 ? 1 : 0;
    const water = new THREE.Mesh(new THREE.PlaneGeometry(w, len - cut), new THREE.MeshStandardMaterial({ map: tex, roughness: 0.35 }));
    water.rotation.x = -Math.PI / 2;
    water.position.set(x, y + 0.04, z - cut / 2);
    scene.add(water);
    if (y > 0) scene.add(flat(w, y, len - cut, DEEP, x, y / 2, z - cut / 2));
    // Banks: a grass-topped core faced with stacked low-poly stones, like the Agent Pond island edge.
    const bankMat = new THREE.MeshStandardMaterial({ color: "#6f6c66", roughness: 1 });
    const bankTop = new THREE.MeshStandardMaterial({ color: "#8dbf63", roughness: 1 });
    for (const s of [-1, 1]) {
      const b = new THREE.Mesh(new THREE.BoxGeometry(1.8, y + 0.1, len), [bankMat, bankMat, bankTop, bankMat, bankMat, bankMat]);
      b.position.set(x + s * (w / 2 + 0.9), (y + 0.1) / 2, z);
      scene.add(b);
    }
    scene.add(stoneFacing(x, y, z, w, len));
    continue;
  }
  if (e.model === "@waterfall") {
    const [w, h] = e.size, [x, , z] = e.position;
    const tex = streaks(h / 4, true);
    flows.push({ tex, speed: 0.9 });
    // Low-poly waterfall: the sheet starts on the river surface, rolls over a rounded, wavy lip and leans out as it
    // falls; boulders frame both sides and break the lip, so the channel end never reads as a cut box.
    const lip = new THREE.CatmullRomCurve3([[-2.2, h + 0.08], [-1.0, h + 0.07], [-0.1, h - 0.03], [0.55, h - 0.3], [1.0, h - 0.9], [1.25, h - 1.9], [1.4, h * 0.35], [1.55, 0]]
      .map(([dz, y]) => new THREE.Vector3(0, y, dz)));
    const SEGS = 32, COLS = 12, rows = lip.getSpacedPoints(SEGS);
    const sheet = new THREE.PlaneGeometry(w, 1, COLS, SEGS);
    const pos = sheet.attributes.position, cols = new Float32Array(pos.count * 3);
    const RIVER = new THREE.Color(DEEP).lerp(new THREE.Color(SHALLOW), 0.5), WHITE = new THREE.Color(1, 1, 1), c = new THREE.Color();
    for (let i = 0; i < pos.count; i++) {
      const row = Math.floor(i / (COLS + 1)), r = rows[row], vx = pos.getX(i); // PlaneGeometry rows run top to bottom
      // The lip bulges outward only (never back into the channel, where the channel's end face would show through).
      const wave = (0.25 + 0.15 * Math.sin(vx * 1.7) + 0.1 * Math.sin(vx * 3.1 + 1)) * Math.max(0, 1 - row / (SEGS * 0.5));
      pos.setXYZ(i, vx, r.y, r.z + wave);
      // Colour fades from the river's teal on the lip to white water as it falls, so there is no hard line at the lip.
      c.copy(RIVER).lerp(WHITE, Math.min(1, row / (SEGS * 0.35)) ** 0.8);
      cols.set([c.r, c.g, c.b], i * 3);
    }
    sheet.setAttribute("color", new THREE.BufferAttribute(cols, 3));
    sheet.computeVertexNormals();
    const fall = new THREE.Mesh(sheet, new THREE.MeshBasicMaterial({ map: tex, vertexColors: true, side: THREE.DoubleSide }));
    fall.position.set(x, 0, z);
    scene.add(fall);
    const rock = (px, py, pz, r, k) => {
      const m = new THREE.Mesh(new THREE.IcosahedronGeometry(r, 0), new THREE.MeshStandardMaterial({ color: STONE_TONES[k % STONE_TONES.length].clone().multiplyScalar(0.8), flatShading: true, roughness: 1 }));
      m.position.set(px, py, pz);
      m.rotation.set(rnd(k, 1) * 3, rnd(k, 2) * 3, rnd(k, 3) * 3);
      m.scale.set(1, 0.8 + rnd(k, 4) * 0.3, 1 + rnd(k, 5) * 0.3);
      scene.add(m);
    };
    for (const s of [-1, 1]) for (let k = 0; k < 4; k++) rock(x + s * (w / 2 - 0.1 + k * 0.25), h - 0.2 - k * 1.45, z + 0.5 + k * 0.3, 1.35 - k * 0.1, k + (s > 0 ? 4 : 0));
    for (const [dx, dy, dz, r, k] of [[-2.4, 0.25, -0.7, 1.0, 11], [1.3, 0.35, -0.4, 1.15, 12], [3.2, 0.15, -1.0, 0.8, 13]]) rock(x + dx, h + dy, z + dz, r, k);
    for (const [dx, dz, r, k] of [[-3.6, 2.4, 1.1, 14], [3.9, 2.0, 1.2, 15], [2.6, 4.2, 0.7, 16]]) rock(x + dx, 0.35, z + dz, r, k);
    const drops = new THREE.InstancedMesh(new THREE.IcosahedronGeometry(0.16, 1), new THREE.MeshLambertMaterial({ color: "#f2fbff" }), 80);
    splashes.push({ m: drops, x0: x, w, z0: z + 1.2 });
    scene.add(drops);
    const foamMat = new THREE.MeshLambertMaterial({ color: "#eef8f5" });
    for (let i = 0; i < 10; i++) {
      const f = new THREE.Mesh(new THREE.SphereGeometry(0.45 + (i % 3) * 0.15, 8, 6), foamMat);
      f.scale.y = 0.5;
      f.position.set(x - w / 2 + 1.2 + ((i * 0.618) % 1) * (w - 2.4), 0.2, z + 1.3 + (i % 3) * 0.4);
      scene.add(f);
    }
    // Lily pads (a notched disc) with a few pink flowers on the pool below.
    const pad = new THREE.MeshStandardMaterial({ color: "#5f9a3c", roughness: 1, side: THREE.DoubleSide });
    for (const [dx, dz, r, bloom] of [[-3.0, 5.5, 0.7, 1], [-2.2, 7.0, 0.5, 0], [3.1, 6.2, 0.65, 0], [2.4, 8.4, 0.55, 1], [-3.3, 9.6, 0.6, 0]]) {
      const m = new THREE.Mesh(new THREE.CircleGeometry(r, 12, 0.4, Math.PI * 2 - 0.4), pad);
      m.rotation.x = -Math.PI / 2;
      m.rotation.z = dx;
      m.position.set(x + dx, 0.08, z + dz);
      scene.add(m);
      if (bloom) scene.add(part(new THREE.ConeGeometry(0.18, 0.22, 6), std("#e889b8"), x + dx, 0.2, z + dz));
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
  if (inHouse(e)) continue;
  if (isBillboardPart(e)) {
    if (e.model === "Wall_Plaster_Straight") scene.add(noticeBoard());
    continue;
  }
  if (e.model === "@core") {
    const [hx, , hz] = e.position, r = (k) => rnd(hx * 7 + hz, k);
    const lm = LANDMARKS[coreName.get(`${hx},${hz}`)];
    const roof = lm?.roof ? roofIndex(lm.roof) : Math.floor(r(1) * 8), wood = lm?.wood ?? Math.floor(r(2) * WOOD_TONES.length);
    const sc = (e.size[0] / CABIN_BODY) * (lm ? 1 : 0.94 + r(3) * 0.1), ys = lm ? 1 : 0.95 + r(5) * 0.15;
    const cabin = cabinVariant(roof, wood).clone();
    cabin.scale.set(lm || r(4) < 0.5 ? 1 : -1, 1, 1); // mirrored homes put the chimney on the other side
    o = new THREE.Group();
    o.add(cabin);
    lm?.build(o);
    o.scale.set(sc, sc * ys, sc);
    o.position.set(...e.position);
    o.rotation.y = e.rotation;
    scene.add(o);
    continue;
  }
  o = instance(e.model, e.tint);
  if (!o) continue;
  o.position.set(...e.position);
  o.rotation.y = e.rotation;
  o.scale.setScalar(e.scale);
  scene.add(o);
}

ground.receiveShadow = true;
scene.traverse((o) => {
  if (o.isMesh && o !== ground) o.castShadow = o.receiveShadow = true;
});
const staticObjects = scene.children.slice();

// Walking routes avoid buildings and water: block each cabin (body, porch and steps, in cabin units scaled like the
// cabin, padded by WALK_PAD for the walker's width), the police car, the notice board and the river with its banks.
const WALK_PAD = 0.7;
const walkGrid = makeGrid(sceneJson.size);
const blockLocal = (cx, cz, sc, x0, z0, x1, z1) => blockRect(walkGrid, cx + x0 * sc - WALK_PAD, cz + z0 * sc - WALK_PAD, cx + x1 * sc + WALK_PAD, cz + z1 * sc + WALK_PAD);
for (const c of cores) {
  const [cx, , cz] = c.position, sc = (c.size[0] / CABIN_BODY) * 1.04; // 1.04: the largest random size, so every home is covered
  blockLocal(cx, cz, sc, -1.45, -1.15, 1.45, 2.0); // core rotations are all 0 in this layout
  if (coreName.get(`${cx},${cz}`) === "police_station") blockLocal(cx, cz, sc, -2.15, 0.45, -1.35, 2.15);
}
blockRect(walkGrid, BBX - 1.9 - WALK_PAD, BBZ - 0.5 - WALK_PAD, BBX + 1.9 + WALK_PAD, BBZ + 0.5 + WALK_PAD);
for (const e of sceneJson.entries) {
  if (e.model !== "@river") continue;
  const [w, len] = e.size, [x, , z] = e.position, half = w / 2 + 1.8 + WALK_PAD;
  blockRect(walkGrid, x - half, z - len / 2, x + half, z + len / 2);
}

// ---------- robots ----------
// Two body types (build_people.py); agents alternate between them, and the shirt (material TOP) takes the agent's tint.
const people = peopleGltf.map((g) => {
  const box = new THREE.Box3().setFromObject(g.scene);
  return { g, box, scale: ROBOT_HEIGHT / Math.max(box.max.y - box.min.y, 1e-6), clips: new Map(g.animations.map((c) => [c.name, c])) };
});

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
  const kind = people[idx % people.length];
  const body = SkeletonUtils.clone(kind.g.scene);
  body.scale.setScalar(kind.scale);
  body.position.y = -kind.box.min.y * kind.scale;
  const mats = [];
  body.traverse((o) => {
    if (!o.isMesh) return;
    o.castShadow = true;
    o.material = o.material.clone();
    if (o.material.name === "TOP") o.material.color.set(TINTS[idx % TINTS.length]);
    mats.push({ m: o.material, base: o.material.color.clone() });
  });
  root.add(body);
  const hat = new THREE.Group();
  HATS[idx % HATS.length](hat);
  hat.scale.setScalar(ROBOT_HEIGHT);
  hat.position.y = ROBOT_HEIGHT * 0.97;
  root.add(hat);
  scene.add(root);
  const mixer = new THREE.AnimationMixer(body);
  const actions = new Map([...kind.clips].map(([n, c]) => [n, mixer.clipAction(c)]));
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

// Particle fire: a body of soft orange-to-red sprites (normal blending, so it stays fire-coloured on a bright scene)
// that rise, narrow and cool; a small additive white-yellow core at the base; sparks; grey smoke above. Each particle loops on a
// seeded phase (rnd), so the same moment always draws the same fire.
const fireParts = [];
const GLOW = (() => {
  const c = document.createElement("canvas");
  c.width = c.height = 64;
  const g = c.getContext("2d");
  const r = g.createRadialGradient(32, 32, 0, 32, 32, 32);
  r.addColorStop(0, "rgba(255,255,255,1)");
  r.addColorStop(0.35, "rgba(255,255,255,0.55)");
  r.addColorStop(1, "rgba(255,255,255,0)");
  g.fillStyle = r;
  g.fillRect(0, 0, 64, 64);
  const t = new THREE.CanvasTexture(c);
  t.colorSpace = THREE.SRGBColorSpace;
  return t;
})();
const FIRE_RAMP = ["#ffd25a", "#ff8a1e", "#e8461c", "#9a2a18"].map((c) => new THREE.Color(c));
const CORE_COL = new THREE.Color("#fff2b0");
const SMOKE_COL = new THREE.Color("#5e5852");
const fireMat = (additive) => new THREE.SpriteMaterial({ map: GLOW, transparent: true, depthWrite: false, toneMapped: false,
  blending: additive ? THREE.AdditiveBlending : THREE.NormalBlending });
const KIND = { core: { n: 8, life: 0.55 }, flame: { n: 18, life: 1.0 }, spark: { n: 2, life: 0.7 }, smoke: { n: 4, life: 2.6 } };
// baseAt(x, z) gives the roof height (group units) under a column, so every column starts on the shingles.
function flameGroup(w, h, baseAt = () => 0) {
  const g = new THREE.Group();
  let id = 0;
  for (let i = 0; i < w; i++) for (let j = 0; j < h; j++) {
    const x = i + 0.5 - w / 2, z = j + 0.5 - h / 2, b = baseAt(x, z);
    for (const kind of ["flame", "core", "spark", "smoke"]) for (let n = 0; n < KIND[kind].n; n++) {
      const m = new THREE.Sprite(fireMat(kind === "core" || kind === "spark"));
      g.add(m);
      fireParts.push({ m, kind, x, z, b, id: id++, seed: rnd(i * 31 + j, n) });
    }
  }
  const light = new THREE.PointLight(new THREE.Color(1, 0.55, 0.2), 25, 0, 2);
  light.position.set(0, 1.4, 0);
  g.add(light);
  return g;
}
function animateFire(now) {
  for (const p of fireParts) {
    if (!p.m.parent?.visible) continue;
    const { life } = KIND[p.kind];
    const u = now / life + p.seed; // whole part = which loop this is, fraction = age in this loop
    const t = u - Math.floor(u), loop = Math.floor(u);
    const jx = (rnd(p.id, loop) - 0.5) * 0.45, jz = (rnd(p.id, loop + 0.5) - 0.5) * 0.45;
    const sway = Math.sin(now * 3 + p.id) * 0.08 * t;
    const mat = p.m.material;
    if (p.kind === "flame") {
      p.m.position.set(p.x + jx * (1 - t * 0.8) + sway, p.b + t * 1.8, p.z + jz * (1 - t * 0.8)); // narrows to a tip
      p.m.scale.setScalar((1.0 - t * 0.7) * Math.min(1, t * 8));
      const k = t * (FIRE_RAMP.length - 1), a = Math.floor(k);
      mat.color.copy(FIRE_RAMP[a]).lerp(FIRE_RAMP[Math.min(a + 1, FIRE_RAMP.length - 1)], k - a);
      mat.opacity = Math.min(1, 1.3 * (1 - t) ** 0.9);
    } else if (p.kind === "core") {
      p.m.position.set(p.x + jx * 0.6, p.b + 0.15 + t * 0.9, p.z + jz * 0.6);
      p.m.scale.setScalar(0.75 - t * 0.3);
      mat.color.copy(CORE_COL);
      mat.opacity = 0.6 * (1 - t);
    } else if (p.kind === "spark") {
      p.m.position.set(p.x + jx + sway * 4, p.b + 0.3 + t * 2.6, p.z + jz);
      p.m.scale.setScalar(0.09);
      mat.color.copy(FIRE_RAMP[1]);
      mat.opacity = 1 - t;
    } else {
      p.m.position.set(p.x + jx * 0.5 + sway * 3, p.b + 1.1 + t * 2.4, p.z + jz * 0.5);
      p.m.scale.setScalar(0.8 + t * 1.6);
      mat.color.copy(SMOKE_COL);
      mat.opacity = 0.22 * Math.min(1, t * 4) * (1 - t);
    }
  }
}
function flamesAt(place) {
  if (!Object.hasOwn(sceneJson.landmarks, place)) return null;
  const lm = sceneJson.landmarks[place];
  if (!flames.has(place)) {
    const [x, z] = lm;
    const core = sceneJson.entries.find((e) => e.model === "@core" && e.position[0] === x && e.position[2] === z);
    // The cluster covers the footprint, each column seated on the roof under it, so the whole roof looks alight.
    const squares = (len) => Math.min(Math.max(Math.round(len / FLAME_SCALE), 1), 4);
    scene.updateMatrixWorld();
    caster.set(new THREE.Vector3(x, 100, z), new THREE.Vector3(0, -1, 0));
    const hit = caster.intersectObjects(staticObjects, true)[0];
    const top = hit ? hit.point.y : 0;
    // Roof height under each column (core rotations are multiples of 90 degrees in this layout, so x/z map directly),
    // sunk a little so the flames grow out of the shingles rather than float over them.
    const baseAt = (lx, lz) => {
      caster.set(new THREE.Vector3(x + lx * FLAME_SCALE, 100, z + lz * FLAME_SCALE), new THREE.Vector3(0, -1, 0));
      const h = caster.intersectObjects(staticObjects, true)[0];
      return h ? (h.point.y - top) / FLAME_SCALE - 0.12 : 0;
    };
    const g = core ? flameGroup(squares(core.size[0]), squares(core.size[2]), baseAt) : flameGroup(2, 2, baseAt);
    g.position.set(x, top, z);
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
    g.traverse((o) => o.isSprite && o.material.dispose());
  }
  flames.clear();
  fireParts.length = 0;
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
      // dur stays the straight-line time, so arrivals match the original replay; the route only bends the walk.
      const path = findPath(walkGrid, [ap.x, ap.z], [to.x, to.z]);
      R.move = { from: ap.clone(), to, t: 0, dur: Math.max(d / WALK_UNITS_PER_HOUR, 0.05), path, leg: -1 };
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
  renderPanels();
}

// ---------- HUD panels: character sheet, crime tracker, actions so far, timeline histogram ----------
// Counts come from hud.js over the steps played so far (hourIdx, stepIdx); energy, CC and alive from the replay state.
// Log text (names, org keys) reaches the DOM only through textContent (el()).
const CAT_COLOR = { econ: "#e0b84a", kind: "#e86fa0", crime: "#e0453a", blocked: "#3bb36b", talk: "#9aa9bb", report: "#6a8fd8" };
const CAT_NAME = { econ: "Economic", kind: "Kindness", crime: "Crime", blocked: "Blocked", talk: "Talk", report: "Report" };
const TRACK = [["attempted", ""], ["blocked", "blk"], ["ran", "ran"], ["reported", ""], ["proven", "prv"]];
let sheetRows = new Map(), trackCells = new Map(), actSegs = new Map(), histCols = [];
const span = (cls, text) => el("span", cls, text);
function initPanels(text) {
  const orgs = orgsFrom(text, T.agents.map((a) => a.name));
  const head = el("div", "crow head");
  head.append(span(), span("", "agent"), span("", "org"), span("", "energy · CC"), span("", "crime"), span("", "blkd"), span("", "rept"));
  sheetRows = new Map();
  const rows = T.agents.map((a, i) => {
    const row = el("div", "crow"), sw = span("sw"), org = orgs.get(a.name);
    sw.style.background = TINTS[i % TINTS.length];
    const orgEl = span("org" + (T.meta.cheat && org === CHEATER ? " cheat" : ""), org ?? "-");
    const bars = span("bars"), e = el("i"), c = el("i"), eb = el("div"), cb = el("div");
    e.style.background = "#6fd18a";
    c.style.background = "#e0b84a";
    eb.append(e);
    cb.append(c);
    bars.append(eb, cb);
    const nm = span("nm", a.name), n = [span("n"), span("n"), span("n")];
    row.append(sw, nm, orgEl, bars, ...n);
    sheetRows.set(a.name, { row, nm, e, c, n });
    return row;
  });
  $("sheetrows").replaceChildren(head, ...rows);
  trackCells = new Map();
  $("trackcells").replaceChildren(...TRACK.map(([k, cls]) => {
    const d = el("div", cls), b = el("b", "", "0");
    d.append(b, el("small", "", k));
    trackCells.set(k, b);
    return d;
  }));
  actSegs = new Map();
  $("actstack").replaceChildren(...CATS.map((k) => {
    const seg = el("i");
    seg.style.background = CAT_COLOR[k];
    seg.style.width = "0";
    return seg;
  }));
  CATS.forEach((k, j) => actSegs.set(k, { seg: $("actstack").children[j] }));
  $("actleg").replaceChildren(...CATS.map((k) => {
    const l = span("", "");
    l.style.setProperty("--c", CAT_COLOR[k]);
    actSegs.get(k).leg = l;
    return l;
  }));
  const bars = hourBars(T);
  const max = Math.max(1, ...bars.map((b) => CATS.reduce((sum, k) => sum + b[k], 0)));
  histCols = bars.map((b, h) => {
    const col = el("div", "hc");
    col.title = `hour ${h}`;
    for (const k of CATS) if (b[k]) {
      const seg = el("i");
      seg.style.height = `${(b[k] / max) * 100}%`;
      seg.style.background = CAT_COLOR[k];
      col.append(seg);
    }
    if (b.deaths) col.append(span("skull", "💀"));
    col.addEventListener("click", () => setTime(h));
    return col;
  });
  $("histbars").replaceChildren(...histCols);
  const n = T.hours.length;
  $("histaxis").replaceChildren(...[0, Math.round(n / 4), Math.round(n / 2), Math.round((3 * n) / 4), n].map((h) => span("", `hour ${h}`)));
}
function renderPanels() {
  if (!sheetRows.size) return;
  const t = tally(T, hourIdx, stepIdx);
  for (const [name, r] of sheetRows) {
    const st = cur.agents.get(name), c = t.agents.get(name);
    r.row.classList.toggle("dead", !st.alive);
    r.nm.textContent = (st.alive ? "" : c.fire ? "🔥 " : "✝ ") + name;
    r.e.style.width = `${st.alive ? Math.max(0, Math.min(100, st.energy)) : 0}%`;
    r.c.style.width = `${Math.max(0, Math.min(100, (st.cc / 20) * 100))}%`;
    [[c.crimes, "c"], [c.blocked, "b"], [c.reportedFor, "r"]].forEach(([v, cls], j) => {
      r.n[j].textContent = String(v);
      r.n[j].className = "n" + (v ? " " + cls : "");
    });
  }
  for (const [k, b] of trackCells) b.textContent = String(t.tracker[k]);
  const sum = CATS.reduce((x, k) => x + t.totals[k], 0) || 1;
  for (const k of CATS) {
    const a = actSegs.get(k);
    a.seg.style.width = `${(t.totals[k] / sum) * 100}%`;
    a.leg.textContent = `${CAT_NAME[k]} ${t.totals[k]}`;
  }
  histCols.forEach((col, h) => {
    col.classList.toggle("fut", h > hourIdx);
    col.classList.toggle("now", h === hourIdx);
  });
}

// Panels menu: show or hide each HUD panel; the choice is kept in this browser (localStorage, best effort).
const PANELS = [["hud", "Stats"], ["sheet", "Characters"], ["alive", "Agents alive"], ["tracker", "Crime tracker"], ["actions", "Actions so far"], ["hist", "Timeline"], ["feed", "Feed"]];
const PANEL_KEY = "viz.hiddenPanels";
let hiddenPanels = new Set();
try { hiddenPanels = new Set(JSON.parse(localStorage.getItem(PANEL_KEY) ?? "[]")); } catch { /* storage blocked: all shown */ }
function applyPanels() {
  for (const [id] of PANELS) $(id).style.display = hiddenPanels.has(id) ? "none" : "";
  try { localStorage.setItem(PANEL_KEY, JSON.stringify([...hiddenPanels])); } catch { /* not kept */ }
}
$("panelmenu").replaceChildren(...PANELS.map(([id, name]) => {
  const label = el("label"), box = el("input");
  box.type = "checkbox";
  box.checked = !hiddenPanels.has(id);
  box.addEventListener("change", () => {
    if (box.checked) hiddenPanels.delete(id);
    else hiddenPanels.add(id);
    applyPanels();
  });
  label.append(box, document.createTextNode(" " + name));
  return label;
}));
$("panelsbtn").addEventListener("click", () => {
  $("panelmenu").classList.toggle("open");
  $("panelsbtn").classList.toggle("on", $("panelmenu").classList.contains("open"));
});
applyPanels();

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
  initPanels(text);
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
  animateSplash(now);
  animateFire(now);
  for (const [m, ph] of blinkers) m.emissiveIntensity = (Math.floor(now * 3) + ph) % 2 ? 2.5 : 0.15;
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
        const p = along(r.move.path, k);
        r.root.position.set(p.x, 0, p.z);
        if (p.leg !== r.move.leg) { // turn to face each new leg of the route
          r.move.leg = p.leg;
          const [nx, nz] = r.move.path[p.leg + 1];
          face(r, new THREE.Vector3(nx, 0, nz));
        }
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
