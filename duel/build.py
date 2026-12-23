"""Arena duel: the frost mage against the fire knight, 24 fps.

Needs frost_mage.blend, fire_knight.blend and colosseum.blend next to it.
    python build.py                         # writes duel.blend
    python build.py --frames 1-612 --size 640x360 --samples 8 --out frames
    python build.py --frames 1-612:12 ...   # every 12th frame, for checking
"""
import argparse
import importlib.util
import math
import os
import random
import sys

import bpy
import numpy as np
from mathutils import Euler, Matrix, Quaternion, Vector

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)


def module(name):
    spec = importlib.util.spec_from_file_location(name, os.path.join(ROOT, name, "build.py"))
    m = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(m)
    return m


cm = module("colosseum")
S = 1 / 16
END = 612
rnd = random.Random(5)
IMPACTS = []          # (frame, strength, position, colour) -> shake, star, light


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


# ------------------------------------------------------------------- actors
SHORT = {"sp": "spine", "hd": "head", "uaR": "upper_arm.R", "faR": "forearm.R", "haR": "hand.R",
         "uaL": "upper_arm.L", "faL": "forearm.L", "haL": "hand.L", "thR": "thigh.R",
         "shR": "shin.R", "ftR": "foot.R", "thL": "thigh.L", "shL": "shin.L", "ftL": "foot.L"}
BODY = ["root"] + list(SHORT.values())


def R3(x=0., y=0., z=0.):
    return (Matrix.Rotation(math.radians(z), 3, "Z") @ Matrix.Rotation(math.radians(y), 3, "Y")
            @ Matrix.Rotation(math.radians(x), 3, "X"))


def facing(a, b):
    """Yaw that makes a character at a look at b (rest pose looks to -Y)."""
    return math.degrees(math.atan2(b[0] - a[0], -(b[1] - a[1])))


class Actor:
    def __init__(self, arm):
        self.arm, self.keys, self.last = arm, [], {}
        arm.animation_data_clear()
        for pb in arm.pose.bones:
            pb.rotation_mode = "QUATERNION"
            pb.location, pb.rotation_quaternion = (0, 0, 0), (1, 0, 0, 0)
        self.rest = {b: arm.pose.bones[b].bone.matrix_local.to_3x3() for b in
                     [p.name for p in arm.pose.bones]}

    def quat(self, bone, xyz):
        B = self.rest[bone]
        return (B.inverted() @ R3(*xyz) @ B).to_quaternion()

    def key(self, f, pose, pos=None, yaw=None, z=0., tilt=(0, 0, 0), interp="BEZIER", **over):
        """Full-body key. pose/over: short bone name -> degrees around X, Y, Z."""
        prev = self.keys[-1] if self.keys else None
        pose = {**pose, **over}
        pos = tuple(pos) if pos is not None else prev["pos"]
        yaw = yaw if yaw is not None else prev["yaw"]
        if prev:
            while yaw - prev["yaw"] > 180:
                yaw -= 360
            while yaw - prev["yaw"] < -180:
                yaw += 360
        full = lambda v: tuple(v) + (0,) * (3 - len(tuple(v))) if isinstance(v, (tuple, list)) else (v, 0, 0)
        ang = {b: full(pose.get(s, 0)) for s, b in SHORT.items()}
        for s in "LR":                      # soles stay flat unless told otherwise
            if "ft" + s not in pose:
                t, h = ang["thigh." + s], ang["shin." + s]
                ang["foot." + s] = (-(t[0] + h[0]), -(t[1] + h[1]), 0)
        pb = self.arm.pose.bones
        for b, a in ang.items():
            pb[b].rotation_quaternion = self.quat(b, a)
        R, c = R3(*tilt), Vector((0, 0, 1.0))
        pb["root"].rotation_quaternion = self.quat("root", tilt)
        pb["root"].location = (0, 0, 0)
        bpy.context.view_layer.update()
        low = min(min(pb["foot." + s].tail.z, pb["shin." + s].head.z - 2.2 * S) for s in "LR")
        off = c - R @ c
        off.z = -low
        loc = self.rest["root"].inverted() @ off
        q = {b: pb[b].rotation_quaternion.copy() for b in BODY}
        if prev:
            for b in BODY:
                if q[b].dot(prev["q"][b]) < 0:
                    q[b].negate()
        self.keys.append(dict(f=f, q=q, loc=loc, pos=pos, yaw=yaw, z=z, pose=pose, tilt=tilt,
                              interp=interp, ang=ang))

    def spin(self, f, pose, extra, **k):
        """Key after a full turn: yaw keeps counting beyond 180 degrees."""
        self.key(f, pose, **k)
        self.keys[-1]["yaw"] += extra

    def hold(self, f, **k):
        p = self.keys[-1]
        self.key(f, p["pose"], z=k.pop("z", p["z"]), tilt=k.pop("tilt", p["tilt"]), **k)

    def walk(self, f0, f1, a, b, base, step=11, amp=26):
        n = max(1, round((f1 - f0) / step))
        yaw = facing(a, b)
        for i in range(n + 1):
            t = i / n
            sg = 1 if i % 2 else -1
            w = dict(base)
            w["thR"], w["shR"] = (sg * amp, 0, 0), (8 if sg < 0 else 20)
            w["thL"], w["shL"] = (-sg * amp, 0, 0), (8 if sg > 0 else 20)
            w["uaL"] = (sg * amp * .7, -8, 0)
            w["sp"] = (6, 0, sg * 7)
            w["hd"] = (-4, 0, -sg * 6)
            p = [lerp(a[k], b[k], t) for k in (0, 1)]
            self.key(round(lerp(f0, f1, t)), w, p, yaw)
            if i < n:                         # passing pose
                m = dict(w)
                m["thR"], m["shR"] = ((-4, 0, 0), 4) if sg < 0 else ((-22, 0, 0), 48)
                m["thL"], m["shL"] = ((-4, 0, 0), 4) if sg > 0 else ((-22, 0, 0), 48)
                m["sp"], m["hd"], m["uaL"] = (6, 0, 0), (-4, 0, 0), (0, -8, 0)
                p = [lerp(a[k], b[k], (i + .5) / n) for k in (0, 1)]
                self.key(round(lerp(f0, f1, (i + .5) / n)), m, p, yaw)

    def pos(self, f):
        return Vector([fc.evaluate(f) for fc in self.pos_fc])

    def bake(self):
        """Writes keys to f-curves, then adds springy cape and coat motion."""
        ks = sorted(self.keys, key=lambda k: k["f"])
        fr = [k["f"] for k in ks]
        arm = self.arm
        P = np.array([(*k["pos"], k["z"]) for k in ks])
        self.pos_fc = [curve(arm, "location", i, fr, P[:, i], "BEZIER") for i in range(3)]
        arm.rotation_mode = "XYZ"
        yaw = curve(arm, "rotation_euler", 2, fr, [math.radians(k["yaw"]) for k in ks], "BEZIER")
        for b in BODY:
            curves(arm, f'pose.bones["{b}"].rotation_quaternion', fr, [k["q"][b] for k in ks], "BEZIER")
        curves(arm, 'pose.bones["root"].location', fr, [k["loc"] for k in ks], "BEZIER")
        for fc in bag(arm).fcurves:
            for k, p in zip(ks, fc.keyframe_points):
                p.interpolation = k["interp"]
        sx = np.interp(range(1, END + 1), fr, [k["ang"]["spine"][0] + k["tilt"][0] for k in ks])
        th = {s: np.interp(range(1, END + 1), fr, [k["ang"]["thigh." + s][0] for k in ks]) for s in "LR"}
        a, v, side, vs = 8., 0., 0., 0.
        out = {b: [] for b in ("cape.01", "cape.02", "cape.03", "skirt.L", "skirt.R")}
        prev = self.pos(1)
        frames = list(range(1, END + 1))
        for i, f in enumerate(frames):
            p = self.pos(f)
            vel = (p - prev) * 24
            prev = p
            if vel.length > 25:
                vel = vel.normalized() * 25
            y = yaw.evaluate(f)
            fwd = vel.dot(Vector((math.sin(y), -math.cos(y), 0)))
            gust = 5 * math.sin(f * .21) + 3 * math.sin(f * .47 + 1)
            goal = 10 + gust + 7 * fwd - 5 * vel.z - min(0, sx[i]) * .9
            v = v * .74 + (max(-4, min(110, goal)) - a) * .13
            a += v
            goal = -7 * math.degrees(yaw.evaluate(f + 1) - yaw.evaluate(f)) * .25
            vs = vs * .75 + (max(-35, min(35, goal)) - side) * .15
            side += vs
            a = max(-3, a)
            lag = math.sin(f * .33) * 4
            out["cape.01"].append(self.quat("cape.01", (a * .42, side * .3, 0)))
            out["cape.02"].append(self.quat("cape.02", (a * .3 + lag, side * .4, 0)))
            out["cape.03"].append(self.quat("cape.03", (a * .22 + lag * 1.6, side * .4, 0)))
            for s in "LR":
                t = th[s][i]
                out["skirt." + s].append(self.quat("skirt." + s, (
                    t * (.75 if t < 0 else .35) + a * .08, 0, 0)))
        for b, q in out.items():
            curves(arm, f'pose.bones["{b}"].rotation_quaternion', frames, q)


