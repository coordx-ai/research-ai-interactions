"""data/landmarks.json -> viz/scene.json (deterministic). Run: python3 viz/build_scene.py

Entries are {model, position, rotation (radians about y), scale, tint?}. `model` is a node name in
assets/village.glb or assets/platformer.glb, or an "@..." shape the viewer builds in code
(@path has from/to instead of position, @sky_wheel is a ring, @core is a house's solid
interior: size [w, wall height, d] plus roof_h, tint = roof colour).
Village walls are 2 wide and 3.12 high; outward is -z before rotation.
"""
import json
import math
import os
import random

HERE = os.path.dirname(os.path.abspath(__file__))
with open(os.path.join(HERE, "..", "data", "landmarks.json"), encoding="utf8") as f:
    LANDMARKS = {k: v for k, v in json.load(f).items() if not k.startswith("_")}

WALL_H = 3.12
ROOFS = {2: "Roof_RoundTiles_4x4", 3: "Roof_RoundTiles_6x6", 4: "Roof_RoundTiles_8x8"}
# id -> (walls per side, wall style, roof tint)
BUILDINGS = {
    "town_hall": (4, "UnevenBrick", None),
    "police_station": (3, "Plaster", "#4a6fd1"),
    "bean_and_brew_charging_station": (2, "Plaster", "#d9a441"),
    "public_library": (3, "UnevenBrick", None),
    "central_bank": (3, "UnevenBrick", None),
    "agent_techhub": (3, "Plaster", None),
    "bookworm": (2, "UnevenBrick", None),
    "fitlife_club": (3, "Plaster", None),
}
GREEN = ("central_park", "riverside_park", "community_garden", "central_plaza")
ROW = [k for k in LANDMARKS if k.endswith("_row")]
BUILDINGS.update({k: (2, "Plaster", None) for k in ROW})

out = []


def add(model, x, z, rot=0.0, scale=1.0, y=0.0, tint=None):
    e = {"model": model, "position": [round(x, 2), round(y, 2), round(z, 2)], "rotation": round(rot, 4), "scale": scale}
    if tint:
        e["tint"] = tint
    out.append(e)


def house(cx, cz, n, style, roof_tint):
    half = n  # side length is 2n
    for k in range(n):
        o = -(n - 1) + 2 * k
        door = k == n // 2
        south = f"Wall_{style}_Door_Flat" if door else f"Wall_{style}_Straight"
        add(south, cx + o, cz + half, math.pi)
        add(f"Wall_{style}_Straight", cx + o, cz - half, 0)
        add(f"Wall_{style}_Straight", cx + half, cz + o, -math.pi / 2)
        add(f"Wall_{style}_Straight", cx - half, cz + o, math.pi / 2)
    add(ROOFS[n], cx, cz, y=WALL_H, tint=roof_tint)
    # solid core: closes the roof ends and every window or door hole; the ridge runs along z
    core = {"model": "@core", "position": [round(cx, 2), 0, round(cz, 2)], "rotation": 0, "scale": 1,
            "size": [2 * n, WALL_H, 2 * n], "roof_h": round(1.1 * n + 1.05, 2)}
    if roof_tint:
        core["tint"] = roof_tint
    out.append(core)


rng = random.Random(20261109)
SCALE = {"Tree": 0.55, "Bush": 0.7, "Rock_1": 0.8}

for name, (x, z) in LANDMARKS.items():
    if name in BUILDINGS:
        n, style, tint = BUILDINGS[name]
        house(x, z, n, style, tint)
        if name == "town_hall":
            add("Goal_Flag", x + 5.5, z + 5.5, scale=1.6)
        if name == "police_station":
            add("Goal_Flag", x + 4.5, z + 4.5, scale=1.4, tint="#4a6fd1")
        if name == "bean_and_brew_charging_station":
            add("Prop_Crate", x + 3.2, z + 3.2)
            add("Coin", x - 3.2, z + 3.4, y=1.2, scale=0.9, tint="#ffd24d")
    elif name in GREEN:
        r = 9 if name != "central_plaza" else 6
        for i in range(10 if name != "central_plaza" else 5):
            a = 2 * math.pi * i / 10 + rng.uniform(-0.2, 0.2)
            d = rng.uniform(3, r)
            kind = rng.choice(["Tree", "Bush", "Bush"]) if name != "community_garden" else "Bush"
            add(kind, x + d * math.cos(a), z + d * math.sin(a), rng.uniform(0, 6.28), round(SCALE[kind] * rng.uniform(0.8, 1.2), 2))
        if name == "community_garden":
            for i in range(8):
                add("Prop_WoodenFence_Single", x - 7 + 2 * i, z + 8, 0)
                add("Prop_WoodenFence_Single", x - 7 + 2 * i, z - 8, 0)
        if name in ("central_park", "riverside_park"):
            for i in range(8):
                add("Prop_WoodenFence_Single", x - 7 + 2 * i, z + 8, 0)
                add("Prop_WoodenFence_Single", x - 7 + 2 * i, z - 8, 0)
                add("Prop_WoodenFence_Single", x + 8, z - 7 + 2 * i, math.pi / 2)
                add("Prop_WoodenFence_Single", x - 8, z - 7 + 2 * i, math.pi / 2)
        if name == "central_plaza":
            add("Chest", x, z, scale=1.5)
    elif name == "victory_arch":
        add("Wall_Arch", x, z, 0, scale=3.0)
        add("Goal_Flag", x + 4.5, z, scale=1.6, tint="#ffd24d")
    elif name == "agent_billboard":
        add("Prop_Support", x - 3, z, 0, y=0, scale=1.6)
        add("Prop_Support", x + 3, z, 0, y=0, scale=1.6)
        add("Wall_Plaster_Straight", x, z, math.pi, y=2.2, scale=1.5)
    elif name == "sky_wheel":
        out.append({"model": "@sky_wheel", "position": [x, 0, z], "rotation": 0, "scale": 1})

# paths: Prim's minimum spanning tree over all landmarks
names = list(LANDMARKS)
dist = lambda a, b: math.dist(LANDMARKS[a], LANDMARKS[b])
tree, rest = [names[0]], set(names[1:])
while rest:
    a, b = min(((a, b) for a in tree for b in rest), key=lambda p: (dist(*p), p))
    out.insert(0, {"model": "@path", "from": LANDMARKS[a], "to": LANDMARKS[b]})
    tree.append(b)
    rest.remove(b)

# scatter, kept clear of every landmark
for i in range(160):
    x, z = rng.uniform(5, 235), rng.uniform(5, 235)
    if min(math.dist((x, z), p) for p in LANDMARKS.values()) < 12:
        continue
    kind = rng.choice(["Tree", "Tree", "Tree", "Bush", "Rock_1"])
    add(kind, x, z, rng.uniform(0, 6.28), round(SCALE[kind] * rng.uniform(0.8, 1.2), 2))

scene = {"size": 240, "wall_height": WALL_H, "landmarks": LANDMARKS, "entries": out}
with open(os.path.join(HERE, "scene.json"), "w", encoding="utf8") as f:
    json.dump(scene, f, indent=None, separators=(",", ":"))
    f.write("\n")
print(len(out), "entries")
