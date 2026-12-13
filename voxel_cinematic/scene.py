"""Voxel cinematic test shot: a hooded mage raises a glowing staff at sunset
while an army gathers on the ridge behind. Original characters.

Run:  python scene.py [--out DIR] [--res 1280x720] [--samples 64]
Produces DIR/raw.exr (linear HDR); post.py turns it into the graded frame.
"""
import argparse
import math
import os
import random
import sys

import bpy
import bmesh
import numpy as np
from mathutils import Matrix, Vector

ap = argparse.ArgumentParser()
ap.add_argument("--out", default=os.path.join(os.path.dirname(__file__), "out"))
ap.add_argument("--res", default="1280x720")
ap.add_argument("--samples", type=int, default=64)
ap.add_argument("--engine", choices=["cycles", "eevee"], default="cycles")
ap.add_argument("--gpu", action="store_true", help="Cycles on the GPU (CUDA/OptiX/HIP/Metal)")
args = ap.parse_args(sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else sys.argv[1:])
os.makedirs(args.out, exist_ok=True)
RX, RY = map(int, args.res.split("x"))

rng = np.random.default_rng(7)
random.seed(7)

# ---------------------------------------------------------------- reset
bpy.ops.wm.read_factory_settings(use_empty=True)
scene = bpy.context.scene


# ---------------------------------------------------------------- pixel textures
def hex2rgb(h):
    h = h.lstrip("#")
    return [int(h[i:i + 2], 16) / 255 for i in (0, 2, 4)]


def pixel_tex(name, palette, size=16, pattern=None):
    """Make a size x size nearest-filtered texture from a palette."""
    pal = np.array([hex2rgb(c) for c in palette])
    idx = rng.integers(0, len(pal), (size, size))
    if pattern is not None:
        idx = pattern(idx, size)
    px = np.ones((size, size, 4))
    px[..., :3] = pal[np.clip(idx, 0, len(pal) - 1)]
    img = bpy.data.images.new(name, size, size)
    img.pixels.foreach_set(px.astype(np.float32).ravel())
    img.pack()
    return img


def weighted(weights):
    def f(idx, s):
        return rng.choice(len(weights), (s, s), p=np.array(weights) / sum(weights))
    return f


def planks(idx, s):
    out = rng.choice(3, (s, s), p=[0.6, 0.3, 0.1])
    out[::4, :] = 3
    return out


TEX = {
    "grass": pixel_tex("grass", ["#5f9e3a", "#4f8a30", "#6fb043", "#447a2a"], pattern=weighted([4, 3, 2, 1])),
    "dirt": pixel_tex("dirt", ["#7a5535", "#6b4a2e", "#8a6440", "#5a3d25"], pattern=weighted([4, 3, 2, 1])),
    "stone": pixel_tex("stone", ["#8a8a8a", "#7a7a7a", "#9a9a9a", "#6a6a6a"], pattern=weighted([4, 3, 2, 1])),
    "bark": pixel_tex("bark", ["#5b4128", "#4a3420", "#6b4d30", "#3a2918"], pattern=weighted([3, 3, 2, 1])),
    "leaf": pixel_tex("leaf", ["#3f7a2a", "#336622", "#4d8f33", "#25501a"], pattern=weighted([3, 3, 2, 2])),
    "cloak": pixel_tex("cloak", ["#3a2f5a", "#33284f", "#41356a", "#2a2140"], pattern=weighted([4, 3, 2, 1])),
    "cloak_trim": pixel_tex("cloak_trim", ["#c9a24a", "#b08a38", "#dcb85e"], pattern=weighted([3, 2, 1])),
    "skin": pixel_tex("skin", ["#c99b7a", "#bf8f6e", "#d3a886"], pattern=weighted([4, 2, 1])),
    "iron": pixel_tex("iron", ["#b8bcc2", "#a3a8ae", "#cfd3d8", "#8c9096"], pattern=weighted([3, 3, 2, 1])),
    "tunic_red": pixel_tex("tunic_red", ["#8a2a24", "#7a231e", "#9c342c", "#6a1d19"], pattern=weighted([4, 3, 2, 1])),
    "tunic_blue": pixel_tex("tunic_blue", ["#2a4a8a", "#233f7a", "#34579c", "#1d3469"], pattern=weighted([4, 3, 2, 1])),
    "leather": pixel_tex("leather", ["#6e4a2c", "#5e3e24", "#7e5634"], pattern=weighted([3, 2, 1])),
    "wood": pixel_tex("wood", ["#9a7448", "#8a663e", "#aa8252", "#5a4026"], pattern=planks),
    "banner": pixel_tex("banner", ["#a3241c", "#93201a", "#b32c22"], pattern=weighted([3, 2, 1])),
}


