"""Voxel colosseum, built entirely in code with Blender.

1 unit = 1 m, the arena centre is the origin, the closed gate is at +Y and the
open gate with the hall behind it at -Y.
    python build.py                       # colosseum.blend
    python build.py --render              # + all shots
    python build.py --render --only hero --scale 50 --samples 24
"""
import argparse
import math
import os
import random
import sys

import bpy
import numpy as np
from mathutils import Vector

HERE = os.path.dirname(os.path.abspath(__file__))
rnd = random.Random(7)
N_BAYS = 36
DA = 2 * math.pi / N_BAYS

STONE = ["b3aec4", "a29db5", "938ea8", "bdb9cc", "a8a6bf", "8883a0"]
PALE = ["cbc6d8", "c0bbcf", "d3cfde"]
SHADE = ["6f6a88", "625d7b", "7a7592"]
BLUISH = ["8e9ccb", "7c8dc4", "9aa6cf"]
SEAT = ["2c4296", "3a56b6", "22337a", "4c6ccb", "314a9f", "5a6ba8", "6f83c0"]
CAPB = ["3c5fc4", "3354b4", "4a70d0"]
WOOD = ["6b4128", "5a3520", "7a4c2e"]
IRON = ["3a2c30", "2f2429", "453438"]
BLOCK, FLOOR, FIRE, CLOTH = range(4)


# ------------------------------------------------------------ block batches
def _template():
    """Chamfered unit box: signs of 24 vertices, faces, projection axes."""
    corner = [(x, y, z) for x in (-1, 1) for y in (-1, 1) for z in (-1, 1)]
    vid = lambda c, a: corner.index(tuple(c)) * 3 + a
    faces = []
    for a in range(3):                                    # sides
        b, c = [i for i in range(3) if i != a]
        for s in (-1, 1):
            f = []
            for sb, sc in ((-1, -1), (1, -1), (1, 1), (-1, 1)):
                p = [0, 0, 0]
                p[a], p[b], p[c] = s, sb, sc
                f.append(vid(p, a))
            faces.append((f, a, [s if i == a else 0 for i in range(3)]))
        for sb in (-1, 1):                                # edges along a
            for sc in (-1, 1):
                f = []
                for sa, ax in ((-1, b), (1, b), (1, c), (-1, c)):
                    p = [0, 0, 0]
                    p[a], p[b], p[c] = sa, sb, sc
                    f.append(vid(p, ax))
                faces.append((f, b, [0 if i == a else (sb if i == b else sc)
                                     for i in range(3)]))
    for p in corner:
        faces.append(([vid(p, 0), vid(p, 1), vid(p, 2)], 0, list(p)))
    sign = np.repeat(np.array(corner, float), 3, 0)
    inset = np.array([[0 if i == a else 1 for i in range(3)] for _ in corner
                      for a in range(3)], float)
    pos = sign * (1 - .2 * inset)
    loops, start, u, v, n = [], [], [], [], 0
    for f, ax, nrm in faces:
        q = [Vector(pos[i]) for i in f]
        if (q[1] - q[0]).cross(q[2] - q[0]).dot(Vector(nrm)) < 0:
            f = f[::-1]
        start.append(n)
        n += len(f)
        loops += f
        o = [i for i in range(3) if i != ax]
        u += [o[0]] * len(f)
        v += [o[1]] * len(f)
    return sign, inset, np.array(loops), np.array(start), np.array(u), np.array(v)


T_SIGN, T_INSET, T_LOOP, T_START, T_U, T_V = _template()


def srgb(h):
    return [int(h[i:i + 2], 16) / 255 for i in (0, 2, 4)]


class Blocks:
    def __init__(self, keep=None):
        self.c, self.s, self.r, self.col, self.m = [], [], [], [], []
        self.keep = keep

    def add(self, c, s, rot=0., color="b3aec4", mat=BLOCK, vary=.07):
        if self.keep and not self.keep(c):
            return
        k = 1 + rnd.uniform(-vary, vary)
        self.c.append(c)
        self.s.append(s)
        self.r.append(rot)
        self.col.append([min(1, x * k) for x in srgb(color)])
        self.m.append(mat)

    def mesh(self, name, mats, chamfer=.04):
        n = len(self.c)
        c, s = np.array(self.c, float), np.array(self.s, float)
        r = np.array(self.r, float)
        ch = np.minimum(chamfer, s.min(1) * .2)[:, None, None]
        loc = T_SIGN[None] * (s[:, None] / 2 - ch * T_INSET[None])
        cs, sn = np.cos(r)[:, None], np.sin(r)[:, None]
        co = np.stack([loc[..., 0] * cs - loc[..., 1] * sn,
                       loc[..., 0] * sn + loc[..., 1] * cs, loc[..., 2]], -1) + c[:, None]
        nl, nf = len(T_LOOP), len(T_START)
        me = bpy.data.meshes.new(name)
        me.vertices.add(n * 24)
        me.vertices.foreach_set("co", co.ravel().astype("f"))
        me.loops.add(n * nl)
        me.loops.foreach_set("vertex_index",
                             (T_LOOP[None] + 24 * np.arange(n)[:, None]).ravel().astype("i"))
        me.polygons.add(n * nf)
        me.polygons.foreach_set("loop_start",
                                (T_START[None] + nl * np.arange(n)[:, None]).ravel().astype("i"))
        me.polygons.foreach_set("material_index", np.repeat(self.m, nf).astype("i"))
        # metres on every side, shifted per block, so the shader can draw pixels
        off = np.random.default_rng(3).integers(0, 400, (n, 2)) / 8
        uv = np.stack([loc[:, T_LOOP, T_U] + s[:, T_U] / 2 + off[:, :1],
                       loc[:, T_LOOP, T_V] + s[:, T_V] / 2 + off[:, 1:]], -1)
        me.uv_layers.new(name="UVMap").uv.foreach_set("vector", uv.ravel().astype("f"))
        at = me.color_attributes.new("Col", "BYTE_COLOR", "POINT")
        rgba = np.ones((n, 4), "f")
        rgba[:, :3] = self.col
        at.data.foreach_set("color_srgb", np.repeat(rgba, 24, 0).ravel())
        for m in mats:
            me.materials.append(m)
        me.update(calc_edges=True)
        return me


# ------------------------------------------------------------ wall building
def polar(r, a0=0.):
    """u metres along the ring at radius r, v metres outwards."""
    def place(u, v, z):
        t = u / r + a0
        return ((r + v) * math.sin(t), (r + v) * math.cos(t), z), -t
    return place


def flat(x0=0., y0=0., rot=0.):
    c, s = math.cos(rot), math.sin(rot)
    return lambda u, v, z: ((x0 + u * c - v * s, y0 + u * s + v * c, z), rot)


def arch(w, spring, bottom=0.):
    """Half width of an arched opening at height z."""
    def hw(z):
        if z < bottom or z > spring + w:
            return 0.
        return w if z <= spring else math.sqrt(max(0, w * w - (z - spring) ** 2))
    return hw


