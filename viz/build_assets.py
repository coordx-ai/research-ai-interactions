"""Blender script: pack the raw CC0 models into viz/assets/*.glb.

Run: /Applications/Blender.app/Contents/MacOS/Blender -b -P viz/build_assets.py
Each GLB holds several models as top-level nodes named after the model, laid out in a row;
viewer.js finds them by name and clones them, so shared textures are stored once.
"""
import os

import bpy

HERE = os.path.dirname(os.path.abspath(__file__))
RAW = os.path.join(HERE, "assets", "raw")
OUT = os.path.join(HERE, "assets")
MAX_TEX = 512

VILLAGE = os.path.join(RAW, "Medieval Village MegaKit[Standard]", "glTF")
PLAT = os.path.join(RAW, "Ultimate Platformer Pack - Dec 2021")
VILLAGE_MODELS = [
    "Wall_Plaster_Straight", "Wall_Plaster_Door_Flat", "Wall_UnevenBrick_Straight", "Wall_UnevenBrick_Door_Flat",
    "Wall_Arch", "Roof_RoundTiles_4x4", "Roof_RoundTiles_6x6", "Roof_RoundTiles_8x8",
    "Prop_Support", "Prop_WoodenFence_Single", "Prop_Crate",
    "Wall_Plaster_WoodGrid", "Prop_Chimney", "Prop_Wagon",
]
PLAT_MODELS = {
    "Tree": "Nature", "Bush": "Nature", "Rock_1": "Nature",
    "Coin": "Powerups and Pickups", "Heart": "Powerups and Pickups",
    "Goal_Flag": "Level and Mechanics", "Chest": "Level and Mechanics",
    "Bridge_Small": "Level and Mechanics", "Plant_Small": "Level and Mechanics", "Plant_Large": "Level and Mechanics",
    "Bush_Fruit": "Nature",
}


def reset():
    bpy.ops.wm.read_factory_settings(use_empty=True)


def export(name):
    for img in bpy.data.images:
        if img.size[0] > MAX_TEX:
            img.scale(MAX_TEX, MAX_TEX * img.size[1] // img.size[0])
    path = os.path.join(OUT, name + ".glb")
    bpy.ops.export_scene.gltf(filepath=path, export_format="GLB", export_animations=True,
                              export_animation_mode="ACTIONS", export_force_sampling=False)
    print("WROTE", path, os.path.getsize(path))


def pack(models):
    reset()
    for i, (model, path) in enumerate(models):
        before = set(bpy.data.objects)
        bpy.ops.import_scene.gltf(filepath=path)
        new = [o for o in bpy.data.objects if o not in before]
        roots = [o for o in new if o.parent is None]
        roots[0].name = model
        for extra in roots[1:]:
            extra.parent = roots[0]
        roots[0].location.x += i * 20
        xs = [v[0] for o in new if o.type == "MESH" for v in o.bound_box]
        ys = [v[2] for o in new if o.type == "MESH" for v in o.bound_box]
        print("SIZE", model, "x", round(max(xs) - min(xs), 2), "up", round(max(ys) - min(ys), 2))


reset()
pack([(m, os.path.join(VILLAGE, m + ".gltf")) for m in VILLAGE_MODELS])
export("village")

pack([(m, os.path.join(PLAT, d, "glTF", m + ".gltf")) for m, d in PLAT_MODELS.items()])
export("platformer")

reset()
bpy.ops.import_scene.fbx(filepath=os.path.join(RAW, "Animated Robot by Quaternius", "FBX", "Robot.fbx"))
for a in bpy.data.actions:
    a.name = a.name.split("|")[-1].removeprefix("Robot_")
print("CLIPS", [a.name for a in bpy.data.actions])
export("robot")
