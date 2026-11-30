"""Blender script: two Uplift characters -> viz/assets/person_{a,b}.glb with the viewer's 8 clips.

Run: /Applications/Blender.app/Contents/MacOS/Blender -b -P viz/build_people.py
Inputs (git-ignored): viz/assets/raw/pond/{Claude,Codex}_Uplift.glb (16-bone rig, Idle + Walk).
Keeps Idle, renames Walk -> Walking, and keys No, Punch, Wave, ThumbsUp, Yes, Death by hand.
Poses are written as rotations in armature axes (X = character's left, -Y = forward, Z = up).
"""
import math
import os

import bpy
from mathutils import Euler, Matrix

HERE = os.path.dirname(os.path.abspath(__file__))
RAW = os.path.join(HERE, "assets", "raw", "pond")
OUT = os.path.join(HERE, "assets")
KEEP = {"Idle": "Idle", "Walk": "Walking"}
D = math.radians

# Clip -> list of (frame, {bone: (x, y, z) degrees in armature axes}). Bones not named are at rest.
# Forward arm raise is -X, a forward lean of an upward bone is +X, the left arm goes out with -Y, the right with +Y.
CLIPS = {
    "No": [(1, {}), (5, {"head": (0, 0, 28), "spine": (8, 0, 0)}), (10, {"head": (0, 0, -28), "spine": (8, 0, 0)}),
           (15, {"head": (0, 0, 28), "spine": (8, 0, 0)}), (20, {"head": (0, 0, -28), "spine": (8, 0, 0)}), (26, {})],
    "Punch": [(1, {}),
              (6, {"spine": (0, 0, 25), "upperarm.R": (-35, 0, 0), "forearm.R": (-110, 0, 0), "upperarm.L": (-50, 0, 0), "forearm.L": (-90, 0, 0)}),
              (10, {"spine": (10, 0, -25), "upperarm.R": (-95, 0, 0), "forearm.R": (0, 0, 0), "upperarm.L": (-50, 0, 0), "forearm.L": (-90, 0, 0), "thigh.R": (-20, 0, 0)}),
              (16, {"spine": (10, 0, -25), "upperarm.R": (-95, 0, 0), "upperarm.L": (-50, 0, 0), "forearm.L": (-90, 0, 0), "thigh.R": (-20, 0, 0)}),
              (26, {})],
    "Wave": [(1, {})] + [(5 + 6 * i, {"upperarm.R": (0, 100, 0), "forearm.R": (0, 70 if i % 2 else 30, 0), "head": (0, 0, -10)}) for i in range(5)] + [(36, {})],
    "ThumbsUp": [(1, {}),
                 (7, {"upperarm.R": (-55, 15, 0), "forearm.R": (-75, 0, 0), "pelvis": (0, 0, 0), "head": (-8, 0, 0)}),
                 (22, {"upperarm.R": (-55, 15, 0), "forearm.R": (-75, 0, 0), "head": (-8, 0, 0)}),
                 (30, {})],
    "Yes": [(1, {}), (5, {"head": (22, 0, 0)}), (10, {"head": (-6, 0, 0)}), (15, {"head": (22, 0, 0)}), (20, {"head": (-6, 0, 0)}), (24, {})],
    "Death": [(1, {}),
              (8, {"spine": (20, 0, 0), "head": (20, 0, 0), "upperarm.L": (-30, 0, 0), "upperarm.R": (-30, 0, 0), "shin.L": (40, 0, 0), "shin.R": (40, 0, 0)}),
              (22, {"root": (-90, 0, 0), "upperarm.L": (0, -70, 0), "upperarm.R": (0, 70, 0), "head": (-10, 0, 15)}),
              (30, {"root": (-90, 0, 0), "upperarm.L": (0, -70, 0), "upperarm.R": (0, 70, 0), "head": (-10, 0, 15)})],
}


def local_quat(pb, deg):
    # Rotation given in armature axes -> the bone's own rest frame.
    b = pb.bone.matrix_local.to_3x3()
    r = Euler(tuple(D(v) for v in deg), "XYZ").to_matrix()
    return (b.inverted() @ r @ b).to_quaternion()


def build(src, name):
    bpy.ops.wm.read_factory_settings(use_empty=True)
    bpy.ops.import_scene.gltf(filepath=os.path.join(RAW, src))
    for o in list(bpy.data.objects):
        if o.type == "MESH" and o.parent is None:  # stray Icosphere in the source file
            bpy.data.objects.remove(o)
    arm = next(o for o in bpy.data.objects if o.type == "ARMATURE")
    for a in list(bpy.data.actions):
        if a.name in KEEP:
            a.name = KEEP[a.name]
        else:
            bpy.data.actions.remove(a)
    ad = arm.animation_data or arm.animation_data_create()
    for pb in arm.pose.bones:
        pb.rotation_mode = "QUATERNION"
    for clip, keys in CLIPS.items():
        act = bpy.data.actions.new(clip)
        ad.action = act
        for frame, pose in keys:
            for pb in arm.pose.bones:
                pb.location = (0, 0, 0)
                pb.rotation_quaternion = local_quat(pb, pose.get(pb.name, (0, 0, 0)))
                pb.keyframe_insert("rotation_quaternion", frame=frame)
        act.use_fake_user = True
    for tr in list(ad.nla_tracks):  # the importer's tracks still carry the old clip names
        ad.nla_tracks.remove(tr)
    for a in bpy.data.actions:  # export one clip per NLA track, named after the track
        tr = ad.nla_tracks.new()
        tr.name = a.name
        tr.strips.new(a.name, 1, a)
    ad.action = None
    path = os.path.join(OUT, name + ".glb")
    bpy.ops.export_scene.gltf(filepath=path, export_format="GLB", export_animations=True,
                              export_animation_mode="NLA_TRACKS", export_force_sampling=True)
    print("WROTE", path, os.path.getsize(path), sorted(a.name for a in bpy.data.actions))


build("Claude_Uplift.glb", "person_a")
build("Codex_Uplift.glb", "person_b")
