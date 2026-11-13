"""viz/layout.py -> viz/scene.json (deterministic). Run: python3 viz/build_scene.py

Entries are {model, position, rotation (radians about y), scale, tint?}. `model` is a node name in
assets/village.glb or assets/platformer.glb, or an "@..." shape the viewer builds in code
(@path has from/to instead of position plus optional w, y, tint; @sky_wheel is a ring; @core is a
house's solid interior: size [w, wall height, d] plus roof_h, tint = roof colour; @river has size
[width, length] and position y = water height; @waterfall has size [width, height]; @flowers, @sign
and @lamp are small props). Positions come from layout.py, a compact hand-placed layout that is
for illustration only.
Village walls are 2 wide and 3.12 high; outward is -z before rotation.
"""
import json
import math
import os
import random

from layout import C, GREEN, LAYOUT, N, footprint

HERE = os.path.dirname(os.path.abspath(__file__))
WALL_H = 3.12
ROOFS = {2: "Roof_RoundTiles_4x4", 3: "Roof_RoundTiles_6x6", 4: "Roof_RoundTiles_8x8"}
STRAIGHT = {"Plaster": "Wall_Plaster_Straight", "UnevenBrick": "Wall_UnevenBrick_Straight", "WoodGrid": "Wall_Plaster_WoodGrid"}
DOOR = {"Plaster": "Wall_Plaster_Door_Flat", "UnevenBrick": "Wall_UnevenBrick_Door_Flat", "WoodGrid": "Wall_Plaster_Door_Flat"}
HOME_ROOFS = ["#d9b44a", "#c0452f", "#3f6fa8"]  # straw yellow, red, blue
# id -> (public wall style, roof tint); police stays blue
PUBLIC = {
    "town_hall": ("UnevenBrick", "#b5703a"),
    "police_station": ("Plaster", "#4a6fd1"),
    "bean_and_brew_charging_station": ("Plaster", "#e08a2e"),
    "public_library": ("UnevenBrick", "#3fae8f"),
    "central_bank": ("UnevenBrick", "#8c96a3"),
    "agent_techhub": ("Plaster", "#a77bd0"),
    "bookworm": ("UnevenBrick", "#d0734f"),
    "fitlife_club": ("Plaster", "#45b4c4"),
}
FLOWER_COLORS = ["#f4d03f", "#ffffff", "#e8707a", "#7fb3f0", "#f58231"]
RIVER_X, RIVER_W, FALL_Z, FALL_H = C + 35.5, 9, C + 4, 5.0

out = []


def add(model, x, z, rot=0.0, scale=1.0, y=0.0, tint=None):
    e = {"model": model, "position": [round(x, 2), round(y, 2), round(z, 2)], "rotation": round(rot, 4), "scale": scale}
    if tint:
        e["tint"] = tint
    out.append(e)


def tf(cx, cz, f, dx, dz):
    return cx + dx * math.cos(f) + dz * math.sin(f), cz - dx * math.sin(f) + dz * math.cos(f)


