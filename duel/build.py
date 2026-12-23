"""Arena duel: the frost mage against the fire knight, 24 fps.

Needs frost_mage.blend, fire_knight.blend and colosseum.blend next to it.
    python build.py                         # writes duel.blend
    python build.py --frames 1-612 --size 640x360 --samples 8 --out frames
    python build.py --frames 1-612:12 ...   # every 12th frame, for checking
"""
import argparse
import importlib.util
import json
import math
import os
import random
import sys

import bpy
import numpy as np
from mathutils import Euler, Matrix, Quaternion, Vector
from bpy_extras.object_utils import world_to_camera_view

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path.insert(0, HERE)
import vfx                                             # noqa: E402
from motion import Actor, facing                       # noqa: E402


def module(name):
    spec = importlib.util.spec_from_file_location(name, os.path.join(ROOT, name, "build.py"))
    m = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(m)
    return m


cm = module("colosseum")
S = 1 / 16
END = 612
rnd = random.Random(5)
# frame: camera kick. Hits land exactly on these frames; assemble.py uses them too.
SHAKE = {112: 1.8, 234: 1.2, 247: 1., 256: .8, 286: 1.2, 303: 1.6, 336: .9, 380: 2., 414: .7, 427: .7,
         458: .8, 511: 2.4, 536: .45}
IMPACTS = []          # (frame, position) for the lens effects in assemble.py

# ------------------------------------------------------------ fast keyframes
def bag(ob):
    """F-curve container of a data-block (layered actions)."""
    ad = ob.animation_data or ob.animation_data_create()
    if not ad.action:
        ad.action = bpy.data.actions.new(ob.name)
        ad.action_slot = ad.action.slots.new(ob.id_type, ob.name)
        ad.action.layers.new("Layer").strips.new(type="KEYFRAME")
    return ad.action.layers[0].strips[0].channelbag(ad.action_slot, ensure=True)


def curve(ob, path, idx, frames, values, interp="LINEAR"):
    fc = bag(ob).fcurves.new(path, index=idx)
    k = fc.keyframe_points
    k.add(len(frames))
    k.foreach_set("co", np.column_stack([frames, values]).ravel().astype("f"))
    code = {"CONSTANT": 0, "LINEAR": 1, "BEZIER": 2}[interp]
    k.foreach_set("interpolation", np.full(len(frames), code, "i"))
    if interp == "BEZIER":
        for p in k:
            p.handle_left_type = p.handle_right_type = "AUTO_CLAMPED"
    fc.update()
    return fc


def curves(ob, path, frames, rows, interp="LINEAR"):
    for i, vals in enumerate(np.array(rows, float).T):
        curve(ob, path, i, frames, vals, interp)


def lerp(a, b, t):
    return a + (b - a) * t


# -------------------------------------------------------------------- poses
STAND = dict(sp=(4, 0, -8), hd=(-2, 0, 8), uaR=(-22, 8, 0), faR=(-48, 0, 0), haR=(-20, 0, 0),
             uaL=(6, -10, 0), faL=-14, thL=(-8, -8, 0), shL=8, thR=(8, 8, 0), shR=6)
BLOCK = dict(sp=(-6, 0, 0), hd=(-14, 0, 0), uaR=(-128, 12, 0), faR=-34, haR=(0, 0, 90),
             uaL=(-128, -12, 0), faL=-34, thL=(-44, -6, 0), shL=52, thR=(30, 8, 0), shR=28)
DUCK = dict(sp=(-62, 0, 14), hd=(30, 0, -10), uaR=(20, 34, 0), faR=-20, haR=(30, 0, 0),
            uaL=(24, -44, 0), faL=-14, thL=(-58, -12, 0), shL=92, thR=(-30, 14, 0), shR=88)
SLAM = dict(sp=(42, 0, 0), hd=(-34, 0, 0), uaR=(-74, 0, 0), faR=-42, haR=(-14, 0, 0),
            uaL=(-40, -40, 0), faL=-30, thL=(-76, -10, 0), shL=84, thR=(-4, 12, 0), shR=78)
HIT = dict(sp=(48, 0, 0), hd=(18, 0, 0), uaR=(-96, 34, 0), faR=-12, haR=(30, 0, 0),
           uaL=(-100, -34, 0), faL=-10, thL=(-62, -8, 0), shL=18, thR=(-70, 8, 0), shR=12)
SLIDE = dict(sp=(52, 0, 10), hd=(-44, 0, -8), uaR=(34, 40, 0), faR=-30, haR=(20, 0, 0),
             uaL=(-86, -14, 0), faL=-6, thL=(-74, -18, 0), shL=88, thR=(34, 16, 0), shR=40)
SURF = dict(sp=(16, 0, -46), hd=(-10, 0, 44), uaR=(-30, 74, 0), faR=-22, haR=(52, 0, 0),
            uaL=(-24, -76, 0), faL=-26, thL=(-42, -20, 0), shL=58, thR=(-8, 26, 0), shR=48)
LAND = dict(sp=(48, 0, 0), hd=(-34, 0, 0), uaR=(20, 44, 0), faR=-26, haR=(20, 0, 0),
            uaL=(-58, -10, 0), faL=-6, thL=(-92, -8, 0), shL=104, thR=(-22, 12, 0), shR=98)
OVER = dict(sp=(-24, 0, 0), hd=(12, 0, 0), uaR=(-166, -6, 0), faR=-46, haR=(-10, 0, 0),
            uaL=(-164, 8, 0), faL=-50, thL=(-40, -8, 0), shL=30, thR=(24, 8, 0), shR=26)
LEAP = dict(OVER, thL=(-74, -10, 0), shL=96, thR=(-34, 12, 0), shR=104, ftL=20, ftR=26)
K_STAND = dict(sp=(6, 0, 6), hd=(2, 0, -6), uaR=(-10, 18, 0), faR=-26, haR=(58, 0, -8),
               uaL=(8, -20, 0), faL=-26, thL=(-12, -16, 0), shL=14, thR=(10, 16, 0), shR=8)


STAFF_ARM = dict(uaR=(-22, 8, 0), faR=(-48, 0, 0), haR=(-20, 0, 0))   # staff carried upright
SURF_L = dict(SURF, sp=(30, 0, -30), hd=(-22, 0, 30), thL=(-70, -20, 0), shL=88, thR=(-30, 26, 0), shR=78)
SURF_R = dict(SURF, sp=(4, 14, -56), hd=(-4, -10, 50), thL=(-30, -24, 0), shL=40, thR=(-4, 30, 0), shR=30)


