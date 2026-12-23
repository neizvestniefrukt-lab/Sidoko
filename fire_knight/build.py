"""Fire knight: cracked black armour with lava inside, horns and a molten sword.

Shares the voxel builder and the rig (same bone names) with the frost mage, so
poses and actions can be copied between the two.
    python build.py [--render] [--scale 50] [--samples 24]
"""
import argparse
import importlib.util
import math
import os
import random
import sys

import bpy
import numpy as np
from mathutils import Vector

HERE = os.path.dirname(os.path.abspath(__file__))
_spec = importlib.util.spec_from_file_location(
    "frost_mage", os.path.join(HERE, "..", "frost_mage", "build.py"))
fm = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(fm)
Part, pick, lerp, S = fm.Part, fm.pick, fm.lerp, fm.S

ARM = ["1d1a23", "25212c", "2c2734", "18151d", "211d28"]
DEEP = ["0f0d13", "131018", "0c0a0f"]
STEEL = ["47414f", "524b5b", "3d3744"]
BRONZE = ["7d4a26", "8d5830", "693c1f"]
LAVA = ["ff9a1e", "ff7412", "ff520c", "ffb83c"]
EMBER = ["c23a0c", "a82c0a", "d94a10"]
CLOTH = ["6a1417", "571014", "7c1a1b", "4a0d12"]
EYE, LAVA_M = 1, 2


class Cracks:
    """Random lava veins: walks over a face grid, the same on every run."""
    def __init__(self, seed, walks=2, length=5):
        self.seed, self.walks, self.length, self.memo = seed, walks, length, {}

    def __call__(self, s, u, r, nu, nr):
        key = (s, nu, nr)
        if key not in self.memo:
            g, cells = random.Random(repr((self.seed, key))), set()
            # small plates mostly stay whole, big ones get a thin vein or two
            n = sum(g.random() < min(.8, nu * nr / 40) for _ in range(self.walks))
            for _ in range(n):
                a, b = g.randrange(nu), g.randrange(nr)
                for _ in range(g.randint(2, self.length)):
                    cells.add((a, b))
                    if g.random() < .55:
                        b += 1
                    else:
                        a += g.choice((-1, 1))
            self.memo[key] = cells
        return (u, r) in self.memo[key]


def plate(p, lo, hi, n, bone, pal=ARM, cracks=None, edge=None, **kw):
    """Armour box; cracks glow, the top row can be a lighter steel edge."""
    def hot(s, c, d, r):
        if not cracks or s in "TD":
            return False
        return cracks(s, c if s in "FB" else d, r, n[0] if s in "FB" else n[1], n[2])

    def col(s, c, d, r):
        if hot(s, c, d, r):
            return pick(LAVA, p.name, s, c, d, r)
        if edge and (r == 0 or s == "T"):
            return pick(edge, p.name, s, c, d)
        return pick(pal, p.name, p.n, s, c, d, r)
    p.box(lo, hi, n, col, bone, mat=lambda *a: LAVA_M if hot(*a) else 0, **kw)


