"""Character motion: animator-made clips and hand poses on one timeline.

Each `Actor` has a list of acts (what the body does) and path keys (where it
stands). Acts cross-fade; warp points pin a clip frame to a film frame, so a
blow always lands on its impact frame.
"""
import math
import os

import numpy as np
from mathutils import Euler, Matrix, Quaternion, Vector
from scipy.interpolate import PchipInterpolator

HERE = os.path.dirname(os.path.abspath(__file__))
S = 1 / 16
HIP = .75
SHORT = {"sp": "spine", "hd": "head", "uaR": "upper_arm.R", "faR": "forearm.R", "haR": "hand.R",
         "uaL": "upper_arm.L", "faL": "forearm.L", "haL": "hand.L", "thR": "thigh.R",
         "shR": "shin.R", "ftR": "foot.R", "thL": "thigh.L", "shL": "shin.L", "ftL": "foot.L"}
PARENT = {"spine": "root", "head": "spine",
          **{f"{a}.{s}": (f"{b}.{s}" if b not in ("root", "spine") else b) for s in "LR" for a, b in (
              ("upper_arm", "spine"), ("forearm", "upper_arm"), ("hand", "forearm"),
              ("thigh", "root"), ("shin", "thigh"), ("foot", "shin"))}}
BODY = ["root", *PARENT]
CLIPS = np.load(os.path.join(HERE, "clips.npz"))
_B = list(CLIPS["bones"])
# our arms hang in the rest pose, the clips start from a T-pose
_ARM = {f"{b}.{s}": Quaternion((0, 1, 0), (1 if s == "R" else -1) * math.pi / 2)
        for s in "LR" for b in ("upper_arm", "forearm", "hand")}


def R3(x=0., y=0., z=0.):
    return (Matrix.Rotation(math.radians(z), 3, "Z") @ Matrix.Rotation(math.radians(y), 3, "Y")
            @ Matrix.Rotation(math.radians(x), 3, "X"))


def facing(a, b):
    """Yaw that makes a character at a look at b (rest pose looks to -Y)."""
    return math.degrees(math.atan2(b[0] - a[0], -(b[1] - a[1])))


_full = lambda v: tuple(v) + (0,) * (3 - len(v)) if isinstance(v, (tuple, list)) else (v, 0, 0)


def pose_local(p):
    """Pose dictionary -> local rotations in character axes."""
    out = {b: R3(*_full(p.get(s, 0))).to_quaternion() for s, b in SHORT.items()}
    out["root"] = R3(*_full(p.get("root", 0))).to_quaternion()
    for s in "LR":
        if "ft" + s not in p:                       # soles stay flat unless told otherwise
            leg = out["thigh." + s] @ out["shin." + s]
            out["foot." + s] = leg.inverted()
    return out, Vector((0, 0, 0))


def clip_local(name, c):
    q, h = CLIPS[name + "/q"], CLIPS[name + "/h"]
    c = min(max(c, 0), len(q) - 1)
    i = min(int(c), len(q) - 2)
    t = c - i
    W = {b: Quaternion(q[i, k]).slerp(Quaternion(q[i + 1, k]), t) @ _ARM.get(b, Quaternion())
         for k, b in enumerate(_B)}
    loc = {b: W[p].inverted() @ W[b] for b, p in PARENT.items()}
    loc["root"] = W["root"]
    return loc, Vector(h[i] * (1 - t) + h[i + 1] * t) * HIP