# ---------------------------------------------------------------- materials
def mat_pixel(name, tex, rough=0.8, metal=0.0, emit=None, emit_strength=0.0):
    m = bpy.data.materials.new(name)
    nt = m.node_tree
    nt.nodes.clear()
    out = nt.nodes.new("ShaderNodeOutputMaterial")
    bsdf = nt.nodes.new("ShaderNodeBsdfPrincipled")
    tc = nt.nodes.new("ShaderNodeTexCoord")
    mp = nt.nodes.new("ShaderNodeMapping")
    im = nt.nodes.new("ShaderNodeTexImage")
    im.image = tex
    im.interpolation = "Closest"
    im.projection = "BOX"
    im.projection_blend = 0.0
    nt.links.new(tc.outputs["Object"], mp.inputs["Vector"])
    nt.links.new(mp.outputs["Vector"], im.inputs["Vector"])
    nt.links.new(im.outputs["Color"], bsdf.inputs["Base Color"])
    bsdf.inputs["Roughness"].default_value = rough
    bsdf.inputs["Metallic"].default_value = metal
    if emit is not None:
        bsdf.inputs["Emission Color"].default_value = (*emit, 1)
        bsdf.inputs["Emission Strength"].default_value = emit_strength
    nt.links.new(bsdf.outputs["BSDF"], out.inputs["Surface"])
    return m


def mat_flat(name, color, rough=0.6, emit_strength=0.0, metal=0.0):
    m = bpy.data.materials.new(name)
    bsdf = m.node_tree.nodes["Principled BSDF"]
    bsdf.inputs["Base Color"].default_value = (*color, 1)
    bsdf.inputs["Roughness"].default_value = rough
    bsdf.inputs["Metallic"].default_value = metal
    if emit_strength:
        bsdf.inputs["Emission Color"].default_value = (*color, 1)
        bsdf.inputs["Emission Strength"].default_value = emit_strength
    return m


M = {k: mat_pixel(k, t) for k, t in TEX.items()}
M["iron"] = mat_pixel("iron_m", TEX["iron"], rough=0.35, metal=0.9)
M["cloak_trim"] = mat_pixel("trim_m", TEX["cloak_trim"], rough=0.3, metal=0.8)
M["eye"] = mat_flat("eye", (0.02, 0.02, 0.03), rough=0.3)
M["eye_glow"] = mat_flat("eye_glow", (0.3, 0.9, 1.0), emit_strength=25)
M["crystal"] = mat_flat("crystal", (0.25, 0.85, 1.0), emit_strength=25)
M["magic"] = mat_flat("magic", (0.35, 0.8, 1.0), emit_strength=8)
M["magic_purple"] = mat_flat("magic_purple", (0.7, 0.35, 1.0), emit_strength=6)


# ---------------------------------------------------------------- geometry helpers
def box_into(bm, mat_index, size, center, rot=None, pivot=None):
    sx, sy, sz = size
    cx, cy, cz = center
    verts = []
    for dx in (-0.5, 0.5):
        for dy in (-0.5, 0.5):
            for dz in (-0.5, 0.5):
                v = Vector((cx + dx * sx, cy + dy * sy, cz + dz * sz))
                if rot is not None:
                    p = Vector(pivot)
                    v = rot @ (v - p) + p
                verts.append(bm.verts.new(v))
    faces = [(0, 1, 3, 2), (4, 6, 7, 5), (0, 4, 5, 1), (2, 3, 7, 6), (0, 2, 6, 4), (1, 5, 7, 3)]
    for f in faces:
        face = bm.faces.new([verts[i] for i in f])
        face.material_index = mat_index