def wall(B, place, u0, u1, z0, z1, depth, pal=STONE, bw=.85, bh=.45, hole=None,
         jit=.05, bond=True, trim=0, trim_pal=PALE, ring=False, mat=BLOCK):
    """Courses of blocks. v=0 is the visible face, depth goes to +v."""
    rows = max(1, round((z1 - z0) / bh))
    n = max(1, round((u1 - u0) / bw))
    h, w = (z1 - z0) / rows, (u1 - u0) / n
    for k in range(rows):
        z = z0 + (k + .5) * h
        hw = hole(z) if hole else 0
        odd = bond and k % 2
        spans = [(u0 + (i + .5 * odd) * w, u0 + (i + 1 + .5 * odd) * w) for i in range(n)]
        if odd and not ring:
            spans = [(u0, u0 + w / 2)] + spans[:-1] + [(u1 - w / 2, u1)]
        for a, b in spans:
            parts = [(a, b)]
            if hw:
                parts = [(a, min(b, -hw)), (max(a, hw), b)]
            for a, b in parts:
                if b - a < .06:
                    continue
                j = rnd.uniform(-jit, jit)
                c, rot = place((a + b) / 2, depth / 2 + j / 2, z)
                p = pal if rnd.random() > .05 else BLUISH if pal is STONE else pal
                B.add(c, (b - a, depth - j, h), rot, rnd.choice(p), mat)
        if trim and hole:
            up = hole(z + h)
            if hw:                                   # stepped surround
                a, b = up + .42 if up else 0, hw + .42
                for sg in (-1, 1):
                    c, rot = place(sg * (hw + .21), -trim / 2 + .1, z)
                    B.add(c, (.42, trim + .2, h), rot, rnd.choice(trim_pal))
                    if up < hw - .05 and b - a > .05:
                        c, rot = place(sg * (a + b) / 2, -trim / 2 + .1, z + h)
                        B.add(c, (b - a, trim + .2, h), rot, rnd.choice(trim_pal))


def cornice(B, place, u0, u1, z, out, pal=PALE, h=.4, bw=.8, corbels=True, depth=.8):
    n = max(1, round((u1 - u0) / bw))
    w = (u1 - u0) / n
    for i in range(n):
        u = u0 + (i + .5) * w
        c, rot = place(u, depth / 2 - out, z + h / 2)
        B.add(c, (w, depth + rnd.uniform(0, .08), h), rot, rnd.choice(pal))
        if corbels:
            c, rot = place(u, depth / 2 - out * .55, z - .17)
            B.add(c, (w * .5, depth, .34), rot, rnd.choice(STONE))


def pillar(B, place, u, v, w, d, z0, z1, pal=STONE, cap=0, bh=.45, nb=0):
    n = nb or max(1, round(w / .8))
    rows = max(1, round((z1 - z0) / bh))
    h = (z1 - z0) / rows
    for k in range(rows):
        e = cap if cap and (k == 0 or k >= rows - 1) else 0
        ww, dd = w + 2 * e, d + 2 * e
        cuts = [0] + [(i + (.5 if k % 2 else 0)) / n for i in range(1 - k % 2, n)] + [1]
        for a, b in zip(cuts, cuts[1:]):
            c, rot = place(u + ((a + b) / 2 - .5) * ww, v, z0 + (k + .5) * h)
            B.add(c, ((b - a) * ww, dd + rnd.uniform(-.05, .05), h), rot,
                  rnd.choice(PALE if e else pal))


# ------------------------------------------------------------------- pieces
def bay(B, a0=0.):
    """One of 36 bays, centred on angle a0, all rings from podium to top."""
    P = lambda r: polar(r, a0)
    H = lambda r: r * DA / 2

    # podium parapet and walk
    r = 24.6
    wall(B, P(r), -H(r), H(r), 0, 1.25, .7, ring=True, bw=.7, bh=.42)
    cornice(B, P(r), -H(r), H(r), 1.25, .12, corbels=False, h=.28, bw=1.05, depth=.9)
    if rnd.random() < .6:
        c, rot = P(r)(rnd.uniform(-1, 1), .3, 1.85)
        B.add(c, (.75, .7, .65), rot, rnd.choice(BLUISH + PALE))
    wall(B, P(25.3), -H(25.3), H(25.3), .0, .3, 2.2, pal=SHADE, ring=True, bw=1.2)

    # lower arcade
    r = 27.2
    wall(B, P(r), -H(r), H(r), 0, 6.6, 1.1, hole=arch(1.25, 3), trim=.14, ring=True)
    for sg in (-1, 1):
        pillar(B, P(r), sg * (H(r) - .3), -.1, .6, .5, 0, 6.2, cap=.08, nb=1)
    wall(B, P(29.6), -H(29.6), H(29.6), 0, 5, .4, pal=SHADE, ring=True, bh=.6, bw=1.1)
    for i in range(-2, 3):                      # grille inside the niche
        c, rot = P(28.4)(i * .5, 0, 2)
        B.add(c, (.13, .13, 4), rot, rnd.choice(IRON))
    c, rot = P(28.4)(0, 0, 2.4)
    B.add(c, (2.6, .14, .16), rot, rnd.choice(IRON))
    cornice(B, P(r), -H(r), H(r), 6.6, .45)
    wall(B, P(r - .1), -H(r), H(r), 7, 7.9, .6, ring=True, pal=STONE + PALE, bw=.7)

    # lower seating, eight rows
    def seating(r0, z0, rows, run, rise):
        for k in range(rows):
            r = r0 + k * run
            n = round(2 * H(r) / .8)
            w = 2 * H(r) / n
            for i in range(n):
                c, rot = P(r)(-H(r) + (i + .5 + .5 * (k % 2)) * w, run / 2,
                              z0 + k * rise - .1 + rnd.uniform(-.04, .04))
                pal = SEAT if rnd.random() < .93 else SHADE + BLUISH
                B.add(c, (w, run + rnd.uniform(0, .12), rise + .5), rot, rnd.choice(pal))
                if rnd.random() < .45:           # backrests break up the steps
                    c, rot = P(r)(-H(r) + (i + .5) * w, run * .85,
                                  z0 + k * rise + rise / 2 + .22)
                    B.add(c, (w * .9, .22, .34), rot, rnd.choice(SEAT))
    seating(27.8, 7.3, 9, .82, .5)

    # second arcade with a gallery
    r = 35.2
    wall(B, P(r), -H(r), H(r), 11.2, 16.2, 1.0, hole=arch(1.75, 13.4, 12.2), trim=.16, ring=True)
    for sg in (-1, 1):
        pillar(B, P(r), sg * (H(r) - .45), -.2, .9, .7, 11.2, 16.2, cap=.12, nb=1)
    wall(B, P(38.6), -H(38.6), H(38.6), 11.2, 16.2, .5, pal=SHADE, ring=True, bh=.6, bw=1.1,
         hole=arch(.7, 13.9, 12.8))
    wall(B, P(36), -H(36), H(36), 11.2, 11.7, 3, pal=SHADE, ring=True, bw=1.3)
    cornice(B, P(r), -H(r), H(r), 16.2, .5)
    wall(B, P(r - .15), -H(r), H(r), 16.6, 17.4, .55, ring=True, pal=STONE + PALE, bw=.7)
    seating(35.9, 16.6, 6, .8, .5)

    # top wall: windows to the sky, battlements
    r = 40.6
    wall(B, P(r), -H(r), H(r), 0, 16, 1.6, ring=True, bw=1.3, bh=.8,
         hole=arch(.9, 13.8, 12.6))
    wall(B, P(r), -H(r), H(r), 16, 25, 1.6, hole=arch(1.6, 21.6, 19.8), trim=.18, ring=True)
    for sg in (-1, 1):
        pillar(B, P(r), sg * (H(r) - .5), -.25, 1.0, .8, 19.2, 24.8, cap=.14, nb=1)
        pillar(B, P(42.2), sg * (42.2 * DA / 2 - .5), .2, 1.0, .8, 0, 24.8, cap=.14, nb=1, bh=.8)
    cornice(B, P(r), -H(r), H(r), 19.3, .3, corbels=False, h=.35)
    cornice(B, P(r), -H(r), H(r), 24.9, .55, depth=2.5)
    for z in (8.5, 17):
        cornice(B, P(42.2), -H(42.2), H(42.2), z, -.0, corbels=False)
    wall(B, P(r - .3), -H(r), H(r), 25.3, 26, .6, ring=True, bw=.7, pal=STONE + PALE)
    n = 8
    for i in range(n):
        for rr in (r - .3, 42.0):
            c, rot = polar(rr, a0)(((i + .5) / n - .5) * 2 * rr * DA / 2, .3,
                                   25.6 + (.75 if i % 2 else .3))
            B.add(c, (rr * DA / n, .62, .9), rot, rnd.choice(PALE + STONE[:3]))