def build_head():
    p = Part("Head")
    slit = lambda c, d, r: d == 0 and r == 4 and c in (1, 2, 5, 6)
    grill = lambda c, d, r: d == 0 and r in (6, 7) and c in (1, 3, 4, 6)

    def col(s, c, d, r):
        if s == "F" and d == 1:
            return LAVA[2] if r > 5 else "0d0a10"
        return pick(ARM if r not in (0, 7) else ARM + STEEL[2:], "h", s, c, d, r)
    p.box((-4.15, -4.15, 23.9), (4.15, 4.15, 32.2), (8, 8, 8), col, "head",
          solid=lambda *a: not slit(*a) and not grill(*a),
          mat=lambda s, c, d, r: LAVA_M if s == "F" and d == 1 and r > 5 else 0)
    ck = Cracks("helm", 3, 5)
    for sx in (-1, 1):
        X = lambda a, b: sorted((sx * a, sx * b))
        x = X(1.5, 3.0)                                    # eyes
        p.box((x[0], -3.75, 27.25), (x[1], -3.3, 27.95), (2, 1, 1),
              lambda *a: LAVA[3], "head", mat=lambda *a: EYE)
        for k in range(4):                                 # angry stepped brow
            x = X(.5 + k * 1.0, 1.55 + k * 1.0)
            plate(p, (x[0], -4.95 + .1 * k, 28.0 + .32 * k), (x[1], -3.9, 29.2 + .32 * k),
                  (1, 1, 1), "head", STEEL)
        x = X(3.2, 4.75)                                   # cheek guards
        plate(p, (x[0], -4.8, 23.0), (x[1], -1.4, 27.2), (1, 3, 4), "head", ARM, ck, STEEL)
        x = X(3.9, 4.75)
        plate(p, (x[0], -1.8, 24.6), (x[1], 4.4, 30.2), (1, 6, 5), "head", ARM, ck, STEEL)
        # horns: thick at the root, curving out, forward and up
        for k, (a, y, z, w) in enumerate(((4.2, -.6, 29.0, 2.6), (5.5, -.8, 29.4, 2.4),
                                          (6.6, -1.2, 30.4, 2.2), (7.2, -1.7, 31.7, 1.9),
                                          (7.4, -2.2, 33.0, 1.6), (7.3, -2.7, 34.2, 1.25),
                                          (7.0, -3.2, 35.2, .9))):
            x = X(a, a + w)
            hot = k >= 5
            p.box((x[0], y - w / 2, z - w / 2), (x[1], y + w / 2, z + w / 2 + .3), (1, 1, 1),
                  lambda s, c, d, r, k=k: pick(LAVA if k >= 5 else BRONZE if k % 2 else STEEL, k, s),
                  "head", mat=lambda *a, hot=hot: LAVA_M if hot else 0)
    plate(p, (-.75, -5.25, 24.6), (.75, -4, 31.2), (1, 1, 6), "head", STEEL)     # nasal
    plate(p, (-4.5, -4.5, 31.2), (4.5, 4.5, 32.7), (8, 8, 1), "head", ARM, None, STEEL)
    # flame crest
    ramp = LAVA + EMBER
    for j in range(8):
        h = [1.2, 2.2, 3.1, 3.6, 3.3, 2.7, 1.9, 1.1][j]
        for i in (-1, 0, 1):
            hh = h * (1 if i == 0 else .55)
            n = max(1, round(hh))
            y = -3.6 + j * 1.0
            p.box((-.45 + i * .9, y, 32.6), (.45 + i * .9, y + 1.0, 32.6 + hh), (1, 1, n),
                  lambda s, c, d, r, n=n, i=i, j=j: pick(EMBER if n > 1 and r == 0 else LAVA, i, j, r),
                  "head", mat=lambda *a: LAVA_M)


