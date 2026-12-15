"""
"Облети вселенную": лоупольные модели для Roblox, построенные кодом в Blender.

Что делает скрипт:
  * строит модули корабля: корпус, двигатели, крылья и антенну-магнит,
    у каждого 3 уровня внешнего вида (Hull_1..3, Engine_1..3, Wings_1..3, Antenna_1..3);
  * строит ускоритель для взлёта с Земли, бластер, турель, пришельцев,
    астероиды, кристалл, ремкомплект и декор для планет;
  * красит всё через одну текстуру-палитру (palette.png), как принято в low-poly;
  * экспортирует всё одним файлом out/obleti_assets.fbx для 3D Importer в Roblox Studio;
  * пишет ../src/shared/ShipLayout.luau: где стоит каждый модуль корабля и какого он размера,
    чтобы код в Roblox собирал корабль ровно так, как он задуман здесь;
  * по желанию рендерит превью (--render).

Запуск:
  blender -b -P models.py -- --out out [--render]
  или без Blender:  pip install bpy  &&  python models.py --out out --render

Оси: в Blender нос корабля смотрит в +Y, верх это +Z, 1 единица = 1 стад.
FBX пишется с осями по умолчанию (forward -Z, up Y), так что в Roblox нос смотрит в -Z,
то есть вдоль LookVector.
"""

import argparse
import json
import math
import os
import random
import sys

import bpy
import bmesh
from mathutils import Matrix, Vector

HERE = os.path.dirname(os.path.abspath(__file__))

# ---------------------------------------------------------------- palette
# Палитра: 16 цветов в сетке 4x4, каждый цвет занимает блок 64x64 пикселя.
PALETTE = [
    ("white", (0.93, 0.94, 0.96)),
    ("light", (0.70, 0.73, 0.78)),
    ("dark", (0.22, 0.24, 0.29)),
    ("orange", (1.00, 0.55, 0.12)),
    ("red", (0.90, 0.20, 0.22)),
    ("glass", (0.30, 0.85, 1.00)),
    ("blue", (0.18, 0.38, 0.95)),
    ("yellow", (1.00, 0.85, 0.20)),
    ("green", (0.35, 0.90, 0.35)),
    ("purple", (0.60, 0.30, 0.95)),
    ("pink", (1.00, 0.45, 0.75)),
    ("ice", (0.70, 0.92, 1.00)),
    ("lava", (0.95, 0.30, 0.05)),
    ("brown", (0.45, 0.30, 0.20)),
    ("black", (0.05, 0.05, 0.07)),
    ("lime", (0.75, 1.00, 0.20)),
]
COLOR = {name: i for i, (name, _) in enumerate(PALETTE)}
CELL = 64
GRID = 4


def palette_uv(index):
    col, row = index % GRID, index // GRID
    u = (col + 0.5) / GRID
    v = 1.0 - (row + 0.5) / GRID
    return (u, v)


def make_palette_image(path):
    size = CELL * GRID
    img = bpy.data.images.new("palette", width=size, height=size, alpha=False)
    pixels = [0.0] * (size * size * 4)
    for idx, (_, rgb) in enumerate(PALETTE):
        col, row = idx % GRID, idx // GRID
        # строки картинки в Blender идут снизу вверх
        y0 = size - (row + 1) * CELL
        x0 = col * CELL
        for y in range(y0, y0 + CELL):
            for x in range(x0, x0 + CELL):
                p = (y * size + x) * 4
                pixels[p:p + 4] = [rgb[0], rgb[1], rgb[2], 1.0]
    img.pixels = pixels
    img.filepath_raw = path
    img.file_format = "PNG"
    img.save()
    return img


def make_material(img):
    mat = bpy.data.materials.new("Palette")
    if hasattr(mat, 'use_nodes') and not mat.use_nodes:
        mat.use_nodes = True
    nt = mat.node_tree
    bsdf = nt.nodes.get("Principled BSDF")
    tex = nt.nodes.new("ShaderNodeTexImage")
    tex.image = img
    tex.interpolation = "Closest"
    nt.links.new(tex.outputs["Color"], bsdf.inputs["Base Color"])
    bsdf.inputs["Roughness"].default_value = 0.55
    return mat


# ---------------------------------------------------------------- mesh helpers
class Builder:
    """Собирает один модуль из нескольких цветных кусков, потом склеивает их."""

    def __init__(self, name):
        self.name = name
        self.verts = []
        self.faces = []  # (indices, color)

    def add(self, verts, faces, color, matrix=None):
        base = len(self.verts)
        for v in verts:
            v = Vector(v)
            if matrix is not None:
                v = matrix @ v
            self.verts.append(v)
        for f in faces:
            self.faces.append(([base + i for i in f], COLOR[color]))

    def add_mirrored(self, verts, faces, color, matrix=None):
        self.add(verts, faces, color, matrix)
        mirrored = []
        for v in verts:
            v = Vector(v)
            if matrix is not None:
                v = matrix @ v
            mirrored.append((-v.x, v.y, v.z))
        self.add(mirrored, [tuple(reversed(f)) for f in faces], color)

    def build(self, material):
        mesh = bpy.data.meshes.new(self.name)
        bm = bmesh.new()
        bverts = [bm.verts.new(v) for v in self.verts]
        uv_layer = bm.loops.layers.uv.new("UVMap")
        for idx, color in self.faces:
            try:
                face = bm.faces.new([bverts[i] for i in idx])
            except ValueError:
                continue  # вырожденная грань
            face.smooth = False
            uv = palette_uv(color)
            for loop in face.loops:
                loop[uv_layer].uv = uv
        bmesh.ops.remove_doubles(bm, verts=bm.verts, dist=1e-5)
        bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
        bm.to_mesh(mesh)
        bm.free()
        mesh.materials.append(material)
        obj = bpy.data.objects.new(self.name, mesh)
        bpy.context.scene.collection.objects.link(obj)
        return obj