def rib(B):
    """Stair wall between seating blocks with piers for the braziers."""
    p = flat()
    for sg in (-1, 1):
        for k in range(9):
            y = 27.8 + k * .82
            B.add((sg * 1.05, y + .41, 7.45 + k * .5), (.5, .86, 1.7), 0, rnd.choice(STONE + PALE))
        for k in range(6):
            B.add((sg * 1.05, 36.3 + k * .8, 16.9 + k * .5), (.5, .84, 1.5), 0,
                  rnd.choice(STONE + PALE))
    for k in range(18):
        B.add((0, 27.8 + k * .41 + .2, 7.3 + k * .25), (1.7, .44, .5), 0, rnd.choice(PALE))
    pillar(B, p, 0, 27.3, 2.5, 1.7, 0, 8.7, cap=.18)
    pillar(B, p, 0, 35.1, 2.6, 1.9, 10.5, 18.2, cap=.2)
    pillar(B, p, 0, 41.2, 2.4, 3.0, 17, 27.2, cap=.2)


def pedestal(B):
    p = flat()
    pillar(B, p, 0, 0, 3.0, 3.0, 0, .8, pal=STONE, nb=4, bh=.4)
    pillar(B, p, 0, 0, 2.2, 2.2, .8, 3.5, pal=STONE + PALE, nb=3)
    for x in (-.95, .95):
        for y in (-.95, .95):
            B.add((x, y, 2.1), (.55, .55, 2.6), 0, rnd.choice(PALE))
    pillar(B, p, 0, 0, 2.7, 2.7, 3.5, 3.9, pal=PALE, nb=3, bh=.4)
    pillar(B, p, 0, 0, 3.1, 3.1, 3.9, 4.3, pal=PALE, nb=4, bh=.4)


def brazier(B):
    """Wooden tray with voxel flames, 2.2 m wide, z=0 at the bottom."""
    for k, (w, z) in enumerate(((1.5, .1), (2.2, .3))):
        B.add((0, 0, z), (w, w, .2), 0, WOOD[k])
    for sg in (-1, 1):
        B.add((sg * 1.05, 0, .5), (.18, 2.4, .26), 0, WOOD[2])
        B.add((0, sg * 1.05, .5), (2.4, .18, .26), 0, WOOD[0])
    s = .27
    ramp = ["ffe07a", "ffc23c", "ffa01f", "fb7a12", "ee500c", "cf300a"]
    for i in range(-3, 4):
        for j in range(-3, 4):
            d = math.hypot(i, j)
            if d > 3.5:
                continue
            top = max(1, round(6.5 - 1.6 * d + rnd.uniform(-1.2, 1.4)))
            for k in range(top):
                heat = .5 + k * .6 + d * .55 + rnd.uniform(-.5, .5)
                B.add((i * s, j * s, .5 + (k + .5) * s), (s, s, s), 0,
                      ramp[max(0, min(5, int(heat)))], FIRE)
    for _ in range(16):
        e = rnd.uniform(.05, .13)
        z = rnd.uniform(1.8, 3.6)
        B.add((rnd.gauss(.1 * z, .4), rnd.gauss(0, .4), z), (e, e, e), 0,
              rnd.choice(ramp[2:]), FIRE)


def lantern(B):
    B.add((0, 0, .02), (.44, .44, .08), 0, WOOD[1])
    B.add((0, 0, .27), (.3, .3, .42), 0, "ffae38", FIRE)
    B.add((0, 0, .52), (.44, .44, .1), 0, WOOD[1])
    B.add((0, 0, .62), (.2, .2, .12), 0, WOOD[0])
    for x in (-.18, .18):
        for y in (-.18, .18):
            B.add((x, y, .27), (.06, .06, .44), 0, IRON[0])


EMB_S = ["..W..", ".WWW.", "WWLWW", ".WWW.", "..W.."]
EMB_L = ["....W....", "..WWWWW..", "..WWLWW..", "WWWL.LWWW", "WWL.W.LWW",
         "WWWL.LWWW", "..WWLWW..", "..WWWWW..", "....W...."]


def banner(B, cols, rows, px, emblem):
    """Hangs from z=0 downwards, the picture faces -Y."""
    mid = (cols - 1) / 2
    top = (rows - len(emblem)) // 2 - 1
    for r in range(rows):
        for c in range(cols):
            tail = rows - 1 - int(abs(c - mid) * .8)
            if r > tail:
                continue
            col = rnd.choice(["2443b4", "1f3aa4", "2a4dc2"])
            if c in (0, cols - 1):
                col = "7f9be6" if r % 2 else "4d6fd6"
            elif r == tail:
                col = "aebdee"
            er, ec = r - top, c - int(mid) + len(emblem[0]) // 2
            if 0 <= er < len(emblem) and 0 <= ec < len(emblem[0]):
                col = {"W": "d6d6ee", "L": "8fa6e4", ".": col}[emblem[er][ec]]
            y = .05 * math.sin(r * .55 + c * .35) * min(1, r / 6)
            B.add(((c - mid) * px, y, -(r + .5) * px), (px, .06, px), 0, col, CLOTH, .05)
    B.add((0, 0, .04), (cols * px + .3, .14, .14), 0, WOOD[1])


