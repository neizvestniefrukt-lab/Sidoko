"""Hooded frost mage: voxel character built entirely in code with Blender.

Units: 1 "px" = 1/16 m, the figure is about 2 m tall and faces -Y.
    python build.py                     # frost_mage.blend + .glb + atlas
    python build.py --render            # + renders (Cycles)
    blender -b -P build.py -- --render  # the same from a Blender install
"""
import argparse
import math
import os
import random
import sys

import bpy
import numpy as np
from mathutils import Matrix, Vector

HERE = os.path.dirname(os.path.abspath(__file__))
S = 1 / 16
ATLAS = 128

# ------------------------------------------------------------------ palette
TEAL = ["0e8ea6", "0b7a96", "149cb0", "09688a", "0c84a0"]
TEAL_D = ["0b5a82", "0a4a78", "0d5480"]
NAVY = ["103a72", "0e3064", "12427c"]
INK = ["14213f", "121c36", "172747"]
BLUE = ["1560c0", "104cae", "1a6acc"]
CAPE = ["0f4a98", "0c3f8a", "1153a2", "0e4592"]
WHITE = ["dcd6ea", "d2cce2", "e4dff0"]
GREY = ["a29fb8", "9592ab", "adaac2"]
SLATE = ["77748c", "6c6980", "827f97"]
SKIN = ["a6a8c2", "9da0bb", "adafc8"]
DUSK = ["3a3152", "322a48", "42385c"]
PANTS = ["221d33", "1c182b", "2a243e"]
MAUVE = ["8b7488"]


def pick(pal, *key):
    return random.Random(repr(key)).choice(pal)


# ------------------------------------------------------------- mesh builder
class Part:
    """Collects quads for one object; every quad owns one texel of the atlas."""
    all = []

    def __init__(self, name):
        self.name, self.v, self.f = name, [], []
        self.col, self.uvkey, self.mat, self.w = [], [], [], []
        self.n = 0
        Part.all.append(self)

    def vert(self, p, w):
        self.v.append(Vector(p) * S)
        self.w.append(w if isinstance(w, dict) else {w: 1.0})
        return len(self.v) - 1

    def quad(self, idx, color, group, u, v, mat=0):
        self.f.append(idx)
        self.col.append(color)
        self.uvkey.append((group, u, v))
        self.mat.append(mat)

    def vox(self, x, y, z, color, bone, solid=None, mat=None):
        """Voxel grid between coordinate lines x, y, z (z upwards).
        color(side, c, d, r): c column from -X, d depth from the front,
        r row from the top. Only exposed faces are created."""
        self.n += 1
        nx, ny, nz = len(x) - 1, len(y) - 1, len(z) - 1
        solid = solid or (lambda c, d, r: True)
        occ = {(c, d, k) for c in range(nx) for d in range(ny)
               for k in range(nz) if solid(c, d, nz - 1 - k)}
        ids = {}

        def vid(a, b, k):
            if (a, b, k) not in ids:
                ids[a, b, k] = self.vert((x[a], y[b], z[k]), bone)
            return ids[a, b, k]

        sides = {
            "F": ((0, -1, 0), [(0, 0, 0), (1, 0, 0), (1, 0, 1), (0, 0, 1)]),
            "B": ((0, 1, 0), [(1, 1, 0), (0, 1, 0), (0, 1, 1), (1, 1, 1)]),
            "R": ((-1, 0, 0), [(0, 1, 0), (0, 0, 0), (0, 0, 1), (0, 1, 1)]),
            "L": ((1, 0, 0), [(1, 0, 0), (1, 1, 0), (1, 1, 1), (1, 0, 1)]),
            "T": ((0, 0, 1), [(0, 0, 1), (1, 0, 1), (1, 1, 1), (0, 1, 1)]),
            "D": ((0, 0, -1), [(0, 1, 0), (1, 1, 0), (1, 0, 0), (0, 0, 0)]),
        }
        for c, d, k in sorted(occ):
            for s, (n, cs) in sides.items():
                if (c + n[0], d + n[1], k + n[2]) in occ:
                    continue
                r = nz - 1 - k
                u, v, lay = {"F": (c, k, d), "B": (nx - 1 - c, k, d),
                             "R": (ny - 1 - d, k, c), "L": (d, k, c),
                             "T": (c, d, k), "D": (c, ny - 1 - d, k)}[s]
                self.quad([vid(c + a, d + b, k + e) for a, b, e in cs],
                          color(s, c, d, r), (self.n, s, lay), u, v,
                          mat(s, c, d, r) if mat else 0)

    def box(self, lo, hi, n, color, bone, **kw):
        self.vox(*[np.linspace(lo[a], hi[a], n[a] + 1) for a in range(3)],
                 color, bone, **kw)

    def sheet(self, P, thick, color, weight, mat=None):
        """Cloth: P[row][col] outer points (row 0 on top), extruded inwards."""
        self.n += 1
        nr, nc = len(P) - 1, len(P[0]) - 1
        P = [[Vector(p) for p in row] for row in P]
        out, inn = {}, {}
        for r in range(nr + 1):
            for c in range(nc + 1):
                du = P[r][min(c + 1, nc)] - P[r][max(c - 1, 0)]
                dv = P[min(r + 1, nr)][c] - P[max(r - 1, 0)][c]
                nrm = dv.cross(du).normalized()   # points outwards
                out[r, c] = self.vert(P[r][c], weight(r, c))
                inn[r, c] = self.vert(P[r][c] - nrm * thick, weight(r, c))
        for r in range(nr):
            for c in range(nc):
                q = [(r + 1, c), (r + 1, c + 1), (r, c + 1), (r, c)]
                m = mat(r, c) if mat else 0
                self.quad([out[i] for i in q], color("O", r, c),
                          (self.n, "O"), c, nr - 1 - r, m)
                self.quad([inn[i] for i in reversed(q)], color("I", r, c),
                          (self.n, "I"), nc - 1 - c, nr - 1 - r)

        def rim(a, b, r, c, tag, u):
            self.quad([out[b], out[a], inn[a], inn[b]], color("O", r, c),
                      (self.n, tag), u, 0)
        for c in range(nc):
            rim((nr, c), (nr, c + 1), nr - 1, c, "eb", c)
            rim((0, c + 1), (0, c), 0, c, "et", c)
        for r in range(nr):
            rim((r, 0), (r + 1, 0), r, 0, "el", r)
            rim((r + 1, nc), (r, nc), r, nc - 1, "er", r)