def loft(rings, seg=8, rot=None):
    """Тело вращения вдоль оси Y.
    rings: список (y, rx, rz[, cx, cz]); радиус 0 даёт острый кончик."""
    if rot is None:
        rot = math.pi / seg
    verts, faces, ring_ids = [], [], []
    for ring in rings:
        y, rx, rz = ring[0], ring[1], ring[2]
        cx = ring[3] if len(ring) > 3 else 0.0
        cz = ring[4] if len(ring) > 4 else 0.0
        if rx == 0 and rz == 0:
            ring_ids.append([len(verts)])
            verts.append((cx, y, cz))
            continue
        ids = []
        for i in range(seg):
            a = 2 * math.pi * i / seg + rot
            ids.append(len(verts))
            verts.append((cx + rx * math.cos(a), y, cz + rz * math.sin(a)))
        ring_ids.append(ids)
    for r in range(len(ring_ids) - 1):
        A, B = ring_ids[r], ring_ids[r + 1]
        if len(A) == 1 and len(B) == 1:
            continue
        if len(A) == 1:
            for i in range(seg):
                faces.append((A[0], B[(i + 1) % seg], B[i]))
        elif len(B) == 1:
            for i in range(seg):
                faces.append((A[i], A[(i + 1) % seg], B[0]))
        else:
            for i in range(seg):
                j = (i + 1) % seg
                faces.append((A[i], A[j], B[j], B[i]))
    if len(ring_ids[0]) > 1:
        faces.append(tuple(reversed(ring_ids[0])))
    if len(ring_ids[-1]) > 1:
        faces.append(tuple(ring_ids[-1]))
    return verts, faces


def prism(outline, z0, z1):
    """Плоская фигура (контур в XY), вытянутая по Z от z0 до z1."""
    n = len(outline)
    verts = [(x, y, z0) for x, y in outline] + [(x, y, z1) for x, y in outline]
    faces = [tuple(range(n)), tuple(range(2 * n - 1, n - 1, -1))]
    for i in range(n):
        j = (i + 1) % n
        faces.append((i, j, n + j, n + i))
    return verts, faces


def box(cx, cy, cz, sx, sy, sz):
    x0, x1 = cx - sx / 2, cx + sx / 2
    y0, y1 = cy - sy / 2, cy + sy / 2
    z0, z1 = cz - sz / 2, cz + sz / 2
    return prism([(x0, y0), (x1, y0), (x1, y1), (x0, y1)], z0, z1)


def rock(radius, seed, jitter=0.25, subdiv=1, stretch=(1, 1, 1)):
    rnd = random.Random(seed)
    bm = bmesh.new()
    bmesh.ops.create_icosphere(bm, subdivisions=subdiv, radius=radius)
    verts, faces = [], []
    index = {}
    for v in bm.verts:
        k = 1.0 + rnd.uniform(-jitter, jitter)
        index[v.index] = len(verts)
        verts.append((v.co.x * k * stretch[0], v.co.y * k * stretch[1], v.co.z * k * stretch[2]))
    for f in bm.faces:
        faces.append(tuple(index[v.index] for v in f.verts))
    bm.free()
    return verts, faces


def T(x=0.0, y=0.0, z=0.0):
    return Matrix.Translation((x, y, z))


def RX(deg):
    return Matrix.Rotation(math.radians(deg), 4, "X")


def RY(deg):
    return Matrix.Rotation(math.radians(deg), 4, "Y")


def RZ(deg):
    return Matrix.Rotation(math.radians(deg), 4, "Z")


UP = RX(90)  # loft вдоль Y -> вдоль Z (для вертикальных моделей)


# ---------------------------------------------------------------- ship modules
# Все уровни корпуса заканчиваются сзади на y = -5, двигатели крепятся к этому срезу,
# крылья к бокам на x = +-1.5, антенна сверху. Поэтому модули любых уровней сочетаются.