def flag(B):
    B.add((0, 0, .5), (.55, .55, 1.0), 0, PALE[0])
    B.add((0, 0, 2.4), (.18, .18, 4.0), 0, WOOD[0])
    for c in range(8):
        for r in range(4 if c < 6 else 3 - (c == 7)):
            dz = .16 * math.sin(c * 1.0)
            B.add((.3 + c * .36, .12 * math.sin(c * .9), 4.2 - r * .36 + round(dz / .12) * .12),
                  (.36, .1, .36), 0, rnd.choice(["3f66d2", "5279dd", "3459c4", "6d8fe6"]), CLOTH)


GATE_W = 8.3


def gate(B):
    """Gatehouse, passage and hall; local +Y points away from the arena."""
    hole = arch(3.0, 4.9)
    wall(B, flat(0, 26.4), -GATE_W, GATE_W, 0, 9.4, 1.4, hole=hole, trim=.35)
    outer = lambda z: hole(z) + .42 if hole(z) else (0 if z > 8.4 else 1.2)
    wall(B, flat(0, 25.95), -3.9, 3.9, 0, 9.0, .5, hole=lambda z: max(outer(z), 0) or 0,
         bw=.6, pal=STONE + PALE)
    # flanking piers with blue caps
    p = flat()
    for sg in (-1, 1):
        x = sg * 6.2
        pillar(B, p, x, 25.7, 3.6, 2.4, 0, 1.2, cap=.15)
        pillar(B, p, x, 25.7, 3.0, 2.0, 1.2, 11.4)
        for e in (-1.35, 1.35):
            pillar(B, p, x + e, 24.75, .6, .6, 1.2, 11.4, nb=1, pal=PALE)
        pillar(B, p, x, 25.7, 3.9, 2.9, 11.4, 11.85, pal=PALE, nb=5)
        pillar(B, p, x, 25.7, 4.3, 3.3, 11.85, 12.75, pal=CAPB, nb=6)
        pillar(B, p, x, 25.7, 3.6, 2.7, 12.75, 13.2, pal=PALE, nb=5)
        pillar(B, p, x, 25.7, 2.2, 1.9, 13.2, 14.1, pal=STONE, nb=3)
        # sides of the gatehouse
        wall(B, flat(sg * GATE_W, 0, sg * math.pi / 2), *sorted((sg * 26.4, sg * 36)), 0, 10.4,
             .5 if sg > 0 else .5, bw=1.1)
        pillar(B, p, sg * 4.4, 27.2, 1.3, 1.7, 9.4, 19.6, cap=.14)
        pillar(B, p, sg * 4.4, 27.2, 1.0, 1.0, 19.6, 20.6, pal=PALE, nb=1)
    # attic with the great banner
    wall(B, flat(0, 27.2), -4, 4, 9.4, 18.6, 1.3)
    cornice(B, flat(0, 27.2), -4, 4, 18.6, .3, depth=1.7)
    for i in range(8):
        B.add((-3.5 + i, 27.6, 19.3 + .2 * (i % 2)), (.98, .6, .7 + .4 * (i % 2)), 0,
              rnd.choice(PALE))
    cornice(B, flat(0, 26.4), -4.6, 4.6, 9.3, .3, depth=1.4)
    # stepped roof up to the gallery
    for k in range(10):
        y = 27.9 + k * .82
        wall(B, flat(0, y), -GATE_W, GATE_W, 9.0 + k * .24, 9.8 + k * .24, .86,
             pal=SEAT if k % 5 else STONE, bh=.8, bond=False)
    # passage
    for y in (27.8, 29.5, 31.2):
        wall(B, flat(0, y), -4.6, 4.6, 0, 8.9, 1.7, hole=hole, bw=1.1, pal=STONE)
    # hall side of the arch
    back = flat(0, 34.0, math.pi)
    wall(B, back, -7.5, 7.5, 0, 10.8, 1.1, hole=hole, trim=.4)
    wall(B, flat(0, 34.35, math.pi), -4.4, 4.4, 0, 9.4, .36, bw=.6, pal=STONE,
         hole=lambda z: hole(z) + .5 if hole(z) else 1.0 if z < 8.3 else 0)
    for sg in (-1, 1):
        wall(B, flat(sg * 7.5, 0, -sg * math.pi / 2), *sorted((-sg * 33.5, -sg * 44)), 0, 10.8, .6)
        for y in (35.4, 39.2):
            pillar(B, p, sg * 6.9, y, 1.4, 1.5, 0, 10.8, cap=.2)
            for k in range(4):
                B.add((sg * (6.6 - k * .62), y, 8.8 + k * .5), (1.3, 1.4, .52), 0,
                      rnd.choice(STONE + SHADE))
    for i in range(11):
        for j in range(10):
            B.add((-7 + i * 1.4, 34.2 + j * .95, 11.0 + rnd.uniform(-.12, .12)), (1.4, .95, .5),
                  0, rnd.choice(SHADE))
    for i in range(20):
        for j in range(25):
            x, y = -7.1 + i * .75, 25.4 + j * .75
            if y > 33.7 or abs(x) < 3.2:
                B.add((x, y, -.15 + rnd.uniform(-.012, .012)), (.75, .75, .3), 0,
                      rnd.choice(PALE + STONE + BLUISH[:1]), FLOOR)


def portcullis(B, lift=0.):
    hole = arch(3.0, 4.9)
    col = lambda: rnd.choice(IRON + WOOD[1:2])
    top = lambda x: 4.9 + math.sqrt(max(0, 9 - x * x))
    for i in range(-3, 5):
        x = (i - .5) * .8
        z1 = top(x)
        B.add((x, 0, (lift + z1) / 2), (.34, .3, z1 - lift), 0, col())
        if lift:
            B.add((x, 0, lift - .15), (.2, .2, .3), 0, IRON[1])
    z = lift + .45
    while z < 7.9:
        w = hole(z)
        B.add((0, -.04, z), (2 * w, .3, .34), 0, col())
        z += .8


def value_noise(seed, scale):
    g = np.random.default_rng(seed).random((90, 90))

    def f(x, y):
        x, y = x / scale + 40, y / scale + 40
        i, j = int(x), int(y)
        u, v = x - i, y - j
        return ((g[i, j] * (1 - u) + g[i + 1, j] * u) * (1 - v)
                + (g[i, j + 1] * (1 - u) + g[i + 1, j + 1] * u) * v)
    return f