def build_body():
    p = Part("Body")
    plate(p, (-4, -2, 12), (4, 2, 24), (8, 4, 12), "spine", DEEP, Cracks("core", 5, 7))
    ck = Cracks("chest", 3, 5)
    core = {(3, 2), (4, 2), (2, 3), (3, 3), (4, 3), (5, 3), (3, 4), (4, 4)}

    def chest(s, c, d, r):
        if s == "F" and d == 1:
            return LAVA[3] if (c, r) in ((3, 3), (4, 3)) else pick(LAVA, c, r)
        if s == "F" and r < 6 and ck(s, c, r, 8, 6):
            return pick(LAVA, "c", c, r)
        return pick(STEEL if r == 0 else ARM, "ch", s, c, d, r)
    p.box((-4.5, -3.5, 17.4), (4.5, 2.5, 24.3), (8, 5, 6), chest, "spine",
          solid=lambda c, d, r: not (d == 0 and (c, r) in core),
          mat=lambda s, c, d, r: LAVA_M if s == "F" and (d == 1 or ck(s, c, r, 8, 6)) else 0)
    for sx in (-1, 1):                                     # raised breast plates
        x = sorted((sx * 2.3, sx * 4.7))
        plate(p, (x[0], -3.9, 21.6), (x[1], -3.0, 24.0), (2, 1, 2), "spine", ARM, None, STEEL)
    plate(p, (-3.9, -2.75, 15.6), (3.9, 2.4, 17.5), (6, 4, 2), "spine", ARM, Cracks("ab", 2, 3), STEEL)
    plate(p, (-3.6, -2.6, 13.9), (3.6, 2.3, 15.7), (6, 4, 2), "spine", ARM, Cracks("ab2", 2, 3), STEEL)
    plate(p, (-4.6, -2.9, 12.0), (4.6, 2.7, 13.9), (8, 4, 1), "spine", BRONZE)
    plate(p, (-1.4, -3.5, 11.6), (1.4, -2.6, 14.3), (3, 1, 3), "spine", STEEL)
    p.box((-.5, -3.65, 12.5), (.5, -3.3, 13.5), (1, 1, 1), lambda *a: LAVA[0], "spine",
          mat=lambda *a: LAVA_M)
    plate(p, (-3.4, -2.7, 23.6), (3.4, 2.7, 24.9), (6, 4, 1), "spine", BRONZE)   # gorget
    plate(p, (-4.05, -2.05, 10.9), (4.05, 2.05, 12.4), (8, 4, 1), "spine", DEEP)


def build_limbs():
    for side, sx in (("R", -1), ("L", 1)):
        p = Part("Arm." + side)
        ua, fa, hand = "upper_arm." + side, "forearm." + side, "hand." + side
        X = lambda a, b: sorted((sx * a, sx * b))

        def ring(i, o, z0, z1, n, bone, pal=ARM, ck=None, edge=None, e=None):
            x = X(6 - i, 6 + o)
            e = e or o
            plate(p, (x[0], -e, z0), (x[1], e, z1), n, bone, pal, ck, edge)
        ring(2, 2, 16.5, 24, (4, 4, 7), ua, DEEP, Cracks("ua" + side, 4, 5))
        ring(2.4, 2.45, 17.9, 19.6, (4, 4, 2), ua, ARM, Cracks("ub" + side, 2, 3), STEEL)
        # three-storey pauldron
        ring(2.35, 3.0, 19.6, 22.2, (5, 5, 2), ua, ARM, Cracks("p1" + side, 3, 3), STEEL, 3.0)
        ring(2.45, 3.6, 21.4, 24.2, (5, 5, 2), ua, ARM, Cracks("p2" + side, 3, 4), STEEL, 3.4)
        ring(2.3, 3.1, 24.1, 25.6, (5, 5, 1), ua, ARM, None, STEEL, 2.9)
        for y, h in ((-1.9, 1.6), (0, 2.6), (1.9, 1.6)):   # spikes
            for k in range(3):
                w = .75 - .2 * k
                x = X(8.0 + k * .5 - w, 8.0 + k * .5 + w)
                p.box((x[0], y - w, 25.4 + k * h * .55), (x[1], y + w, 25.5 + (k + 1) * h * .55),
                      (1, 1, 1), lambda s, c, d, r, k=k: LAVA[1] if k == 2 else pick(BRONZE, s, k),
                      ua, mat=lambda *a, k=k: LAVA_M if k == 2 else 0)
        ring(2.15, 2.3, 15.3, 18.1, (4, 4, 3), fa, DEEP, Cracks("fa" + side, 3, 4))
        ring(2.6, 2.75, 14.4, 17.2, (4, 4, 3), fa, ARM, Cracks("ga" + side, 2, 4), STEEL)
        x = X(8.5, 9.3)
        plate(p, (x[0], -1.0, 14.8), (x[1], 1.0, 18.3), (1, 2, 3), fa, STEEL)    # elbow fin
        ring(2.25, 2.4, 11.6, 14.5, (4, 4, 3), hand, ARM + STEEL[2:])

        p = Part("Leg." + side)
        th, sh, ft = "thigh." + side, "shin." + side, "foot." + side

        def leg(r, z0, z1, n, bone, pal=ARM, ck=None, edge=None, front=0.):
            plate(p, (sx * 2 - r, -r - front, z0), (sx * 2 + r, r, z1), n, bone, pal, ck, edge)
        leg(1.98, 5.6, 12, (4, 4, 6), th, DEEP, Cracks("th" + side, 4, 5))
        leg(2.25, 7.4, 10.4, (4, 4, 3), th, ARM, Cracks("tp" + side, 2, 4), STEEL)
        leg(1.96, 1.5, 6.6, (4, 4, 4), sh, DEEP, Cracks("sh" + side, 3, 3))
        leg(2.4, 4.9, 6.7, (4, 4, 2), sh, ARM, None, STEEL, .35)
        plate(p, (sx * 2 - .7, -3.6, 5.4), (sx * 2 + .7, -2.5, 7.4), (1, 1, 2), sh, BRONZE)
        leg(2.3, 2.5, 4.6, (4, 4, 2), sh, ARM, Cracks("gr" + side, 2, 3), STEEL)
        leg(2.55, 1.2, 2.8, (4, 4, 1), ft, STEEL, None, None, .3)
        leg(2.75, 0, 1.35, (4, 4, 1), ft, ARM, None, None, .8)