def hull(tier):
    b = Builder(f"Hull_{tier}")
    if tier == 1:
        v, f = loft([(-5, 1.25, 1.0), (-4.6, 1.5, 1.25), (2.0, 1.5, 1.25), (4.6, 1.05, 0.9),
                     (6.4, 0.45, 0.45), (7.0, 0, 0)], seg=8)
        b.add(v, f, "white")
        v, f = loft([(-5.0, 1.3, 1.05), (-4.2, 1.3, 1.05)], seg=8)
        b.add(v, f, "orange")
        v, f = loft([(0.2, 0, 0), (0.8, 0.75, 0.55), (2.6, 0.75, 0.55), (3.6, 0, 0)], seg=6)
        b.add(v, f, "glass", T(0, 0, 1.05))
    elif tier == 2:
        v, f = loft([(-5, 1.35, 1.1), (-4.5, 1.7, 1.35), (1.0, 1.7, 1.35), (4.5, 1.25, 1.0),
                     (7.6, 0.5, 0.45), (8.6, 0, 0)], seg=8)
        b.add(v, f, "white")
        v, f = loft([(-5.0, 1.42, 1.15), (-3.8, 1.42, 1.15)], seg=8)
        b.add(v, f, "blue")
        v, f = loft([(2.6, 1.32, 1.06), (3.2, 1.32, 1.06)], seg=8)
        b.add(v, f, "blue")
        v, f = loft([(0.8, 0, 0), (1.5, 0.8, 0.6), (3.8, 0.75, 0.55), (5.0, 0, 0)], seg=6)
        b.add(v, f, "glass", T(0, 0, 1.15))
        fin = [(-4.9, 0.0), (-1.2, 0.0), (-3.4, 1.6), (-4.9, 1.8)]
        verts = [(-0.12, y, z) for y, z in fin] + [(0.12, y, z) for y, z in fin]
        faces = [(0, 1, 2, 3), (7, 6, 5, 4), (0, 4, 5, 1), (1, 5, 6, 2), (2, 6, 7, 3), (3, 7, 4, 0)]
        b.add(verts, faces, "orange", T(0, 0, 1.25))
    else:
        v, f = loft([(-5, 1.45, 1.1), (-4.4, 1.85, 1.35), (0.0, 1.85, 1.3), (4.0, 1.4, 1.0),
                     (8.0, 0.65, 0.5), (9.6, 0.25, 0.2), (10.4, 0, 0)], seg=10)
        b.add(v, f, "white")
        v, f = loft([(-5.0, 1.5, 1.15), (-3.6, 1.5, 1.15)], seg=10)
        b.add(v, f, "purple")
        v, f = loft([(4.0, 1.42, 1.02), (4.8, 1.38, 0.98)], seg=10)
        b.add(v, f, "purple")
        v, f = loft([(9.0, 0.42, 0.33), (9.4, 0.38, 0.3)], seg=10)
        b.add(v, f, "yellow")
        v, f = loft([(0.4, 0, 0), (1.4, 0.85, 0.62), (4.6, 0.8, 0.58), (6.2, 0, 0)], seg=6)
        b.add(v, f, "glass", T(0, 0, 1.15))
        # боковые воздухозаборники
        v, f = loft([(-3.5, 0.45, 0.55), (0.5, 0.5, 0.6), (1.6, 0.0, 0.0)], seg=6)
        b.add_mirrored(v, f, "dark", T(1.85, 0, -0.1))
        # хребет
        spine = [(-4.8, 0.0), (2.0, 0.0), (-1.0, 0.75), (-4.8, 0.9)]
        verts = [(-0.14, y, z) for y, z in spine] + [(0.14, y, z) for y, z in spine]
        faces = [(0, 1, 2, 3), (7, 6, 5, 4), (0, 4, 5, 1), (1, 5, 6, 2), (2, 6, 7, 3), (3, 7, 4, 0)]
        b.add(verts, faces, "yellow", T(0, 0, 1.25))
    return b


def engine(tier):
    """Двигатели и точки свечения сопел (для неоновых дисков в Roblox)."""
    b = Builder(f"Engine_{tier}")
    nozzles = []
    if tier == 1:
        for sx in (-1, 1):
            v, f = loft([(-6.6, 0.55, 0.55), (-6.2, 0.62, 0.62), (-3.2, 0.62, 0.62), (-2.4, 0.4, 0.4)], seg=8)
            b.add(v, f, "light", T(sx * 1.75, 0, -0.35))
            v, f = loft([(-7.0, 0.5, 0.5), (-6.6, 0.42, 0.42)], seg=8)
            b.add(v, f, "dark", T(sx * 1.75, 0, -0.35))
            nozzles.append(((sx * 1.75, -7.0, -0.35), 0.45))
        v, f = box(0, -4.0, -0.35, 3.2, 1.2, 0.3)
        b.add(v, f, "dark")
    elif tier == 2:
        for sx in (-1, 1):
            m = T(sx * 2.0, 0, -0.3)
            v, f = loft([(-7.4, 0.75, 0.75), (-6.9, 0.85, 0.85), (-3.0, 0.8, 0.8), (-2.0, 0.45, 0.45)], seg=8)
            b.add(v, f, "light", m)
            v, f = loft([(-6.0, 0.88, 0.88), (-5.4, 0.88, 0.88)], seg=8)
            b.add(v, f, "blue", m)
            v, f = loft([(-7.9, 0.7, 0.7), (-7.4, 0.6, 0.6)], seg=8)
            b.add(v, f, "dark", m)
            fin = [(-7.2, 0.0), (-4.8, 0.0), (-6.6, 1.3), (-7.4, 1.3)]
            verts = [(-0.1, y, z) for y, z in fin] + [(0.1, y, z) for y, z in fin]
            faces = [(0, 1, 2, 3), (7, 6, 5, 4), (0, 4, 5, 1), (1, 5, 6, 2), (2, 6, 7, 3), (3, 7, 4, 0)]
            b.add(verts, faces, "orange", T(sx * 2.0, 0, 0.45))
            nozzles.append(((sx * 2.0, -7.9, -0.3), 0.62))
        v, f = box(0, -4.2, -0.3, 3.6, 1.6, 0.35)
        b.add(v, f, "dark")
    else:
        for sx, sz, r in ((-1, -0.3, 0.85), (1, -0.3, 0.85), (0, 0.55, 0.7)):
            m = T(sx * 2.2, 0, sz)
            v, f = loft([(-7.8, r * 0.95, r * 0.95), (-7.2, r * 1.05, r * 1.05), (-3.0, r, r), (-1.8, r * 0.5, r * 0.5)], seg=10)
            b.add(v, f, "white", m)
            v, f = loft([(-6.6, r * 1.08, r * 1.08), (-5.8, r * 1.08, r * 1.08)], seg=10)
            b.add(v, f, "purple", m)
            v, f = loft([(-8.4, r * 0.85, r * 0.85), (-7.8, r * 0.75, r * 0.75)], seg=10)
            b.add(v, f, "dark", m)
            nozzles.append(((sx * 2.2, -8.4, sz), r * 0.75))
        v, f = box(0, -4.4, -0.3, 4.0, 2.0, 0.4)
        b.add(v, f, "dark")
    return b, nozzles