def arena_floor(B):
    s = .75
    dark, blue = value_noise(1, 2.6), value_noise(2, 3.4)
    n = int(25.6 / s)
    for i in range(-n, n + 1):
        for j in range(-n, n + 1):
            x, y = i * s, j * s
            if math.hypot(x, y) > 25.2:
                continue
            ax, ay = abs(i), abs(j)
            d, m = ax + ay, max(ax, ay, (ax + ay) * .72)
            pal, split = PALE + STONE[:2] + STONE[3:4], 1
            if dark(x, y) > .77:
                pal, split = SHADE + ["57526e"], 3
            elif blue(x, y) > .78:
                pal = BLUISH + ["6f86cc"]
            elif rnd.random() < .1:
                pal = SHADE + STONE[4:]
            B_ = ["3d5cb8", "4a6ac4", "35509f", "5878cc"]
            if d <= 1:
                pal, split = SHADE, 1
            elif d in (4, 5) or (m > 9.2 and m <= 11.6 and rnd.random() < .96):
                pal, split = B_, 1
            elif d < 11:
                pal, split = PALE, 1
            elif (min(ax, ay) <= 1 and 12 <= max(ax, ay) <= 31 and rnd.random() < .6) or \
                    abs(max(ax, ay) - 18) + min(ax, ay) in (3, 4) or \
                    (abs(ax - ay) <= 1 and 9 < ax < 15 and rnd.random() < .75):
                pal, split = B_, 1
            e = s / split
            for a in range(split):
                for b in range(split):
                    B.add((x + (a - (split - 1) / 2) * e, y + (b - (split - 1) / 2) * e,
                           -.15 + rnd.uniform(-.015, .012)), (e, e, .3), 0,
                          rnd.choice(pal), FLOOR)


def house(B):
    w, d, h = rnd.uniform(7, 11), rnd.uniform(7, 12), rnd.uniform(5, 9)
    wall(B, flat(0, -d / 2), -w / 2, w / 2, 0, h, d, bw=1.6, bh=1.0, pal=STONE + SHADE)
    for k in range(4):
        e = 1.2 - k * 1.7
        wall(B, flat(0, -(d + e) / 2), -(w + e) / 2, (w + e) / 2, h + k * .8, h + (k + 1) * .8,
             d + e, bw=1.6, bh=.8, pal=["c9cfe8", "b9c2e2", "d6daee"])


def tree(B):
    h = rnd.randint(4, 7)
    B.add((0, 0, h / 2), (.9, .9, h), 0, WOOD[1])
    for i in range(-3, 4):
        for j in range(-3, 4):
            for k in range(5):
                if math.hypot(i, j) + rnd.uniform(0, 1.2) < 3.7 - k * .6:
                    B.add((i, j, h - 1 + k), (1, 1, 1), 0,
                          rnd.choice(["2f5a5c", "27504f", "3a6a68", "8fa8c8" if k > 2 else "2f5a5c"]))


def cloud(B, rx, ry, layers, s, flatness=1.):
    f = value_noise(rnd.randint(0, 999), 2.2)
    for k in range(layers):
        for i in range(-rx, rx + 1):
            for j in range(-ry, ry + 1):
                q = (i / rx) ** 2 + (j / ry) ** 2 + (k / layers) ** 2 * .9
                if q + (f(i + k * .7, j) - .5) * 1.5 < .72:
                    B.add((i * s, j * s, k * s * flatness), (s, s, s * flatness), 0, "ffffff", 0, 0)


# ------------------------------------------------------------ materials
def principled(name):
    m = bpy.data.materials.new(name)
    m.use_nodes = True
    return m, m.node_tree, next(n for n in m.node_tree.nodes if n.type == "BSDF_PRINCIPLED")


def make_materials():
    def pixels(name, density, amount, rough):
        """Block colour times two octaves of hard-edged pixel noise."""
        m, nt, b = principled(name)
        N, L = nt.nodes.new, nt.links.new
        col = N("ShaderNodeVertexColor")
        col.layer_name = "Col"
        uv = N("ShaderNodeUVMap")
        val = None
        for d, a in ((density, amount), (density / 4, amount * .7)):
            sc = N("ShaderNodeVectorMath")
            sc.operation = "SCALE"
            sc.inputs["Scale"].default_value = d
            fl = N("ShaderNodeVectorMath")
            fl.operation = "FLOOR"
            wn = N("ShaderNodeTexWhiteNoise")
            wn.noise_dimensions = "2D"
            mr = N("ShaderNodeMapRange")
            mr.inputs["To Min"].default_value, mr.inputs["To Max"].default_value = 1 - a, 1 + a * .6
            L(uv.outputs[0], sc.inputs[0])
            L(sc.outputs[0], fl.inputs[0])
            L(fl.outputs[0], wn.inputs["Vector"])
            L(wn.outputs["Value"], mr.inputs["Value"])
            if val:
                mu = N("ShaderNodeMath")
                mu.operation = "MULTIPLY"
                L(val, mu.inputs[0])
                L(mr.outputs[0], mu.inputs[1])
                val = mu.outputs[0]
            else:
                val = mr.outputs[0]
        out = N("ShaderNodeVectorMath")
        out.operation = "SCALE"
        L(col.outputs[0], out.inputs[0])
        L(val, out.inputs["Scale"])
        L(out.outputs[0], b.inputs["Base Color"])
        b.inputs["Roughness"].default_value = rough
        return m
    fire, nt, b = principled("Fire")
    col = nt.nodes.new("ShaderNodeVertexColor")
    col.layer_name = "Col"
    nt.links.new(col.outputs[0], b.inputs["Emission Color"])
    b.inputs["Base Color"].default_value = (0, 0, 0, 1)
    b.inputs["Emission Strength"].default_value = 1.4
    return [pixels("Blocks", 8, .15, .8), pixels("Arena_Floor", 8, .13, .27), fire,
            pixels("Cloth", 10, .12, .9)]


def emissive(name, base, emit, strength):
    m, nt, b = principled(name)
    b.inputs["Base Color"].default_value = (*base, 1)
    b.inputs["Emission Color"].default_value = (*emit, 1)
    b.inputs["Emission Strength"].default_value = strength
    b.inputs["Roughness"].default_value = 1
    return m


# --------------------------------------------------------------- the scene
def put(coll, name, data, loc=(0, 0, 0), rot=0., scale=1.):
    ob = bpy.data.objects.new(name, data)
    coll.objects.link(ob)
    ob.location, ob.rotation_euler.z = loc, rot
    ob.scale = (scale,) * 3
    return ob


def at(ang, r, z):
    """Position on a ring, ang measured from +Y counter-clockwise."""
    return (-r * math.sin(ang), r * math.cos(ang), z)


