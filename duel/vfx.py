"""Effects: fluid flipbooks, slashes, lightning, beams, shock waves, cracks."""
import math
import os
import random

import bpy
import numpy as np
from mathutils import Quaternion, Vector

HERE = os.path.dirname(os.path.abspath(__file__))
rnd = random.Random(11)
FIRE = [(0, (.0, .0, .0)), (.15, (.35, .015, .0)), (.4, (1.3, .12, .005)), (.7, (2.6, .6, .04)), (1, (4.2, 2.2, .6))]
FROST = [(0, (.0, .0, .0)), (.15, (.005, .04, .25)), (.4, (.02, .22, 1.1)), (.7, (.15, .9, 2.4)), (1, (1.5, 3., 4.2))]
# name: sheet, ramp, smoke colour, smoke opacity
BOOKS = {"fire": ("explosion", FIRE, (.05, .025, .03), .85), "fire2": ("explosion2", FIRE, (.05, .025, .03), .85),
         "frost": ("explosion", FROST, (.1, .2, .45), .4), "frost2": ("explosion2", FROST, (.1, .2, .45), .4),
         "ground_fire": ("ground", FIRE, (.09, .055, .07), .8), "ground_frost": ("ground", FROST, (.12, .22, .48), .45),
         "dust": ("ground", None, (.2, .13, .16), .6), "puff": ("explosion2", None, (.2, .13, .16), .5),
         "mist": ("ground", None, (.1, .19, .42), .3),
         "flame": ("flame", FIRE, (.05, .02, .02), .15), "cold_flame": ("flame", FROST, (.03, .08, .2), .1)}


class Tree:
    """Tiny helper: shader maths without the noise of node wiring."""

    def __init__(self, name):
        self.m = bpy.data.materials.new(name)
        self.m.use_nodes = True
        self.nt = self.m.node_tree
        self.nt.nodes.clear()

    def n(self, kind, **props):
        x = self.nt.nodes.new("ShaderNode" + kind)
        for k, v in props.items():
            setattr(x, k, v)
        return x

    def link(self, a, b):
        self.nt.links.new(a, b)

    def put(self, sock, v):
        if isinstance(v, bpy.types.NodeSocket):
            self.link(v, sock)
        else:
            sock.default_value = v

    def math(self, op, *a, clamp=False):
        x = self.n("Math", operation=op, use_clamp=clamp)
        for s, v in zip(x.inputs, a):
            self.put(s, v)
        return x.outputs[0]

    def vec(self, x=0., y=0., z=0.):
        c = self.n("CombineXYZ")
        for s, v in zip(c.inputs, (x, y, z)):
            self.put(s, v)
        return c.outputs[0]

    def sep(self, v):
        s = self.n("SeparateXYZ")
        self.link(v, s.inputs[0])
        return s.outputs

    def color(self):
        """Animated object colour: r clock, g strength, b variation."""
        s = self.n("SeparateColor")
        self.link(self.n("ObjectInfo").outputs["Color"], s.inputs[0])
        return s.outputs

    def noise(self, v, scale, detail=3., rough=.6):
        x = self.n("TexNoise")
        self.link(v, x.inputs["Vector"])
        for k, val in (("Scale", scale), ("Detail", detail), ("Roughness", rough)):
            x.inputs[k].default_value = val
        return x.outputs[0]

    def ramp(self, fac, stops):
        """Colour stops may exceed 1: they are scaled back after the ramp."""
        top = max(max(c) for _, c in stops)
        x = self.n("ValToRGB")
        el = x.color_ramp.elements
        while len(el) < len(stops):
            el.new(.5)
        for e, (p, c) in zip(el, stops):
            e.position, e.color = p, (*[(v / top) for v in c], 1)
        self.link(fac, x.inputs[0])
        return x.outputs[0], top

    def out(self, colour, strength, alpha):
        e, t, mix = self.n("Emission"), self.n("BsdfTransparent"), self.n("MixShader")
        self.put(e.inputs[0], colour if isinstance(colour, bpy.types.NodeSocket) else (*colour, 1))
        self.put(e.inputs[1], strength)
        self.put(mix.inputs[0], alpha)
        self.link(t.outputs[0], mix.inputs[1])
        self.link(e.outputs[0], mix.inputs[2])
        self.link(mix.outputs[0], self.n("OutputMaterial").inputs[0])
        self.m.use_backface_culling = False
        return self.m