def pack_atlas():
    """Shelf-packs the texel groups of all parts, returns pixels and offsets."""
    size = {}
    for p in Part.all:
        for g, u, v in p.uvkey:
            a, b = size.get((p.name, g), (0, 0))
            size[p.name, g] = (max(a, u + 1), max(b, v + 1))
    pos, x, y, h = {}, 0, 0, 0
    for key, (w, t) in sorted(size.items(), key=lambda e: (-e[1][1], repr(e[0]))):
        if x + w > ATLAS:
            x, y, h = 0, y + h, 0
        pos[key] = (x, y)
        x, h = x + w, max(h, t)
    assert y + h <= ATLAS, "atlas overflow"
    px = np.zeros((ATLAS, ATLAS, 4), np.float32)
    px[..., 3] = 1
    for p in Part.all:
        for col, (g, u, v) in zip(p.col, p.uvkey):
            ox, oy = pos[p.name, g]
            px[oy + v, ox + u, :3] = [int(col[i:i + 2], 16) / 255 for i in (0, 2, 4)]
    return px, pos


# ---------------------------------------------------------------- character
def build_head():
    p = Part("Head")

    def face(s, c, d, r):
        if d == 0 and r in (4, 5) and c in (0, 1, 2, 5, 6, 7) and s != "F":
            return "0d1430"
        if s == "F" and d == 1:
            return "0b1230"
        if s == "F":
            return pick(SKIN if r < 7 else SKIN[1:2] + GREY, "f", c, r)
        return pick(INK, "h", c, d, r)
    p.box((-4, -4, 24), (4, 4, 32), (8, 8, 8), face, "head",
          solid=lambda c, d, r: not (d == 0 and r in (4, 5) and c in (1, 2, 5, 6)))

    # hood shell, open in front
    def hood_solid(c, d, r):
        if d == 0:
            return r < 3 or (r == 3 and c in (0, 1, 6, 7)) or c in (0, 7)
        return c in (0, 7) or d == 7 or r == 0

    def hood(s, c, d, r):
        if s == "F":
            return pick(["TTTTTTTD", "TTNNNNTT", "TDNNNNDT", "NNNNNNNN"][r][c]
                        == "T" and TEAL or NAVY, "hf", c, r) if r < 4 else pick(NAVY, c, r)
        a = c if s in "BT" else d
        if s == "D" or (s in "LR" and c not in (0, 7)):
            return pick(INK, c, d, r)
        if s == "T":
            return pick(TEAL + TEAL[:1] + TEAL_D[:1], "ht", c, d)
        edge = random.Random(f"{s}{a}").choice([5, 6, 6])
        if r >= edge:
            return pick(NAVY + TEAL_D, s, a, r)
        streak = random.Random(f"{s}{a}{r // 2}").random()
        return pick(TEAL_D if streak < .28 else TEAL, s, a, r)
    H = 1.13
    ztop = 32.6
    p.box((-4.52, -4.5, ztop - 8 * H), (4.52, 4.55, ztop), (8, 8, 8), hood, "head",
          solid=hood_solid)

    # raised hem of the hood at the back and the sides
    def hem_solid(c, d, r):
        if not (c in (0, 7) or d == 4):
            return False
        return r == 0 and d > 1 or r == 1 and (c > 3 and d == 4 or c == 7 and d > 2)
    p.box((-4.85, -.8, 22.95), (4.85, 4.88, 24.95), (8, 5, 2),
          lambda s, c, d, r: pick(NAVY + TEAL_D, "hem", s, c, d, r), "head",
          solid=hem_solid)

    # white trim framing the face
    zr = [ztop - H * i for i in range(9)]
    white = lambda s, c, d, r: pick(WHITE, "trim", s, c, r)
    p.box((-2.26, -4.95, zr[3]), (2.26, -4.2, zr[2]), (4, 1, 1), white, "head")
    for sx in (-1, 1):
        lo, hi = sorted((sx * 3.41, sx * 2.24))
        p.box((lo, -4.88, zr[4] - .02), (hi, -4.2, zr[3] + .02), (1, 1, 1), white, "head")
        lo, hi = sorted((sx * 4.95, sx * 3.45))
        p.box((lo, -5.0, 23.25), (hi, -3.6, zr[4]), (1, 1, 5),
              lambda s, c, d, r: pick(GREY if r == 4 else WHITE, "post", s, sx, r), "head")

    # jaw and nose
    p.box((-3, -4.02, 22.7), (3, -3, 24.3), (6, 1, 2),
          lambda s, c, d, r: pick(SKIN[1:2] + GREY, "jaw", s, c, r), "head",
          solid=lambda c, d, r: r == 0 or c in (1, 2, 3, 4))
    p.box((-1.25, -4.6, 22.2), (1.25, -3.9, 25.7), (2, 1, 3),
          lambda s, c, d, r: pick(GREY, "nb", c, r), "head")
    p.box((-.9, -6.05, 21.5), (.9, -4.3, 26.1), (2, 2, 4),
          lambda s, c, d, r: SLATE[2] if (s, c, r) == ("F", 0, 1)
          else pick([SKIN[0], SKIN[0], SKIN[1]], "n", s, c, d, r), "head")
    p.box((-.72, -5.8, 20.6), (.72, -4.5, 21.6), (1, 1, 1),
          lambda s, c, d, r: WHITE[1], "head")