def build_world(coll):
    mats = make_materials()

    def make(name, fn, *a, chamfer=.04, **k):
        B = Blocks(k.pop("keep", None))
        fn(B, *a, **k)
        me = B.mesh(name, mats, chamfer)
        print(f"{name}: {len(B.c)} blocks")
        return me
    arch_c, props, fires, land = [bpy.data.collections.new(n) for n in
                                  ("Architecture", "Banners_Flags", "Fire_Lights", "Surroundings")]
    for c in (arch_c, props, fires, land):
        coll.children.link(c)

    bays = [make(f"Bay_{i}", bay) for i in range(4)]
    gate_bays = (-1.5, -.5, .5, 1.5)
    for i in range(N_BAYS):
        a = (i + .5) * DA
        if any(abs(math.remainder(a - g - b * DA, 2 * math.pi)) < 1e-6
               for g in (0, math.pi) for b in gate_bays):
            continue
        put(arch_c, f"Bay.{i:02d}", bays[i % 4], rot=a)

    def gate_side(B):
        for b in gate_bays:
            bay(B, b * DA)
    clear = lambda c: not (abs(c[0]) < GATE_W + .1 and c[1] < 34.9 and c[2] < 30) and \
        not (abs(c[0]) < 7.8 and c[1] < 40.4 and c[2] < 11.2)
    side = make("Gate_Bays", gate_side, keep=clear)
    house_ = make("Gatehouse", gate)
    for n, a in (("North", 0), ("South", math.pi)):
        put(arch_c, "Gate_Bays_" + n, side, rot=a)
        put(arch_c, "Gatehouse_" + n, house_, rot=a)
    put(arch_c, "Portcullis_Closed", make("Portcullis_Closed", portcullis), (0, 26.9, 0))
    put(arch_c, "Portcullis_Raised", make("Portcullis_Raised", portcullis, 3.7), (0, -33.3, 0))
    put(arch_c, "Arena_Floor", make("Arena_Floor", arena_floor, chamfer=.014))

    # warm glow behind the closed gate
    glow = emissive("Gate_Glow", (0, 0, 0), (1, .33, .045), 2.2)
    nt = glow.node_tree
    b = next(n for n in nt.nodes if n.type == "BSDF_PRINCIPLED")
    tc, sep = nt.nodes.new("ShaderNodeTexCoord"), nt.nodes.new("ShaderNodeSeparateXYZ")
    mr = nt.nodes.new("ShaderNodeMapRange")
    for k, v in (("From Min", 0), ("From Max", 8), ("To Min", 2.3), ("To Max", .3)):
        mr.inputs[k].default_value = v
    nt.links.new(tc.outputs["Object"], sep.inputs[0])
    nt.links.new(sep.outputs["Z"], mr.inputs["Value"])
    nt.links.new(mr.outputs[0], b.inputs["Emission Strength"])
    me = bpy.data.meshes.new("Gate_Glow")
    me.from_pydata([(-3.4, 0, 0), (3.4, 0, 0), (3.4, 0, 8.4), (-3.4, 0, 8.4)], [], [(0, 1, 2, 3)])
    me.materials.append(glow)
    put(fires, "Gate_Glow", me, (0, 28.6, 0))

    rib_m, ped = make("Rib", rib), make("Pedestal", pedestal)
    braz = [make(f"Brazier_{i}", brazier) for i in range(3)]
    lan = make("Lantern", lantern)
    small = make("Banner_Small", banner, 9, 19, .2, EMB_S, chamfer=.004)
    tall = make("Banner_Tall", banner, 11, 28, .2, EMB_L, chamfer=.004)
    great = make("Banner_Great", banner, 17, 30, .26, EMB_L, chamfer=.004)
    flag_m = make("Flag", flag)

    def light(name, power, radius, color=(1, .43, .12)):
        L = bpy.data.lights.new(name, "POINT")
        L.energy, L.shadow_soft_size, L.color = power, radius, color
        return L
    big, mid, tiny = light("Brazier_Light", 1500, .5), light("Pier_Light", 700, .35), \
        light("Lantern_Light", 130, .15)

    def fire(p, scale, L, rot=0.):
        put(fires, "Brazier", rnd.choice(braz), p, rot + rnd.randrange(4) * math.pi / 2, scale)
        put(fires, "Light", L, (p[0], p[1], p[2] + 1.9 * scale + .3))

    def lamp(p, rot=0., scale=1.):
        put(fires, "Lantern", lan, p, rot, scale)
        r = math.hypot(p[0], p[1])
        put(fires, "Light", tiny, (p[0] * (1 - .55 / r), p[1] * (1 - .55 / r), p[2] + .3))

    for i in range(12):
        a = i * math.pi / 6
        if i % 6:
            put(arch_c, f"Rib.{i:02d}", rib_m, rot=a)
            put(arch_c, f"Pedestal.{i:02d}", ped, at(a, 21.8, 0), a)
            fire(at(a, 21.8, 4.3), 1, big, a)
            fire(at(a, 35.1, 18.2), .8, mid, a)
            put(props, "Banner_Tall", tall, at(a, 34.0, 17.5), a)
            put(props, "Banner_Small", small, at(a, 26.3, 7.6), a, 1.1)
        fire(at(a, 41.0, 27.2 if i % 6 else 26.2), .8, mid, a)
    for a in (0, math.pi):
        c, s = math.cos(a), math.sin(a)
        w = lambda x, y, z: (x * c - y * s, x * s + y * c, z)
        put(props, "Banner_Great", great, w(0, 27.05, 18.2), a)
        for sg in (-1, 1):
            put(props, "Banner_Tall", tall, w(sg * 6.2, 24.55, 11.2), a, 1.1)
            fire(w(sg * 6.2, 25.7, 14.1), .6, mid, a)
            lamp(w(sg * 3.75, 25.6, 2.2), a)
            put(props, "Banner_Tall_Hall", tall, w(sg * 5.35, 34.55, 8.9), a + math.pi, 1.0)
            x, y, z = w(sg * 6.15, 36.45, 3.6)
            put(fires, "Hall_Brazier", braz[0], (x, y, z), a, .42)
            put(fires, "Light", light("Hall_Light", 240, .3, (1, .62, .36)), w(sg * 5.4, 36.9, 4.8))
            lamp(w(sg * 3.9, 34.7, 2.4), a)

    # bay boundaries: banners, lanterns and flags
    for i in range(N_BAYS):
        a = i * DA
        near = min(abs(math.remainder(a - g, 2 * math.pi)) for g in (0, math.pi))
        if i % 3 and near > .36:
            put(props, "Banner_Small", small, at(a, 34.6, 15.9), a, 1.05)
            if i % 3 == 1:
                put(props, "Banner_Small", small, at(a, 26.65, 6.2), a, .95)
        if i % 3:
            put(props, "Banner_Small", small, at(a, 39.75, 24.4), a, 1.1)
        if i % 3 == 0 or i % 6 == 1:
            pass
        if i % 2 == 1:
            put(props, "Flag", flag_m, at(a, 41.3, 26), rnd.uniform(-.15, .15), 1.25)
        m = a + DA / 2
        nearm = min(abs(math.remainder(m - g, 2 * math.pi)) for g in (0, math.pi))
        if nearm > .36:
            lamp(at(m, 28.0, .3 if i % 2 else 3.0), m, 1.3)
            lamp(at(m + .02, 36.4, 11.75), m, 1.3)
        lamp(at(m + (.02 if i % 2 else -.02), 40.9, 19.75), m, 1.5)

    # surroundings
    g = bpy.data.meshes.new("Ground")
    g.from_pydata([(-600, -600, -.35), (600, -600, -.35), (600, 600, -.35), (-600, 600, -.35)],
                  [], [(0, 1, 2, 3)])
    g.materials.append(emissive("Ground", (.09, .13, .2), (0, 0, 0), 0))
    put(land, "Ground", g)
    houses = [make(f"House_{i}", house) for i in range(4)]
    trees = [make(f"Tree_{i}", tree) for i in range(4)]
    for i in range(110):
        a, r = rnd.uniform(0, 2 * math.pi), 56 + 130 * rnd.random() ** 1.3
        put(land, "House", rnd.choice(houses), at(a, r, -.3), rnd.randrange(4) * math.pi / 2 + .2,
            rnd.uniform(.8, 1.4))
    for i in range(650):
        a, r = rnd.uniform(0, 2 * math.pi), 49 + 170 * rnd.random() ** 1.3
        put(land, "Tree", rnd.choice(trees), at(a, r, -.3), rnd.uniform(0, 6), rnd.uniform(.8, 1.5))
    return mats