def book_material(name):
    sheet, stops, smoke, opacity = BOOKS[name]
    T = Tree("Book_" + name)
    clock, power, _ = T.color()
    i = T.math("ROUND", T.math("MULTIPLY", clock, 31.))
    u, v, _ = T.sep(T.n("TexCoord").outputs["UV"])
    col, row = T.math("MODULO", i, 8.), T.math("FLOOR", T.math("DIVIDE", i, 8.))
    img = T.n("TexImage", extension="CLIP")
    path = os.path.join(HERE, "sims", sheet + ".png")
    img.image = bpy.data.images.load(path, check_existing=True)
    img.image.colorspace_settings.name = "Non-Color"
    img.image.pack()
    T.link(T.vec(T.math("DIVIDE", T.math("ADD", u, col), 8.),
                 T.math("DIVIDE", T.math("SUBTRACT", T.math("ADD", v, 3.), row), 4.)), img.inputs[0])
    s = T.n("SeparateColor")
    T.link(img.outputs[0], s.inputs[0])
    heat, dens = s.outputs[0], s.outputs[1]
    body = T.math("MULTIPLY", dens, opacity)
    if not stops:                                       # dust: denser parts read as lit from above
        shade = T.math("ADD", .45, T.math("MULTIPLY", dens, 1.1))
        return T.out(smoke, shade, T.math("MULTIPLY", body, power, clamp=True))
    c, top = T.ramp(heat, stops)
    add = T.n("Mix", data_type="RGBA", blend_type="ADD")
    rgba = [x for x in add.inputs if x.type == "RGBA"]
    add.inputs[0].default_value = 1
    T.link(c, rgba[0])
    rgba[1].default_value = (*[x / top for x in smoke], 1)
    a = T.math("MAXIMUM", body, T.math("MULTIPLY", heat, 1.7), clamp=True)
    return T.out(next(o for o in add.outputs if o.type == "RGBA"), top, T.math("MULTIPLY", a, power, clamp=True))


def slash_material(name, deep, bright):
    """r: age along the swing (1 = blade now), g: across, from grip to tip."""
    T = Tree(name)
    s = T.n("SeparateColor")
    T.link(T.n("VertexColor", layer_name="Swing").outputs[0], s.inputs[0])
    age, across = s.outputs[0], s.outputs[1]
    streak = T.noise(T.vec(T.math("MULTIPLY", across, 9.), T.math("MULTIPLY", age, 1.1)), 1.6)
    streak = T.math("SMOOTH_MIN", 1., T.math("MULTIPLY", T.math("SUBTRACT", streak, .28), 2.6), .1)
    edge = T.math("POWER", across, 5.)
    a = T.math("MULTIPLY", T.math("POWER", age, 1.5), T.math("MULTIPLY", T.math("POWER", across, 1.6), streak))
    a = T.math("ADD", a, T.math("MULTIPLY", edge, T.math("POWER", age, 2.5)))
    mix = T.n("Mix", data_type="RGBA")
    T.link(T.math("MULTIPLY", edge, age, clamp=True), mix.inputs[0])
    rgba = [x for x in mix.inputs if x.type == "RGBA"]
    rgba[0].default_value, rgba[1].default_value = (*deep, 1), (*bright, 1)
    return T.out(next(o for o in mix.outputs if o.type == "RGBA"), 5., T.math("MULTIPLY", a, 1., clamp=True))