def lerp(a, b, t):
    return a + (b - a) * t


# -------------------------------------------------------------------- poses
STAND = dict(sp=(4, 0, -8), hd=(-2, 0, 8), uaR=(-22, 8, 0), faR=(-48, 0, 0), haR=(-20, 0, 0),
             uaL=(6, -10, 0), faL=-14, thL=(-8, -8, 0), shL=8, thR=(8, 8, 0), shR=6)
GUARD = dict(sp=(12, 0, -22), hd=(-8, 0, 22), uaR=(-40, 14, 0), faR=(-62, 0, 0), haR=(34, 0, -8),
             uaL=(-52, -14, 0), faL=-48, thL=(-36, -8, 0), shL=42, thR=(26, 8, 0), shR=22)
DASH = dict(sp=(42, 0, -12), hd=(-34, 0, 10), uaR=(48, 16, 0), faR=-20, haR=(40, 0, 0),
            uaL=(-40, -10, 0), faL=-60, thL=(-78, 0, 0), shL=70, thR=(48, 0, 0), shR=20)
DASH2 = dict(DASH, thL=(44, 0, 0), shL=24, thR=(-74, 0, 0), shR=72, sp=(42, 0, 8), hd=(-34, 0, -8))
BLOCK = dict(sp=(-6, 0, 0), hd=(-14, 0, 0), uaR=(-128, 12, 0), faR=-34, haR=(0, 0, 90),
             uaL=(-128, -12, 0), faL=-34, thL=(-44, -6, 0), shL=52, thR=(30, 8, 0), shR=28)
SHOVE = dict(sp=(24, 0, 0), hd=(-14, 0, 0), uaR=(-82, 8, 0), faR=-6, haR=(0, 0, 90),
             uaL=(-82, -8, 0), faL=-6, thL=(-48, 0, 0), shL=40, thR=(36, 0, 0), shR=8)
DUCK = dict(sp=(-62, 0, 14), hd=(30, 0, -10), uaR=(20, 34, 0), faR=-20, haR=(30, 0, 0),
            uaL=(24, -44, 0), faL=-14, thL=(-58, -12, 0), shL=92, thR=(-30, 14, 0), shR=88)
SWING_A = dict(sp=(10, 0, -62), hd=(0, 0, 50), uaR=(-55, 52, -30), faR=-24, haR=(62, 0, -20),
               uaL=(-60, 10, -20), faL=-50, thL=(-30, -10, 0), shL=36, thR=(28, 10, 0), shR=18)
SWING_B = dict(sp=(16, 0, 68), hd=(-6, 0, -50), uaR=(-84, -22, 44), faR=-6, haR=(74, 0, 34),
               uaL=(24, -38, 0), faL=-30, thL=(-38, -8, 0), shL=34, thR=(36, 8, 0), shR=8)
CAST = dict(sp=(20, 0, 24), hd=(-14, 0, -22), uaR=(-92, -8, 0), faR=-6, haR=(78, 0, 0),
            uaL=(38, -28, 0), faL=-22, thL=(-20, -8, 0), shL=26, thR=(-34, 8, 0), shR=30)
CHARGE = dict(sp=(-14, 0, -34), hd=(6, 0, 32), uaR=(-60, 46, 0), faR=-78, haR=(50, 0, 0),
              uaL=(-78, -6, 20), faL=-10, thL=(-34, -10, 0), shL=40, thR=(20, 12, 0), shR=34)
STRAIN = dict(CAST, sp=(36, 0, 16), hd=(-24, 0, -14), uaL=(-90, 12, 0), faL=-14,
              thL=(40, -6, 0), shL=10, thR=(-52, 6, 0), shR=56)
