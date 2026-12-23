"""Takes body motion from the KayKit Adventurers pack (CC0, Kay Lousberg).

    python clips.py path/to/Characters/gltf/Knight.glb      # writes clips.npz
Every clip is stored at 24 fps as world-space rotation away from the T-pose for
the bones our rigs have, plus the hip travel in units of leg length.
"""
import os
import sys

import bpy
import numpy as np

BONES = {"root": "hips", "spine": "chest", "head": "head",
         **{f"{a}.{s}": f"{b}.{s.lower()}" for s in "LR" for a, b in (
             ("upper_arm", "upperarm"), ("forearm", "lowerarm"), ("hand", "handslot"),
             ("thigh", "upperleg"), ("shin", "lowerleg"), ("foot", "foot"))}}


def main():
    bpy.ops.wm.read_factory_settings(use_empty=True)
    sc = bpy.context.scene
    sc.render.fps = 24
    bpy.ops.import_scene.gltf(filepath=sys.argv[1])
    arm = next(o for o in bpy.data.objects if o.type == "ARMATURE")
    for o in bpy.data.objects:
        if o.type == "MESH":
            o.hide_viewport = True
    for t in list(arm.animation_data.nla_tracks):
        arm.animation_data.nla_tracks.remove(t)
    rest = {b: arm.data.bones[s].matrix_local.to_3x3().inverted() for b, s in BONES.items()}
    hip = arm.data.bones["hips"].head_local.copy()
    out = {"bones": np.array(list(BONES))}
    for act in bpy.data.actions:
        if "Pose" in act.name or "Sit" in act.name or "pose" in act.name:
            continue
        arm.animation_data.action = act
        arm.animation_data.action_slot = act.slots[0]
        n = int(round(act.frame_range[1])) + 1
        q, h = np.zeros((n, len(BONES), 4)), np.zeros((n, 3))
        for f in range(n):
            sc.frame_set(f)
            for i, (b, s) in enumerate(BONES.items()):
                q[f, i] = (arm.pose.bones[s].matrix.to_3x3().normalized() @ rest[b]).to_quaternion()
                if f and q[f, i] @ q[f - 1, i] < 0:
                    q[f, i] *= -1
            h[f] = (arm.pose.bones["hips"].head - hip) / (hip.z + .11)
        out[act.name + "/q"], out[act.name + "/h"] = q.astype("f4"), h.astype("f4")
    np.savez_compressed(os.path.join(os.path.dirname(os.path.abspath(__file__)), "clips.npz"), **out)


if __name__ == "__main__":
    main()