class Builder:
    """Collect boxes per material into one mesh object."""

    def __init__(self, name, collection):
        self.name, self.coll = name, collection
        self.bm = bmesh.new()
        self.mats = []

    def box(self, mat, size, center, rot=None, pivot=None):
        if mat not in self.mats:
            self.mats.append(mat)
        box_into(self.bm, self.mats.index(mat), size, center, rot, pivot)

    def finish(self, loc=(0, 0, 0)):
        me = bpy.data.meshes.new(self.name)
        bmesh.ops.recalc_face_normals(self.bm, faces=self.bm.faces)
        self.bm.to_mesh(me)
        self.bm.free()
        for m in self.mats:
            me.materials.append(m)
        ob = bpy.data.objects.new(self.name, me)
        ob.location = loc
        self.coll.objects.link(ob)
        return ob


def rot_x(deg):
    return Matrix.Rotation(math.radians(deg), 3, "X")


def rot_y(deg):
    return Matrix.Rotation(math.radians(deg), 3, "Y")


def new_coll(name, link=True):
    c = bpy.data.collections.new(name)
    if link:
        scene.collection.children.link(c)
    return c


# ---------------------------------------------------------------- characters
# Proportions (m): leg 0.75, torso 0.75, head 0.5 -> 2.0 tall. Character faces -Y.
def humanoid(b, tunic, legs, skin=M["skin"], arm_r=None, arm_l=None, helmet=None, glow_eyes=False):
    b.box(legs, (0.25, 0.25, 0.75), (-0.125, 0, 0.375))
    b.box(legs, (0.25, 0.25, 0.75), (0.125, 0, 0.375))
    b.box(tunic, (0.5, 0.25, 0.75), (0, 0, 1.125))
    for side, rot in ((1, arm_r), (-1, arm_l)):
        x = side * 0.375
        piv = (x, 0, 1.4)
        b.box(tunic, (0.25, 0.25, 0.3), (x, 0, 1.35), rot, piv)
        b.box(skin, (0.24, 0.24, 0.45), (x, 0, 0.975), rot, piv)
    b.box(skin, (0.5, 0.5, 0.5), (0, 0, 1.75))
    eye = M["eye_glow"] if glow_eyes else M["eye"]
    for ex in (-0.11, 0.11):
        b.box(eye, (0.09, 0.02, 0.06), (ex, -0.255, 1.76))
    if helmet:
        b.box(helmet, (0.56, 0.56, 0.2), (0, 0, 2.0))
        b.box(helmet, (0.56, 0.1, 0.12), (0, 0.24, 1.85))
        b.box(helmet, (0.08, 0.04, 0.22), (0, -0.28, 1.82))


def make_soldier(name, tunic):
    c = new_coll(name, link=False)
    b = Builder(name, c)
    spear_arm = rot_x(-25)
    humanoid(b, M[tunic], M["leather"], arm_r=spear_arm, helmet=M["iron"])
    # spear held upright in right hand
    piv = Vector((0.375, 0, 1.4))
    hand = spear_arm @ (Vector((0.375, 0, 0.8)) - piv) + piv
    b.box(M["wood"], (0.07, 0.07, 3.0), (hand.x, hand.y - 0.05, hand.z + 0.6))
    b.box(M["iron"], (0.12, 0.04, 0.35), (hand.x, hand.y - 0.05, hand.z + 2.25))
    # shield on left arm
    b.box(M["wood"], (0.08, 0.6, 0.75), (-0.55, -0.05, 1.0))
    b.box(M["iron"], (0.1, 0.12, 0.12), (-0.6, -0.05, 1.0))
    b.finish()
    return c