SLAM_UP = dict(sp=(-20, 0, 0), hd=(4, 0, 0), uaR=(-158, 6, 0), faR=-24, haR=(100, 0, 0),
               uaL=(-150, -6, 0), faL=-30, thL=(-20, -8, 0), shL=26, thR=(16, 8, 0), shR=22)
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
# knight only
OVER = dict(sp=(-24, 0, 0), hd=(12, 0, 0), uaR=(-166, -6, 0), faR=-46, haR=(-10, 0, 0),
            uaL=(-164, 8, 0), faL=-50, thL=(-40, -8, 0), shL=30, thR=(24, 8, 0), shR=26)
CHOP = dict(sp=(34, 0, 0), hd=(-24, 0, 0), uaR=(-70, -14, 0), faR=-8, haR=(34, 0, 0),
            uaL=(-72, 14, 0), faL=-10, thL=(-58, -8, 0), shL=62, thR=(38, 8, 0), shR=14)
CHOP_HI = dict(CHOP, sp=(20, 0, 0), uaR=(-104, -14, 0), uaL=(-104, 14, 0), faR=-14, faL=-16,
               haR=(66, 0, 0))
KICK_A = dict(sp=(8, 0, 20), hd=(-4, 0, -16), uaR=(26, 36, 0), faR=-40, haR=(20, 0, 0),
              uaL=(-30, -30, 0), faL=-70, thL=(-12, -6, 0), shL=26, thR=(-96, 6, 0), shR=104)
KICK_B = dict(sp=(-34, 0, -10), hd=(26, 0, 8), uaR=(40, 44, 0), faR=-24, haR=(20, 0, 0),
              uaL=(-20, -50, 0), faL=-40, thL=(10, -4, 0), shL=12, thR=(-98, 0, 0), shR=4, ftR=-14)
LEAP = dict(OVER, thL=(-74, -10, 0), shL=96, thR=(-34, 12, 0), shR=104, ftL=20, ftR=26)
REEL = dict(sp=(-30, 0, 16), hd=(-12, 0, -10), uaR=(16, 58, 0), faR=-30, haR=(20, 0, 0),
            uaL=(-104, -22, 0), faL=-60, thL=(-40, -8, 0), shL=26, thR=(34, 10, 0), shR=30)
POINT = dict(STAND, uaR=(-88, 8, 0), faR=-4, haR=(88, 0, 0), sp=(2, 0, 16), hd=(0, 0, -14))
K_STAND = dict(sp=(6, 0, 6), hd=(2, 0, -6), uaR=(-10, 18, 0), faR=-26, haR=(58, 0, -8),
               uaL=(8, -20, 0), faL=-26, thL=(-12, -16, 0), shL=14, thR=(10, 16, 0), shR=8)