def tube_material(name, colour, strength, core):
    """Energy tube: soft rim, streaks that race along the length."""
    T = Tree(name)
    clock, power, _ = T.color()
    x, y, z = T.sep(T.n("TexCoord").outputs["Object"])
    v = T.vec(T.math("MULTIPLY", x, 1.4), T.math("SUBTRACT", T.math("MULTIPLY", y, 9.),
                                                T.math("MULTIPLY", clock, 90.)), T.math("MULTIPLY", z, 1.4))
    n = T.noise(v, 1.3)
    facing = T.math("SUBTRACT", 1., T.n("LayerWeight").outputs["Facing"])
    a = T.math("MULTIPLY", T.math("POWER", facing, 1.2 if core else 2.2),
               T.math("ADD", .55 if core else .05, T.math("MULTIPLY", n, 1. if core else 1.3)))
    return T.out(colour, strength, T.math("MULTIPLY", a, power, clamp=True))


def ring_material(name, colour, strength):
    T = Tree(name)
    clock, power, _ = T.color()
    x, y, _z = T.sep(T.n("TexCoord").outputs["Object"])
    r = T.math("SQRT", T.math("ADD", T.math("MULTIPLY", x, x), T.math("MULTIPLY", y, y)))
    d = T.math("SUBTRACT", r, clock)                    # sharp front, long tail behind it
    front = T.math("EXPONENT", T.math("MULTIPLY", T.math("ABSOLUTE", d), -34.))
    tail = T.math("MULTIPLY", T.math("EXPONENT", T.math("MULTIPLY", T.math("ABSOLUTE", d), -7.)),
                  T.math("LESS_THAN", d, 0.))
    n = T.noise(T.vec(T.math("DIVIDE", x, T.math("ADD", r, .05)), T.math("DIVIDE", y, T.math("ADD", r, .05)),
                      T.math("MULTIPLY", r, .8)), 5.)
    n = T.math("MULTIPLY", T.math("SUBTRACT", n, .3), 2.2, clamp=True)
    a = T.math("MULTIPLY", T.math("ADD", front, T.math("MULTIPLY", tail, .45)), n)
    return T.out(colour, strength, T.math("MULTIPLY", a, power, clamp=True))


def crack_material(name, colour, strength):
    T = Tree(name)
    _, power, seed = T.color()
    x, y, _z = T.sep(T.n("TexCoord").outputs["Object"])
    r = T.math("SQRT", T.math("ADD", T.math("MULTIPLY", x, x), T.math("MULTIPLY", y, y)))
    vor = T.n("TexVoronoi", feature="DISTANCE_TO_EDGE")
    T.link(T.vec(x, y, seed), vor.inputs["Vector"])
    vor.inputs["Scale"].default_value = 4.5
    line = T.math("SUBTRACT", 1., T.math("DIVIDE", vor.outputs[0], T.math("ADD", .012, T.math(
        "MULTIPLY", T.math("SUBTRACT", 1., r, clamp=True), .05))), clamp=True)
    fall = T.math("SUBTRACT", 1.15, T.math("MULTIPLY", T.math("ADD", r, T.math(
        "MULTIPLY", T.noise(T.vec(x, y, seed), 3.), .7)), 1.05), clamp=True)
    return T.out(colour, strength, T.math("MULTIPLY", T.math("MULTIPLY", line, fall), power, clamp=True))


def ice_material(name, low, high, glow):
    """Crystal: dark blue foot, pale tip, bright rim; cheap to trace."""
    m = bpy.data.materials.new(name)
    m.use_nodes = True
    T = Tree.__new__(Tree)
    T.m, T.nt = m, m.node_tree
    b = next(n for n in T.nt.nodes if n.type == "BSDF_PRINCIPLED")
    z = T.sep(T.n("TexCoord").outputs["Generated"])[2]
    c, _ = T.ramp(z, [(0, low), (.55, tuple((a + b2) / 2 for a, b2 in zip(low, high))), (1, high)])
    T.link(c, b.inputs["Base Color"])
    rim = T.math("POWER", T.n("LayerWeight").outputs["Facing"], 2.5)
    pulse = T.noise(T.n("TexCoord").outputs["Object"], 2.4)
    T.link(T.math("ADD", T.math("MULTIPLY", rim, glow * 2.4), T.math("MULTIPLY", T.math("POWER", pulse, 3.), glow * 1.6)),
           b.inputs["Emission Strength"])
    b.inputs["Emission Color"].default_value = (.06, .42, 1, 1)
    b.inputs["Roughness"].default_value = .12
    return m