def make_mage():
    c = new_coll("mage_src", link=False)
    b = Builder("mage", c)
    arm_r = rot_x(-150) @ rot_y(-8)  # staff arm raised high
    arm_l = rot_x(-40) @ rot_y(20)
    humanoid(b, M["cloak"], M["cloak"], arm_r=arm_r, arm_l=arm_l, glow_eyes=True)
    # hood: shell around the head, open at the front
    b.box(M["cloak"], (0.62, 0.08, 0.66), (0, 0.29, 1.78))
    b.box(M["cloak"], (0.08, 0.6, 0.66), (-0.29, 0.0, 1.78))
    b.box(M["cloak"], (0.08, 0.6, 0.66), (0.29, 0.0, 1.78))
    b.box(M["cloak"], (0.62, 0.62, 0.1), (0, 0.0, 2.08))
    b.box(M["cloak"], (0.4, 0.4, 0.12), (0, 0.06, 2.18))
    # robe skirt + cape + gold trim
    b.box(M["cloak"], (0.6, 0.36, 0.9), (0, 0.02, 0.5))
    b.box(M["cloak"], (0.66, 0.08, 1.6), (0, 0.2, 0.95), rot_x(8), (0, 0.2, 1.7))
    b.box(M["cloak_trim"], (0.62, 0.38, 0.06), (0, 0.02, 0.07))
    b.box(M["cloak_trim"], (0.52, 0.27, 0.06), (0, 0, 0.78))
    b.box(M["cloak_trim"], (0.06, 0.02, 0.7), (0, -0.135, 1.12))
    # staff in raised right hand
    piv = Vector((0.375, 0, 1.4))
    hand = arm_r @ (Vector((0.375, 0, 0.8)) - piv) + piv
    b.box(M["wood"], (0.08, 0.08, 2.4), (hand.x, hand.y, hand.z + 0.1))
    b.box(M["cloak_trim"], (0.22, 0.22, 0.08), (hand.x, hand.y, hand.z + 1.3))
    ob = b.finish()
    # crystal
    tip = Vector((hand.x, hand.y, hand.z + 1.55))
    bm = bmesh.new()
    bmesh.ops.create_icosphere(bm, subdivisions=0, radius=0.2)
    for v in bm.verts:
        v.co.z *= 1.6
    me = bpy.data.meshes.new("crystal")
    bm.to_mesh(me)
    bm.free()
    me.materials.append(M["crystal"])
    cr = bpy.data.objects.new("crystal", me)
    cr.location = tip
    c.objects.link(cr)
    return c, tip


# ---------------------------------------------------------------- terrain
def height(x, y):
    h = 0.0
    # gentle foreground slope, a valley, then the ridge where the army stands
    h += 1.2 * math.sin(x * 0.11 + 0.5) + 0.8 * math.sin(y * 0.17 + x * 0.05)
    h += 9.0 * math.exp(-((y - 42) / 9.0) ** 2)
    h += 4.0 * max(0.0, (y - 50) / 20.0)
    h += 1.5 * math.exp(-((x) ** 2 + (y - 2) ** 2) / 18.0)  # mage's outcrop
    h += 0.6 * math.sin(x * 0.37) * math.sin(y * 0.29)
    return int(math.floor(h))


X0, X1, Y0, Y1 = -60, 60, -14, 90
H = {(x, y): height(x, y) for x in range(X0, X1) for y in range(Y0, Y1)}


def build_terrain():
    c = new_coll("terrain")
    b = Builder("terrain", c)
    for (x, y), h in H.items():
        top = h
        # top face block
        b.box(M["grass"], (1, 1, 1), (x + 0.5, y + 0.5, top - 0.5))
        # sides down to the lowest neighbour
        lo = min(H.get((x + dx, y + dy), top) for dx, dy in ((1, 0), (-1, 0), (0, 1), (0, -1)))
        for z in range(lo, top - 1):
            mat = M["dirt"] if top - 1 - z < 3 else M["stone"]
            b.box(mat, (1, 1, 1), (x + 0.5, y + 0.5, z + 0.5))
    ob = b.finish()
    # merge doubles to drop hidden internal faces
    bm = bmesh.new()
    bm.from_mesh(ob.data)
    bmesh.ops.remove_doubles(bm, verts=bm.verts, dist=1e-4)
    # remove faces fully enclosed (two coincident faces): dissolve duplicates
    seen = {}
    dup = []
    for f in bm.faces:
        key = tuple(sorted((round(v.co.x, 3), round(v.co.y, 3), round(v.co.z, 3)) for v in f.verts))
        if key in seen:
            dup += [f, seen[key]]
        else:
            seen[key] = f
    bmesh.ops.delete(bm, geom=list(set(dup)), context="FACES_ONLY")
    bm.to_mesh(ob.data)
    bm.free()
    return ob


def ground(x, y):
    return H.get((int(math.floor(x)), int(math.floor(y))), 0)