def wings(tier):
    b = Builder(f"Wings_{tier}")
    if tier == 1:
        outline = [(1.3, -3.6), (1.3, 0.8), (4.4, -2.6), (4.4, -3.8)]
        v, f = prism(outline, -0.55, -0.3)
        b.add_mirrored(v, f, "light")
        v, f = prism([(4.0, -3.8), (4.4, -3.8), (4.4, -2.6), (4.0, -2.3)], -0.6, -0.25)
        b.add_mirrored(v, f, "orange")
    elif tier == 2:
        outline = [(1.4, -4.2), (1.4, 1.2), (3.2, -0.8), (5.6, -3.4), (5.6, -4.6)]
        v, f = prism(outline, -0.6, -0.32)
        b.add_mirrored(v, f, "white")
        v, f = prism([(5.3, -4.8), (5.9, -4.8), (5.9, -2.6), (5.3, -3.0)], -0.75, -0.15)
        b.add_mirrored(v, f, "blue")
        v, f = loft([(-3.0, 0.18, 0.18), (1.2, 0.18, 0.18), (1.9, 0, 0)], seg=6)
        b.add_mirrored(v, f, "dark", T(3.4, 0, -0.62))
    else:
        outline = [(1.5, -4.6), (1.5, 1.6), (3.4, 0.2), (6.6, -1.2), (6.9, -2.2), (4.6, -4.8)]
        v, f = prism(outline, -0.65, -0.33)
        b.add_mirrored(v, f, "white")
        v, f = prism([(2.0, -4.4), (4.4, -4.6), (4.2, -3.6), (2.0, -3.4)], -0.7, -0.28)
        b.add_mirrored(v, f, "purple")
        # излучатели щита на концах крыльев
        v, f = loft([(-3.6, 0, 0), (-3.0, 0.38, 0.38), (0.0, 0.38, 0.38), (0.8, 0, 0)], seg=8)
        b.add_mirrored(v, f, "glass", T(6.8, 0, -0.5))
    return b


def antenna(tier):
    b = Builder(f"Antenna_{tier}")
    base = T(0, -2.2, 1.25)
    if tier == 1:
        v, f = loft([(0, 0.12, 0.12), (1.6, 0.12, 0.12)], seg=6)
        b.add(v, f, "light", base @ UP)
        v, f = rock(0.32, 1, jitter=0.0, subdiv=1)
        b.add(v, f, "red", base @ T(0, 0, 1.75))
    elif tier == 2:
        v, f = loft([(0, 0.14, 0.14), (1.2, 0.14, 0.14)], seg=6)
        b.add(v, f, "light", base @ UP)
        # тарелка
        v, f = loft([(0.0, 0.0, 0.0), (0.25, 0.55, 0.55), (0.45, 0.95, 0.95), (0.5, 0.9, 0.9), (0.3, 0.45, 0.45), (0.1, 0.1, 0.1)], seg=10)
        b.add(v, f, "white", base @ T(0, 0, 1.25) @ RX(60))
        v, f = loft([(0.3, 0.06, 0.06), (1.1, 0.06, 0.06), (1.25, 0, 0)], seg=6)
        b.add(v, f, "red", base @ T(0, 0, 1.25) @ RX(60))
    else:
        v, f = loft([(0, 0.2, 0.2), (0.9, 0.2, 0.2)], seg=6)
        b.add(v, f, "dark", base @ UP)
        # кольцо-магнит: тор из сегментов
        seg = 12
        R, r = 1.1, 0.22
        for i in range(seg):
            a0 = 2 * math.pi * i / seg
            color = "red" if i % 2 == 0 else "white"
            m = base @ T(0, 0, 2.0) @ RY(0) @ Matrix.Rotation(a0, 4, "Y") @ T(R, 0, 0)
            v, f = loft([(-R * math.pi / seg - 0.02, r, r), (R * math.pi / seg + 0.02, r, r)], seg=6)
            b.add(v, f, color, m @ RX(90))
        v, f = rock(0.35, 2, jitter=0.0, subdiv=1)
        b.add(v, f, "glass", base @ T(0, 0, 2.0))
    return b