class Actor:
    def __init__(self, arm, curve, curves, end):
        self.arm, self.curve, self.curves, self.end = arm, curve, curves, end
        self.acts, self.keys = [], []
        arm.animation_data_clear()
        for pb in arm.pose.bones:
            pb.rotation_mode = "QUATERNION"
            pb.location, pb.rotation_quaternion = (0, 0, 0), (1, 0, 0, 0)
        self.rest = {b.name: b.matrix_local.to_quaternion() for b in arm.data.bones}
        self.head = {b.name: b.head_local.copy() for b in arm.data.bones}

    # ---- score
    def act(self, what, *warp, blend=4, over=None, tilt=None, jitter=0., air=False, loop=0):
        """what: clip name or pose; warp: (film frame, clip frame) pairs."""
        if isinstance(warp[0], (int, float)):
            warp = tuple((f, 0) for f in warp)
        self.acts.append(dict(what=what, f=warp[0][0], warp=warp, blend=blend, over=over, tilt=tilt,
                              jitter=jitter, air=air, loop=loop))

    def go(self, f, pos=None, yaw=None, z=None, ease=True):
        p = self.keys[-1] if self.keys else dict(pos=(0, 0), yaw=0, z=0)
        yaw = p["yaw"] if yaw is None else yaw
        yaw -= 360 * round((yaw - p["yaw"]) / 360)
        self.keys.append(dict(f=f, pos=pos or p["pos"], yaw=yaw, z=p["z"] if z is None else z, ease=ease))

    # ---- evaluation
    def _one(self, a, f):
        if isinstance(a["what"], str):
            fr, cl = zip(*a["warp"])
            if len(fr) == 1:
                c = cl[0] + f - fr[0]
            elif f > fr[-1]:
                c = cl[-1] + (f - fr[-1]) * a["loop"]
            else:
                c = float(np.interp(f, fr, cl))
            if a["loop"]:
                c %= len(CLIPS[a["what"] + "/q"]) - 1
            loc, hip = clip_local(a["what"], c)
        else:
            loc, hip = pose_local(a["what"])
        if a["over"]:
            o, _ = pose_local(a["over"])
            for s in a["over"]:
                b = SHORT[s]
                loc[b] = o[b]
        if a["tilt"]:
            fr = [w[0] for w in a["tilt"]]
            x = [float(np.interp(f, fr, [w[1][i] for w in a["tilt"]])) for i in range(3)]
            T = R3(*x).to_quaternion()
            loc = {**loc, "root": T @ loc["root"]}
        if a["jitter"]:
            j = a["jitter"]
            n = lambda k: math.sin(f * 2.9 + k) * .6 + math.sin(f * 1.7 + 2 * k) * .5
            for k, b in enumerate(("spine", "head", "upper_arm.R", "upper_arm.L", "forearm.R")):
                loc[b] = loc[b] @ R3(j * n(k), j * .5 * n(k + 9), j * .7 * n(k + 4)).to_quaternion()
        return loc, hip

    def _low(self, loc):
        """Lowest sole corner with the hip pivot at its rest height."""
        c, z = Vector((0, 0, HIP)), []
        for s in "LR":
            Q, p = loc["root"], c + loc["root"] @ (self.head["thigh." + s] - c)
            for b, n in (("thigh.", "shin."), ("shin.", "foot."), ("foot.", None)):
                Q = Q @ loc[b + s]
                if n:
                    p = p + Q @ (self.head[n + s] - self.head[b + s])
            for y in (-4 * S, 2 * S):
                z.append((p + Q @ Vector((0, y, -2 * S))).z)
        return min(z)

    def bake(self):
        acts = sorted(self.acts, key=lambda a: a["f"])
        F = list(range(1, self.end + 1))
        locs, offs, lows, air = [], [], [], []
        for f in F:
            i = max([k for k, a in enumerate(acts) if a["f"] <= f] or [0])
            loc, hip = self._one(acts[i], f)
            w = 1.
            if i and f < acts[i]["f"] + acts[i]["blend"]:
                t = (f - acts[i]["f"] + 1) / (acts[i]["blend"] + 1)
                w = t * t * (3 - 2 * t)
                l0, h0 = self._one(acts[i - 1], f)
                loc = {b: l0[b].slerp(loc[b], w) for b in BODY}
                hip = h0.lerp(hip, w)
            locs.append(loc), offs.append(hip), lows.append(self._low(loc))
            g = float(acts[i]["air"])
            air.append(g * w + (1 - w) * float(acts[i - 1]["air"]) if i else g)
        c, rows = Vector((0, 0, HIP)), {b: [] for b in BODY}
        root = []
        self.locs, self.offs = locs, []
        for loc, hip, low, a in zip(locs, offs, lows, air):
            o = c - loc["root"] @ c + hip
            grounded = -low
            o.z = (c - loc["root"] @ c).z + grounded * (1 - a) + a * max(hip.z, grounded)
            self.offs.append(o)
            root.append(self.rest["root"].inverted() @ o)
            for b in BODY:
                q = self.rest[b].inverted() @ loc[b] @ self.rest[b]
                if rows[b] and q.dot(rows[b][-1]) < 0:
                    q.negate()
                rows[b].append(q)
        arm = self.arm
        for b in BODY:
            self.curves(arm, f'pose.bones["{b}"].rotation_quaternion', F, rows[b])
        self.curves(arm, 'pose.bones["root"].location', F, root)
        # path: monotone curves, so nobody overshoots a stop
        ks = sorted(self.keys, key=lambda k: k["f"])
        fr = [k["f"] for k in ks]
        P = np.array([(*k["pos"], k["z"], k["yaw"]) for k in ks], float)
        E = np.clip(F, fr[0], fr[-1])
        path = np.column_stack([PchipInterpolator(fr, P[:, i])(E) for i in range(4)])
        self.path = path
        self.curves(arm, "location", F, path[:, :3])
        arm.rotation_mode = "XYZ"
        self.curve(arm, "rotation_euler", 2, F, np.radians(path[:, 3]))
        self._cloth(F, locs, path)

    def pos(self, f):
        i = min(max(f, 1), self.end) - 1
        k = int(i)
        return Vector((self.path[k] * (1 - i + k) + self.path[min(k + 1, self.end - 1)] * (i - k))[:3])

    def point(self, bone, p, f):
        """World position of an armature-space point carried by a bone."""
        i = min(max(f, 1), self.end) - 1
        k, j = int(i), min(int(i) + 1, self.end - 1)
        t = i - k
        x, b = Vector(p), bone
        while b:
            q = self.locs[k][b]
            q = q.slerp(self.locs[j][b], t) if t else q
            if b == "root":
                x = q @ x + self.offs[k].lerp(self.offs[j], t)
            else:
                x = self.head[b] + q @ (x - self.head[b])
            b = PARENT.get(b)
        yaw = math.radians(self.path[k, 3] * (1 - t) + self.path[j, 3] * t)
        return Matrix.Rotation(yaw, 3, "Z") @ x + self.pos(f)

    def _cloth(self, F, locs, path):
        """Springy cape and coat driven by speed, turns and wind."""
        out = {b: [] for b in ("cape.01", "cape.02", "cape.03", "skirt.L", "skirt.R")}
        conj = lambda b, x: self.rest[b].inverted() @ R3(*x).to_quaternion() @ self.rest[b]
        body = [l["root"] @ l["spine"] for l in locs]
        a, v, side, vs = 8., 0., 0., 0.
        for i, f in enumerate(F):
            j = max(i - 1, 0)
            vel = Vector((path[i] - path[j])[:3]) * 24
            if vel.length > 25:
                vel = vel.normalized() * 25
            y = math.radians(path[i, 3])
            head = Matrix.Rotation(y, 3, "Z") @ body[i].to_matrix()
            fwd, up = vel.dot(head @ Vector((0, -1, 0))), vel.z
            lean = math.degrees(math.asin(max(-1, min(1, -(body[i] @ Vector((0, 0, 1))).y))))
            spin = math.degrees((body[j].inverted() @ body[i]).to_euler().z) + path[i, 3] - path[j, 3]
            gust = 5 * math.sin(f * .21) + 3 * math.sin(f * .47 + 1)
            goal = 10 + gust + 7 * fwd - 5 * up + abs(spin) * 1.6 + max(0, -lean) * .9 - max(0, lean) * .35
            v = v * .74 + (max(-4, min(115, goal)) - a) * .13
            a = max(-3, a + v)
            vs = vs * .75 + (max(-40, min(40, -2 * spin)) - side) * .15
            side += vs
            lag = math.sin(f * .33) * 4
            out["cape.01"].append(conj("cape.01", (a * .42, side * .3, 0)))
            out["cape.02"].append(conj("cape.02", (a * .3 + lag, side * .4, 0)))
            out["cape.03"].append(conj("cape.03", (a * .22 + lag * 1.6, side * .4, 0)))
            for s in "LR":
                leg = locs[i]["spine"].inverted() @ locs[i]["thigh." + s]
                t = math.degrees(math.atan2((leg @ Vector((0, 0, -1))).y, -(leg @ Vector((0, 0, -1))).z))
                t = max(-95, min(60, t))
                out["skirt." + s].append(conj("skirt." + s, (t * (.75 if t < 0 else .35) + a * .08, 0, 0)))
        for b, q in out.items():
            self.curves(self.arm, f'pose.bones["{b}"].rotation_quaternion', F, q)