def build_cloth():
    p = Part("Cape")
    nr, nc = 17, 9
    cut = [random.Random(k * 7).uniform(-3.4, 1.2) for k in range(nc + 1)]

    def pt(r, c):
        v, u = r / nr, 1 - 2 * c / nc
        fl = max(0, v - .25) / .75
        half = 3.9 + 2.7 * fl
        y = 3.0 + .3 * min(1, v * 6) + 3.4 * fl ** 1.3 + .4 * fl * math.cos(c * math.pi)
        return u * half, y, 24.2 - (19.0 + cut[c]) * v

    def hot(s, r, c):
        return s == "O" and r == nr - 1 and c % 2 == 0

    def col(s, r, c):
        if r >= nr - 1:
            return pick(EMBER + LAVA[2:3], s, c)
        if r >= nr - 3 and random.Random(repr((r, c))).random() < .5:
            return "2a0a0d"
        return pick(CLOTH, s, r, c)

    def wt(r, c):
        t = r / nr * 3
        names = ["spine", "cape.01", "cape.02", "cape.03"]
        i = min(2, int(t))
        return {names[i]: 1 - (t - i), names[i + 1]: t - i}
    p.sheet([[pt(r, c) for c in range(nc + 1)] for r in range(nr + 1)], .3, col, wt,
            mat=lambda r, c: LAVA_M if r == nr - 1 and c % 2 == 0 else 0)
    for side, sx in (("R", -1), ("L", 1)):                 # tassets on the coat bones
        p = Part("Tasset." + side)
        b = "skirt." + side
        X = lambda a, c: sorted((sx * a, sx * c))
        for k in range(3):
            x = X(1.0, 4.9 + .25 * k)
            plate(p, (x[0], -3.3 - .3 * k, 10.2 - 2 * k), (x[1], -2.5 - .1 * k, 12.4 - 2 * k),
                  (3, 1, 2), b, ARM, Cracks(f"ta{side}{k}", 1, 3), STEEL)
            x = X(4.3 + .2 * k, 5.1 + .3 * k)
            plate(p, (x[0], -2.6, 10.0 - 2 * k), (x[1], 2.8, 12.3 - 2 * k),
                  (1, 5, 2), b, ARM, Cracks(f"tb{side}{k}", 1, 3), STEEL)