def quad(name, half=False):
    y0, y1 = (0, 1) if half else (-.5, .5)
    me = bpy.data.meshes.new(name)
    me.from_pydata([(-.5 * (1 + half), y0, 0), (.5 * (1 + half), y0, 0), (.5 * (1 + half), y1, 0),
                    (-.5 * (1 + half), y1, 0)], [], [(0, 1, 2, 3)])
    uv = me.uv_layers.new()
    for i, c in enumerate(((0, 0), (1, 0), (1, 1), (0, 1))):
        uv.data[i].uv = c
    return me


def build(Base, curve, curves, sample):
    class FX(Base):
        def __init__(self, coll, cam_at):
            super().__init__(coll)
            self.cam, self.books = cam_at, {}
            for k in BOOKS:
                me = quad("Book_" + k, BOOKS[k][0] == "ground")
                me.materials.append(book_material(k))
                self.books[k] = me
            red, blue = (1, .13, .01), (.02, .3, 1)
            self.slash = {"fire": slash_material("Slash_Fire", red, (1, .72, .3)),
                          "ice": slash_material("Slash_Ice", blue, (.6, .92, 1))}
            self.tube = {"fire": tube_material("Beam_Fire", red, 5, False), "ice": tube_material("Beam_Ice", blue, 5, False),
                         "fire_core": tube_material("Beam_Fire_Core", (1, .62, .22), 8, True),
                         "ice_core": tube_material("Beam_Ice_Core", (.55, .88, 1), 8, True)}
            self.ringm = {"fire": ring_material("Ring_Fire", (1, .3, .05), 7), "ice": ring_material("Ring_Ice", (.12, .55, 1), 6),
                          "white": ring_material("Ring_White", (1, .85, .75), 6)}
            self.crackm = {"fire": crack_material("Crack_Fire", (1, .2, .02), 7), "ice": crack_material("Crack_Ice", (.08, .5, 1), 5)}
            self.boltm = {}
            for k, c in (("ice", (.35, .75, 1)), ("fire", (1, .42, .1))):
                T = Tree("Bolt_" + k)
                self.boltm[k] = T.out(c, 14, 1.)

        def glow(self, o):
            """Effect cards light the scene through lamps, not by themselves."""
            for k in ("visible_shadow", "visible_diffuse", "visible_volume_scatter"):
                setattr(o, k, False)
            return o

        def book(self, kind, f0, pos, size, life=22, spin=None, power=1., start=0, loop=False, grow=1.,
                 roll=None, fade=5, stretch=1., rate=1.):
            """One flipbook card that faces the camera. pos: point or frame -> point."""
            upright = BOOKS[kind][0] == "ground"
            o = self.glow(self.ob("Book_" + kind, self.books[kind]))
            o.rotation_mode = "QUATERNION"
            F = list(range(f0, f0 + life + 1))
            base = rnd.uniform(0, 6.28) if spin is None else spin
            L, Q, C, Z = [], [], [], []
            for f in F:
                t = (f - f0) / life
                p = Vector(pos(f) if callable(pos) else pos)
                d = self.cam(f) - p
                if upright or roll is not None:
                    d = Vector((d.x, d.y, 0 if upright else d.z))
                q = d.to_track_quat("Z", "Y")
                if not upright:
                    q = q @ Quaternion((0, 0, 1), roll(f) if roll else base)
                L.append(p), Q.append(q)
                k = int(start + (f - f0) * rate) % 32 if loop else min(31, start + t * (31 - start))
                C.append((k / 31, power * min(1, (f0 + life - f) / fade)))
                s = size * (1 + (grow - 1) * t)
                Z.append((s, s * stretch, s))
            curves(o, "location", F, L)
            curves(o, "rotation_quaternion", F, Q)
            curves(o, "scale", F, Z)
            for i in (0, 1):
                curve(o, "color", i, F, [c[i] for c in C], "CONSTANT")
            self.visible(o, f0, f0 + life)
            return o

        def blast(self, f, pos, size, cold=False, life=26, floor=True, power=3000.):
            """Explosion: layered fireballs, rolling ground cloud, light, ring."""
            a, b, g = ("frost", "frost2", "ground_frost") if cold else ("fire", "fire2", "ground_fire")
            p = Vector(pos)
            self.book(a, f, p, size * 1.5, life, start=2)
            self.book(b, f + 1, p + Vector((rnd.uniform(-.3, .3), rnd.uniform(-.3, .3), .25)) * size * .5, size * 1.1,
                      round(life * .8), start=3)
            if floor:
                for dx in (-.35, .4):
                    self.book(g, f, (p.x + dx * size, p.y + .2, 0), size * 1.25, round(life * 1.3))
                self.ring(f, (p.x, p.y, .06), "ice" if cold else "fire", size * 1.9)
            self.light(f, p + Vector((0, 0, .3)), (.3, .65, 1) if cold else (1, .45, .14), power, 12)

        def dust(self, f, pos, size=1., n=3, life=26, kind="dust", spread=.5):
            for i in range(n):
                p = Vector(pos) + Vector((rnd.uniform(-1, 1), rnd.uniform(-1, 1), 0)) * spread
                self.book(kind, f + i % 2, p, size * rnd.uniform(.8, 1.25), round(life * rnd.uniform(.85, 1.2)), grow=1.25)

        def disc(self, name, mat, pos, r):
            o = self.glow(self.ob(name, quad(name)))
            o.data.materials.append(mat)
            for v in o.data.vertices:
                v.co *= 2.0
            o.location, o.scale = pos, (r, r, 1)
            return o

        def ring(self, f, pos, kind, r=5., life=12):
            o = self.disc("Shockwave", self.ringm[kind], pos, r)
            F = list(range(f, f + life + 1))
            curve(o, "color", 0, F, [1 - (1 - (k + 1) / (life + 1)) ** 2.2 for k in range(life + 1)])
            curve(o, "color", 1, F, [(1 - k / life) ** .8 * 1.4 for k in range(life + 1)])
            self.visible(o, f, f + life)

        def crack(self, f, pos, r, kind, life=110):
            o = self.disc("Cracks", self.crackm[kind], (pos[0], pos[1], .035 + rnd.random() * .01), r)
            o.color[2] = rnd.random() * 9
            curve(o, "color", 1, [f - 1, f, f + 10, f + life], [0, 1.6, 1., 0])
            self.visible(o, f, f + life)

        def trail(self, arm, f0, f1, tip, mid, kind, tail=5):
            """Slash that follows the real blade, one curved ribbon per frame."""
            sub, across = 6, 5
            fr = [f0 - tail + i / sub for i in range((f1 - f0 + tail) * sub + 1)]
            P = sample(arm, {"t": ("hand.R", tip), "m": ("hand.R", mid)}, fr)
            for f in range(f0, f1 + 1):
                e = (f - f0 + tail) * sub
                n = tail * sub
                vs, cs, fs = [], [], []
                for i in range(n + 1):
                    a, b = P["m"][e - n + i], P["t"][e - n + i]
                    for j in range(across + 1):
                        vs.append(a.lerp(b, j / across * 1.04))
                        cs.append((i / n, j / across, 0, 1))
                w = across + 1
                for i in range(n):
                    for j in range(across):
                        q = i * w + j
                        fs.append((q, q + 1, q + w + 1, q + w))
                me = bpy.data.meshes.new("Slash")
                me.from_pydata(vs, [], fs)
                at = me.color_attributes.new("Swing", "FLOAT_COLOR", "POINT")
                at.data.foreach_set("color", np.array(cs, "f").ravel())
                me.materials.append(self.slash[kind])
                self.visible(self.glow(self.ob("Slash", me)), f, f)

        def bolt(self, f0, f1, a, b, kind, width=.035, wild=.16, forks=2, every=2):
            """Lightning between two points (or frame -> point), redrawn every other frame."""
            get = lambda v, f: Vector(v(f) if callable(v) else v)
            for f in range(f0, f1 + 1, every):
                p, q, cam = get(a, f), get(b, f), self.cam(f)
                vs, fs = [], []

                def strand(p, q, w, depth):
                    pts, L = [p, q], (q - p).length * wild
                    for _ in range(4):
                        new = [pts[0]]
                        for x, y in zip(pts, pts[1:]):
                            new += [(x + y) / 2 + Vector([rnd.gauss(0, 1) for _ in range(3)]) * L * .5, y]
                        pts, L = new, L * .52
                    for i, x in enumerate(pts):
                        d = (pts[min(i + 1, len(pts) - 1)] - pts[max(i - 1, 0)]).cross(cam - x).normalized()
                        t = w * (1 - i / len(pts) * (.85 if depth else .3)) * rnd.uniform(.6, 1.3)
                        vs.extend((x - d * t, x + d * t))
                        if i:
                            k = len(vs)
                            fs.append((k - 4, k - 3, k - 1, k - 2))
                    if not depth:
                        for _ in range(forks):
                            s = pts[rnd.randrange(3, len(pts) - 3)]
                            strand(s, s + (q - p) * rnd.uniform(.15, .3) + Vector(
                                [rnd.gauss(0, 1) for _ in range(3)]) * (q - p).length * .16, w * .6, 1)
                strand(p, q, width, 0)
                me = bpy.data.meshes.new("Bolt")
                me.from_pydata(vs, [], fs)
                me.materials.append(self.boltm[kind])
                self.visible(self.glow(self.ob("Bolt", me)), f, f + every - 1)

        def beam(self, F, a, b, kind, width):
            """Glowing tube with a white core and two ribbons twisting round it."""
            ring, seg = 14, 24
            for part, w in ((kind, 1.), (kind + "_core", .42)):
                vs = [(math.cos(2 * math.pi * i / ring), j / seg, math.sin(2 * math.pi * i / ring))
                      for j in range(seg + 1) for i in range(ring)]
                fs = [(j * ring + i, j * ring + (i + 1) % ring, (j + 1) * ring + (i + 1) % ring, (j + 1) * ring + i)
                      for j in range(seg) for i in range(ring)]
                me = bpy.data.meshes.new("Beam")
                me.from_pydata(vs, [], fs)
                me.shade_smooth()
                me.materials.append(self.tube[part])
                self._along(self.glow(self.ob("Beam_" + part, me)), F, a, b, width * w, 0)
            vs, fs = [], []
            for h in (0, 1, 2):
                for i in range(97):
                    t = i / 96
                    ang = t * 30 + h * 2.09
                    r = .85 + .45 * math.sin(t * 40 + h)
                    for dr in (0, .16):
                        vs.append((math.cos(ang) * (r + dr), t, math.sin(ang) * (r + dr)))
                    if i:
                        k = len(vs)
                        fs.append((k - 4, k - 3, k - 1, k - 2))
            me = bpy.data.meshes.new("Beam_Ribbon")
            me.from_pydata(vs, [], fs)
            me.materials.append(self.boltm[kind])
            self._along(self.glow(self.ob("Beam_Ribbon", me)), F, a, b, width * .8, 1.1)

        def _along(self, o, F, a, b, width, twist):
            o.rotation_mode = "QUATERNION"
            Q, Z = [], []
            for f, p, q in zip(F, a, b):
                d = q - p
                Q.append(d.to_track_quat("Y", "Z") @ Quaternion((0, 1, 0), twist * f))
                w = width * rnd.uniform(.88, 1.14) * min(1, (f - F[0] + 1) / 3)
                Z.append((w, d.length, w))
            curves(o, "location", F, a, "CONSTANT")
            curves(o, "rotation_quaternion", F, Q, "CONSTANT")
            curves(o, "scale", F, Z, "CONSTANT")
            curve(o, "color", 0, F, [((f - F[0]) % 200) / 200 for f in F])
            curve(o, "color", 1, F, [1.] * len(F))
            self.visible(o, F[0], F[-1])

    return FX