def build_body():
    p = Part("Body")

    def shirt(s, c, d, r):
        if s == "F":
            if c == 3:
                return pick(INK if r < 2 else BLUE, "s", r)
            return pick(INK if r < 1 else BLUE[1:2] + ["1a4590"], "s2", r)
        return pick(INK, s, c, d, r)
    p.box((-4, -2, 12), (4, 2, 24), (8, 4, 12), shirt, "spine")
    # collar / neck
    p.box((-3, -2.3, 23.3), (3, 2.3, 24.6), (6, 4, 1),
          lambda s, c, d, r: pick(INK, "col", s, c, d), "spine")

    # coat, open in the middle
    def coat(s, c, d, r):
        a = c if s in "FB" else d
        light = random.Random(f"coat{s}{a}{r // 4}").random()
        if s == "F" and c in (2, 5) and r == 1:
            return pick(GREY, c)
        if s in "TD":
            return pick(TEAL_D, c, d)
        return pick(TEAL if light < .3 else TEAL_D if light < .65 else NAVY, "coat", s, a, r)
    p.box((-4.35, -2.4, 13.9), (4.35, 2.35, 24.1), (8, 4, 10), coat, "spine",
          solid=lambda c, d, r: (d > 0 or c in (0, 1, 6, 7) or (c in (2, 5) and r < 2))
          and (c in (0, 7) or d in (0, 3)))
    trim = lambda s, c, d, r: pick(WHITE if (r % 5) < 4 else GREY, "vt", s, r)
    p.box((-2.1, -2.72, 13.6), (-1.15, -1.9, 22.3), (1, 1, 9), trim, "spine")
    p.box((1.15, -2.98, 11.9), (2.1, -1.9, 22), (1, 1, 10), trim, "spine")
    p.box((-1.2, -2.5, 15), (1.2, -1.9, 16.05), (2, 1, 1),
          lambda s, c, d, r: pick(WHITE + GREY, "bar", s, c), "spine")
    p.box((-3.1, -2.6, 13.7), (-2.05, -2, 15), (1, 1, 1),
          lambda s, c, d, r: GREY[0], "spine")
    # belt and buckle
    p.box((-4.6, -2.65, 12.1), (4.6, 2.6, 13.75), (8, 4, 1),
          lambda s, c, d, r: pick(DUSK + ["4a4252"], "belt", s, c, d), "spine")
    p.box((-1.75, -2.92, 11.85), (1.3, -2.3, 14), (3, 1, 3),
          lambda s, c, d, r: PANTS[0] if (c, r) == (1, 1) and s == "F"
          else pick(SLATE[2:] + GREY, "bk", s, c, r), "spine")
    # hips
    p.box((-4.05, -2.05, 10.9), (4.05, 2.05, 12.4), (8, 4, 1),
          lambda s, c, d, r: pick(PANTS, "hip", s, c, d), "spine")


def build_limbs():
    for side, sx in (("R", -1), ("L", 1)):
        p = Part("Arm." + side)
        ua, fa = "upper_arm." + side, "forearm." + side
        X = lambda a, b: tuple(sorted((sx * a, sx * b)))

        def ring(r0, r1, z0, z1, n, col, bone, solid=None):
            """Box around the arm axis; r0 = reach inwards, r1 = outwards."""
            x = X(6 - r0, 6 + r1)
            p.box((x[0], -r1, z0), (x[1], r1, z1), n, col, bone, solid=solid)
        outer = lambda c, n=4: c == (n - 1 if sx > 0 else 0)

        def sleeve(s, c, d, r):
            return pick(INK + NAVY + (TEAL_D[:1] if r > 1 else []), side, s, c, d, r)
        ring(2, 2, 16.5, 24, (4, 4, 7), sleeve, ua)
        ring(2.2, 2.25, 18.6, 19.7, (4, 4, 1),
             lambda s, c, d, r: pick(INK + NAVY + TEAL_D[:1], side, "e", s, c, d), ua)

        # pauldron: teal lower plate, pale cap above, notch showing the plate
        def low(s, c, d, r):
            corner = (outer(c, 5) and s in "FB") or (s in "LR" and d in (0, 4))
            if s in "TD":
                return pick(NAVY, c, d)
            if corner:
                return pick(WHITE[1:2] + GREY, side, s, r)
            if r == 1 and (c if s in "FB" else d) == 2:
                return MAUVE[0]
            return pick(TEAL if r < 3 else TEAL[1:] + TEAL_D, side, "p", s, c, d, r)
        ring(2.35, 2.75, 19.9, 24.2, (5, 5, 4), low, ua)

        def cap(s, c, d, r):
            if s == "T" or r == 0:
                return pick(WHITE + GREY[2:], side, "c", s, c, d)
            return pick(GREY[1:2] + SLATE, side, "c2", s, c, d, r)
        ring(2.5, 3.05, 22.0, 24.75, (5, 5, 3), cap, ua,
             solid=lambda c, d, r: r < 2 or outer(c, 5) and d in (0, 1, 3, 4)
             or d in (0, 4) and c in ((3, 4) if sx > 0 else (0, 1)))

        # forearm, cuff, glove
        ring(2.12, 2.3, 15.8, 18.1, (4, 4, 2),
             lambda s, c, d, r: pick(DUSK + INK[2:], side, "f", s, c, d, r), fa)
        ring(2.5, 2.65, 14.2, 16.5, (4, 4, 2),
             lambda s, c, d, r: pick(WHITE if r else GREY + SLATE, side, "k", s, c, d, r), fa)
        inner = lambda c: (c < 2) if sx > 0 else (c >= 2)

        def glove(s, c, d, r):
            return pick(DUSK + PANTS[2:], side, "g", s, c, d, r)
        ring(2.2, 2.35, 11.6, 14.5, (4, 4, 3), glove, fa,
             solid=lambda c, d, r: not (r > 0 and d == 0 and c == (1 if sx > 0 else 2)))

        p = Part("Leg." + side)
        th, sh, ft = "thigh." + side, "shin." + side, "foot." + side

        def leg(r, z0, z1, n, col, bone, front=0):
            p.box((sx * 2 - r, -r - front, z0), (sx * 2 + r, r, z1), n, col, bone)
        pants = lambda t: lambda s, c, d, r: pick(PANTS, side, t, s, c, d, r)

        def band(pal, t):
            return lambda s, c, d, r: pick(pal if s in "FBLR" and
                                           (c if s in "FB" else d) in (1, 2) else DUSK,
                                           side, t, s, c, d, r)
        leg(1.98, 5.6, 12, (4, 4, 6), pants("t"), th)
        leg(1.96, 1.5, 6.6, (4, 4, 4), pants("s"), sh)
        leg(2.24, 4.7, 6.2, (4, 4, 1), band(["4d485c", "464154"], "kn"), sh)
        leg(2.26, 2.5, 4.0, (4, 4, 1), band(SLATE[:2] + ["5b566b"], "sh"), sh)
        leg(2.45, 1.15, 2.7, (4, 4, 1), band(["5b5566", "524c5d"], "bo"), ft, .15)
        leg(2.62, 0, 1.3, (4, 4, 1),
            lambda s, c, d, r: pick(DUSK + ["4a4351"], side, "so", s, c), ft, .2)