def sky(name, sun_dir, stops, glow, glow_pow, strength):
    w = bpy.data.worlds.new(name)
    w.use_nodes = True
    nt = w.node_tree
    N, L = nt.nodes.new, nt.links.new
    bg = next(n for n in nt.nodes if n.type == "BACKGROUND")
    tc, sep, ramp = N("ShaderNodeTexCoord"), N("ShaderNodeSeparateXYZ"), N("ShaderNodeValToRGB")
    L(tc.outputs["Generated"], sep.inputs[0])
    L(sep.outputs["Z"], ramp.inputs[0])
    el = ramp.color_ramp.elements
    while len(el) < len(stops):
        el.new(.5)
    for e, (p, c) in zip(el, stops):
        e.position, e.color = p, (*c, 1)
    dot = N("ShaderNodeVectorMath")
    dot.operation = "DOT_PRODUCT"
    dot.inputs[1].default_value = sun_dir
    L(tc.outputs["Generated"], dot.inputs[0])
    cl, pw, sc, add = N("ShaderNodeClamp"), N("ShaderNodeMath"), N("ShaderNodeVectorMath"), \
        N("ShaderNodeVectorMath")
    pw.operation, sc.operation, add.operation = "POWER", "SCALE", "ADD"
    pw.inputs[1].default_value = glow_pow
    sc.inputs[0].default_value = glow
    L(dot.outputs["Value"], cl.inputs[0])
    L(cl.outputs[0], pw.inputs[0])
    L(pw.outputs[0], sc.inputs["Scale"])
    L(ramp.outputs[0], add.inputs[0])
    L(sc.outputs[0], add.inputs[1])
    L(add.outputs[0], bg.inputs[0])
    bg.inputs[1].default_value = strength
    return w


def direction(az, el):
    """az in degrees from +Y towards -X (left when looking at the gate)."""
    a, e = math.radians(az), math.radians(el)
    return Vector((-math.sin(a) * math.cos(e), math.cos(a) * math.cos(e), math.sin(e)))


def clouds(coll, mat, seed, count, zr, scale, flatness=1.):
    global rnd
    keep, rnd = rnd, random.Random(seed)
    shapes = []
    for i in range(5):
        B = Blocks()
        cloud(B, rnd.randint(6, 10), rnd.randint(4, 6), rnd.randint(3, 5), 1, flatness)
        shapes.append(B.mesh(f"{coll.name}_{i}", [mat], .0))
    for i in range(count):
        a, r = i / count * 2 * math.pi + rnd.uniform(-.2, .2), rnd.uniform(260, 480)
        put(coll, "Cloud", rnd.choice(shapes), at(a, r, r * rnd.uniform(*zr)),
            a + rnd.uniform(-.3, .3), rnd.uniform(.7, 1.3) * scale * r / 300)
    rnd = keep


def compositor(sc, haze, haze_max, bloom, beams=None, grade=None):
    ng = bpy.data.node_groups.new("Post_" + sc.name, "CompositorNodeTree")
    ng.interface.new_socket("Image", in_out="OUTPUT", socket_type="NodeSocketColor")
    N, L = ng.nodes.new, ng.links.new
    rl = N("CompositorNodeRLayers")
    rl.scene = sc
    sc.view_layers[0].use_pass_mist = True
    mr = N("ShaderNodeMapRange")
    mr.inputs["To Max"].default_value = haze_max
    L(rl.outputs["Mist"], mr.inputs["Value"])
    mix = N("ShaderNodeMix")
    mix.data_type = "RGBA"
    cin = [s for s in mix.inputs if s.type == "RGBA"]
    cin[1].default_value = (*haze, 1)
    L(mr.outputs[0], mix.inputs[0])
    L(rl.outputs["Image"], cin[0])
    last = next(s for s in mix.outputs if s.type == "RGBA")
    if grade:                           # colour multiply
        mu = N("ShaderNodeMix")
        mu.data_type, mu.blend_type = "RGBA", "MULTIPLY"
        mu.inputs[0].default_value = 1
        cin = [x for x in mu.inputs if x.type == "RGBA"]
        cin[1].default_value = (*grade, 1)
        L(last, cin[0])
        last = next(x for x in mu.outputs if x.type == "RGBA")
    layers = [("Bloom", 1.0, bloom, .55)] + ([("Sun Beams", 1.0, beams[0], .5)] if beams else [])
    for i, (kind, thr, strength, size) in enumerate(layers):
        gl = N("CompositorNodeGlare")
        gl.label = kind
        for k, v in (("Type", kind), ("Threshold", thr), ("Strength", strength), ("Size", size)):
            gl.inputs[k].default_value = v
        if kind == "Sun Beams":
            gl.name = "Beams"
            gl.inputs["Sun Position"].default_value = beams[1]
        L(last, gl.inputs["Image"])
        last = gl.outputs["Image"]
    out = N("NodeGroupOutput")
    L(last, out.inputs[0])
    for i, n in enumerate(ng.nodes):
        n.location = (i * 220, 0)
    sc.compositing_node_group = ng


# name: scene, (width, height), camera, target, lens, focus distance, f-stop
SHOTS = {
    "hero": ("Day", (1672, 941), (-1.5, -18.5, 2.1), (-4.6, 10, 8.4), 20, 0, 0),
    "stands": ("Day", (1254, 468), (-31, -9.5, 12.8), (-17, 30, 17.6), 22, 0, 0),
    "banner_row": ("Day", (1254, 468), (-22.6, -8.5, 6.4), (-14.5, 28, 14), 20, 0, 0),
    "gate": ("Day", (1254, 468), (0, 6.5, 2.3), (0, 27, 6.9), 23, 0, 0),
    "arena": ("Day", (1254, 468), (6, -20.5, 2.2), (-7, 20, 9.5), 19, 0, 0),
    "brazier": ("Day", (1254, 468), (-15, -9, 3.6), (-21.5, 16, 10.6), 21, 0, 0),
    "aerial": ("Dusk", (1254, 468), (0, -78, 84), (0, 0, 2), 33, 0, 0),
    "top": ("Dusk", (1254, 705), (0, -.01, 125), (0, 0, 0), 33, 0, 0),
    "tunnel": ("Day", (1254, 705), (0, -40.3, 1.8), (0, -26, 5.2), 15, 0, 0),
    "sunset": ("Sunset", (1672, 470), (0, -19.5, 2.3), (0, 20, 12), 17, 0, 0),
}