def booster():
    """Ступень-ускоритель: корабль стоит на ней носом вверх при старте с Земли."""
    b = Builder("Booster")
    v, f = loft([(-21.0, 2.0, 2.0), (-20.2, 2.3, 2.3), (-8.4, 2.3, 2.3), (-6.8, 1.6, 1.6), (-6.3, 1.4, 1.4)], seg=12)
    b.add(v, f, "white")
    for y in (-18.0, -12.0):
        v, f = loft([(y, 2.34, 2.34), (y + 1.0, 2.34, 2.34)], seg=12)
        b.add(v, f, "red")
    v, f = loft([(-22.4, 1.7, 1.7), (-21.0, 1.1, 1.1)], seg=12)
    b.add(v, f, "dark")
    for k in range(4):
        fin = [(-21.5, 0.0), (-16.5, 0.0), (-19.0, 2.2), (-22.2, 2.4)]
        verts = [(-0.16, y, z) for y, z in fin] + [(0.16, y, z) for y, z in fin]
        faces = [(0, 1, 2, 3), (7, 6, 5, 4), (0, 4, 5, 1), (1, 5, 6, 2), (2, 6, 7, 3), (3, 7, 4, 0)]
        b.add(verts, faces, "red", Matrix.Rotation(math.radians(45 + 90 * k), 4, "Y") @ T(0, 0, 2.1))
    return b


# ---------------------------------------------------------------- props
def blaster():
    b = Builder("Blaster")
    v, f = loft([(-0.6, 0.22, 0.26), (0.9, 0.22, 0.26), (1.3, 0.12, 0.12)], seg=6)
    b.add(v, f, "white")
    v, f = loft([(1.2, 0.09, 0.09), (1.9, 0.09, 0.09)], seg=6)
    b.add(v, f, "dark")
    v, f = loft([(1.9, 0.13, 0.13), (2.05, 0.13, 0.13)], seg=6)
    b.add(v, f, "glass")
    v, f = box(0, -0.25, -0.45, 0.28, 0.35, 0.7)
    b.add(v, f, "dark", RX(-15))
    v, f = box(0, 0.3, 0.32, 0.12, 0.9, 0.12)
    b.add(v, f, "orange")
    return b


def turret_base():
    b = Builder("Turret_Base")
    v, f = loft([(0.0, 1.6, 1.6), (0.5, 1.6, 1.6), (0.7, 1.2, 1.2), (2.2, 0.7, 0.7), (2.4, 0.9, 0.9), (2.6, 0.9, 0.9)], seg=8)
    b.add(v, f, "dark", UP)
    v, f = loft([(0.5, 1.62, 1.62), (0.6, 1.62, 1.62)], seg=8)
    b.add(v, f, "yellow", UP)
    return b


def turret_head():
    b = Builder("Turret_Head")
    v, f = rock(1.0, 3, jitter=0.0, subdiv=1, stretch=(1.0, 1.2, 0.8))
    b.add(v, f, "light")
    for sx in (-0.4, 0.4):
        v, f = loft([(0.5, 0.16, 0.16), (2.4, 0.16, 0.16)], seg=6)
        b.add(v, f, "dark", T(sx, 0, 0))
        v, f = loft([(2.4, 0.2, 0.2), (2.6, 0.2, 0.2)], seg=6)
        b.add(v, f, "red", T(sx, 0, 0))
    v, f = rock(0.25, 4, jitter=0.0, subdiv=1)
    b.add(v, f, "glass", T(0, 0.75, 0.45))
    return b


def eyes(b, positions, r=0.32, pupil="black"):
    for (x, y, z) in positions:
        v, f = rock(r, 5, jitter=0.0, subdiv=1)
        b.add(v, f, "white", T(x, y, z))
        v, f = rock(r * 0.5, 6, jitter=0.0, subdiv=1)
        b.add(v, f, pupil, T(x, y + r * 0.7, z))


def alien_iceling():
    """Криона: ледяной шар с шипами."""
    b = Builder("Alien_Iceling")
    v, f = rock(1.4, 11, jitter=0.12, subdiv=1)
    b.add(v, f, "ice")
    rnd = random.Random(12)
    for i in range(9):
        theta = rnd.uniform(0, 2 * math.pi)
        phi = rnd.uniform(-0.2, 1.3)
        d = Vector((math.cos(theta) * math.cos(phi), math.sin(theta) * math.cos(phi), math.sin(phi)))
        if d.y > 0.55:
            continue  # спереди оставляем место под глаза
        m = Matrix.Translation(d * 1.1) @ d.to_track_quat("Y", "Z").to_matrix().to_4x4()
        v, f = loft([(0, 0.32, 0.32), (1.1, 0, 0)], seg=5)
        b.add(v, f, "white", m)
    eyes(b, [(-0.55, 1.2, 0.35), (0.55, 1.2, 0.35)], r=0.5, pupil="blue")
    return b


def alien_ember():
    """Игнис: огненная капля."""
    b = Builder("Alien_Ember")
    v, f = loft([(-1.3, 0, 0), (-1.1, 0.8, 0.8), (-0.4, 1.25, 1.25), (0.5, 1.0, 1.0), (1.3, 0.45, 0.45), (2.4, 0, 0)], seg=8)
    b.add(v, f, "lava", UP)
    v, f = loft([(0.9, 0.5, 0.5), (1.6, 0.3, 0.3), (2.0, 0, 0)], seg=8)
    b.add(v, f, "yellow", UP @ T(0, 0, 0.3))
    eyes(b, [(-0.48, 1.0, 0.05), (0.48, 1.0, 0.05)], r=0.45)
    return b