def choreography(M, K):
    """All body keys. The mage starts at the gate (+Y), the knight lands south."""
    # 1. gate, entrance
    M.walk(1, 64, (0, 28.0), (0, 21.0), dict(STAND, haR=(-8, 0, 0)))
    M.walk(65, 87, (0, 15.2), (0, 13.0), dict(STAND, haR=(-8, 0, 0)))
    M.key(94, STAND, (0, 12.6))
    M.hold(128)
    # 2. meteor landing
    K.key(1, LAND, (0, 2), 180, z=-6)
    K.key(111, LAND, (0, 2), 180, z=-6, interp="CONSTANT")
    K.key(112, LAND, (0, 2), 180)
    K.key(126, LAND, sp=(52, 0, 0), hd=(-28, 0, 0))
    K.key(138, K_STAND, sp=(20, 0, 0), hd=(-14, 0, 0))
    K.key(146, K_STAND, sp=(-10, 0, 8), hd=(6, 0, 0), uaR=(6, 50, 0), uaL=(2, -48, 0))
    K.key(153, K_STAND)
    # 3. stand-off
    M.key(140, GUARD, sp=(4, 0, -20))
    M.key(152, STAND)
    M.key(160, SWING_A)
    M.key(165, POINT, sp=(8, 0, 26))
    M.hold(176)
    M.key(190, GUARD)
    M.key(199, GUARD, sp=(34, 0, -30), hd=(-28, 0, 28), thL=(-62, -8, 0), shL=78, thR=(2, 8, 0), shR=64)
    K.key(158, K_STAND)
    K.key(166, K_STAND, uaR=(-30, 40, 0), haR=(10, 0, 0))
    K.key(186, K_STAND, sp=(14, 0, -10))
    K.key(199, SLIDE, uaR=(30, 40, 0), sp=(38, 0, -20))
    # 4. dash
    M.key(204, DASH, (0, 11.4), z=.05)
    M.key(212, DASH2, (0, 9.8), z=.25)
    M.key(219, DASH, (0, 8.5), z=.1)
    M.key(225, SLIDE, (0, 7.7), uaL=(-60, -20, 0))
    K.key(204, DASH, (0, 2.6), z=.05)
    K.key(212, DASH2, (0, 3.9), z=.2)
    K.key(219, DASH, (0, 5.0), z=.1)
    # 5. clash one: overhead chop against the staff
    K.key(227, OVER, (0, 5.5), z=.3)
    K.key(231, OVER, (0, 5.65), z=.32, sp=(-32, 0, 0))
    M.key(231, BLOCK, (0, 7.55))
    K.key(234, CHOP_HI, (0, 5.95))
    M.key(234, BLOCK, (0, 7.65), sp=(-10, 0, 0))
    K.key(239, CHOP_HI, (0, 5.95))
    M.key(239, BLOCK, (0, 7.65), sp=(-10, 0, 0))
    for i, f in enumerate(range(242, 254, 3)):            # trembling lock
        j = (-1) ** i
        K.key(f, CHOP_HI, (0, 6.0 + .02 * i), sp=(26 + j, 0, 1.5 * j), uaR=(-100 + 2 * j, -14, 0))
        M.key(f, BLOCK, (0, 7.72 + .03 * i), sp=(-13 - j, 0, -1.5 * j), thL=(-52, -6, 0), shL=66)
    M.key(256, SHOVE, (0, 7.45))
    K.key(258, REEL, (0, 5.0))
    K.key(262, REEL, (0, 4.7), sp=(-18, 0, 10))
    M.key(262, GUARD, (0, 7.3))
    # 6. sweep, duck, spinning counter
    K.key(267, SWING_A, (0, 5.0))
    K.key(270, SWING_A, (0, 5.25), sp=(12, 0, -72))
    K.key(274, SWING_B, (0, 5.7))
    K.key(278, SWING_B, (0, 5.7), sp=(18, 0, 78))
    M.key(269, GUARD, (0, 7.25))
    M.key(273, DUCK, (0, 7.45))
    M.key(277, DUCK, (0, 7.45), sp=(-56, 0, 20))
    M.key(281, SWING_A, (0, 7.2), yaw=-150)
    M.spin(286, SWING_B, 0, pos=(0, 6.95), yaw=-352)
    K.key(286, REEL, (0, 5.35), hd=(-20, 0, 40))
    M.hold(289)
    K.hold(289)
    K.key(293, REEL, (0, 4.9), sp=(-22, 0, 34))
    M.key(294, GUARD, (0, 6.9))
    # 7. kick sends the mage flying
    K.key(298, KICK_A, (0, 5.2))
    K.key(302, KICK_B, (0, 5.65))
    M.key(301, GUARD, (0, 6.95))
    M.key(303, HIT, (0, 7.1), z=.15)
    K.hold(306)
    M.hold(306)
    M.key(312, HIT, (0, 10.2), z=1.0, tilt=(-14, 0, 0))
    M.key(319, SLIDE, (0, 13.0))
    M.key(327, SLIDE, (0, 14.6), sp=(46, 0, 10))
    K.key(312, K_STAND, (0, 5.5), sp=(16, 0, 0))
    # 8. ice spikes race along the floor, the knight leaps over them
    M.key(332, SLAM_UP, (0, 14.5), z=.12)
    M.key(336, SLAM, (0, 14.4))
    M.hold(341)
    M.key(352, SLAM, sp=(34, 0, 0))
    K.key(332, SLIDE, (0, 5.5), sp=(44, 0, 0))
    K.key(340, SLIDE, (0, 5.6), thL=(-88, -10, 0), shL=100)
    K.key(345, LEAP, (0, 6.7), z=1.9, sp=(6, 0, 0))
    K.key(352, LEAP, (0, 8.0), z=2.75)
    K.key(372, LEAP, (0, 8.9), z=2.95, sp=(-34, 0, 0), tilt=(-6, 0, 0))
    K.key(377, CHOP, (0, 10.6), z=.9, thL=(-60, -8, 0), shL=80, thR=(-20, 8, 0), shR=90, tilt=(10, 0, 0))
    K.key(380, CHOP, (0, 11.3))
    K.hold(384)
    K.key(394, K_STAND, (0, 11.1), sp=(18, 0, 0))
    M.key(362, GUARD, (0, 14.5), hd=(-24, 0, 20))
    M.key(368, CHARGE, (0, 14.5))
    M.key(373, CAST, (0, 14.4), uaL=(-90, 10, 0))
    M.hold(379)
    M.key(384, HIT, (-1.6, 15.6), z=.9)
    M.key(391, SLIDE, (-3.4, 16.6))
    # 9. riding the ice wave around the knight
    c, r = KNIGHT_STAND, 7.4
    M.key(396, SURF, wave(0), yaw=wave_yaw(0), z=WAVE_Z(0))
    for i in range(1, 9):
        t = i / 8
        M.key(396 + round(44 * t), SURF, wave(t), yaw=wave_yaw(t), z=WAVE_Z(t),
              sp=(16 + 6 * math.sin(i * 2), 6 * math.sin(i * 1.7), -46 + 8 * math.sin(i)))
    yk = lambda t: facing(c, wave(t))
    K.key(400, SWING_A, c, yk(.15))
    K.key(405, SWING_B, c, yk(.3))
    K.key(413, SWING_A, c, yk(.45))
    K.key(418, SWING_B, c, yk(.6))
    K.key(430, GUARD, c, yk(.85))
    # 10. beams
    top = wave(1)
    M.key(446, CHARGE, top, facing(top, c), z=WAVE_Z(1))
    M.key(454, CHARGE, z=WAVE_Z(1), sp=(-20, 0, -42))
    M.key(458, CAST, z=WAVE_Z(1), sp=(24, 0, 24), hd=(-6, 0, -22))
    K.key(446, CHARGE, c, facing(c, top))
    K.key(454, CHARGE, sp=(-20, 0, -42))
    K.key(458, CAST, sp=(6, 0, 24), hd=(-10, 0, -22))
    for i, f in enumerate(range(464, 512, 4)):
        j = (-1) ** i
        k = min(1, max(0, (f - 484) / 14))
        M.key(f, STRAIN if f > 480 else CAST, z=WAVE_Z(1), sp=(22 + 10 * k + 1.5 * j, 0, 22 + j))
        K.key(f, CAST if f < 492 else REEL, sp=((4 - 16 * k) + 1.5 * j, 0, 22 - 10 * k + j),
              pos=(c[0] + .5 * k, c[1] + .8 * k))
    # 11. frozen, and the way out
    K.key(514, REEL, (c[0] + .9, c[1] + 1.5), sp=(-36, 0, 16))
    K.hold(600)
    M.key(514, CAST, z=WAVE_Z(1))
    M.key(522, SURF, z=WAVE_Z(1))
    M.key(529, LEAP, lerp2(top, OUT_A, .5), z=WAVE_Z(1) + .3, uaR=(-30, 60, 0), uaL=(-30, -60, 0),
          sp=(10, 0, 0), faR=-20, haR=(20, 0, 0))
    M.key(536, LAND, OUT_A)
    M.hold(543)
    M.key(553, STAND, OUT_A)
    M.key(560, STAND, OUT_A, facing(OUT_A, OUT_B))
    M.walk(563, 612, OUT_A, OUT_B, dict(STAND, haR=(-8, 0, 0)))
    M.keys = [k for i, k in enumerate(M.keys)]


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
        ice=mat("Ice", (.16, .42, .9), (.03, .22, .9), .42, .12),
        ice2=mat("Ice_Pale", (.5, .75, 1), (.08, .32, 1), .5, .15),
        clear=mat("Ice_Clear", (.35, .65, 1), (.03, .2, .8), .12, .05, .2),
        blue=mat("Magic_Blue", (0, 0, 0), (.03, .3, 1), 5),
        core=mat("Magic_Core", (0, 0, 0), (.45, .8, 1), 5),
        fire=mat("Fire_Orange", (0, 0, 0), (1, .2, .02), 4),
        hot=mat("Fire_Hot", (0, 0, 0), (1, .58, .16), 5),
        ember=mat("Fire_Ember", (.05, .01, 0), (1, .07, .008), 2.2),
        stone=mat("Debris_Stone", (.32, .28, .38), rough=.9),
        smoke=mat("Smoke", (.3, .24, .32), (.3, .1, .1), .15, 1., .5),
        white=mat("Flash", (0, 0, 0), (1, .95, .9), 9))