def choreography(M, K):
    """Who does what, and when. Clip names come from clips.npz (see clips.py)."""
    chop, slice2, spin = "2H_Melee_Attack_Chop", "2H_Melee_Attack_Slice", "2H_Melee_Attack_Spin"
    diag, horiz, shoot = "1H_Melee_Attack_Slice_Diagonal", "1H_Melee_Attack_Slice_Horizontal", "Spellcast_Shoot"
    # 1. gate, entrance
    M.act("Walking_A", (1, 0), loop=1., over=STAFF_ARM)
    M.go(1, (0, 28.0), 0), M.go(64, (0, 24.0)), M.go(65, (0, 14.0)), M.go(84, (0, 12.8)), M.go(90, (0, 12.6))
    M.act(STAND, 84, blend=8, over=STAFF_ARM)
    # 2. meteor landing, roar
    K.go(1, (0, 2), 180)
    K.act(LAND, 1)
    K.act("Jump_Land", (127, 6), (138, 14), blend=7)
    K.act("Spellcast_Raise", (138, 4), (143, 8), (146, 12), (153, 20), blend=4)
    K.act("2H_Melee_Idle", (156, 0), loop=1, blend=6)
    # 3. stand-off: the mage twirls the staff and points it
    M.act(spin, (150, 8), (164, 45), blend=5)
    M.act(shoot, (165, 6), (168, 11), (186, 13), blend=4)
    M.act("2H_Melee_Idle", (188, 0), loop=1, blend=5)
    M.act("Jump_Start", (195, 2), (200, 6), blend=4)
    K.act("Jump_Start", (194, 2), (200, 6), blend=5)
    # 4. dash
    for A, y0, y1 in ((M, 12.6, 8.1), (K, 2.0, 5.3)):
        A.act("Running_B", (201, 3), (224, 55), loop=2.2, blend=3, air=True,
              tilt=((201, (0, 0, 0)), (205, (20, 0, 0)), (220, (20, 0, 0)), (224, (0, 0, 0))))
        A.go(200, (0, y0)), A.go(205, (0, lerp(y0, y1, .22))), A.go(222, (0, y1))
    # 5. exchange: chop against the raised staff, backhand cut parried, thrust gets through
    K.act(chop, (224, 6), (227, 12), (231, 15.5), (234, 19.4), (239, 19.7), (242, 14), blend=4)
    K.go(228, (0, 5.35)), K.go(234, (0, 5.75))
    M.act(BLOCK, 227, blend=4), M.go(230, (0, 7.95)), M.go(234, (0, 7.95)), M.go(238, (0, 8.15))
    K.act(slice2, (242, 5), (244, 7), (247, 9.4), (250, 9.8), (254, 14), blend=3)
    K.go(242, (0, 5.7)), K.go(247, (0, 5.95))
    M.act("Block_Hit", (243, 24), (246, 26), (247, 0), (249, 3), (252, 8), blend=4,
          over=dict(uaR=(-70, 20, 0), faR=(-50, 0, 0), haR=(30, 0, 0)))
    M.act("2H_Melee_Attack_Stab", (251, 5), (254, 9), (256, 11), (260, 13), (264, 30), blend=3)
    M.go(250, (0, 8.2)), M.go(256, (0, 7.55))
    K.act("Hit_B", (256, 2), (259, 7), (264, 14), blend=2)
    K.go(255, (0, 5.9)), K.go(261, (0, 5.2))
    # 6. sweep, duck, spinning counter
    K.act(horiz, (264, 1), (267, 3), (270, 4), (274, 9), (278, 13), (284, 20), blend=4)
    K.go(267, (0, 5.1)), K.go(274, (0, 5.7))
    M.act("2H_Melee_Idle", (265, 0), loop=1, blend=4)
    M.act(DUCK, 270, blend=3), M.go(269, (0, 7.6)), M.go(275, (0, 7.85))
    M.act(spin, (277, 13), (281, 20), (286, 31), (289, 32), (295, 48), blend=4)
    M.go(278, (0, 7.8)), M.go(286, (0, 7.4))
    K.act("Hit_B", (286, 2), (289, 5), (294, 11), blend=2)
    K.go(285, (0, 5.7)), K.go(292, (0, 5.35))
    # 7. kick sends the mage flying
    K.act("Unarmed_Melee_Attack_Kick", (295, 2), (299, 6), (303, 10.5), (307, 11), (312, 18), blend=4)
    K.go(297, (0, 5.4)), K.go(303, (0, 6.1))
    M.act("2H_Melee_Idle", (297, 0), loop=1, blend=4)
    M.act(HIT, 303, blend=1, air=True, tilt=((303, (0, 0, 0)), (307, (-6, 0, 0)), (313, (-32, 0, 0)), (318, (0, 0, 0))))
    M.go(302, (0, 7.4), z=0), M.go(306, (0, 7.6), z=.15), M.go(312, (0, 11.2), z=1.15), M.go(318, (0, 13.6), z=0)
    M.act(SLIDE, 318, blend=3), M.go(330, (0, 15.0))
    # 8. ice spikes race along the floor, the knight somersaults over them in slow motion
    M.act(chop, (328, 7), (332, 13), (336, 20.5), (342, 21.5), (352, 27), blend=5)
    M.go(336, (0, 14.7))
    K.act("2H_Melee_Idle", (314, 0), loop=1, blend=5)
    K.act("Jump_Start", (334, 1), (341, 6.5), (344, 10), blend=5)
    K.act(OVER, 345, blend=6, air=True,
          over=dict(thL=(-84, -10, 0), shL=96, thR=(-60, 12, 0), shR=104),
          tilt=((345, (0, 0, 0)), (349, (60, 0, 0)), (369, (300, 0, 0)), (373, (350, 0, 0)), (376, (360, 0, 0))))
    K.go(343, (0, 6.1), z=0), K.go(349, (0, 7.6), z=2.2), K.go(358, (0, 8.4), z=2.9)
    K.go(369, (0, 9.2), z=2.75), K.go(376, (0, 10.4), z=1.1), K.go(380, (0, 11.2), z=0)
    K.act(chop, (375, 13), (380, 19.5), (384, 21), (392, 27), blend=3)
    K.go(394, (0, 10.6))
    M.act("Spellcast_Raise", (362, 3), (367, 8), (370, 12), (379, 15), blend=5)
    M.act(HIT, 380, blend=2, air=True, tilt=((380, (0, 0, 0)), (386, (-28, 0, 0)), (391, (0, 0, 0))))
    M.go(379, (0, 14.7), z=0), M.go(385, (-1.9, 15.8), z=1.0), M.go(391, (-3.3, 16.8), z=0)
    # 9. riding the ice wave around the knight, leaning away from his fire
    M.act(SURF, 392, blend=4)
    M.act(SURF_R, 402, blend=6), M.act(SURF_L, 410, blend=4), M.act(SURF, 418, blend=6)
    M.act(SURF_L, 424, blend=4), M.act(SURF_R, 433, blend=7)
    for i in range(23):
        t = i / 22
        M.go(396 + 2 * i, wave(t), wave_yaw(t), WAVE_Z(t))
    c, yk = KNIGHT_STAND, lambda t: facing(KNIGHT_STAND, wave(t))
    K.act(diag, (398, 2), (402, 6), (405, 10), (409, 13), blend=4)
    K.act(horiz, (411, 2), (415, 4), (418, 8), (423, 13), blend=4)
    K.act("2H_Melee_Idle", (428, 0), loop=1, blend=5)
    K.go(398, c, yk(.1)), K.go(405, c, yk(.32)), K.go(418, c, yk(.62)), K.go(432, c, yk(.92))
    # 10. beams
    top = wave(1)
    M.go(446, top, facing(top, c), WAVE_Z(1)), K.go(446, c, facing(c, top))
    for A in (M, K):
        A.act(shoot, (443, 1), (450, 4), (455, 5), (458, 10), (511, 12.5), blend=5)
    lean = dict(sp=(26, 0, 14), hd=(-14, 0, -10), thL=(-62, -6, 0), shL=64, thR=(30, 8, 0), shR=12,
                uaR=(-104, -6, 0), faR=-8, haR=(80, 0, 0), uaL=(-70, 14, 0), faL=-24)
    M.act(shoot, (458, 10), (472, 11), blend=1, jitter=1.6)
    M.act(lean, 474, blend=12, jitter=2.2)
    K.act(shoot, (458, 10), (492, 12), blend=1, jitter=1.6)
    K.act(dict(lean, sp=(-16, 0, 10), hd=(10, 0, -8), thL=(-46, -8, 0), shL=26, thR=(34, 8, 0), shR=40),
          492, blend=12, jitter=3.5)
    K.go(490, c), K.go(510, (c[0] + .5, c[1] + .8))
    # 11. frozen, and the way out
    K.act("Hit_B", (511, 2), (514, 6), blend=2), K.go(514, (c[0] + .9, c[1] + 1.4))
    K.acts[-1]["warp"] = ((511, 2), (514, 6), (612, 6))
    M.act("2H_Melee_Idle", (512, 0), loop=1, blend=6)
    M.act("Jump_Start", (520, 2), (525, 6), (528, 11), (533, 14), blend=3, air=True)
    M.go(526, top, z=WAVE_Z(1)), M.go(530, lerp2(top, OUT_A, .5), z=WAVE_Z(1) + .5), M.go(536, OUT_A, z=0)
    M.act(LAND, 536, blend=2)
    M.act("Jump_Land", (543, 8), (552, 16), blend=5)
    M.act("Walking_A", (556, 0), loop=1., over=STAFF_ARM, blend=8)
    M.go(549, OUT_A), M.go(560, lerp2(OUT_A, OUT_B, .1), facing(OUT_A, OUT_B)), M.go(612, OUT_B)