def alien_sporik():
    """Мицелла: летающий гриб."""
    b = Builder("Alien_Sporik")
    v, f = loft([(0.0, 1.9, 1.9), (0.5, 1.8, 1.8), (1.2, 1.2, 1.2), (1.6, 0, 0)], seg=10)
    b.add(v, f, "pink", UP)
    v, f = loft([(-0.05, 1.7, 1.7), (0.0, 1.9, 1.9)], seg=10)
    b.add(v, f, "white", UP)
    for i in range(5):
        a = 2 * math.pi * i / 5
        v, f = rock(0.25, 20 + i, jitter=0.0, subdiv=1)
        b.add(v, f, "white", T(math.cos(a) * 1.0, math.sin(a) * 1.0, 1.1))
    v, f = loft([(-1.4, 0.6, 0.6), (-0.6, 0.75, 0.75), (0.0, 0.7, 0.7)], seg=8)
    b.add(v, f, "white", UP)
    eyes(b, [(-0.32, 0.7, -0.55), (0.32, 0.7, -0.55)], r=0.3)
    return b


def alien_drone():
    """Кибра: робот-дрон с кольцом."""
    b = Builder("Alien_Drone")
    v, f = box(0, 0, 0, 1.8, 1.6, 1.6)
    b.add(v, f, "light")
    v, f = loft([(-0.15, 2.0, 2.0), (0.15, 2.0, 2.0)], seg=8)
    b.add(v, f, "dark", UP)
    v, f = box(0, 0.82, 0.15, 1.2, 0.1, 0.5)
    b.add(v, f, "black")
    v, f = box(0, 0.86, 0.15, 0.4, 0.1, 0.3)
    b.add(v, f, "red")
    v, f = loft([(0.8, 0.08, 0.08), (1.6, 0.08, 0.08)], seg=6)
    b.add(v, f, "dark", UP)
    v, f = rock(0.2, 7, jitter=0.0, subdiv=1)
    b.add(v, f, "red", T(0, 0, 1.7))
    return b


def alien_jelly():
    """Аэрон: небесная медуза."""
    b = Builder("Alien_Jelly")
    v, f = loft([(-0.2, 1.7, 1.7), (0.0, 1.8, 1.8), (0.8, 1.5, 1.5), (1.5, 0.8, 0.8), (1.8, 0, 0)], seg=10)
    b.add(v, f, "purple", UP)
    for i in range(6):
        a = 2 * math.pi * i / 6
        x, y = math.cos(a) * 1.1, math.sin(a) * 1.1
        v, f = loft([(-2.4, 0, 0), (-1.6, 0.14, 0.14), (-0.8, 0.2, 0.2), (0.0, 0.18, 0.18)], seg=5)
        b.add(v, f, "pink", T(x, y, -0.1) @ UP @ RZ(20 * (i % 2 * 2 - 1)))
    eyes(b, [(-0.55, 1.4, 0.5), (0.55, 1.4, 0.5)], r=0.42)
    return b


def alien_saucer():
    """Ядро галактики: классическая тарелка с пилотом."""
    b = Builder("Alien_Saucer")
    v, f = loft([(-0.4, 0, 0), (-0.3, 1.2, 1.2), (0.0, 2.4, 2.4), (0.25, 2.2, 2.2), (0.45, 1.1, 1.1)], seg=12)
    b.add(v, f, "light", UP)
    v, f = loft([(-0.05, 2.45, 2.45), (0.08, 2.45, 2.45)], seg=12)
    b.add(v, f, "lime", UP)
    # купол в Roblox делается полупрозрачным кодом, тут он отдельным цветом
    v, f = loft([(0.4, 1.0, 1.0), (0.7, 0.95, 0.95)], seg=10)
    b.add(v, f, "glass", UP)
    v, f = rock(0.6, 8, jitter=0.0, subdiv=1)
    b.add(v, f, "green", T(0, 0, 1.1))
    eyes(b, [(-0.24, 0.5, 1.25), (0.24, 0.5, 1.25)], r=0.22)
    return b


def asteroid(i):
    b = Builder(f"Asteroid_{i}")
    v, f = rock(3.0, 100 + i, jitter=0.28, subdiv=1, stretch=(1.0, 0.85 + 0.1 * i, 0.8))
    b.add(v, f, "brown")
    return b


def crystal():
    b = Builder("Crystal")
    v, f = loft([(-1.2, 0, 0), (-0.2, 0.7, 0.7), (0.4, 0.6, 0.6), (1.6, 0, 0)], seg=6)
    b.add(v, f, "glass", UP)
    return b


def repair_kit():
    b = Builder("RepairKit")
    v, f = box(0, 0, 0, 2.2, 1.4, 1.6)
    b.add(v, f, "white")
    v, f = box(0, 0, 0, 1.4, 1.46, 0.4)
    b.add(v, f, "green")
    v, f = box(0, 0, 0, 0.4, 1.46, 1.2)
    b.add(v, f, "green")
    return b