class FX:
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

    def smoke(self, f, pos, n, size=.7, spread=.8, rise=1.2, life=40, mats=("smoke",)):
        for _ in range(n):
            a, r = rnd.uniform(0, 6.28), spread * rnd.uniform(.3, 1.6)
            p0 = Vector(pos) + Vector((math.cos(a) * r * .4, math.sin(a) * r * .4, rnd.uniform(0, .4)))
            p1 = p0 + Vector((math.cos(a) * r, math.sin(a) * r, rnd.uniform(.3, 1) * rise))
            L, s = round(life * rnd.uniform(.6, 1.1)), size * rnd.uniform(.4, 1)
            o = self.ob("Smoke", self.cube[rnd.choice(mats)])
            curves(o, "location", [f, f + 6, f + L], [p0, p0.lerp(p1, .6), p1])
            curves(o, "scale", [f - 1, f, f + 5, f + L], [(0,) * 3, (s * .3,) * 3, (s,) * 3, (0,) * 3])
            q = [rnd.uniform(-1, 1) for _ in range(3)]
            curves(o, "rotation_euler", [f, f + L], [q, [x * 2.2 for x in q]])
            self.visible(o, f, f + L)

    def ring(self, f, pos, mat, r=5., life=11, size=.2):
        B = cm.Blocks()
        for i in range(30):
            a = i / 30 * 2 * math.pi
            B.add((math.cos(a), math.sin(a), 0), (.05, .19, size * .4 * rnd.uniform(.4, 1.6)), a)
        o = self.ob("Shockwave", B.mesh("Shockwave", [self.m[mat]], .01))
        o.location = pos
        curves(o, "scale", [f, f + life * .4, f + life], [(.2, .2, 1), (r * .75, r * .75, .8), (r, r, 0)])
        self.visible(o, f, f + life)

    def light(self, f, pos, color, power, life=10):
        L = bpy.data.lights.new("FX_Light", "POINT")
        L.color, L.shadow_soft_size = color, .4
        o = self.ob("FX_Light", L)
        o.location = pos
        curve(L, "energy", 0, [f - 1, f, f + 3, f + life], [0, power, power * .45, 0])
        return o

    def impact(self, f, pos, strength, mat, star=1.6, color=(1, .7, .45)):
        IMPACTS.append((f, strength, Vector(pos), star, mat))
        self.light(f, pos, color, 2600 * strength)

    def spike(self, f, pos, h, w, lean=(0, 0), mat="ice", end=END, twist=0.):
        """Ice column that shoots out of the floor with a small overshoot."""
        B = cm.Blocks()
        z, ww = 0., w
        while z < h:
            hh = min(h - z, rnd.uniform(.35, .7) * max(.6, h * .4))
            B.add((rnd.uniform(-.04, .04), rnd.uniform(-.04, .04), z + hh / 2), (ww, ww, hh + .02))
            z += hh
            ww *= .74 if lean != (0, 0) else .97
        o = self.ob("Ice", B.mesh("Ice", [self.m[mat]], .05))
        o.location, o.rotation_euler = pos, (lean[0], lean[1], twist)
        curves(o, "scale", [f - 1, f, f + 2, f + 4],
               [(.6, .6, 0), (.8, .8, .3), (1, 1, 1.14), (1, 1, 1)])
        self.visible(o, f, end)
        return o

    def stretch(self, name, mat, frames, a, b, width):
        """Voxel beam between two moving points."""
        B = cm.Blocks()
        for i in range(26):
            w = rnd.uniform(.75, 1.25)
            B.add((rnd.uniform(-.1, .1), (i + .5) / 26, rnd.uniform(-.1, .1)), (w, 1 / 25, w), 0)
        o = self.ob(name, B.mesh(name, [self.m[mat]], .001))
        o.rotation_mode = "QUATERNION"
        loc, rot, sc = [], [], []
        for f, p, q in zip(frames, a, b):
            d = q - p
            loc.append(p)
            rot.append(d.to_track_quat("Y", "Z") @ Quaternion((0, 1, 0), rnd.randrange(4) * math.pi / 2))
            w = width * rnd.uniform(.8, 1.2) * min(1, (f - frames[0] + 1) / 3)
            sc.append((w, d.length, w))
        curves(o, "location", frames, loc, "CONSTANT")
        curves(o, "rotation_quaternion", frames, rot, "CONSTANT")
        curves(o, "scale", frames, sc, "CONSTANT")
        self.visible(o, frames[0], frames[-1])

    def cluster(self, name, mats, n, size):
        B = cm.Blocks()
        for _ in range(n):
            d = Vector([rnd.gauss(0, .3) for _ in range(3)])
            s = size * rnd.uniform(.5, 1.2) * max(.4, 1 - d.length)
            B.add(tuple(d), (s, s, s), rnd.uniform(0, 1), mat=rnd.randrange(len(mats)))
        return self.ob(name, B.mesh(name, [self.m[k] for k in mats], .02))

    def fireball(self, f0, f1, a, b, size=.5, arc=0.):
        a, b = Vector(a), Vector(b)
        o = self.cluster("Fireball", ["hot", "fire", "fire"], 34, .6)
        fr = list(range(f0, f1 + 1))
        P = []
        for f in fr:
            t = (f - f0) / (f1 - f0)
            P.append(a.lerp(b, t) + Vector((0, 0, arc * 4 * t * (1 - t))))
        curves(o, "location", fr, P)
        curves(o, "rotation_euler", [f0, f1], [(0, 0, 0), (7, 4, 9)])
        o.scale = (size * 1.6,) * 3
        self.visible(o, f0, f1)
        L = bpy.data.lights.new("Fireball_Light", "POINT")
        L.color, L.shadow_soft_size = (1, .35, .08), .3
        l = self.ob("Fireball_Light", L)
        curves(l, "location", fr, P)
        curve(L, "energy", 0, [f0 - 1, f0, f1, f1 + 1], [0, 900 * size, 900 * size, 0])
        for f, p in zip(fr, P):
            self.burst(f, p, 5, ["fire", "ember", "hot"], 1.2, .8, (.08 * size + .03, .3 * size), 12,
                       (0, 0, 0), .25 * size, 1.)


def sample(arm, points, frames):
    """World positions of armature-space points carried by bones, per frame."""
    sc, out = bpy.context.scene, {k: [] for k in points}
    for f in frames:
        sc.frame_set(int(math.floor(f)), subframe=f - math.floor(f))
        for k, (bone, p) in points.items():
            pb = arm.pose.bones[bone]
            out[k].append(arm.matrix_world @ pb.matrix @ pb.bone.matrix_local.inverted() @ Vector(p))
    return out