def build_trees():
    c = new_coll("trees")
    b = Builder("trees", c)
    spots = [(-14, 10), (-18, 16), (12, 14), (17, 9), (-9, 24), (22, 22), (-26, 26), (28, 30), (-6, 14), (9, 28)]
    for tx, ty in spots:
        g = ground(tx, ty)
        th = random.randint(4, 6)
        for z in range(th):
            b.box(M["bark"], (1, 1, 1), (tx + 0.5, ty + 0.5, g + z + 0.5))
        for dx in range(-2, 3):
            for dy in range(-2, 3):
                for dz in range(0, 3):
                    r = abs(dx) + abs(dy) + dz
                    if r > 3 or (abs(dx) == 2 and abs(dy) == 2 and random.random() < 0.7):
                        continue
                    if dz == 0 and dx == 0 and dy == 0:
                        continue
                    b.box(M["leaf"], (1, 1, 1), (tx + dx + 0.5, ty + dy + 0.5, g + th - 1 + dz + 0.5))
    b.finish()


# ---------------------------------------------------------------- scene assembly
build_terrain()
build_trees()

army = new_coll("army")
sold_red = make_soldier("soldier_red", "tunic_red")
sold_blue = make_soldier("soldier_blue", "tunic_blue")


def instance(coll, loc, rz=0.0, scale=1.0, into=army):
    e = bpy.data.objects.new(coll.name + "_inst", None)
    e.instance_type = "COLLECTION"
    e.instance_collection = coll
    e.location = loc
    e.rotation_euler = (0, 0, rz)
    e.scale = (scale,) * 3
    into.objects.link(e)
    return e


# army ranks along the ridge, facing the camera (-Y)
for row in range(7):
    for col in range(-28, 29):
        x = col * 1.1 + rng.normal(0, 0.15) + (row % 2) * 0.5
        y = 38 + row * 1.3 + rng.normal(0, 0.2)
        instance(sold_red if (col + row) % 5 else sold_blue, (x, y, ground(x, y)), rz=rng.normal(0, 0.15))

# banners
ban = new_coll("banners")
for col in range(-24, 25, 6):
    x, y = col * 1.1, 37.5
    g = ground(x, y)
    b = Builder("banner", ban)
    b.box(M["wood"], (0.12, 0.12, 6.0), (0, 0, 3.0))
    b.box(M["wood"], (1.4, 0.1, 0.1), (0.6, 0, 5.9))
    b.box(M["banner"], (1.2, 0.05, 2.2), (0.6, 0, 4.75), rot_y(rng.normal(0, 3)), (0.6, 0, 5.85))
    b.box(M["cloak_trim"], (1.2, 0.06, 0.12), (0.6, 0, 3.65))
    b.finish((x, y, g))

# the mage, on the outcrop in the foreground
mage_src, tip_local = make_mage()
MAGE_POS = Vector((0.6, 2.2, ground(0.6, 2.2)))
MAGE_ROT = math.radians(-28)  # three-quarter toward camera, army behind
mage = instance(mage_src, MAGE_POS, rz=MAGE_ROT, into=scene.collection)
tip_world = Matrix.Translation(MAGE_POS) @ Matrix.Rotation(MAGE_ROT, 4, "Z") @ tip_local

# magic: light at the crystal, orbiting motes, ground rune ring
lamp = bpy.data.lights.new("staff_light", "POINT")
lamp.energy = 150
lamp.color = (0.35, 0.85, 1.0)
lamp.shadow_soft_size = 0.15
lo = bpy.data.objects.new("staff_light", lamp)
lo.location = tip_world
scene.collection.objects.link(lo)

fx = new_coll("magic_fx")
b = Builder("motes", fx)
for i in range(45):
    t = i / 70
    ang = t * 9 * math.pi
    r = 0.4 + 1.6 * t
    z = tip_world.z - 2.6 * t + rng.normal(0, 0.15)
    s = 0.05 * (1 - 0.5 * t)
    b.box(M["magic"] if i % 3 else M["magic_purple"], (s, s, s),
          (tip_world.x + r * math.cos(ang), tip_world.y + r * math.sin(ang), z))
b.finish()