def lerp(a, b, t):
    return a + (b - a) * t


def build_cloth():
    # cape: 9 x 19 texels, hangs from the collar and flares, pointed hem
    p = Part("Cape")
    nr, nc = 19, 9
    emblem = {(3, 4), (4, 3), (4, 4), (4, 5), (5, 4), (6, 3), (6, 4), (6, 5)} \
        | {(r, 4) for r in range(7, 13)}

    def pt(r, c):
        v, u = r / nr, 1 - 2 * c / nc     # seen from behind, column 0 is +X
        flare = max(0, v - .3) / .7
        half = 4.0 + 2.6 * flare ** 1.3
        drop = lerp(18.2, 20.3 - 0.5 * abs(u), min(1, 1.25 - 1.25 * abs(u)))
        fold = .28 * flare * math.cos(c * math.pi)
        y = 2.75 + .35 * min(1, v * 6) + 3.1 * flare ** 1.4 - .7 * abs(u) ** 2 * (.3 + flare) + fold
        return u * half, y, 24.3 - drop * v

    def col(s, r, c):
        if r == nr - 1:
            return pick(WHITE, s, "hem", c)
        if s == "I":
            return pick(["16356c", "143060"], r, c)
        if (r, c) in emblem:
            return WHITE[2] if r != 12 and r != 7 else GREY[2]
        if r == 0:
            return pick(TEAL_D, c)
        if r == nr - 2:
            return pick(TEAL_D + NAVY, "h2", c)
        if c in (0, 8) or (c in (1, 7) and r > 9):
            return pick(TEAL[3:] + TEAL_D, "ce", c, r // 2)
        return pick(CAPE + (NAVY if (r + c) % 3 == 0 else []), "cp", r, c)

    def wt(r, c):
        t = r / nr * 3
        names = ["spine", "cape.01", "cape.02", "cape.03"]
        i = min(2, int(t))
        return {names[i]: 1 - (t - i), names[i + 1]: t - i}
    p.sheet([[pt(r, c) for c in range(nc + 1)] for r in range(nr + 1)], .3, col, wt,
            mat=lambda r, c: 2 if (r, c) in emblem else 0)

    # coat skirts: front flap, corner, side, tucked behind the cape
    for side, sx in (("R", -1), ("L", 1)):
        p = Part("Skirt." + side)
        n_f, n_s, nr = 4, 6, 7

        def path(v, a):
            """a: 0..1 front part, 1..2 side part."""
            e = v ** 1.1
            p0 = Vector((lerp(1.0, 3.3, e), lerp(-2.45, -4.1, e)))
            p1 = Vector((lerp(4.45, 6.3, e), lerp(-2.45, -3.9, e)))
            p2 = Vector((lerp(4.35, 6.9, e), lerp(2.5, 5.2, e)))
            q = p0.lerp(p1, a) if a <= 1 else p1.lerp(p2, a - 1)
            drop = 6.4 if a <= 1 else lerp(6.4, 7.8, a - 1)
            return Vector((sx * q.x, q.y, 12.5 - drop * v))
        cols = [i / n_f for i in range(n_f)] + [1 + i / n_s for i in range(n_s + 1)]

        def fold(r, i):
            w = path(r / nr, cols[i])
            if i > n_f:
                w.x += sx * .16 * (r / nr) * (-1) ** i
            return w
        grid = [[fold(r, i) for i in range(len(cols))] for r in range(nr + 1)]
        idx = lambda c: c
        if sx > 0:                       # keep columns running left to right
            pass
        else:
            grid = [row[::-1] for row in grid]
            idx = lambda c: n_f + n_s - 1 - c

        def col(s, r, c, idx=idx, side=side):
            i = idx(c)
            if r == nr - 1 or i == 0:
                return pick(WHITE if r != 1 else GREY, side, s, r, i)
            if s == "I":
                return pick(["16356c", "143060"], r, i)
            if i == 1 and r == nr - 2:
                return pick(TEAL_D, side, r)
            if i < n_f + 2:
                return pick(TEAL[3:] + TEAL_D + NAVY[2:], side, r, i)
            return pick(BLUE[1:2] + CAPE + TEAL_D[:1], side, i, r // 2)
        name = "skirt." + side
        p.sheet(grid, .3, col, lambda r, c, name=name: {
            "spine": 1 - min(1, r / 3), name: min(1, r / 3)})


def build_face():
    """Eyes, lids and brows; returns shape key targets as vertex offsets."""
    p = Part("Face")
    keys = {k: {} for k in ("Relaxed", "Angry", "Blank")}

    def prism(x0, x1, y0, y1, zi0, zi1, zo0, zo1):
        """8 corners, x0/zi = inner end (nose side), x1/zo = outer end."""
        return [(x0, y0, zi0), (x1, y0, zo0), (x1, y0, zo1), (x0, y0, zi1),
                (x0, y1, zi0), (x1, y1, zo0), (x1, y1, zo1), (x0, y1, zi1)]

    def add(sx, base, color, mat, tag, **shapes):
        flip = lambda q: [(sx * a, b, c) for a, b, c in q]
        i0 = len(p.v)
        for q in flip(base):
            p.vert(q, "head")
        for k, q in shapes.items():
            for i, co in enumerate(flip(q)):
                keys[k][i0 + i] = Vector(co) * S
        p.n += 1
        for n, f in enumerate([(0, 1, 2, 3), (5, 4, 7, 6), (4, 0, 3, 7),
                               (1, 5, 6, 2), (3, 2, 6, 7), (4, 5, 1, 0)]):
            f = [i0 + i for i in f]
            p.quad(f if sx > 0 else f[::-1], color, (p.n, tag), n, 0, mat)

    for sx in (-1, 1):
        hide = prism(1.4, 1.9, -2.6, -2.5, 26.3, 26.4, 26.3, 26.4)
        add(sx, prism(1.35, 2.15, -3.72, -3.2, 26.2, 27.05, 26.2, 27.05),
            "35c8ff", 1, "pupil",
            Relaxed=prism(1.7, 2.35, -3.72, -3.2, 26.02, 26.5, 26.02, 26.5),
            Angry=prism(1.3, 2.3, -3.72, -3.2, 26.1, 26.42, 26.3, 26.68),
            Blank=hide)
        add(sx, prism(1.0, 3.0, -3.93, -3.1, 28.1, 28.6, 28.1, 28.6),
            SKIN[1], 0, "lid",
            Relaxed=prism(1.0, 3.0, -3.93, -3.1, 27.35, 28.6, 27.95, 28.6),
            Angry=prism(1.0, 3.0, -3.93, -3.1, 26.85, 28.6, 27.75, 28.6),
            Blank=prism(1.0, 3.0, -3.93, -3.1, 27.1, 28.6, 27.1, 28.6))
        add(sx, prism(.9, 3.05, -3.9, -3.2, 28.2, 28.7, 28.2, 28.7),
            SKIN[2], 0, "brow",
            Angry=prism(.75, 3.2, -4.45, -3.6, 26.75, 27.4, 27.65, 28.4))
    return keys


# -------------------------------------------------------------- scene set-up
def make_materials(px):
    img = bpy.data.images.new("frost_mage_atlas", ATLAS, ATLAS)
    img.pixels.foreach_set(px.ravel())
    img.filepath_raw = os.path.join(HERE, "frost_mage_atlas.png")
    img.file_format = "PNG"
    img.save()
    img.pack()
    mats = []
    for name, emit in (("Mage_Pixels", 0), ("Mage_Eyes", 5), ("Mage_Emblem", .6), ("Mage_Edge", 1)):
        m = bpy.data.materials.new(name)
        m.use_nodes = True
        nt = m.node_tree
        b = next(n for n in nt.nodes if n.type == "BSDF_PRINCIPLED")
        b.inputs["Roughness"].default_value = .52
        if name == "Mage_Eyes":
            b.inputs["Base Color"].default_value = (.0, .12, .3, 1)
            b.inputs["Emission Color"].default_value = (.01, .2, 1, 1)
        else:
            t = nt.nodes.new("ShaderNodeTexImage")
            t.image, t.interpolation = img, "Closest"
            t.location = (-400, 200)
            nt.links.new(t.outputs[0], b.inputs["Base Color"])
            if name == "Mage_Emblem":
                b.inputs["Emission Color"].default_value = (.32, .42, 1, 1)
            if name == "Mage_Edge":
                edge_glow(nt, b)
        b.inputs["Emission Strength"].default_value = emit
        mats.append(m)
    return mats


def edge_glow(nt, bsdf, main=(.01, .4, 1), second=(.01, .12, 1), power=(8, 4)):
    """Glowing rim for the bevelled edges: cyan from the upper left, blue from
    the right. Edges sunk between other parts stay dark (ambient occlusion)."""
    def node(kind, **props):
        n = nt.nodes.new(kind)
        for k, v in props.items():
            setattr(n, k, v)
        return n

    def math_(op, a, b):
        n = node("ShaderNodeMath", operation=op)
        for sock, v in zip(n.inputs, (a, b)):
            if isinstance(v, (int, float)):
                sock.default_value = v
            else:
                nt.links.new(v, sock)
        return n.outputs[0]
    geo = node("ShaderNodeNewGeometry")
    ao = node("ShaderNodeAmbientOcclusion", samples=8)
    ao.inputs["Distance"].default_value = .22
    # the glow fades towards the boots, as if the light came from above
    xyz = node("ShaderNodeSeparateXYZ")
    nt.links.new(geo.outputs["Position"], xyz.inputs[0])
    fade = node("ShaderNodeMapRange", interpolation_type="SMOOTHSTEP")
    for k, v in (("From Min", .1), ("From Max", 1.5), ("To Min", .06), ("To Max", 1)):
        fade.inputs[k].default_value = v
    nt.links.new(xyz.outputs["Z"], fade.inputs["Value"])
    open_ = math_("MULTIPLY", math_("POWER", ao.outputs["AO"], 4), fade.outputs[0])

    def side(direction, lo, hi, color, strength):
        dot = node("ShaderNodeVectorMath", operation="DOT_PRODUCT")
        dot.inputs[1].default_value = Vector(direction).normalized()
        nt.links.new(geo.outputs["Normal"], dot.inputs[0])
        ramp = node("ShaderNodeMapRange", interpolation_type="SMOOTHSTEP")
        ramp.inputs["From Min"].default_value = lo
        ramp.inputs["From Max"].default_value = hi
        nt.links.new(dot.outputs["Value"], ramp.inputs["Value"])
        k = math_("MULTIPLY", math_("MULTIPLY", ramp.outputs[0], open_), strength)
        out = node("ShaderNodeVectorMath", operation="SCALE")
        out.inputs[0].default_value = color
        nt.links.new(k, out.inputs["Scale"])
        return out.outputs[0]
    add = node("ShaderNodeVectorMath", operation="ADD")
    nt.links.new(side((-.7, .1, .7), .15, .65, main, power[0]), add.inputs[0])
    nt.links.new(side((.9, .3, .2), .3, .8, second, power[1]), add.inputs[1])
    nt.links.new(add.outputs[0], bsdf.inputs["Emission Color"])


def sparks(coll, arm, mat):
    """Small glowing cubes drifting around the figure."""
    rnd = random.Random(11)
    vs, fs = [], []
    for _ in range(20):
        a = rnd.uniform(0, 2 * math.pi)
        d, z, e = rnd.uniform(8.5, 13), rnd.uniform(1.5, 33), rnd.choice([.06, .08, .1, .15])
        o = Vector((d * math.cos(a), d * .8 * math.sin(a) + 1, z))
        i = len(vs)
        vs += [(o + Vector((x, y, w)) * e) * S for w in (-1, 1)
               for x, y in ((-1, -1), (1, -1), (1, 1), (-1, 1))]
        fs += [[i + j for j in q] for q in ((3, 2, 1, 0), (4, 5, 6, 7), (0, 1, 5, 4),
                                            (1, 2, 6, 5), (2, 3, 7, 6), (3, 0, 4, 7))]
    me = bpy.data.meshes.new("Sparks")
    me.from_pydata(vs, [], fs)
    me.materials.append(mat)
    ob = bpy.data.objects.new("Sparks", me)
    coll.objects.link(ob)
    ob.parent = arm


def make_objects(coll, mats, pos, arm):
    obs = {}
    for p in Part.all:
        me = bpy.data.meshes.new(p.name)
        me.from_pydata(p.v, [], p.f)
        uv = me.uv_layers.new(name="UVMap")
        for poly, (g, u, v), m in zip(me.polygons, p.uvkey, p.mat):
            ox, oy = pos[p.name, g]
            poly.material_index = m
            e = .08
            for li, (a, b) in zip(poly.loop_indices, ((e, e), (1 - e, e), (1 - e, 1 - e), (e, 1 - e))):
                uv.data[li].uv = ((ox + u + a) / ATLAS, (oy + v + b) / ATLAS)
        for m in mats:
            me.materials.append(m)
        me.validate()
        ob = bpy.data.objects.new(p.name, me)
        coll.objects.link(ob)
        for i, w in enumerate(p.w):
            for bone, val in w.items():
                if val > 0:
                    (ob.vertex_groups.get(bone) or ob.vertex_groups.new(name=bone)) \
                        .add([i], val, "REPLACE")
        ob.parent = arm
        if p.name != "Face":
            b = ob.modifiers.new("Bevel", "BEVEL")
            b.width, b.segments, b.limit_method = .085 * S, 2, "ANGLE"
            b.angle_limit = math.radians(50)
            b.material = 3              # Mage_Edge
        ob.modifiers.new("Armature", "ARMATURE").object = arm
        obs[p.name] = ob
    return obs


def make_armature(coll):
    data = bpy.data.armatures.new("MageRig")
    arm = bpy.data.objects.new("MageRig", data)
    coll.objects.link(arm)
    bpy.context.view_layer.objects.active = arm
    bpy.ops.object.mode_set(mode="EDIT")

    def bone(name, h, t, parent=None, connect=False):
        b = data.edit_bones.new(name)
        b.head, b.tail = Vector(h) * S, Vector(t) * S
        if parent:
            b.parent = data.edit_bones[parent]
            b.use_connect = connect
    bone("root", (0, 0, 0), (0, 4, 0))
    bone("spine", (0, 0, 12), (0, 0, 24), "root")
    bone("head", (0, 0, 24), (0, 0, 32), "spine", True)
    for s, x in (("L", 1), ("R", -1)):
        bone("upper_arm." + s, (x * 5.6, 0, 22.5), (x * 6, 0, 17.3), "spine")
        bone("forearm." + s, (x * 6, 0, 17.3), (x * 6, 0, 11.6), "upper_arm." + s, True)
        bone("hand." + s, (x * 6, 0, 12.9), (x * 6, -4, 12.9), "forearm." + s)
        bone("thigh." + s, (x * 2, 0, 12), (x * 2, 0, 6), "root")
        bone("shin." + s, (x * 2, 0, 6), (x * 2, 0, 2), "thigh." + s, True)
        bone("foot." + s, (x * 2, 0, 2), (x * 2, 0, 0), "shin." + s, True)
        bone("skirt." + s, (x * 3.5, 0, 12), (x * 5.5, 0, 6), "spine")
    bone("cape.01", (0, 2.8, 24), (0, 3.2, 17.5), "spine")
    bone("cape.02", (0, 3.2, 17.5), (0, 4.3, 11), "cape.01", True)
    bone("cape.03", (0, 4.3, 11), (0, 6, 4.2), "cape.02", True)
    bpy.ops.object.mode_set(mode="OBJECT")
    data.display_type = "STICK"
    arm.show_in_front = True
    return arm


def rot(arm, bone, x=0, y=0, z=0):
    """Rotate a bone around the character's axes (degrees), not its own."""
    pb = arm.pose.bones[bone]
    pb.rotation_mode = "QUATERNION"
    R = (Matrix.Rotation(math.radians(z), 3, "Z") @ Matrix.Rotation(math.radians(y), 3, "Y")
         @ Matrix.Rotation(math.radians(x), 3, "X"))
    B = pb.bone.matrix_local.to_3x3()
    pb.rotation_quaternion = (B.inverted() @ R @ B).to_quaternion()


def stance(arm):
    """Reference pose. Alt+R and Alt+G in pose mode return to the rest pose."""
    for s, x in (("L", 1), ("R", -1)):
        rot(arm, "upper_arm." + s, x=6 if x < 0 else -4, y=-10 * x)
        rot(arm, "forearm." + s, x=-10, y=2 * x)
        rot(arm, "thigh." + s, y=-18 * x, x=-8 if x < 0 else 5)
        rot(arm, "shin." + s, y=7 * x, x=3 if x < 0 else 0)
        rot(arm, "foot." + s, y=11 * x, x=5 if x < 0 else -5)
        rot(arm, "skirt." + s, y=-5 * x)
    rot(arm, "head", x=3, y=3)
    # lower the hips so that the soles rest on the ground
    bpy.context.view_layer.update()
    low = min((arm.pose.bones["foot." + s].tail.z for s in "LR"))
    r = arm.pose.bones["root"]
    r.location = r.bone.matrix_local.to_3x3().inverted() @ Vector((0, 0, -low + .01 * S))


def expression(face, name):
    for k in face.data.shape_keys.key_blocks[1:]:
        k.value = 1.0 if k.name == name else 0.0


def anger_marks(coll, arm):
    m = bpy.data.materials.new("Mage_AngerMarks")
    m.use_nodes = True
    b = next(n for n in m.node_tree.nodes if n.type == "BSDF_PRINCIPLED")
    b.inputs["Base Color"].default_value = (.05, .03, .4, 1)
    b.inputs["Emission Color"].default_value = (.12, .08, 1, 1)
    b.inputs["Emission Strength"].default_value = 1.6
    vs, fs = [], []
    for ang, r0, r1 in ((58, 1.0, 3.2), (24, 1.2, 3.1), (-14, 1.2, 2.9)):
        a = math.radians(ang)
        d, n = Vector((math.cos(a), 0, math.sin(a))), Vector((-math.sin(a), 0, math.cos(a)))
        i = len(vs)
        o = Vector((5.3, -3.5, 29.2))
        vs += [(o + d * r + n * w * k) * S for r, w in ((r0, .28), (r1, .6)) for k in (-1, 1)]
        fs.append((i, i + 2, i + 3, i + 1))
    me = bpy.data.meshes.new("AngerMarks")
    me.from_pydata(vs, [], fs)
    me.materials.append(m)
    ob = bpy.data.objects.new("AngerMarks", me)
    coll.objects.link(ob)
    ob.parent = arm
    ob.vertex_groups.new(name="head").add(range(len(vs)), 1, "REPLACE")
    ob.modifiers.new("Armature", "ARMATURE").object = arm
    ob.hide_render = True
    ob.hide_set(True)
    return ob


def aim(ob, target):
    ob.rotation_euler = (Vector(target) - ob.location).to_track_quat("-Z", "Y").to_euler()


def studio(coll, char):
    # floor sweeping up into a backdrop
    prof = [(-9, 0), (5, 0)] + [(5 + 4 * math.sin(a), 4 - 4 * math.cos(a))
                                for a in np.linspace(.1, math.pi / 2, 14)] + [(9, 14)]
    vs = [(x, y, z) for y, z in prof for x in (-22, 22)]
    me = bpy.data.meshes.new("Backdrop")
    me.from_pydata(vs, [], [(2 * i, 2 * i + 1, 2 * i + 3, 2 * i + 2) for i in range(len(prof) - 1)])
    me.shade_smooth()
    m = bpy.data.materials.new("Backdrop")
    m.use_nodes = True
    b = next(n for n in m.node_tree.nodes if n.type == "BSDF_PRINCIPLED")
    b.inputs["Base Color"].default_value = (.035, .04, .085, 1)
    b.inputs["Roughness"].default_value = .38
    me.materials.append(m)
    coll.objects.link(bpy.data.objects.new("Backdrop", me))

    def area(name, loc, target, size, power, color, only=None):
        L = bpy.data.lights.new(name, "AREA")
        L.size, L.energy, L.color = size, power, color
        ob = bpy.data.objects.new(name, L)
        coll.objects.link(ob)
        ob.location = loc
        aim(ob, target)
        if only:                        # rims must not flood the floor
            ob.light_linking.receiver_collection = only
    area("Key", (2.6, -5.5, 4.2), (0, 0, 1.1), 2.6, 330, (.7, .8, 1))
    area("Fill", (-4, -5, 1.2), (0, 0, 1), 4, 90, (.25, .42, 1))
    area("Rim_Blue", (-7, 3, 2.8), (0, 0, 1.1), 1.8, 470, (.02, .32, 1), char)
    area("Rim_Blue_R", (5, 2.8, 2.4), (0, 0, 1.1), 1.2, 230, (.03, .25, 1), char)
    area("Rim_Cyan_Top", (-.8, 3, 5.6), (0, 0, 1.7), 2, 200, (.04, .75, 1), char)
    area("Floor_Glow", (0, 3.5, 5), (0, 1.5, 0), 5, 230, (.35, .35, 1))
    w = bpy.data.worlds.new("Night")
    w.use_nodes = True
    bg = next(n for n in w.node_tree.nodes if n.type == "BACKGROUND")
    bg.inputs[0].default_value = (.05, .06, .16, 1)
    bg.inputs[1].default_value = .5
    return w


def camera(scene, name, loc, target, lens):
    c = bpy.data.cameras.new(name)
    c.lens = lens
    ob = bpy.data.objects.new(name, c)
    scene.collection.objects.link(ob)
    ob.location = loc
    aim(ob, target)
    scene.camera = ob
    return ob


def setup_render(sc, world, res, samples):
    sc.world = world
    sc.render.engine = "CYCLES"
    sc.cycles.samples = samples
    sc.cycles.use_denoising = True
    sc.render.resolution_x, sc.render.resolution_y = res
    sc.view_settings.view_transform = "Standard"
    # glow lives in the compositor, so F12 gives the same picture
    ng = bpy.data.node_groups.new("Glow_" + sc.name, "CompositorNodeTree")
    ng.interface.new_socket("Image", in_out="OUTPUT", socket_type="NodeSocketColor")
    rl = ng.nodes.new("CompositorNodeRLayers")
    rl.scene = sc
    last = rl.outputs["Image"]
    for i, (thr, strength, size, tint) in enumerate((
            (1.0, .5, .25, (.6, .85, 1, 1)), (1.0, 3.0, .8, (.08, .28, 1, 1)))):
        gl = ng.nodes.new("CompositorNodeGlare")
        gl.label, gl.location = ("Edge bloom", "Blue halo")[i], (300 + 250 * i, 0)
        for k, v in (("Type", "Bloom"), ("Threshold", thr), ("Strength", strength),
                     ("Size", size), ("Tint", tint)):
            gl.inputs[k].default_value = v
        ng.links.new(last, gl.inputs["Image"])
        last = gl.outputs["Image"]
    out = ng.nodes.new("NodeGroupOutput")
    out.location = (850, 0)
    ng.links.new(last, out.inputs[0])
    sc.compositing_node_group = ng


def compose_sheet(out):
    """Turnaround plus the three expressions, laid out like the reference."""
    def load(name, size=None):
        im = bpy.data.images.load(os.path.join(out, name + ".png"))
        if size:
            im.scale(size, size)
        w, h = im.size
        a = np.empty(w * h * 4, np.float32)
        im.pixels.foreach_get(a)
        return a.reshape(h, w, 4)[::-1].copy()
    sheet = load("turnaround")
    h, w = sheet.shape[:2]
    n = int(h * .285)
    for i, name in enumerate(("open", "angry", "blank")):
        y, x = int(h * (.04 + .317 * i)), w - n - int(h * .045)
        sheet[y:y + n, x:x + n] = load("face_" + name, n)
    im = bpy.data.images.new("sheet", w, h)
    im.pixels.foreach_set(sheet[::-1].ravel())
    im.filepath_raw, im.file_format = os.path.join(out, "sheet.png"), "PNG"
    im.save()


def main():
    argv = sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else sys.argv[1:]
    ap = argparse.ArgumentParser()
    ap.add_argument("--render", action="store_true")
    ap.add_argument("--only", default="", help="comma list: sheet,hero,face")
    ap.add_argument("--samples", type=int, default=128)
    ap.add_argument("--scale", type=int, default=100, help="render size, percent")
    ap.add_argument("--out", default=os.path.join(HERE, "renders"))
    a = ap.parse_args(argv)

    bpy.ops.wm.read_factory_settings(use_empty=True)
    sc = bpy.context.scene
    sc.name = "Mage"
    char = bpy.data.collections.new("FrostMage")
    stage = bpy.data.collections.new("Studio")
    sc.collection.children.link(char)
    sc.collection.children.link(stage)

    build_head()
    build_body()
    build_limbs()
    build_cloth()
    keys = build_face()
    px, pos = pack_atlas()
    mats = make_materials(px)
    arm = make_armature(char)
    obs = make_objects(char, mats, pos, arm)
    face = obs["Face"]
    face.shape_key_add(name="Basis")
    for k, moves in keys.items():
        sk = face.shape_key_add(name=k, from_mix=False)
        for i, co in moves.items():
            sk.data[i].co = co
    print("faces:", sum(len(o.data.polygons) for o in obs.values()))

    # game-ready export in the rest pose, without studio
    bpy.ops.object.select_all(action="DESELECT")
    for o in char.objects:
        o.select_set(True)
    bpy.ops.export_scene.gltf(filepath=os.path.join(HERE, "frost_mage.glb"),
                              use_selection=True, export_apply=False)

    marks = anger_marks(char, arm)
    sparks(char, arm, mats[1])
    stance(arm)
    expression(face, "Relaxed")
    world = studio(stage, char)
    setup_render(sc, world, (1080, 1350), a.samples)
    hero = camera(sc, "Cam_Hero", (-2.35, -5.6, .8), (0, 0, 1.04), 84)
    face_cam = camera(sc, "Cam_Face", (.95, -4.4, 1.62), (.04, -.1, 1.72), 172)
    sc.camera = hero

    # second scene: three linked instances of the same character
    sh = bpy.data.scenes.new("Turnaround")
    sh.collection.children.link(stage)
    setup_render(sh, world, (2508, 1412), a.samples)
    for name, x, ang in (("Front", -.66, 30), ("Side", .6, -72), ("Back", 1.68, 160)):
        e = bpy.data.objects.new("View_" + name, None)
        e.instance_type, e.instance_collection = "COLLECTION", char
        e.location, e.rotation_euler.z = (x, 0, 0), math.radians(ang)
        sh.collection.objects.link(e)
    camera(sh, "Cam_Sheet", (.95, -9.5, .9), (.95, 0, 1.03), 73)
    for s in (sc, sh):
        s.render.resolution_percentage = a.scale

    blend = os.path.join(HERE, "frost_mage.blend")
    bpy.ops.wm.save_as_mainfile(filepath=blend, compress=True)
    if not a.render:
        return

    only = [s for s in a.only.split(",") if s] or ["sheet", "hero", "face"]

    def shot(scene, cam, name):
        scene.camera = cam
        scene.render.filepath = os.path.join(a.out, name + ".png")
        bpy.ops.render.render(write_still=True, scene=scene.name)
    if "hero" in only:
        shot(sc, hero, "hero")
    if "sheet" in only:
        shot(sh, sh.camera, "turnaround")
    if "face" in only:
        sc.render.resolution_x = sc.render.resolution_y = 720
        rot(arm, "head", x=4, y=-13)
        for label, key in (("open", "Basis"), ("angry", "Angry"), ("blank", "Blank")):
            expression(face, key)
            marks.hide_render = key != "Angry"
            shot(sc, face_cam, "face_" + label)
    if len(only) == 3:
        compose_sheet(a.out)


if __name__ == "__main__":
    main()