def build_sword():
    """Great sword in the right hand, pointing forward in the rest pose."""
    p = Part("Sword")
    b, x, z = "hand.R", -6, 12.9
    box = lambda lo, hi, n, pal, m=0: p.box(
        (x + lo[0], lo[1], z + lo[2]), (x + hi[0], hi[1], z + hi[2]), n,
        lambda s, c, d, r: pick(pal, "sw", p.n, s, c, d, r), b, mat=lambda *a: m)
    box((-.45, -3.4, -.45), (.45, 5.2, .45), (1, 7, 1), BRONZE)
    box((-.8, 5.0, -.8), (.8, 6.6, .8), (1, 1, 1), LAVA, LAVA_M)
    box((-.9, -4.6, -3.6), (.9, -3.3, 3.6), (1, 1, 7), STEEL)
    box((-1.1, -4.9, -1.2), (1.1, -3.0, 1.2), (2, 2, 2), BRONZE)
    n = 24
    for k in range(n):                                     # serrated edges, hot core
        y = -4.6 - k * 1.15
        w = 2.15 + (.35 if k % 4 == 1 else 0) if k < n - 5 else 2.15 * (n - k) / 6
        core = min(.62, w * .4)
        box((-.5, y - 1.15, -core), (.5, y, core), (1, 1, 2), LAVA, LAVA_M)
        for sg in (-1, 1):
            lo, hi = sorted((sg * core, sg * w))
            box((-.38, y - 1.15, lo), (.38, y, hi), (1, 1, 1),
                STEEL if k % 5 else EMBER, 0 if k % 5 else LAVA_M)


def materials(px):
    img = bpy.data.images.new("fire_knight_atlas", fm.ATLAS, fm.ATLAS)
    img.pixels.foreach_set(px.ravel())
    img.filepath_raw, img.file_format = os.path.join(HERE, "fire_knight_atlas.png"), "PNG"
    img.save()
    img.pack()
    mats = []
    for name in ("Knight_Pixels", "Knight_Eyes", "Knight_Lava", "Knight_Edge"):
        m = bpy.data.materials.new(name)
        m.use_nodes = True
        nt = m.node_tree
        b = next(n for n in nt.nodes if n.type == "BSDF_PRINCIPLED")
        t = nt.nodes.new("ShaderNodeTexImage")
        t.image, t.interpolation, t.location = img, "Closest", (-500, 200)
        nt.links.new(t.outputs[0], b.inputs["Base Color"])
        b.inputs["Roughness"].default_value = .42
        b.inputs["Metallic"].default_value = .25 if name != "Knight_Lava" else 0
        b.inputs["Emission Strength"].default_value = 0
        if name == "Knight_Lava":
            nt.links.new(t.outputs[0], b.inputs["Emission Color"])
            b.inputs["Emission Strength"].default_value = 1.7
        elif name == "Knight_Eyes":
            b.inputs["Emission Color"].default_value = (1, .5, .08, 1)
            b.inputs["Emission Strength"].default_value = 7
        elif name == "Knight_Edge":
            b.inputs["Emission Strength"].default_value = 1
            fm.edge_glow(nt, b, (1, .15, .012), (1, .04, .008), (3.2, 1.6))
        mats.append(m)
    return mats


def build(coll):
    """Creates the knight in a collection, returns the armature and objects."""
    Part.all.clear()
    build_head()
    build_body()
    build_limbs()
    build_cloth()
    build_sword()
    px, pos = fm.pack_atlas()
    mats = materials(px)
    arm = fm.make_armature(coll)
    arm.name = arm.data.name = "KnightRig"
    obs = fm.make_objects(coll, mats, pos, arm)
    for n, o in obs.items():
        o.name = o.data.name = "Knight_" + n
    print("faces:", sum(len(o.data.polygons) for o in obs.values()))
    return arm, obs