b = Builder("runes", fx)
g = MAGE_POS.z + 0.02
for i in range(48):
    a = i / 48 * 2 * math.pi
    for r, w in ((1.9, 0.12), (2.4, 0.08)):
        b.box(M["magic"], (w, 0.3, 0.02), (MAGE_POS.x + r * math.cos(a), MAGE_POS.y + r * math.sin(a), g),
              Matrix.Rotation(a, 3, "Z"), (MAGE_POS.x + r * math.cos(a), MAGE_POS.y + r * math.sin(a), g))
for i in range(6):
    a = i / 6 * 2 * math.pi
    cx, cy = MAGE_POS.x + 2.15 * math.cos(a), MAGE_POS.y + 2.15 * math.sin(a)
    b.box(M["magic_purple"], (0.22, 0.22, 0.02), (cx, cy, g))
b.finish()

# ---------------------------------------------------------------- lighting
SUN_ELEV, SUN_AZ = 15.0, -8.0  # low sun just above the army ridge, left of the mage: backlight
sun_d = bpy.data.lights.new("sun", "SUN")
sun_d.energy = 10.0
sun_d.color = (1.0, 0.55, 0.25)
sun_d.angle = math.radians(1.5)
sun = bpy.data.objects.new("sun", sun_d)
d = Vector((math.sin(math.radians(SUN_AZ)), -math.cos(math.radians(SUN_AZ)), -math.tan(math.radians(SUN_ELEV)))).normalized()
sun.rotation_euler = d.to_track_quat("-Z", "Y").to_euler()
scene.collection.objects.link(sun)

bm = bmesh.new()
bmesh.ops.create_uvsphere(bm, u_segments=24, v_segments=12, radius=9.0)
me = bpy.data.meshes.new("sun_disc")
bm.to_mesh(me)
bm.free()
me.materials.append(mat_flat("sun_disc", (1.0, 0.7, 0.35), emit_strength=40))
disc = bpy.data.objects.new("sun_disc", me)
disc.location = Vector((0, 40, 0)) - d * 380
disc.visible_shadow = False
scene.collection.objects.link(disc)

# sky: warm horizon to cool zenith, with a sun disc glow
world = bpy.data.worlds.new("sky")
scene.world = world
nt = world.node_tree
nt.nodes.clear()
wo = nt.nodes.new("ShaderNodeOutputWorld")
bg = nt.nodes.new("ShaderNodeBackground")
tc = nt.nodes.new("ShaderNodeTexCoord")
sep = nt.nodes.new("ShaderNodeSeparateXYZ")
ramp = nt.nodes.new("ShaderNodeValToRGB")
nt.links.new(tc.outputs["Generated"], sep.inputs[0])
nt.links.new(sep.outputs["Z"], ramp.inputs["Fac"])
cr = ramp.color_ramp
cr.elements[0].position = 0.0
cr.elements[0].color = (1.0, 0.42, 0.1, 1)
cr.elements[1].position = 0.32
cr.elements[1].color = (0.03, 0.09, 0.25, 1)
e = cr.elements.new(0.06)
e.color = (0.95, 0.5, 0.3, 1)
e = cr.elements.new(0.14)
e.color = (0.3, 0.22, 0.38, 1)
nt.links.new(ramp.outputs["Color"], bg.inputs["Color"])
bg.inputs["Strength"].default_value = 0.7
nt.links.new(bg.outputs["Background"], wo.inputs["Surface"])

# atmosphere: a volume box over the whole set (god rays + aerial haze)
bm = bmesh.new()
bmesh.ops.create_cube(bm, size=1.0)
me = bpy.data.meshes.new("atmo")
bm.to_mesh(me)
bm.free()
atmo = bpy.data.objects.new("atmo", me)
atmo.location = (0, 40, 12)
atmo.scale = (140, 120, 40)
vm = bpy.data.materials.new("atmo")
vnt = vm.node_tree
vnt.nodes.clear()
vo = vnt.nodes.new("ShaderNodeOutputMaterial")
pv = vnt.nodes.new("ShaderNodeVolumePrincipled")
pv.inputs["Density"].default_value = 0.005
pv.inputs["Anisotropy"].default_value = 0.45
pv.inputs["Color"].default_value = (1.0, 0.75, 0.5, 1)
# height fog: dense in the valley, thinning out above the ridge
geo = vnt.nodes.new("ShaderNodeNewGeometry")
sepz = vnt.nodes.new("ShaderNodeSeparateXYZ")
mr = vnt.nodes.new("ShaderNodeMapRange")
mr.inputs["From Min"].default_value = 0.0
mr.inputs["From Max"].default_value = 18.0
mr.inputs["To Min"].default_value = 0.005
mr.inputs["To Max"].default_value = 0.0
vnt.links.new(geo.outputs["Position"], sepz.inputs[0])
vnt.links.new(sepz.outputs["Z"], mr.inputs["Value"])
vnt.links.new(mr.outputs["Result"], pv.inputs["Density"])
vnt.links.new(pv.outputs["Volume"], vo.inputs["Volume"])
me.materials.append(vm)
scene.collection.objects.link(atmo)