KNIGHT_STAND = (0, 10.6)
OUT_A, OUT_B = (1.6, 6.6), (3.4, 1.6)
lerp2 = lambda a, b, t: tuple(lerp(x, y, t) for x, y in zip(a, b))


def wave(t):
    """Path of the ice wave: an arc around the knight, counter-clockwise."""
    a = math.radians(lerp(118, 243, t))
    r = lerp(7.0, 7.6, t)
    return (KNIGHT_STAND[0] + r * math.cos(a), KNIGHT_STAND[1] + r * math.sin(a))


WAVE_Z = lambda t: 3.3 * (t * t * (3 - 2 * t)) ** .8 + .25


def wave_yaw(t):
    return facing(wave(t), wave(t + .02))


# ------------------------------------------------------------------ effects
def fx_materials():
    def mat(name, base, emit=(0, 0, 0), power=0., rough=.5, alpha=1.):
        m = cm.emissive(name, base, emit, power)
        b = next(n for n in m.node_tree.nodes if n.type == "BSDF_PRINCIPLED")
        b.inputs["Roughness"].default_value = rough
        b.inputs["Alpha"].default_value = alpha
        return m
    return dict(
        ice=vfx.ice_material("Ice", (.01, .05, .25), (.25, .6, 1), .7),
        ice2=vfx.ice_material("Ice_Pale", (.03, .14, .5), (.6, .85, 1), .55),
        clear=mat("Ice_Clear", (.35, .65, 1), (.03, .2, .8), .12, .05, .2),
        blue=mat("Magic_Blue", (0, 0, 0), (.03, .3, 1), 5),
        core=mat("Magic_Core", (0, 0, 0), (.45, .8, 1), 5),
        fire=mat("Fire_Orange", (0, 0, 0), (1, .2, .02), 4),
        hot=mat("Fire_Hot", (0, 0, 0), (1, .58, .16), 5),
        ember=mat("Fire_Ember", (.05, .01, 0), (1, .07, .008), 2.2),
        stone=mat("Debris_Stone", (.32, .28, .38), rough=.9),
        smoke=mat("Smoke", (.3, .24, .32), (.3, .1, .1), .15, 1., .5),
        white=mat("Flash", (0, 0, 0), (1, .95, .9), 9))


class Base:
    def __init__(self, coll):
        self.coll, self.m = coll, fx_materials()
        self.cube, self.count = {}, 0
        B = cm.Blocks()
        B.add((0, 0, 0), (1, 1, 1))
        for k, m in self.m.items():
            self.cube[k] = B.mesh("FX_Cube_" + k, [m], .06)

    def ob(self, name, mesh):
        o = bpy.data.objects.new(name, mesh)
        self.coll.objects.link(o)
        self.count += 1
        return o

    def visible(self, o, f0, f1):
        fr, v = [f0 - 1, f0, f1 + 1], [1, 0, 1]
        curve(o, "hide_render", 0, fr, v, "CONSTANT")
        curve(o, "hide_viewport", 0, fr, v, "CONSTANT")

    def burst(self, f, pos, n, mats, speed=6., up=4., size=(.06, .2), life=28, push=(0, 0, 0),
              spread=.3, g=11., slow=1.):
        """Flying cubes with gravity, one bounce and spin, thrown at frame f."""
        for _ in range(n):
            a, e = rnd.uniform(0, 2 * math.pi), rnd.random()
            v = Vector((math.cos(a) * speed * e, math.sin(a) * speed * e, rnd.uniform(.2, 1) * up)) \
                + Vector(push) * rnd.uniform(.4, 1.2)
            p = Vector(pos) + Vector([rnd.uniform(-spread, spread) for _ in range(3)])
            s, L = rnd.uniform(*size), round(life * rnd.uniform(.6, 1.15))
            w = [rnd.uniform(-9, 9) for _ in range(3)]
            fr, loc, rot, sc = [f - 1], [p.copy()], [(0, 0, 0)], [(0, 0, 0)]
            t = 0
            while t <= L:
                k = min(1, (L - t) / (L * .35))
                fr.append(f + t)
                loc.append(p.copy())
                rot.append([x * t / 24 * slow for x in w])
                sc.append([s * max(0, k)] * 3)
                for _ in range(4):
                    dt = 2 / 24 / 4 * slow
                    v.z -= g * dt
                    p += v * dt
                    if p.z < s / 2 and v.z < 0:
                        p.z, v.z = s / 2, -v.z * .35
                        v.x, v.y, w = v.x * .6, v.y * .6, [x * .5 for x in w]
                t += 2
            fr.append(f + L + 2)
            loc.append(p.copy()), rot.append(rot[-1]), sc.append((0, 0, 0))
            o = self.ob("Debris", self.cube[rnd.choice(mats)])
            curves(o, "location", fr, loc)
            curves(o, "rotation_euler", fr, rot)
            curves(o, "scale", fr, sc)
            self.visible(o, f, f + L + 1)

    def light(self, f, pos, color, power, life=10):
        L = bpy.data.lights.new("FX_Light", "POINT")
        L.color, L.shadow_soft_size = color, .4
        o = self.ob("FX_Light", L)
        o.location = pos
        power *= .38
        curve(L, "energy", 0, [f - 1, f, f + 3, f + life], [0, power, power * .45, 0])
        return o

    def spike(self, f, pos, h, w, lean=(0, 0), mat="ice", end=END, twist=0., sharp=True):
        """Ice crystal (or block) that shoots out of the floor with a small overshoot."""
        n, vs = 6 if sharp else 4, []
        prof = ((0, 1), (.12, 1.05), (.62, .8), (.86, .42)) if sharp else ((0, 1), (.5, 1.04), (.97, 1), (1, .93))
        turn = rnd.uniform(0, 1)
        r = [w * .5 * (rnd.uniform(.75, 1.2) if sharp else 1.414) for _ in range(n)]
        for z, k in prof:
            for a in range(n):
                t = (a + .5 * (not sharp)) / n * 2 * math.pi + turn * sharp
                vs.append((math.cos(t) * r[a] * k, math.sin(t) * r[a] * k, z * h))
        fs = [(b * n + a, b * n + (a + 1) % n, (b + 1) * n + (a + 1) % n, (b + 1) * n + a)
              for b in range(3) for a in range(n)]
        if sharp:
            vs.append((rnd.uniform(-.1, .1) * w, rnd.uniform(-.1, .1) * w, h))
            fs += [(3 * n + a, 3 * n + (a + 1) % n, 4 * n) for a in range(n)]
        else:
            fs.append(tuple(range(3 * n, 4 * n)))
        me = bpy.data.meshes.new("Ice")
        me.from_pydata(vs, [], fs)
        me.materials.append(self.m[mat])
        o = self.ob("Ice", me)
        o.location, o.rotation_euler = pos, (lean[0], lean[1], twist)
        curves(o, "scale", [f - 1, f, f + 2, f + 4],
               [(.6, .6, 0), (.8, .8, .3), (1, 1, 1.14), (1, 1, 1)])
        self.visible(o, f, end)
        return o

ACTORS = {}


def sample(arm, points, frames):
    """World positions of armature-space points carried by bones, per frame."""
    return {k: [ACTORS[arm.name].point(b, p, f) for f in frames] for k, (b, p) in points.items()}