HAND = Vector((-6 * S, 0, 12.9 * S))
SWORD_TIP, SWORD_MID = HAND + Vector((0, -1.95, 0)), HAND + Vector((0, -.7, 0))
STAFF_TIP, STAFF_MID = HAND + Vector((0, -1.3, 0)), HAND + Vector((0, -.45, 0))


def trail(fx, arm, f0, f1, tip, mid, mat_name, color, tail=4):
    """Glowing sword arc: one ribbon per frame that follows the real blade."""
    m = bpy.data.materials.get(mat_name)
    if not m:
        m = cm.emissive(mat_name, (0, 0, 0), color, 4)
        nt = m.node_tree
        at, b = nt.nodes.new("ShaderNodeVertexColor"), \
            next(n for n in nt.nodes if n.type == "BSDF_PRINCIPLED")
        at.layer_name = "Fade"
        nt.links.new(at.outputs[0], b.inputs["Alpha"])
    sub = 6
    fr = [f0 - tail + i / sub for i in range((f1 - f0 + tail) * sub + 1)]
    P = sample(arm, {"t": ("hand.R", tip), "m": ("hand.R", mid)}, fr)
    for f in range(f0, f1 + 1):
        e = (f - f0 + tail) * sub
        s = e - tail * sub
        vs = [v for i in range(s, e + 1) for v in (P["m"][i], P["t"][i])]
        fs = [(2 * i, 2 * i + 1, 2 * i + 3, 2 * i + 2) for i in range(e - s)]
        me = bpy.data.meshes.new("Trail")
        me.from_pydata(vs, [], fs)
        col = me.color_attributes.new("Fade", "FLOAT_COLOR", "POINT")
        for i in range(e - s + 1):
            t = (i / (e - s)) ** 1.6
            col.data[2 * i].color = (t * .15,) * 3 + (1,)
            col.data[2 * i + 1].color = (t * .85,) * 3 + (1,)
        me.materials.append(m)
        fx.visible(fx.ob("Trail", me), f, f)