# cool fill from camera-left so the shadow side reads blue, not black
fill_d = bpy.data.lights.new("fill", "AREA")
fill_d.energy = 900
fill_d.size = 8
fill_d.color = (0.45, 0.6, 1.0)
fill = bpy.data.objects.new("fill", fill_d)
fill.location = MAGE_POS + Vector((-9, -8, 5))
fill.rotation_euler = (MAGE_POS + Vector((0, 0, 1.5)) - fill.location).to_track_quat("-Z", "Y").to_euler()
scene.collection.objects.link(fill)

# ---------------------------------------------------------------- camera
cam_d = bpy.data.cameras.new("cam")
cam_d.lens = 35
cam_d.sensor_width = 36
cam = bpy.data.objects.new("cam", cam_d)
scene.collection.objects.link(cam)
scene.camera = cam
cam.location = MAGE_POS + Vector((-3.0, -6.0, 0.6))
target = MAGE_POS + Vector((2.4, 6.0, 2.3))
cam.rotation_euler = (target - cam.location).to_track_quat("-Z", "Y").to_euler()
cam_d.dof.use_dof = True
cam_d.dof.focus_distance = (MAGE_POS + Vector((0, 0, 1.6)) - cam.location).length
cam_d.dof.aperture_fstop = 2.0

# ---------------------------------------------------------------- render settings
r = scene.render
if args.engine == "eevee":
    # the engine id changed between Blender versions
    for eid in ("BLENDER_EEVEE", "BLENDER_EEVEE_NEXT"):
        try:
            r.engine = eid
            break
        except TypeError:
            pass
    ee = scene.eevee
    ee.taa_render_samples = args.samples
    for attr, val in (("use_raytracing", True), ("use_shadows", True),
                      ("use_volumetric_shadows", True), ("volumetric_end", 400.0),
                      ("volumetric_tile_size", "4"), ("volumetric_samples", 128),
                      ("use_gtao", True), ("shadow_ray_count", 2), ("shadow_step_count", 8)):
        if hasattr(ee, attr):
            try:
                setattr(ee, attr, val)
            except (TypeError, ValueError):
                pass
else:
    r.engine = "CYCLES"
    scene.cycles.device = "CPU"
    if args.gpu:
        prefs = bpy.context.preferences.addons["cycles"].preferences
        for backend in ("OPTIX", "CUDA", "HIP", "METAL", "ONEAPI"):
            try:
                prefs.compute_device_type = backend
                prefs.get_devices()
                if any(d.type == backend for d in prefs.devices):
                    for d in prefs.devices:
                        d.use = d.type == backend
                    scene.cycles.device = "GPU"
                    print("Cycles GPU:", backend)
                    break
            except TypeError:
                pass
    scene.cycles.samples = args.samples
    scene.cycles.use_denoising = True
    scene.cycles.volume_step_rate = 4.0
    scene.cycles.max_bounces = 4
    scene.cycles.volume_bounces = 0
r.resolution_x, r.resolution_y = RX, RY
r.resolution_percentage = 100
r.film_transparent = False
scene.view_settings.view_transform = "Standard"
r.image_settings.file_format = "OPEN_EXR"
r.image_settings.color_depth = "32"
r.filepath = os.path.join(args.out, "raw.exr")
bpy.ops.wm.save_as_mainfile(filepath=os.path.join(args.out, "scene.blend"))
bpy.ops.render.render(write_still=True)
print("RENDERED", r.filepath)