def house(cx, cz, f, n, style, roof_tint):
    straight, door_model = STRAIGHT[style], DOOR[style]
    door_x = -(n - 1) + 2 * (n // 2)
    for k in range(n):
        o = -(n - 1) + 2 * k
        for dx, dz, r, m in ((o, n, math.pi, door_model if k == n // 2 else straight), (o, -n, 0, straight),
                             (n, o, -math.pi / 2, straight), (-n, o, math.pi / 2, straight)):
            add(m, *tf(cx, cz, f, dx, dz), rot=f + r)
    add(ROOFS[n], cx, cz, rot=f, y=WALL_H, tint=roof_tint)
    roof_h = 1.1 * n + 1.05
    # solid core: closes the roof ends and every window or door hole; the ridge runs along the door axis
    out.append({"model": "@core", "position": [round(cx, 2), 0, round(cz, 2)], "rotation": round(f, 4), "scale": 1,
                "size": [2 * n, WALL_H, 2 * n], "roof_h": round(roof_h, 2), "tint": roof_tint})
    ch_x = 0.45 * (n + 0.75)
    top = WALL_H + roof_h * (1 - ch_x / (n + 0.75))
    x, z = tf(cx, cz, f, ch_x, -0.3 * n)
    add("Prop_Chimney", x, z, rot=f, y=round(top - 0.9, 2), scale=0.6)
    return door_x


rng = random.Random(20261110)
SCALE = {"Tree": 0.55, "Bush": 0.7, "Rock_1": 0.8}
P = lambda dx, dz: (C + dx, C + dz)
rects = []  # footprints plus margin-free keep-out boxes for props

home_i = 0
for name, (x, z, f) in LAYOUT.items():
    hx, hz = footprint(name)
    rects.append((x, z, hx, hz))
    if name in N:
        if name in PUBLIC:
            style, tint = PUBLIC[name]
        else:
            style, tint = ("WoodGrid", "Plaster")[home_i % 2], HOME_ROOFS[(home_i // 5 + home_i) % 3]
        n = N[name]
        door_x = house(x, z, f, n, style, tint)
        if name not in PUBLIC:
            yx, yz = tf(x, z, f, door_x + 1.9, n + 1.3)
            if home_i % 2:
                add("Prop_Crate", yx, yz, scale=0.7)
            else:
                add("@flowers", yx, yz, tint=FLOWER_COLORS[home_i % 5])
            if home_i % 3 != 1:
                for s in (-1, 1):
                    add("Prop_WoodenFence_Single", *tf(x, z, f, door_x + s * 2.6, n + 2.6), rot=f)
            home_i += 1
        elif name == "town_hall":
            add("Goal_Flag", x + 6.4, z, scale=1.6)
        elif name == "police_station":
            add("Goal_Flag", x + 4.6, z - 4.6, scale=1.4, tint="#4a6fd1")
        elif name == "bean_and_brew_charging_station":
            add("Prop_Crate", x + 5.2, z + 3.5)
            add("Coin", x - 5.2, z + 3.5, y=1.2, scale=0.9, tint="#ffd24d")
    elif name in GREEN:
        for i in range(7):
            a = 2 * math.pi * i / 7 + rng.uniform(-0.2, 0.2)
            d = rng.uniform(1.5, 4.5)
            kind = rng.choice(["Tree", "Bush", "Bush"]) if name != "community_garden" else "Bush"
            add(kind, x + d * math.cos(a), z + d * math.sin(a), rng.uniform(0, 6.28), round(SCALE[kind] * rng.uniform(0.8, 1.2), 2))
        for i in range(6):
            add("Prop_WoodenFence_Single", x - 5 + 2 * i, z + 6, 0)
            add("Prop_WoodenFence_Single", x - 5 + 2 * i, z - 6, 0)
            if name != "community_garden":
                add("Prop_WoodenFence_Single", x + 6, z - 5 + 2 * i, math.pi / 2)
                add("Prop_WoodenFence_Single", x - 6, z - 5 + 2 * i, math.pi / 2)
    elif name == "central_plaza":
        out.append({"model": "@path", "from": [x, z - 7], "to": [x, z + 7], "w": 14, "y": 0.03, "tint": "#d4c496"})
        for sx, sz in ((-5.5, 5.5), (5.5, 5.5)):
            add("Tree", x + sx, z + sz, rng.uniform(0, 6.28), 0.5)
        for sx, sz, k in ((-6, -6, 0), (6, -6, 1), (-3, 6, 2), (3, 6, 3)):
            add("@flowers", x + sx, z + sz, tint=FLOWER_COLORS[k])
    elif name == "victory_arch":
        add("Wall_Arch", x, z, 0, scale=3.0)
        add("Goal_Flag", x + 4.5, z, scale=1.6, tint="#ffd24d")
    elif name == "agent_billboard":
        add("Prop_Support", x - 1.2, z, 0, scale=1.2)
        add("Prop_Support", x + 1.2, z, 0, scale=1.2)
        add("Wall_Plaster_Straight", x, z, math.pi, y=1.0, scale=0.8)
    elif name == "sky_wheel":
        out.append({"model": "@sky_wheel", "position": [x, 0, z], "rotation": 0, "scale": 1})

# paths: straight strips along the grid streets (offsets from the plaza)
STREETS = [(-37, 21, 52, 21), (-24, -30, -24, 21), (19.5, -30, 19.5, 21), (-24, -30, 19.5, -30),
           (-7, -3, -24, -3), (7, -3, 19.5, -3), (0, 7, 0, 21)]
segs = []
for a, b, c, d in STREETS:
    (x1, z1), (x2, z2) = P(a, b), P(c, d)
    out.insert(0, {"model": "@path", "from": [x1, z1], "to": [x2, z2]})
    segs.append((min(x1, x2), max(x1, x2), min(z1, z2), max(z1, z2)))

# river on the east edge: high water north of the waterfall, low water south; bridge on the east street
out.append({"model": "@river", "position": [RIVER_X, FALL_H, (C - 114 + FALL_Z) / 2], "size": [RIVER_W, FALL_Z - C + 114], "scale": 1})
out.append({"model": "@river", "position": [RIVER_X, 0, FALL_Z + 60], "size": [RIVER_W, 120], "scale": 1})
out.append({"model": "@waterfall", "position": [RIVER_X, 0, FALL_Z], "size": [RIVER_W, FALL_H], "scale": 1})
add("Bridge_Small", RIVER_X, C + 21, 0, scale=1.4, tint="#aaa49a")


def clear(x, z, margin, on_path=False):
    if abs(x - RIVER_X) < RIVER_W / 2 + margin + 1.5:
        return False
    if any(abs(x - rx) < hx + margin and abs(z - rz) < hz + margin for rx, rz, hx, hz in rects):
        return False
    return on_path or not any(x0 - 1.2 - margin < x < x1 + 1.2 + margin and z0 - 1.2 - margin < z < z1 + 1.2 + margin for x0, x1, z0, z1 in segs)


def scatter(model, count, margin, scale, tints=None, box=(-44, 44, -50, 46)):
    placed = 0
    while placed < count:
        x, z = C + rng.uniform(box[0], box[1]), C + rng.uniform(box[2], box[3])
        if not clear(x, z, margin):
            continue
        add(model, x, z, rng.uniform(0, 6.28), round(scale * rng.uniform(0.8, 1.2), 2), tint=rng.choice(tints) if tints else None)
        placed += 1


scatter("@flowers", 34, 1.0, 1.0, FLOWER_COLORS)
scatter("Plant_Large", 12, 1.0, 1.3)
scatter("Plant_Small", 12, 1.0, 2.2)
scatter("Bush_Fruit", 10, 2.0, 0.55)
scatter("Prop_Crate", 8, 1.0, 0.8)
scatter("Prop_Wagon", 2, 1.5, 1.2)
scatter("Tree", 14, 2.5, 0.55)

# lamp posts along the streets, signs at the four street junctions
for a, b, c, d in STREETS[:4]:
    (x1, z1), (x2, z2) = P(a, b), P(c, d)
    length = math.dist((x1, z1), (x2, z2))
    for i in range(int(length // 14) + 1):
        t = i * 14 + 7
        if t > length:
            break
        x = x1 + (x2 - x1) * t / length + (0 if x1 != x2 else 1.9)
        z = z1 + (z2 - z1) * t / length + (-1.9 if x1 != x2 else 0)
        if clear(x, z, 0.3, on_path=True):
            add("@lamp", x, z)
for jx, jz in ((-24, 21), (19.5, 21), (-24, -30), (19.5, -30)):
    x, z = P(jx + 2.2, jz + 2.2)
    if clear(x, z, 0.3, on_path=True):
        add("@sign", x, z, rng.uniform(-0.4, 0.4))

# edge trees: a thick band outside the village and beyond the river
for _ in range(150):
    x, z = C + rng.uniform(-85, 100), C + rng.uniform(-90, 95)
    if -46 < x - C < 40 and -52 < z - C < 50:
        continue
    if abs(x - RIVER_X) < RIVER_W / 2 + 2:
        continue
    kind = rng.choice(["Tree", "Tree", "Tree", "Bush", "Rock_1"])
    add(kind, x, z, rng.uniform(0, 6.28), round(SCALE[kind] * rng.uniform(0.8, 1.2), 2))

scene = {"size": 240, "wall_height": WALL_H, "landmarks": {k: [v[0], v[1]] for k, v in LAYOUT.items()}, "entries": out}
with open(os.path.join(HERE, "scene.json"), "w", encoding="utf8") as f:
    json.dump(scene, f, indent=None, separators=(",", ":"))
    f.write("\n")
print(len(out), "entries")