def stance(arm):
    rot = fm.rot
    for s, x in (("L", 1), ("R", -1)):
        rot(arm, "upper_arm." + s, x=-8 if x < 0 else 8, y=-14 * x)
        rot(arm, "forearm." + s, x=-28 if x < 0 else -22, y=3 * x)
        rot(arm, "thigh." + s, y=-17 * x, x=-6 if x < 0 else 7)
        rot(arm, "shin." + s, y=6 * x, x=4)
        rot(arm, "foot." + s, y=11 * x, x=2 if x < 0 else -9)
        rot(arm, "skirt." + s, y=-6 * x)
    rot(arm, "hand.R", x=62, z=-12)                        # blade rests towards the floor
    rot(arm, "head", x=7, z=-6)
    bpy.context.view_layer.update()
    low = min(arm.pose.bones["foot." + s].tail.z for s in "LR")
    r = arm.pose.bones["root"]
    r.location = r.bone.matrix_local.to_3x3().inverted() @ Vector((0, 0, -low + .01 * S))


def main():
    argv = sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else sys.argv[1:]
    ap = argparse.ArgumentParser()
    ap.add_argument("--render", action="store_true")
    ap.add_argument("--samples", type=int, default=64)
    ap.add_argument("--scale", type=int, default=100)
    ap.add_argument("--out", default=os.path.join(HERE, "renders"))
    a = ap.parse_args(argv)
    bpy.ops.wm.read_factory_settings(use_empty=True)
    sc = bpy.context.scene
    sc.name = "Knight"
    char, stage = bpy.data.collections.new("FireKnight"), bpy.data.collections.new("Studio")
    sc.collection.children.link(char)
    sc.collection.children.link(stage)
    arm, obs = build(char)
    bpy.ops.object.select_all(action="DESELECT")
    for o in char.objects:
        o.select_set(True)
    bpy.ops.export_scene.gltf(filepath=os.path.join(HERE, "fire_knight.glb"),
                              use_selection=True, export_apply=False)
    stance(arm)
    world = fm.studio(stage, char)
    tint = {"Rim_Blue": ((1, .2, .03), 620), "Rim_Blue_R": ((1, .08, .02), 420),
            "Rim_Cyan_Top": ((1, .38, .08), 260), "Key": ((1, .88, .86), 420),
            "Fill": ((.6, .5, 1), 150), "Floor_Glow": ((1, .3, .2), 230)}
    for n, (c, e) in tint.items():
        L = bpy.data.objects[n].data
        L.color, L.energy = c, e
    bg = next(n for n in world.node_tree.nodes if n.type == "BACKGROUND")
    bg.inputs[0].default_value = (.12, .05, .08, 1)
    fm.setup_render(sc, world, (1080, 1350), a.samples)
    for n in sc.compositing_node_group.nodes:              # warm halo
        if n.label == "Blue halo":
            n.inputs["Tint"].default_value = (1, .22, .05, 1)
            n.inputs["Strength"].default_value = 1.4
        elif n.label == "Edge bloom":
            n.inputs["Tint"].default_value = (1, .7, .45, 1)
    hero = fm.camera(sc, "Cam_Hero", (-2.5, -5.6, .85), (-.05, 0, 1.14), 74)
    back = fm.camera(sc, "Cam_Back", (3.2, 5.0, 1.5), (0, 0, 1.12), 66)
    sc.camera = hero
    sc.render.resolution_percentage = a.scale
    bpy.context.preferences.filepaths.save_version = 0
    bpy.ops.wm.save_as_mainfile(filepath=os.path.join(HERE, "fire_knight.blend"), compress=True)
    if a.render:
        for n, c in (("hero", hero), ("back", back)):
            sc.camera = c
            if n == "back":
                bpy.data.objects["Backdrop"].hide_render = True
            sc.render.filepath = os.path.join(a.out, n + ".png")
            bpy.ops.render.render(write_still=True)


if __name__ == "__main__":
    main()