def decor():
    out = []
    for i, (r, st) in enumerate([(4.0, (1.2, 1.0, 0.7)), (6.0, (1.0, 1.3, 0.6))], start=1):
        b = Builder(f"Rock_{i}")
        v, f = rock(r, 200 + i, jitter=0.3, subdiv=1, stretch=st)
        b.add(v, f, "light")
        out.append(b)
    b = Builder("Spike")
    v, f = loft([(0, 1.4, 1.4), (6.0, 0.5, 0.5), (8.0, 0, 0)], seg=6)
    b.add(v, f, "light", UP)
    out.append(b)
    b = Builder("ShroomTree")
    v, f = loft([(0, 0.9, 0.9), (6.0, 0.6, 0.6), (7.0, 0.7, 0.7)], seg=8)
    b.add(v, f, "white", UP)
    v, f = loft([(6.6, 4.5, 4.5), (7.4, 4.3, 4.3), (8.6, 3.0, 3.0), (9.4, 0, 0)], seg=10)
    b.add(v, f, "pink", UP)
    out.append(b)
    b = Builder("LaunchTower")
    for sx in (-1, 1):
        for sy in (-1, 1):
            v, f = box(sx * 2.0 + 6.0, sy * 2.0, 15.0, 0.5, 0.5, 30.0)
            b.add(v, f, "red")
    for z in range(2, 30, 4):
        v, f = box(6.0, 0, z, 4.5, 4.5, 0.35)
        b.add(v, f, "dark")
    v, f = box(3.2, 0, 22.0, 2.8, 0.8, 0.5)
    b.add(v, f, "dark")
    out.append(b)
    return out


# ---------------------------------------------------------------- scene
def clear_scene():
    for obj in list(bpy.data.objects):
        bpy.data.objects.remove(obj, do_unlink=True)
    for mesh in list(bpy.data.meshes):
        bpy.data.meshes.remove(mesh)


def bbox(obj):
    pts = [obj.matrix_world @ v.co for v in obj.data.vertices]
    lo = Vector((min(p.x for p in pts), min(p.y for p in pts), min(p.z for p in pts)))
    hi = Vector((max(p.x for p in pts), max(p.y for p in pts), max(p.z for p in pts)))
    return lo, hi


def recenter(obj):
    """Переносит origin в центр габаритов (так делает и импортёр Roblox)."""
    lo, hi = bbox(obj)
    c = (lo + hi) / 2
    obj.data.transform(Matrix.Translation(-c))
    obj.location = c
    return c, hi - lo


def to_roblox(v):
    # Blender (x, y, z) -> Roblox (x, z, -y)
    return [round(v.x, 4), round(v.z, 4), round(-v.y, 4)]


def size_to_roblox(s):
    return [round(s.x, 4), round(s.z, 4), round(s.y, 4)]


def write_luau_layout(path, layout):
    lines = [
        "-- СГЕНЕРИРОВАНО blender/models.py, руками не править: перезапусти скрипт.",
        "-- Положение и размер каждого модуля корабля относительно центра корабля (стады).",
        "-- Ось -Z это нос корабля (LookVector), +Y это верх.",
        "",
        "local ShipLayout = {}",
        "",
        "ShipLayout.Modules = {",
    ]
    for name, d in sorted(layout["modules"].items()):
        c, s = d["center"], d["size"]
        lines.append(
            f"\t{name} = {{ center = Vector3.new({c[0]}, {c[1]}, {c[2]}), size = Vector3.new({s[0]}, {s[1]}, {s[2]}) }},"
        )
    lines.append("}")
    lines.append("")
    lines.append("-- Сопла двигателей: тут код рисует неоновое свечение и огонь.")
    lines.append("ShipLayout.Nozzles = {")
    for tier, nozzles in sorted(layout["nozzles"].items()):
        items = ", ".join(
            f"{{ pos = Vector3.new({n['pos'][0]}, {n['pos'][1]}, {n['pos'][2]}), radius = {n['radius']} }}" for n in nozzles
        )
        lines.append(f"\t[{tier}] = {{ {items} }},")
    lines.append("}")
    lines.append("")
    lines.append("-- Размеры остальных моделей (пришельцы, астероиды, декор).")
    lines.append("ShipLayout.Props = {")
    for name, d in sorted(layout["props"].items()):
        s = d["size"]
        lines.append(f"\t{name} = Vector3.new({s[0]}, {s[1]}, {s[2]}),")
    lines.append("}")
    lines.append("")
    lines.append("return ShipLayout")
    with open(path, "w", encoding="utf-8") as fh:
        fh.write("\n".join(lines) + "\n")


def setup_render(out_dir):
    scene = bpy.context.scene
    scene.render.engine = "CYCLES"
    scene.cycles.samples = 48
    scene.cycles.device = "CPU"
    scene.render.resolution_x = 1600
    scene.render.resolution_y = 900
    scene.view_settings.view_transform = "AgX" if "AgX" in [i.identifier for i in scene.view_settings.bl_rna.properties["view_transform"].enum_items] else "Filmic"
    world = bpy.data.worlds.new("Space")
    if not world.use_nodes:
        world.use_nodes = True
    bg = world.node_tree.nodes["Background"]
    bg.inputs["Color"].default_value = (0.015, 0.02, 0.06, 1)
    bg.inputs["Strength"].default_value = 1.0
    scene.world = world
    sun = bpy.data.objects.new("Sun", bpy.data.lights.new("Sun", "SUN"))
    sun.data.energy = 5.5
    sun.rotation_euler = (math.radians(50), math.radians(10), math.radians(-35))
    scene.collection.objects.link(sun)
    fill = bpy.data.objects.new("Fill", bpy.data.lights.new("Fill", "SUN"))
    fill.data.energy = 2.0
    fill.data.color = (0.5, 0.6, 1.0)
    fill.rotation_euler = (math.radians(-60), math.radians(0), math.radians(140))
    scene.collection.objects.link(fill)
    cam = bpy.data.objects.new("Cam", bpy.data.cameras.new("Cam"))
    scene.collection.objects.link(cam)
    scene.camera = cam
    return cam