def make_scenes(a):
    bpy.ops.wm.read_factory_settings(use_empty=True)
    day = bpy.context.scene
    day.name = "Day"
    world = bpy.data.collections.new("Colosseum")
    day.collection.children.link(world)
    build_world(world)
    scenes = {"Day": day}
    for n in ("Dusk", "Sunset"):
        scenes[n] = bpy.data.scenes.new(n)
        scenes[n].collection.children.link(world)

    def sun(sc, d, power, color, angle):
        L = bpy.data.lights.new("Sun_" + sc.name, "SUN")
        L.energy, L.color, L.angle = power, color, math.radians(angle)
        ob = bpy.data.objects.new("Sun_" + sc.name, L)
        ob.rotation_euler = d.to_track_quat("Z", "Y").to_euler()
        sc.collection.objects.link(ob)

    d = direction(50, 41)
    sun(day, d, 8, (1, .74, .55), .7)
    day.world = sky("Sky_Day", d, [(.0, (.6, .52, .85)), (.15, (.36, .48, .95)), (.45, (.09, .25, .85)),
                                   (1, (.06, .17, .66))], (2.2, 1.35, .85), 16, .55)
    d = direction(60, 40)
    sun(scenes["Dusk"], d, 1.1, (.72, .72, 1), 4)
    scenes["Dusk"].world = sky("Sky_Dusk", d, [(0, (.3, .4, .85)), (.3, (.2, .3, .8)),
                                               (1, (.12, .18, .6))], (.2, .2, .3), 4, .75)
    d = direction(0, 20)
    sun(scenes["Sunset"], d, 5, (1, .07, .03), 2)
    scenes["Sunset"].world = sky("Sky_Sunset", d, [(0, (1, .07, .02)), (.35, (.7, .02, .015)),
                                                   (1, (.2, .012, .025))], (1.6, .4, .05), 40, 1.3)

    white = emissive("Cloud_Day", (.8, .78, .85), (1, .86, .95), .62)
    red = emissive("Cloud_Sunset", (.1, .01, .01), (.22, .008, .01), .6)
    for sc, m, args in ((day, white, (5, 34, (.3, .8), 6, .8)),
                        (scenes["Sunset"], red, (9, 46, (.3, .9), 8, .4))):
        c = bpy.data.collections.new("Clouds_" + sc.name)
        sc.collection.children.link(c)
        clouds(c, m, *args)

    # square sun and ground mist for the red scene
    B = Blocks()
    B.add((0, 0, 0), (1, 1, 1), 0, "ffffff")
    cube = B.mesh("Square_Sun", [emissive("Square_Sun", (0, 0, 0), (1, .62, .2), 6)], 0)
    fog = B.mesh("Ground_Mist", [], 0)
    fm = bpy.data.materials.new("Ground_Mist")
    fm.use_nodes = True
    nt = fm.node_tree
    nt.nodes.clear()
    vol, out = nt.nodes.new("ShaderNodeVolumePrincipled"), nt.nodes.new("ShaderNodeOutputMaterial")
    vol.inputs["Color"].default_value = (1, .5, .42, 1)
    vol.inputs["Density"].default_value = .006
    vol.inputs["Anisotropy"].default_value = .3
    nt.links.new(vol.outputs[0], out.inputs["Volume"])
    fog.materials.append(fm)
    x = put(scenes["Sunset"].collection, "Square_Sun", cube, direction(0, 23.5) * 500)
    x.scale = (17, 17, 17)
    x = put(scenes["Sunset"].collection, "Ground_Mist", fog, (0, 0, 1.75))
    x.scale = (54, 54, 3.4)

    compositor(day, (.5, .47, .98), .2, .35, (.35, (.1, .95)))
    compositor(scenes["Dusk"], (.2, .34, .9), .3, .5)
    compositor(scenes["Sunset"], (.6, .02, .015), .32, .6, grade=(1.05, .42, .5))
    for n, sc in scenes.items():
        sc.world.mist_settings.start = 15 if n != "Dusk" else 60
        sc.world.mist_settings.depth = 130 if n != "Dusk" else 170
        sc.render.engine = "CYCLES"
        sc.cycles.samples = a.samples
        sc.cycles.use_denoising = True
        sc.cycles.max_bounces, sc.cycles.diffuse_bounces = 5, 3
        sc.cycles.sample_clamp_indirect = 4
        sc.view_settings.view_transform = "Standard"
        sc.render.resolution_percentage = a.scale
    for name, (sn, res, loc, tgt, lens, *_) in SHOTS.items():
        c = bpy.data.cameras.new("Cam_" + name)
        c.lens, c.clip_end = lens, 2000
        ob = put(scenes[sn].collection, "Cam_" + name, c, loc)
        ob.rotation_euler = (Vector(tgt) - Vector(loc)).to_track_quat("-Z", "Y").to_euler()
        if not scenes[sn].camera:
            use_shot(scenes[sn], name)
    return scenes


SUN_DAY = direction(50, 41)


def use_shot(sc, name):
    sc.camera = bpy.data.objects["Cam_" + name]
    sc.render.resolution_x, sc.render.resolution_y = SHOTS[name][1]
    beams = sc.compositing_node_group.nodes.get("Beams")
    if beams:                           # rays start where the sun is on screen
        q = sc.camera.rotation_euler.to_quaternion().inverted() @ SUN_DAY
        f = sc.camera.data.lens / 36 * 1
        w, h = SHOTS[name][1]
        x, y = .5 + q.x / -q.z * f, .5 + q.y / -q.z * f * w / h
        on = q.z < -.1 and -.4 < x < 1.4 and y < 1.6
        beams.inputs["Sun Position"].default_value = (x, y) if on else (.5, 1)
        beams.inputs["Strength"].default_value = .3 if on else 0


def main():
    argv = sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else sys.argv[1:]
    ap = argparse.ArgumentParser()
    ap.add_argument("--render", action="store_true")
    ap.add_argument("--only", default=",".join(SHOTS))
    ap.add_argument("--samples", type=int, default=96)
    ap.add_argument("--scale", type=int, default=100, help="render size, percent")
    ap.add_argument("--out", default=os.path.join(HERE, "renders"))
    ap.add_argument("--no-save", action="store_true")
    a = ap.parse_args(argv)
    scenes = make_scenes(a)
    if not a.no_save:
        bpy.context.preferences.filepaths.save_version = 0
        bpy.ops.wm.save_as_mainfile(filepath=os.path.join(HERE, "colosseum.blend"), compress=True)
    if a.render:
        for name in a.only.split(","):
            sc = scenes[SHOTS[name][0]]
            use_shot(sc, name)
            sc.render.filepath = os.path.join(a.out, name + ".png")
            bpy.ops.render.render(write_still=True, scene=sc.name)


if __name__ == "__main__":
    main()