def effects(fx, M, K):
    G = 1.0
    # meteor and landing
    fx.fireball(101, 111, (5, -13, 21), (0, 2, .6), 1.6)
    fx.impact(112, (0, 2, .5), 1.6, "hot", 3.2)
    fx.ring(112, (0, 2, .15), "fire", 8, 14, .5)
    fx.burst(112, (0, 2, .2), 60, ["stone", "stone", "ember"], 7, 8, (.06, .22), 34)
    fx.burst(112, (0, 2, .3), 40, ["fire", "hot", "ember"], 6, 9, (.05, .16), 30, g=6)
    fx.smoke(112, (0, 1.4, .05), 30, .6, 2.0, .7, 30)
    for i in range(14):                                   # cracked, burning floor
        a = i / 14 * 6.28
        o = fx.ob("Scorch", fx.cube["ember"])
        o.location = (math.cos(a) * rnd.uniform(.8, 2.4), 2 + math.sin(a) * rnd.uniform(.8, 2.4), .0)
        o.scale, o.rotation_euler.z = (rnd.uniform(.1, .2), rnd.uniform(.4, .9), .05), a + 1.57
        fx.visible(o, 112, 330)
    fx.burst(146, (0, 2, 1.2), 26, ["fire", "ember"], 5, 4, (.04, .12), 22, g=2)
    # mage gathers frost at the challenge
    fx.burst(165, (0, 11.2, 1.7), 22, ["blue", "ice2"], 2.5, 2, (.04, .12), 22, (0, -4, 0), .1, 2)
    fx.smoke(201, (0, 12.6, .1), 9, .5, 1, .6, 20)
    fx.smoke(201, (0, 2.0, .1), 9, .5, 1, .6, 20)
    # clash one
    c = (0, 6.95, 2.05)
    fx.impact(234, c, 1.2, "white", 2.0)
    fx.burst(234, c, 46, ["hot", "fire", "blue", "ice2"], 7, 4, (.03, .11), 22, g=7)
    fx.ring(234, (0, 7.2, .12), "core", 5, 10, .25)
    fx.smoke(234, (0, 7.4, .1), 14, .6, 1.6, .5, 22)
    for f in range(240, 254, 2):
        fx.burst(f, c, 7, ["hot", "blue", "core"], 4, 3, (.03, .07), 12, g=8)
    fx.impact(256, (0, 6.6, 1.5), .5, "core", 1.0, (.3, .6, 1))
    # sweep and counter
    fx.impact(286, (0, 5.9, 1.55), 1.0, "core", 1.7, (.35, .65, 1))
    fx.burst(286, (0, 5.9, 1.55), 40, ["blue", "ice2", "ice", "hot"], 5, 4, (.04, .14), 24, (0, -4, 1))
    # kick
    fx.impact(303, (0, 6.75, 1.2), 1.4, "white", 2.0)
    fx.ring(303, (0, 6.6, .12), "fire", 4.5, 10, .3)
    fx.burst(303, (0, 6.8, 1.1), 26, ["hot", "ember", "stone"], 4, 3, (.04, .14), 22, (0, 7, 0))
    for f in range(317, 330, 2):
        y = M.pos(f).y
        fx.smoke(f, (0, y - .3, .05), 4, .45, .7, .5, 18)
        fx.burst(f, (0, y - .3, .1), 5, ["stone", "ice2"], 2, 2.4, (.04, .12), 14, (0, -2, 0))
    # ice spikes run to the knight
    fx.impact(336, (0, 13.4, .2), .8, "core", 1.2, (.25, .55, 1))
    fx.ring(336, (0, 13.6, .1), "blue", 4, 10, .3)
    for i in range(24):
        y = 13.0 - i * .36
        for sg in (-1, 1):
            h = rnd.uniform(.7, 1.3) + i * .05
            fx.spike(337 + i // 3, (sg * rnd.uniform(.05, .55), y, -.05), h, rnd.uniform(.25, .42),
                     (rnd.uniform(.1, .5), sg * rnd.uniform(.1, .55)), rnd.choice(["ice", "ice2"]),
                     378, rnd.uniform(0, 1.5))
        if i % 3 == 0:
            fx.burst(337 + i // 3, (0, y, .4), 6, ["ice2", "blue"], 2.5, 4, (.04, .12), 16)
    # burning dive against the ice wall
    for f in range(350, 378, 3):
        p = K.pos(f)
        fx.burst(f, p + Vector((0, -.4, 1.9)), 6, ["fire", "ember", "hot"], 1.4, 1, (.04, .14), 20, g=1, slow=.6)
    wall = []
    for i in range(-3, 4):
        for k in range(4):
            if abs(i) + max(0, k - 1) > 4:
                continue
            p = Vector((i * .72 + rnd.uniform(-.05, .05), 12.75 + abs(i) * .1, k * .7))
            o = fx.spike(367 + k // 2 + abs(i) // 2, p, .72, .74, (0, 0), rnd.choice(["ice", "ice2"]), 379)
            wall.append(p)
    fx.impact(380, (0, 12.5, 1.3), 1.8, "white", 3.4)
    fx.ring(380, (0, 12.3, .12), "fire", 8, 13, .5)
    for p in wall:
        fx.burst(380, p + Vector((0, 0, .35)), 6, ["ice", "ice2", "ice", "blue"], 4, 5, (.12, .4), 34,
                 (0, 6, 1.5), .3)
    fx.burst(380, (0, 12.2, .8), 50, ["hot", "fire", "ember"], 8, 6, (.05, .2), 26, g=5)
    fx.smoke(380, (.4, 12.0, .1), 22, .65, 1.8, 1.0, 26)
    # ice wave: columns grow just ahead of the mage and stay
    n = 34
    for i in range(n):
        t = i / (n - 1)
        x, y = wave(t)
        f = round(396 + 44 * t) - 3
        top = WAVE_Z(t)
        a = math.radians(wave_yaw(t))
        fx.spike(f, (x, y, -.02), top, 1.05, (0, 0), "ice2" if i % 3 else "ice", twist=a)
        for sg in (-1, 1):
            q = Vector((x, y, 0)) + Vector((math.cos(a), math.sin(a), 0)) * sg * rnd.uniform(.6, .95)
            fx.spike(f - 1, q, top * rnd.uniform(.45, .92), rnd.uniform(.45, .8), (0, 0),
                     rnd.choice(["ice", "ice2"]), twist=a + rnd.uniform(-.3, .3))
        fx.burst(f + 2, (x, y, top), 5, ["ice2", "blue", "ice"], 2.4, 3, (.05, .15), 18)
    # the knight's fire waves miss
    for f, t, d in ((405, .36, 9), (418, .68, 9)):
        q = wave(t - .1)
        hit = Vector((q[0], q[1], WAVE_Z(t) * .6))
        fx.fireball(f, f + d, (KNIGHT_STAND[0], KNIGHT_STAND[1], 1.5), hit, .75)
        fx.impact(f + d, hit, .8, "hot", 1.8)
        fx.burst(f + d, hit, 34, ["ice", "ice2", "fire", "hot"], 6, 5, (.08, .28), 26)
        fx.smoke(f + d, hit, 10, .8, 1.4, 1.4, 26)
    # beams
    fr = list(range(458, 511))
    a = sample(M.arm, {"t": ("hand.R", STAFF_TIP)}, fr)["t"]
    b = sample(K.arm, {"t": ("hand.R", SWORD_TIP - Vector((0, -.35, 0)))}, fr)["t"]
    mid = []
    for f, p, q in zip(fr, a, b):
        t = np.interp(f, [458, 461, 470, 482, 492, 502, 508, 510], [.1, .5, .52, .34, .36, .66, .9, 1.])
        mid.append(p.lerp(q, float(t) + .012 * math.sin(f * 1.9)))
    fx.stretch("Beam_Ice", "blue", fr, a, mid, .34)
    fx.stretch("Beam_Ice_Core", "core", fr, a, mid, .17)
    fx.stretch("Beam_Fire", "fire", fr, b, mid, .36)
    fx.stretch("Beam_Fire_Core", "hot", fr, b, mid, .17)
    for name, mats, s in (("Clash", ["core", "white", "hot"], .7), ("Clash_Outer", ["blue", "fire"], 1.15)):
        o = fx.cluster(name, mats, 40, .5)
        curves(o, "location", fr, mid)
        curves(o, "rotation_euler", fr, [[rnd.uniform(0, 6) for _ in range(3)] for _ in fr], "CONSTANT")
        curves(o, "scale", fr, [[s * rnd.uniform(.7, 1.15)] * 3 for _ in fr], "CONSTANT")
        fx.visible(o, 460, 510)
    for name, pts, col, e in (("Beam_Light_Ice", a, (.15, .45, 1), 500), ("Beam_Light_Fire", b, (1, .3, .05), 420),
                              ("Clash_Light", mid, (.95, .75, 1), 600)):
        L = bpy.data.lights.new(name, "POINT")
        L.color, L.shadow_soft_size = col, .5
        o = fx.ob(name, L)
        curves(o, "location", fr, pts)
        curve(L, "energy", 0, [457] + fr + [511], [0] + [e * rnd.uniform(.7, 1.2) for _ in fr] + [0])
    for f, p in list(zip(fr, mid))[3::2]:
        fx.burst(f, p, 9, ["blue", "core", "fire", "hot"], 7, 4, (.04, .14), 18, g=5)
    for f in range(445, 458, 2):                           # charge-up
        for act, tip, ms in ((M, STAFF_TIP, ["blue", "core"]), (K, SWORD_TIP, ["fire", "hot"])):
            p = sample(act.arm, {"t": ("hand.R", tip)}, [f])["t"][0]
            fx.burst(f, p, 7, ms, 1.6, 1.2, (.04, .12), 10, g=0)
    # the knight freezes
    e = Vector((KNIGHT_STAND[0] + .8, KNIGHT_STAND[1] + 1.35, 0))
    fx.impact(511, e + Vector((0, 0, 1.3)), 2.0, "white", 4.5, (.5, .75, 1))
    fx.ring(511, e + Vector((0, 0, .15)), "core", 9, 16, .5)
    fx.burst(511, e + Vector((0, 0, 1.4)), 90, ["ice2", "ice", "blue", "core"], 9, 7, (.06, .3), 40)
    fx.smoke(511, e, 22, .55, 2.4, .7, 24, ("smoke", "ice2"))
    yaw = math.radians(facing(KNIGHT_STAND, wave(1)))
    block = fx.ob("Ice_Block", fx.cube["clear"])
    block.location, block.rotation_euler.z = e + Vector((0, 0, 1.3)), yaw + .1
    curves(block, "scale", [511, 512, 514, 516], [(1, 1, .2), (2, 2, 2), (2.35, 2.2, 2.75), (2.25, 2.1, 2.62)])
    fx.visible(block, 512, END)
    for i in range(20):
        t = i / 20 * 6.28
        d = Vector((math.cos(t), math.sin(t), 0))
        fx.spike(512 + i % 3, e + d * rnd.uniform(1.1, 1.7), rnd.uniform(.35, 1.0), rnd.uniform(.3, .55),
                 (-d.y * -.45, d.x * .45), rnd.choice(["ice", "ice2"]))
    fx.smoke(536, (*OUT_A, .1), 14, .55, 1.3, .6, 24)
    fx.ring(536, (*OUT_A, .1), "blue", 3, 9, .2)
    fx.impact(536, (*OUT_A, .1), .35, None, 0, (.3, .6, 1))
    for _ in range(90):                                    # slow embers and frost in the air
        blue = rnd.random() < .45
        o = fx.ob("Mote", fx.cube["blue" if blue else "ember"])
        p = Vector((rnd.uniform(-9, 9), rnd.uniform(-2, 22), rnd.uniform(.2, 5)))
        fr2 = list(range(1, END + 60, 60))
        curves(o, "location", fr2, [p + Vector((.5 * math.sin(k + p.x), .5 * math.cos(k * .8 + p.y),
                                                (k * .35) % 5 - 1)) for k in range(len(fr2))])
        o.scale = (rnd.uniform(.015, .04),) * 3
    # weapon arcs
    fire, ice = (1, .24, .03), (.05, .4, 1)
    for f0, f1 in ((231, 235), (270, 276), (373, 380), (402, 406), (415, 419)):
        trail(fx, K.arm, f0, f1, SWORD_TIP, SWORD_MID, "Trail_Fire", fire)
    for f0, f1 in ((281, 287), (332, 336), (160, 165), (370, 373)):
        trail(fx, M.arm, f0, f1, STAFF_TIP, STAFF_MID, "Trail_Ice", ice)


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
        ("Meteor", 101, 150, [V((3.3, 7.4, .45)), V((2.0, 6.0, .75))], [V((0, 2, 2.2)), V((0, 2, 1.35))], [22, 32]),
        ("Standoff", 151, 172, [V((-1.9, 15.6, 1.5)), V((-1.5, 15.0, 1.6))], [V((.2, 5, 1.35))] * 2, [30, 32]),
        ("Knight_Eyes", 173, 186, [near(K, (-.6, 2.0, -.15)), near(K, (-.4, 1.7, -.05))], [near(K, (0, 0, .08))] * 2, [46, 58]),
        ("Mage_Eyes", 187, 200, [near(M, (-.75, -1.9, -.12)), near(M, (-.5, -1.6, -.06))], [near(M, (0, 0, .03))] * 2, [46, 58]),
        ("Dash", 201, 224, [V((-9.5, 7.6, .8)), V((-6.2, 7.2, .9))], [V((0, 7.2, 1.5)), V((0, 6.9, 1.4))], [22, 26]),
        ("Clash", 225, 262, [V((-4.0, 8.4, .8)), V((-2.6, 10.0, 1.2))], [V((0, 6.6, 1.55))] * 2, [28, 34]),
        ("Sweep", 263, 294, [V((3.9, 5.0, 1.0)), V((3.4, 7.9, 1.25))], [V((0, 6.2, 1.2))] * 2, [27, 30]),
        ("Kick", 295, 312, [V((-4.4, 5.4, .7)), V((-4.6, 7.0, .8))], [V((0, 6.0, 1.25)), V((0, 7.7, 1.3))], [25, 22]),
        ("Slide", 313, 331, [V((-2.4, 17.6, .55)), V((-1.8, 17.8, .6))], [m(1.0), m(1.0)], [30, 32]),
        ("Spikes", 332, 346, [V((3.0, 16.4, 1.7)), V((2.8, 15.6, 1.5))], [V((0, 10.5, .8)), V((0, 8.6, 1.7))], [24, 24]),
        ("Leap", 347, 371, [V((2.5, 11.9, .7)), V((1.7, 12.3, .9))], [k(1.2), k(1.3)], [28, 34]),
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
            sh = sum(s * .62 ** (f - i) for i, s, *_ in IMPACTS if 0 <= f - i < 16)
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


def stars(fx, cams):
    """Two-frame spiky impact star turned to the active camera."""
    for f, s, pos, size, mat in IMPACTS:
        if not size:
            continue
        cam = next((c for c in cams.values() if c[0] <= f <= c[1]), None)
        if not cam:
            continue
        d = (cam[3][f] - pos).normalized()
        size *= .62
        n, vs = 18, [(0, 0, 0)]
        for i in range(n):
            a, r = i / n * 2 * math.pi, (rnd.uniform(.6, 1.) if i % 2 else rnd.uniform(.12, .2))
            vs.append((r * math.cos(a), r * math.sin(a), 0))
        me = bpy.data.meshes.new("Impact_Star")
        me.from_pydata(vs, [], [(0, i + 1, (i + 1) % n + 1) for i in range(n)])
        me.materials.append(fx.m[mat])
        o = fx.ob("Impact_Star", me)
        o.location, o.rotation_mode = pos + d * .6, "QUATERNION"
        o.rotation_quaternion = d.to_track_quat("Z", "Y")
        curves(o, "scale", [f, f + 1, f + 2], [(size * .8,) * 3, (size,) * 3, (size * .5,) * 3])
        fx.visible(o, f, f + 2)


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
    M, K = Actor(mage), Actor(knight)
    choreography(M, K)
    M.bake()
    K.bake()
    fxc, cams = bpy.data.collections.new("Effects"), bpy.data.collections.new("Cameras")
    sc.collection.children.link(fxc)
    sc.collection.children.link(cams)
    fx = FX(fxc)
    effects(fx, M, K)
    stars(fx, make_cameras(sc, cams, M, K))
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
    for name, d, e, col, ang in (("Sun", sun_dir, 5.2, (1, .36, .16), 1.2),
                                 ("Sky_Fill", cm.direction(200, 40), .8, (.42, .38, 1), 40)):
        L = bpy.data.lights.new(name, "SUN")
        L.energy, L.color, L.angle = e, col, math.radians(ang)
        o = bpy.data.objects.new(name, L)
        o.rotation_euler = d.to_track_quat("Z", "Y").to_euler()
        sc.collection.objects.link(o)
    sc.world = cm.sky("Sky_Duel", cm.direction(0, 20), [
        (0, (1, .16, .05)), (.22, (.8, .07, .06)), (.55, (.3, .04, .14)), (1, (.1, .03, .16))],
        (1.6, .5, .1), 30, .75)
    cm.compositor(sc, (.62, .1, .1), .26, .6)
    sc.world.mist_settings.start, sc.world.mist_settings.depth = 10, 90
    sc.render.engine = "CYCLES"
    cy = sc.cycles
    cy.samples, cy.use_denoising, cy.use_adaptive_sampling = a.samples, True, False
    cy.max_bounces, cy.diffuse_bounces, cy.transparent_max_bounces = 4, 2, 8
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