def look_at(cam, eye, target, lens=40):
    cam.location = eye
    d = Vector(target) - Vector(eye)
    cam.rotation_euler = d.to_track_quat("-Z", "Y").to_euler()
    cam.data.lens = lens


def render_to(path):
    bpy.context.scene.render.filepath = path
    bpy.ops.render.render(write_still=True)


def main():
    argv = sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else sys.argv[1:]
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", default=os.path.join(HERE, "out"))
    ap.add_argument("--render", action="store_true", help="отрендерить превью в out/")
    ap.add_argument("--layout", default=os.path.join(HERE, "..", "src", "shared", "ShipLayout.luau"))
    args = ap.parse_args(argv)
    os.makedirs(args.out, exist_ok=True)

    clear_scene()
    img = make_palette_image(os.path.join(args.out, "palette.png"))
    mat = make_material(img)

    layout = {"modules": {}, "nozzles": {}, "props": {}}
    objects = {}

    # --- модули корабля: показ рядами, уровень 1..3 слева направо
    for tier in (1, 2, 3):
        show = Vector(((tier - 2) * 18.0, 0, 0))
        parts = [hull(tier), wings(tier), antenna(tier)]
        eng, nozzles = engine(tier)
        parts.append(eng)
        layout["nozzles"][tier] = [{"pos": to_roblox(Vector(p)), "radius": round(r, 3)} for p, r in nozzles]
        for b in parts:
            obj = b.build(mat)
            c, s = recenter(obj)
            layout["modules"][obj.name] = {"center": to_roblox(c), "size": size_to_roblox(s)}
            obj.location = c + show
            objects[obj.name] = obj

    obj = booster().build(mat)
    c, s = recenter(obj)
    layout["modules"]["Booster"] = {"center": to_roblox(c), "size": size_to_roblox(s)}
    obj.location = c + Vector((0, 0, -12))
    obj.hide_render = True  # на превью не нужен, но в FBX уходит

    # --- пришельцы и предметы: ряд ниже кораблей
    props = [alien_iceling(), alien_ember(), alien_sporik(), alien_drone(), alien_jelly(), alien_saucer(),
             blaster(), turret_base(), turret_head(), crystal(), repair_kit(),
             asteroid(1), asteroid(2), asteroid(3)] + decor()
    x = -36.0
    for b in props:
        obj = b.build(mat)
        c, s = recenter(obj)
        layout["props"][obj.name] = {"size": size_to_roblox(s)}
        obj.location = Vector((x + s.x / 2, -30.0, s.z / 2))
        x += s.x + 2.5
        objects[obj.name] = obj
        if obj.name in ("LaunchTower",) or obj.name.startswith(("Rock_", "Spike", "ShroomTree", "Asteroid")):
            obj.hide_render = True

    # --- экспорт
    fbx_path = os.path.join(args.out, "obleti_assets.fbx")
    bpy.ops.object.select_all(action="DESELECT")
    for o in bpy.context.scene.objects:
        if o.type == "MESH":
            o.select_set(True)
    bpy.ops.export_scene.fbx(
        filepath=fbx_path,
        use_selection=True,
        object_types={"MESH"},
        apply_unit_scale=True,
        apply_scale_options="FBX_SCALE_UNITS",
        axis_forward="-Z",
        axis_up="Y",
        path_mode="COPY",
        embed_textures=True,
        mesh_smooth_type="FACE",
    )
    with open(os.path.join(args.out, "layout.json"), "w", encoding="utf-8") as fh:
        json.dump(layout, fh, indent=1, ensure_ascii=False)
    write_luau_layout(os.path.abspath(args.layout), layout)
    bpy.ops.wm.save_as_mainfile(filepath=os.path.join(args.out, "obleti_assets.blend"))

    tris = sum(sum(len(p.vertices) - 2 for p in o.data.polygons) for o in bpy.context.scene.objects if o.type == "MESH")
    print(f"[models] objects: {len(objects) + 1}, triangles total: {tris}")
    print(f"[models] FBX:    {fbx_path}")
    print(f"[models] layout: {os.path.abspath(args.layout)}")

    if args.render:
        cam = setup_render(args.out)
        for o in bpy.context.scene.objects:
            if o.type == "MESH" and o.location.y < -20:
                o.hide_render = True
        look_at(cam, (30, 34, 18), (0, -1.5, -1), lens=30)
        render_to(os.path.join(args.out, "preview_ships.png"))
        for o in bpy.context.scene.objects:
            if o.type == "MESH":
                o.hide_render = not (o.location.y < -20 and o.name.startswith(("Alien_", "Turret", "Blaster", "Crystal", "RepairKit")))
        shown = [o for o in bpy.context.scene.objects if o.type == "MESH" and not o.hide_render]
        lo = min(o.location.x - o.dimensions.x / 2 for o in shown)
        hi = max(o.location.x + o.dimensions.x / 2 for o in shown)
        cx = (lo + hi) / 2
        dist = ((hi - lo) / 2 + 2.0) / (18 / 34)
        look_at(cam, (cx, -30 + dist, dist * 0.18), (cx, -30, 1.2), lens=34)
        render_to(os.path.join(args.out, "preview_aliens.png"))


if __name__ == "__main__":
    main()