HAND = Vector((-6 * S, 0, 12.9 * S))
SWORD_TIP, SWORD_MID = HAND + Vector((0, -1.95, 0)), HAND + Vector((0, -.7, 0))
STAFF_TIP, STAFF_MID = HAND + Vector((0, -1.3, 0)), HAND + Vector((0, -.45, 0))


FIRE_BITS, ICE_BITS = ["hot", "fire", "ember"], ["core", "blue", "ice2"]


def effects(fx, M, K):
    def hit(f, pos):
        IMPACTS.append((f, Vector(pos)))
        return Vector(pos)
    sword = lambda f, d=.7: sample(K.arm, {"p": ("hand.R", SWORD_MID.lerp(SWORD_TIP, d))}, [f])["p"][0]
    staff = lambda f, d=1.: sample(M.arm, {"p": ("hand.R", STAFF_MID.lerp(STAFF_TIP, d))}, [f])["p"][0]

    # the gate breathes cold fog around the mage
    for i in range(9):
        fx.book("mist", 1 + i * 6, (rnd.uniform(-3, 3), rnd.uniform(20, 26), 0), rnd.uniform(2.4, 3.6), 44, start=6,
                power=.8, fade=14)
    # meteor and landing
    a, b = Vector((5, -13, 21)), Vector((0, 2, .8))
    way = lambda f: a.lerp(b, (f - 99) / 13)
    for k, size in enumerate((4.2, 3.4, 2.8, 2.2, 1.7)):
        fx.book("fire" if k % 2 else "fire2", 100, lambda f, k=k: way(f) + (a - b).normalized() * k * 1.3, size * 1.25, 12,
                start=5 + k, loop=True, rate=.3, fade=1)
    for f in range(100, 112):
        fx.burst(f, way(f), 5, FIRE_BITS, 2, 2, (.06, .2), 16, g=3)
    fx.light(105, way(108), (1, .4, .1), 5000, 9)
    hit(112, (0, 2, .7))
    fx.blast(112, (0, 2, .9), 4.6, life=32, power=9000)
    fx.crack(112, (0, 2), 3.6, "fire", 170)
    fx.dust(113, (0, 1.6, 0), 3.0, 4, 34, spread=1.8)
    fx.burst(112, (0, 2, .2), 60, ["stone", "stone", "ember"], 8, 9, (.07, .28), 36)
    fx.burst(112, (0, 2, .3), 40, FIRE_BITS, 6, 9, (.03, .09), 34, g=6)
    # roar: fire bursts out of the knight
    for f, s in ((143, 1.3), (146, 1.8)):
        fx.book("fire2", f, lambda f: K.pos(f) + Vector((0, -.7, 1.4)), s * 2.4, 20, start=4)
    fx.ring(146, (0, 2, .08), "fire", 5)
    fx.light(146, (0, 1, 2.2), (1, .4, .1), 2500, 14)
    fx.burst(146, (0, 2, 1.2), 34, FIRE_BITS, 5, 5, (.03, .09), 26, g=2)
    # mage gathers frost at the challenge
    fx.trail(M.arm, 153, 166, STAFF_TIP, STAFF_MID, "ice", 7)
    p = staff(168)
    fx.book("frost2", 167, p, .9, 16, start=3)
    fx.bolt(166, 172, p, lambda f: p + Vector((rnd.uniform(-.6, .6), -1., rnd.uniform(-.5, .6))), "ice", .012, .25)
    fx.burst(167, p, 22, ICE_BITS, 2.5, 2, (.02, .07), 22, (0, -4, 0), .1, 2)
    # dash: bursts at the start, wakes of dust, frost and flame
    for y, kind in ((12.8, "ground_frost"), (1.9, "ground_fire")):
        fx.book(kind, 201, (0, y, 0), 1.5, 20)
        fx.dust(201, (0, y, 0), 1.5, 2, 24)
    for f in range(203, 224, 3):
        fx.book("cold_flame", f, M.pos(f) + Vector((0, .3, .9)), 1.1, 9, start=rnd.randrange(20), loop=True, fade=8)
        fx.book("flame", f, K.pos(f) + Vector((0, -.3, .9)), 1.3, 9, start=rnd.randrange(20), loop=True, fade=8)
        fx.dust(f, (0, M.pos(f).y + .3, 0), .8, 1, 16)
        fx.dust(f, (0, K.pos(f).y - .3, 0), .8, 1, 16)
    # exchange
    c = hit(234, (sword(234, .5) + staff(234, .1)) / 2)
    fx.book("fire", 234, c, 2.0, 18, start=3)
    fx.book("frost2", 234, c + Vector((0, .3, 0)), 1.7, 16, start=3)
    fx.light(234, c, (1, .75, .6), 2600, 9)
    fx.ring(234, (0, 7.0, .08), "white", 4.5)
    fx.crack(234, (0, 8.0), 1.6, "ice", 90)
    fx.dust(234, (0, 7.9, 0), 1.6, 3, 26)
    fx.burst(234, c, 46, [*FIRE_BITS, *ICE_BITS], 7, 4, (.02, .08), 22, g=7)
    for k in range(3):
        fx.bolt(234, 240, c, lambda f: c + Vector([rnd.gauss(0, .7) for _ in range(3)]), "ice" if k else "fire", .014, .25)
    for f in range(236, 242, 2):
        fx.burst(f, c, 8, ["hot", "core"], 4, 3, (.015, .04), 12, g=8)
    c = hit(247, (sword(247, .6) + staff(247, .3)) / 2)
    fx.book("fire2", 247, c, 1.6, 16, start=3)
    fx.light(247, c, (1, .6, .3), 1800, 8)
    fx.burst(247, c, 40, ["hot", "hot", "core"], 8, 4, (.02, .07), 20, (3, 0, 1), g=7)
    c = hit(256, (0, K.pos(256).y + .4, 1.4))
    fx.blast(256, c, 1.5, True, 20, False, 2200)
    fx.burst(256, c, 34, ICE_BITS, 5, 4, (.03, .12), 24, (0, -5, 1))
    fx.bolt(256, 262, c, lambda f: c + Vector((rnd.uniform(-.9, .9), rnd.uniform(-1, 0), rnd.uniform(-.9, .8))), "ice", .014, .25)
    # sweep and spinning counter
    c = hit(286, (0, K.pos(286).y + .4, 1.5))
    fx.blast(286, c, 2.2, True, 24, False, 3200)
    fx.ring(286, (0, c.y, .08), "ice", 4)
    fx.burst(286, c, 50, ICE_BITS, 6, 5, (.03, .13), 26, (0, -4, 1))
    fx.bolt(286, 293, c, lambda f: K.pos(f) + Vector((rnd.uniform(-.7, .7), .2, rnd.uniform(.2, 2))), "ice", .016, .3)
    fx.dust(271, (0, 7.8, 0), 1.0, 2, 20)
    # kick
    c = hit(303, (0, 6.95, 1.2))
    fx.blast(303, c, 2.1, False, 22, False, 3400)
    fx.ring(303, (0, 6.6, .08), "white", 4.5)
    fx.dust(303, (0, 6.4, 0), 1.6, 3)
    fx.burst(303, c, 30, ["hot", "ember", "stone"], 4, 3, (.03, .1), 22, (0, 7, 0))
    for f in range(318, 331, 2):
        y = M.pos(f).y
        fx.dust(f, (rnd.uniform(-.3, .3), y - .2, 0), 1.0, 1, 22)
        fx.burst(f, (0, y - .3, .1), 5, ["stone", "ice2"], 2, 2.4, (.03, .09), 14, (0, -2, 0))
    # ice spikes run to the knight
    c = hit(336, staff(336))
    fx.book("frost", 336, (0, c.y, .5), 2.2, 20, start=3)
    fx.ring(336, (0, c.y, .07), "ice", 4)
    fx.crack(336, (0, 13.0), 2.0, "ice", 60)
    fx.light(336, c + Vector((0, 0, .5)), (.3, .65, 1), 2600, 14)
    for i in range(26):
        y, f = 12.6 - i * .31, 337 + i // 3
        for sg in (-1, 1):
            h = rnd.uniform(.7, 1.5) + i * .055
            fx.spike(f, (sg * rnd.uniform(.05, .6), y, -.05), h, rnd.uniform(.3, .55),
                     (rnd.uniform(.1, .6), sg * rnd.uniform(.1, .6)), rnd.choice(["ice", "ice", "ice2"]), 378)
        if i % 3 == 0:
            fx.book("ground_frost", f, (0, y, 0), 1.5, 22, start=3)
            fx.burst(f, (0, y, .4), 6, ICE_BITS, 2.5, 4, (.03, .1), 18)
            fx.light(f, (0, y, .8), (.2, .55, 1), 700, 9)
    # burning somersault
    for f in range(346, 379, 2):
        for d in (.25, .65, 1.):
            fx.book("flame" if d > .3 else "fire2", f, sword(f, d), 1.0 + d * .5, 10, start=rnd.randrange(3, 12),
                    loop=True, fade=9, power=.9)
        fx.burst(f, sword(f), 4, FIRE_BITS, 1.4, 1, (.02, .07), 24, g=1, slow=.6)
    for f in range(346, 376, 8):
        fx.light(f, K.pos(f) + Vector((.8, .8, 1)), (1, .42, .12), 900, 12)
    # wall
    wall = []
    for i in range(-3, 4):
        for k in range(4):
            if abs(i) + max(0, k - 1) <= 4:
                wall.append(Vector((i * .72 + rnd.uniform(-.05, .05), 12.75 + abs(i) * .1, k * .7)))
        fx.spike(367 + abs(i), (i * .7, 12.75 + abs(i) * .1, 0), 2.9 - abs(i) * .28 + rnd.uniform(-.2, .3), .95,
                 (rnd.uniform(-.1, .1), i * .06), rnd.choice(["ice", "ice2"]), 379)
        fx.spike(368 + abs(i), (i * .7 + .3, 13.0 + abs(i) * .1, 0), 2.2 - abs(i) * .2, .8, (-.12, i * .1), "ice", 379)
    fx.book("ground_frost", 367, (0, 12.4, 0), 2.6, 24)
    c = hit(380, (0, 12.6, 1.3))
    fx.blast(380, c, 4.2, False, 30, True, 9000)
    fx.blast(380, c + Vector((0, .9, .2)), 3.0, True, 28, False, 4000)
    fx.crack(380, (0, 12.2), 3.4, "fire", 90)
    fx.dust(382, (0, 12.4, 0), 2.8, 4, 34, spread=1.6)
    for p in wall:
        fx.burst(380, p + Vector((0, 0, .35)), 6, ["ice", "ice2", "ice", "blue"], 4, 5, (.08, .3), 36, (0, 6, 1.5), .3)
    fx.burst(380, (0, 12.2, .8), 50, FIRE_BITS, 8, 7, (.03, .1), 28, g=5)
    # ice wave: crystals grow just ahead of the mage and stay
    n = 34
    for i in range(n):
        t = i / (n - 1)
        x, y = wave(t)
        f, top = round(396 + 44 * t) - 3, WAVE_Z(t)
        a = math.radians(wave_yaw(t))
        fx.spike(f, (x, y, -.02), top, 1.0, (0, 0), "ice2" if i % 3 else "ice", twist=a, sharp=False)
        for sg in (-1, 1):
            q = Vector((x, y, 0)) + Vector((math.cos(a), math.sin(a), 0)) * sg * rnd.uniform(.55, .95)
            fx.spike(f - 1, q, top * rnd.uniform(.5, 1.15) + .3, rnd.uniform(.5, .85),
                     (rnd.uniform(-.2, .2), sg * rnd.uniform(.1, .45)), rnd.choice(["ice", "ice", "ice2"]), twist=a)
        fx.burst(f + 2, (x, y, top), 5, ICE_BITS, 2.4, 3, (.03, .1), 18)
        if i % 2 == 0:
            fx.book("frost2", f + 1, (x, y, top * .9), 1.3, 18, start=6)
            fx.book("ground_frost", f, (x, y, 0), 1.6, 26, start=4)
    # the knight's fire waves miss
    for f, t in ((405, .36), (418, .68)):
        q, e = wave(t - .1), f + 9
        end = Vector((q[0], q[1], WAVE_Z(t) * .6))
        go = lambda x, f=f, end=end: Vector((*KNIGHT_STAND, 1.5)).lerp(end, min(1, (x - f) / 9))
        for k in range(4):
            fx.book("fire2" if k % 2 else "fire", f, lambda x, k=k: go(max(f, x - k * .7)), 1.5 - k * .22, 9,
                    start=5 + 3 * k, loop=True, fade=2)
        for x in range(f, e):
            fx.burst(x, go(x), 4, FIRE_BITS, 1.2, 1, (.03, .1), 14, g=2)
        fx.light(f + 4, go(f + 6), (1, .4, .1), 1600, 8)
        hit(e, end)
        fx.blast(e, end, 2.2, False, 22, False, 3200)
        fx.burst(e, end, 34, ["ice", "ice2", "fire", "hot"], 6, 5, (.05, .2), 26)
    # charge-up: power is sucked into the weapons
    for act, tip, kind, book in ((staff, 1., "ice", "frost2"), (sword, 1., "fire", "fire2")):
        for f in range(444, 458, 2):
            p = act(f, tip)
            fx.book(book, f, p, .5 + (f - 444) * .06, 7, start=6, loop=True, fade=4)
            fx.bolt(f, f + 1, p + Vector([rnd.gauss(0, .7) for _ in range(3)]), p, kind, .012, .25, 1)
        fx.light(457, act(457, tip), (.3, .65, 1) if kind == "ice" else (1, .4, .1), 1500, 10)
    # beams
    fr = list(range(458, 511))
    a = sample(M.arm, {"t": ("hand.R", STAFF_TIP)}, fr)["t"]
    b = sample(K.arm, {"t": ("hand.R", SWORD_TIP - Vector((0, -.35, 0)))}, fr)["t"]
    mid = []
    for f, p, q in zip(fr, a, b):
        t = np.interp(f, [458, 461, 470, 482, 492, 502, 508, 510], [.1, .5, .52, .34, .36, .66, .9, 1.])
        mid.append(p.lerp(q, float(t) + .012 * math.sin(f * 1.9)))
    at = lambda P: (lambda f: P[min(max(f - 458, 0), len(P) - 1)])
    fx.beam(fr, a, mid, "ice", .30)
    fx.beam(fr, b, mid, "fire", .32)
    IMPACTS.append((458, mid[2]))
    for f in range(459, 510, 3):
        fx.book("frost2" if f % 2 else "fire2", f, at(mid), rnd.uniform(1.7, 2.5), 9, start=5, loop=True, fade=4)
        fx.burst(f, at(mid)(f), 11, [*FIRE_BITS, *ICE_BITS], 7, 4, (.02, .09), 18, g=5)
    for f in range(458, 510, 5):
        fx.book("cold_flame", f, at(a), .9, 8, start=f % 20, loop=True)
        fx.book("flame", f, at(b), .9, 8, start=f % 20, loop=True)
        x, y, _ = at(mid)(f)
        fx.dust(f, (x, y, 0), 1.8, 1, 24)
    fx.bolt(460, 509, at(a), at(mid), "ice", .022, .1)
    fx.bolt(460, 509, at(b), at(mid), "fire", .022, .1)
    fx.bolt(462, 508, at(mid), lambda f: Vector((at(mid)(f).x + rnd.gauss(0, 1.2), at(mid)(f).y + rnd.gauss(0, 1.2), .05)),
            "ice", .02, .16, every=3)
    for k, (f0, f1) in enumerate(((459, 476), (476, 493), (493, 510))):
        x, y, _ = at(mid)((f0 + f1) // 2)
        fx.crack(f0, (x, y), 2.2, "ice" if k else "fire", 60)
    for name, pts, col, e in (("Beam_Light_Ice", a, (.15, .45, 1), 420), ("Beam_Light_Fire", b, (1, .3, .05), 420),
                              ("Clash_Light", mid, (.95, .75, 1), 1100)):
        L = bpy.data.lights.new(name, "POINT")
        L.color, L.shadow_soft_size = col, .5
        o = fx.ob(name, L)
        curves(o, "location", fr, pts)
        curve(L, "energy", 0, [457] + fr + [511], [0] + [e * rnd.uniform(.6, 1.3) for _ in fr] + [0])
    # the knight freezes
    e = Vector((KNIGHT_STAND[0] + .9, KNIGHT_STAND[1] + 1.4, 0))
    c = hit(511, e + Vector((0, 0, 1.3)))
    fx.blast(511, c, 4.6, True, 22, True, 9000)
    fx.crack(511, e, 4.0, "ice", 220)
    fx.dust(512, e, 2.4, 3, 34, "mist", 1.8)
    fx.burst(511, e + Vector((0, 0, 1.4)), 90, ICE_BITS + ["ice"], 9, 7, (.03, .2), 42)
    fx.bolt(511, 520, c, lambda f: e + Vector((rnd.gauss(0, 1.8), rnd.gauss(0, 1.8), .05)), "ice", .03, .2, 3)
    for i in range(34):                                    # a crown of crystals closes round him
        t, far = i / 34 * 2 * math.pi, i % 3
        d = Vector((math.cos(t), math.sin(t), 0))
        fx.spike(512 + far, e + d * (.62 + .38 * far + rnd.uniform(0, .15)), (1.15, .95, .65)[far] * rnd.uniform(.7, 1.25),
                 rnd.uniform(.32, .55), (-d.y * -.16 * (1 + far), d.x * .16 * (1 + far)), rnd.choice(["ice", "ice", "ice2"]))
    for i in range(4):
        fx.book("mist", 524 + i * 20, e + Vector((rnd.uniform(-1, 1), -1.2, 0)), 2.6, 50, start=5, fade=20, power=.7)
    fx.book("ground_frost", 536, (*OUT_A, 0), 2.0, 24)
    fx.ring(536, (*OUT_A, .07), "ice", 3)
    fx.dust(536, (*OUT_A, 0), 1.6, 3, 28)
    for _ in range(110):                                   # slow embers and frost in the air
        o = fx.ob("Mote", fx.cube["blue" if rnd.random() < .45 else "ember"])
        p = Vector((rnd.uniform(-9, 9), rnd.uniform(-2, 22), rnd.uniform(.2, 5)))
        fr2 = list(range(1, END + 60, 60))
        curves(o, "location", fr2, [p + Vector((.5 * math.sin(k + p.x), .5 * math.cos(k * .8 + p.y),
                                                (k * .35) % 5 - 1)) for k in range(len(fr2))])
        o.scale = (rnd.uniform(.01, .028),) * 3
    # weapon arcs
    for f0, f1 in ((231, 236), (244, 249), (270, 277), (375, 381), (401, 407), (415, 420)):
        fx.trail(K.arm, f0, f1, SWORD_TIP, SWORD_MID, "fire")
    for f0, f1 in ((253, 257), (278, 289), (331, 338), (365, 370)):
        fx.trail(M.arm, f0, f1, STAFF_TIP, STAFF_MID, "ice")


def body_fire(fx, M, K):
    """Fire licks off the blade and frost off the staff through the whole fight."""
    fr = list(range(112, 511))
    P = sample(K.arm, {k: ("hand.R", SWORD_MID.lerp(SWORD_TIP, k)) for k in (0., .5, .95)}, fr)
    for k, pts in P.items():
        fx.book("flame", 112, lambda f, pts=pts: pts[min(f, 510) - 112] + Vector((0, 0, .22)), .72 - .15 * k, 398,
                start=int(k * 20), loop=True, roll=lambda f: 0., power=.85)
    fr = list(range(60, 612))
    pts = sample(M.arm, {"t": ("hand.R", STAFF_TIP)}, fr)["t"]
    fx.book("cold_flame", 60, lambda f: pts[min(f, 611) - 60] + Vector((0, 0, .2)), .62, 551, start=3, loop=True,
            roll=lambda f: 0., power=.8)


def rim_lights(sc, actors, cam_at):
    """Two lamps per character that stay behind it, seen from the camera."""
    for A, coll, key, back in ((actors[0], "FrostMage", (.45, .65, 1), (.2, .6, 1)),
                               (actors[1], "FireKnight", (1, .55, .35), (1, .2, .04))):
        group = bpy.data.collections[coll]
        for name, side, up, dist, energy, col in (("Rim", .7, 1.6, -2.4, 330, back), ("Key", -1.5, 1.5, 2.2, 75, key)):
            L = bpy.data.lights.new(f"{name}_{coll}", "AREA")
            L.size, L.energy, L.color = 1.2, energy, col
            o = bpy.data.objects.new(L.name, L)
            sc.collection.objects.link(o)
            o.light_linking.receiver_collection = group
            o.rotation_mode = "QUATERNION"
            F, P, Q = list(range(1, END + 1)), [], []
            for f in F:
                c = A.pos(f) + Vector((0, 0, 1.2))
                v = cam_at(f) - c
                v.z = 0
                v = v.normalized() if v.length > .1 else Vector((0, -1, 0))
                p = c + v * dist + Vector((-v.y, v.x, 0)) * side + Vector((0, 0, up))
                q = (c - p).to_track_quat("-Z", "Y")
                if Q and q.dot(Q[-1]) < 0:
                    q.negate()
                P.append(p), Q.append(q)
            curves(o, "location", F, P, "CONSTANT")
            curves(o, "rotation_quaternion", F, Q, "CONSTANT")


# ------------------------------------------------------------------ cameras
def shots(M, K):
    """f0, f1, position, target, lens; pairs move from the first to the second."""
    V = Vector
    m = lambda dz=1.5, d=(0, 0): (lambda f: M.pos(f) + V((d[0], d[1], dz)))
    k = lambda dz=1.5, d=(0, 0): (lambda f: K.pos(f) + V((d[0], d[1], dz)))

    def chase(f):                          # ahead of the surfing mage
        t = min(1.0, max(0., (f - 396) / 44))
        a = V((*wave(min(1.25, t + .36)), 0))
        c = V((*KNIGHT_STAND, 0))
        return a + (c - a).normalized() * lerp(-1.6, .9, t) + V((0, 0, WAVE_Z(t) + lerp(.3, 1.0, t)))
    heads = {}
    for act, rng in ((M, (*range(65, 101), *range(187, 201), *range(473, 491))), (K, range(173, 187))):
        P = sample(act.arm, {"h": ("head", (0, -.2, 1.72))}, rng)["h"]
        heads.update({(act, f): p for f, p in zip(rng, P)})

    def near(act, d, dz=0.):               # camera that stays locked to a face
        return lambda f: heads[act, f] + V(d) + V((0, 0, dz))
    top, c = V((*wave(1), 0)), V((*KNIGHT_STAND, 0))
    mid = (top + c) / 2
    side = (c - top).normalized().cross(V((0, 0, 1)))
    if side.x < 0:
        side = -side
    back = (top - c).normalized()
    e = V((KNIGHT_STAND[0] + .8, KNIGHT_STAND[1] + 1.35, 0))
    out = (V((*OUT_B, 0)) - V((*OUT_A, 0))).normalized()
    return [
        ("Gate", 1, 64, [V((2.6, 11.5, .5)), V((1.5, 14.6, .8))], [V((0, 27, 4.4)), V((0, 25, 2.4))], [24, 30]),
        ("Eyes", 65, 100, [near(M, (.75, -2.1, -.12)), near(M, (.4, -1.7, .02))], [near(M, (0, 0, .04))] * 2, [46, 56]),
        ("Meteor", 101, 150, [V((3.3, 7.4, .45)), V((2.0, 6.0, .75))], [V((1.4, -2, 8.5)), V((0, 2, 1.3))], [20, 31]),
        ("Standoff", 151, 172, [V((-1.9, 15.6, 1.5)), V((-1.5, 15.0, 1.6))], [V((.2, 5, 1.35))] * 2, [30, 32]),
        ("Knight_Eyes", 173, 186, [near(K, (-.6, 2.0, -.15)), near(K, (-.4, 1.7, -.05))], [near(K, (0, 0, .08))] * 2, [46, 58]),
        ("Mage_Eyes", 187, 200, [near(M, (-.75, -1.9, -.12)), near(M, (-.5, -1.6, -.06))], [near(M, (0, 0, .03))] * 2, [46, 58]),
        ("Dash", 201, 224, [V((-9.5, 7.6, .8)), V((-6.2, 7.2, .9))], [V((0, 7.2, 1.5)), V((0, 6.9, 1.4))], [22, 26]),
        ("Clash", 225, 262, [V((-4.2, 7.0, .75)), V((-3.5, 8.6, 1.0))], [V((0, 6.9, 1.5)), V((0, 6.7, 1.4))], [25, 27]),
        ("Sweep", 263, 294, [V((4.2, 5.4, .9)), V((3.7, 7.9, 1.2))], [V((0, 6.5, 1.25))] * 2, [25, 27]),
        ("Kick", 295, 312, [V((-4.4, 5.4, .7)), V((-4.6, 7.0, .8))], [V((0, 6.0, 1.25)), V((0, 7.7, 1.3))], [25, 22]),
        ("Slide", 313, 331, [V((-2.4, 17.6, .55)), V((-1.8, 17.8, .6))], [m(1.0), m(1.0)], [30, 32]),
        ("Spikes", 332, 346, [V((3.0, 16.4, 1.7)), V((2.8, 15.6, 1.5))], [V((0, 10.5, .8)), V((0, 8.6, 1.7))], [24, 24]),
        ("Leap", 347, 371, [V((3.9, 10.3, .8)), V((3.0, 11.6, 1.2))], [k(1.1), k(1.0)], [27, 27]),
        ("Wall", 372, 394, [V((-5.6, 14.6, 1.0)), V((-6.0, 14.0, 1.2))], [V((0, 12.3, 1.5))] * 2, [26, 25]),
        ("Surf", 395, 441, [chase, chase], [m(1.0), m(1.05)], [24, 27]),
        ("Beams", 442, 472, [mid + side * 9.6 + V((0, 0, 1.2)), mid + side * 8.6 + V((0, 0, 1.7))],
         [mid + V((0, 0, 2.75))] * 2, [24, 26]),
        ("Mage_Push", 473, 490, [near(M, tuple(-back * 1.9 + side * 1.25), -.2), near(M, tuple(-back * 1.6 + side * 1.0), -.08)],
         [near(M, (0, 0, 0))] * 2, [40, 50]),
        ("Overpower", 491, 511, [c - back * 3.4 + side * 1.9 + V((0, 0, .7)), c - back * 3.9 + side * 2.3 + V((0, 0, .9))],
         [c + back * 3 + V((0, 0, 2.5)), c + back * 1.5 + V((0, 0, 1.9))], [24, 26]),
        ("Frozen", 512, 545, [e + back * 5.6 + side * 2.0 + V((0, 0, .5)), e + back * 4.4 + side * 1.4 + V((0, 0, .9))],
         [e + V((0, 0, 1.5)), e + V((0, 0, 1.35))], [25, 32]),
        ("Walk_Away", 546, 612, [V((*OUT_B, 0)) + out * 2.8 + V((-1.0, 0, .55)), V((*OUT_B, 0)) + out * 3.4 + V((-1.3, 0, .75))],
         [V((1.3, 7.4, 1.5)), V((1.7, 6.0, 1.4))], [28, 33]),
    ]


def make_cameras(sc, coll, M, K):
    cams = {}
    noise = lambda f, s: math.sin(f * .31 + s) * .5 + math.sin(f * .53 + s * 2.1) * .3 + math.sin(f * .17 + s * 3.7) * .4
    for name, f0, f1, loc, tgt, lens in shots(M, K):
        c = bpy.data.cameras.new("Cam_" + name)
        c.sensor_width, c.clip_end, c.clip_start = 36, 2000, .05
        o = bpy.data.objects.new("Cam_" + name, c)
        coll.objects.link(o)
        o.rotation_mode = "QUATERNION"
        fr = list(range(f0, f1 + 1))
        L, Q, Z, D = [], [], [], []
        ev = lambda v, f: v(f) if callable(v) else v
        for f in fr:
            t = (f - f0) / max(1, f1 - f0)
            t = 1 - (1 - t) ** 1.7                         # fast start, slow settle
            p = ev(loc[0], f).lerp(ev(loc[1], f), t)
            g = ev(tgt[0], f).lerp(ev(tgt[1], f), t)
            sh = sum(s * .62 ** (f - i) for i, s in SHAKE.items() if 0 <= f - i < 16)
            if 458 <= f <= 511:
                sh += .22
            r2 = random.Random(f)
            amp = .07 * sh * min(1, (g - p).length / 4)
            p = p + Vector([amp * r2.uniform(-1, 1) for _ in range(3)])
            p += Vector((noise(f, 1), noise(f, 5), noise(f, 9))) * .012
            q = (g - p).to_track_quat("-Z", "Y")
            q = q @ Euler((0, 0, sh * .03 * r2.uniform(-1, 1) + .01 * noise(f, 3))).to_quaternion()
            if Q and q.dot(Q[-1]) < 0:
                q.negate()
            L.append(p), Q.append(q), Z.append(lerp(lens[0], lens[1], t)), D.append((g - p).length)
        curves(o, "location", fr, L)
        curves(o, "rotation_quaternion", fr, Q)
        curve(c, "lens", 0, fr, Z)
        c.dof.use_dof = True
        c.dof.aperture_fstop = 1.2 if "Eyes" in name or "Push" in name else 2.8
        curve(c, "dof.focus_distance", 0, fr, D)
        sc.timeline_markers.new(name, frame=f0).camera = o
        cams[name] = (f0, f1, o, dict(zip(fr, L)))
    sc.camera = cams["Gate"][2]
    return cams


# ------------------------------------------------------------------ assembly
def append(path, names):
    with bpy.data.libraries.load(os.path.join(ROOT, path), link=False) as (src, dst):
        dst.collections = [n for n in names if n in src.collections]
    return dst.collections


def make_staff(coll, arm):
    ice = cm.emissive("Staff_Crystal", (.1, .4, .9), (.03, .34, 1), 3.2)
    B = cm.Blocks()
    at = lambda y, dx=0, dz=0: (HAND.x + dx, y, HAND.z + dz)
    for i in range(18):
        y = .86 - i * .105
        ring = i in (2, 9, 15)
        w = .085 if ring else .062
        B.add(at(y), (w, .107, w), 0, "d8d3e6" if ring else rnd.choice(["2b4a86", "34579b", "24407a"]))
    B.add(at(.95), (.1, .12, .1), 0, "9fd0ff", 1)
    for s in (-1, 1):                                    # fork that holds the crystal
        for j, (dz, y, L) in enumerate(((.07, -1.02, .1), (.14, -1.1, .12), (.17, -1.22, .16), (.13, -1.36, .14))):
            B.add(at(y, 0, s * dz), (.07 - j * .008, L, .07), 0, "d8d3e6")
    for y, w in ((-1.06, .1), (-1.17, .15), (-1.29, .12), (-1.4, .07)):
        B.add(at(y), (w, .12, w), 0, "7fc4ff", 1)
    me = B.mesh("Mage_Staff", [cm.make_materials()[0], ice], .012)
    o = bpy.data.objects.new("Mage_Staff", me)
    coll.objects.link(o)
    o.vertex_groups.new(name="hand.R").add(range(len(me.vertices)), 1, "REPLACE")
    o.modifiers.new("Armature", "ARMATURE").object = arm
    o.parent = arm


def faces(face):
    ks = face.data.shape_keys
    plan = [(1, "Blank"), (76, "Blank"), (78, "Basis"), (86, "Basis"), (89, "Angry"), (140, "Relaxed"),
            (150, "Angry"), (302, "Angry"), (304, "Basis"), (318, "Basis"), (322, "Angry"),
            (376, "Angry"), (382, "Basis"), (392, "Angry"), (530, "Angry"), (556, "Relaxed")]
    for k in ks.key_blocks[1:]:
        fr = [f for f, _ in plan]
        curve(ks, f'key_blocks["{k.name}"].value', 0, fr, [float(n == k.name) for _, n in plan])


def assemble(a):
    bpy.ops.wm.read_factory_settings(use_empty=True)
    sc = bpy.context.scene
    sc.name = "Duel"
    sc.render.fps, sc.frame_start, sc.frame_end = 24, 1, END
    for path, name in (("frost_mage/frost_mage.blend", "FrostMage"), ("fire_knight/fire_knight.blend", "FireKnight")):
        sc.collection.children.link(append(path, [name])[0])
    mage, knight = [o for n in ("FrostMage", "FireKnight") for o in bpy.data.collections[n].objects
                    if o.type == "ARMATURE"]
    for n in ("Sparks", "AngerMarks"):
        if n in bpy.data.objects:
            bpy.data.objects.remove(bpy.data.objects[n])
    make_staff(bpy.data.collections["FrostMage"], mage)
    meshes = [o for n in ("FrostMage", "FireKnight") for o in bpy.data.collections[n].objects if o.type == "MESH"]
    for o in meshes:
        o.hide_viewport = True                            # only bones matter while sampling
    M, K = (Actor(a_, curve, curves, END) for a_ in (mage, knight))
    ACTORS.update({A.arm.name: A for A in (M, K)})
    choreography(M, K)
    M.bake()
    K.bake()
    fxc, camc = bpy.data.collections.new("Effects"), bpy.data.collections.new("Cameras")
    sc.collection.children.link(fxc)
    sc.collection.children.link(camc)
    cams = make_cameras(sc, camc, M, K)
    where = {f: p for c in cams.values() for f, p in c[3].items()}
    cam_at = lambda f: where[min(max(int(f), 1), END)]
    fx = vfx.build(Base, curve, curves, sample)(fxc, cam_at)
    effects(fx, M, K)
    body_fire(fx, M, K)
    rim_lights(sc, (M, K), cam_at)
    spots = {}
    for f, p in IMPACTS:                                   # where each hit is on screen
        sc.frame_set(f)
        cam = next(c[2] for c in cams.values() if c[0] <= f <= c[1])
        x, y, _ = world_to_camera_view(sc, cam, p)
        spots[f] = [round(x, 4), round(1 - y, 4), SHAKE.get(f, .5)]
    with open(os.path.join(HERE, "impacts.json"), "w") as h:
        json.dump(spots, h, indent=0)
    for o in meshes:
        o.hide_viewport = False
    faces(next(o for o in meshes if o.name.startswith("Face")))
    # keep the characters out of sight until their entrance
    for o in bpy.data.collections["FireKnight"].objects:
        if o.type == "MESH":
            fx.visible(o, 112, END)
    print("effect objects:", fx.count)

    arena = append("colosseum/colosseum.blend", ["Colosseum", "Clouds_Sunset"])
    for c in arena:
        sc.collection.children.link(c)
    land = bpy.data.collections["Surroundings"]
    for o in list(land.objects):
        if o.name.split(".")[0] in ("House", "Tree"):
            bpy.data.objects.remove(o)
    for o in list(bpy.data.collections["Fire_Lights"].objects):
        if o.type == "LIGHT" and o.data.name.startswith("Lantern"):
            bpy.data.objects.remove(o)                    # 80 tiny lights only add noise
    gate = bpy.data.objects["Portcullis_Closed"]
    fr = list(range(1, 46, 2))
    curve(gate, "location", 2, fr, [5.2 * min(1, (f / 45) ** .9) + .03 * (f % 4 > 1) for f in fr])

    glow = bpy.data.materials["Gate_Glow"].node_tree
    ramp = next(n for n in glow.nodes if n.type == "MAP_RANGE")
    ramp.inputs["To Min"].default_value, ramp.inputs["To Max"].default_value = 1.15, .1
    sun_dir = cm.direction(24, 43)
    for name, d, e, col, ang in (("Sun", sun_dir, 3.4, (1, .33, .14), 1.2),
                                 ("Sky_Fill", cm.direction(200, 40), .45, (.42, .38, 1), 40)):
        L = bpy.data.lights.new(name, "SUN")
        L.energy, L.color, L.angle = e, col, math.radians(ang)
        o = bpy.data.objects.new(name, L)
        o.rotation_euler = d.to_track_quat("Z", "Y").to_euler()
        sc.collection.objects.link(o)
    sc.world = cm.sky("Sky_Duel", cm.direction(0, 20), [
        (0, (1, .16, .05)), (.22, (.8, .07, .06)), (.55, (.3, .04, .14)), (1, (.1, .03, .16))],
        (1.6, .5, .1), 30, .42)
    cm.compositor(sc, (.34, .07, .12), .42, .32)
    sc.world.mist_settings.start, sc.world.mist_settings.depth = 7, 45
    sc.render.engine = "CYCLES"
    cy = sc.cycles
    cy.samples, cy.use_denoising, cy.use_adaptive_sampling = a.samples, True, False
    cy.max_bounces, cy.diffuse_bounces, cy.transparent_max_bounces = 4, 2, 24
    cy.sample_clamp_indirect, cy.sample_clamp_direct = 3, 12
    if getattr(a, "draft", False):                        # half the time, nearly the same look
        cy.samples, cy.max_bounces, cy.diffuse_bounces, cy.glossy_bounces = 4, 2, 1, 1
        cy.use_fast_gi = True
    sc.render.use_persistent_data = True
    sc.render.use_motion_blur, sc.render.motion_blur_shutter = True, .45
    sc.view_settings.view_transform = "Standard"
    sc.render.resolution_x, sc.render.resolution_y = [int(v) for v in a.size.split("x")]
    return sc


def main():
    argv = sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else sys.argv[1:]
    ap = argparse.ArgumentParser()
    ap.add_argument("--frames", default="", help="1-612 or 1-612:12 or 5,90,234")
    ap.add_argument("--size", default="1280x720")
    ap.add_argument("--samples", type=int, default=64)
    ap.add_argument("--out", default=os.path.join(HERE, "frames"))
    ap.add_argument("--no-save", action="store_true")
    ap.add_argument("--draft", action="store_true", help="4 samples, simplified bounce light")
    a = ap.parse_args(argv)
    sc = assemble(a)
    if not a.no_save:
        bpy.context.preferences.filepaths.save_version = 0
        sc.frame_set(234)
        bpy.ops.wm.save_as_mainfile(filepath=os.path.join(HERE, "duel.blend"), compress=True)
    frames = []
    for part in filter(None, a.frames.split(",")):
        r, _, st = part.partition(":")
        lo, _, hi = r.partition("-")
        frames += range(int(lo), int(hi or lo) + 1, int(st or 1))
    for f in frames:
        path = os.path.join(a.out, f"{f:04d}.png")
        if os.path.exists(path):
            continue                                      # an interrupted run continues
        sc.frame_set(f)
        sc.render.filepath = path
        bpy.ops.render.render(write_still=True)


if __name__ == "__main__":
    main()
