"""@file eden_meadow.py
@brief 制作星庭战斗区贴地的折叶与低矮星花，单位为米，不改变地形或落脚面。
"""

import random
from math import cos, sin, sqrt, tau

from mathutils import Vector

from eden_highland import Z, mix, polar, tint


def meadow_floret(mesh, base, phase, size, pigment):
    """一朵花共用一条弯茎，两层花被错开，花心稍高于内层。"""
    reach = polar(phase, 0.046 * size, 0.178 * size)
    head = base + reach
    mesh.tube([base, base + reach * 0.51 + polar(phase + 1.7, 0.013), head],
              [0.004, 0.003, 0.002], (0.065, 0.28, 0.12), 3)
    for k in range(8):
        direction = phase + k * tau / 8
        inner = k % 2
        length = (0.086 if not inner else 0.055) * size
        opening = (0.032 + inner * 0.017 + 0.031 * cos(direction - phase)) * size
        petal = polar(direction, length, opening)
        side = polar(direction + tau / 4, 0.024 * size)
        color = tint(pigment, (1.03 - inner * 0.28) * (1.0 + 0.13 * sin(direction)))
        root = mesh.pt(head, (0.91, 0.47, 0.128))
        left = mesh.pt(head + petal * 0.54 - side, color)
        ridge = mesh.pt(head + petal * 0.61 - Z * 0.009 * size, tint(color, 0.66))
        right = mesh.pt(head + petal * 0.54 + side, tint(color, 0.89))
        tip = mesh.pt(head + petal, tint(color, 1.34))
        mesh.face(root, left, ridge)
        mesh.face(root, ridge, right)
        mesh.face(left, tip, ridge)
        mesh.face(ridge, tip, right)
    mesh.ell(head + Z * 0.017 * size, (0.019 * size, 0.019 * size, 0.023 * size),
             (1.93, 1.29, 0.27), 5, 2, jitter=0.03)


def stone_border(mesh, origin, axis, width, depth, rng, engraved):
    """三圈切面让踏石的边缘在斜光下可读。石顶的花饰沿用玻璃踏面上的八瓣轮廓。"""
    color = mix((0.17, 0.23, 0.24), (0.55, 0.54, 0.42), rng.random())
    contour = []
    for j in range(13):
        angle = (j + rng.uniform(-0.21, 0.21)) * tau / 13
        contour.append((polar(axis, cos(angle) * width) + polar(axis + tau / 4, sin(angle) * depth))
                       * rng.uniform(0.82, 1.03))
    rings = []
    for scale, z, light in ((1.02, -0.079, 0.29), (0.994, -0.023, 0.69), (0.922, 0.0, 1.14)):
        ring = [mesh.pt(origin + d * scale + Z * z, tint(color, light * rng.uniform(0.86, 1.06)))
                for d in contour]
        if rings:
            for i in range(13):
                mesh.face(rings[-1][i - 1], rings[-1][i], ring[i], ring[i - 1], slot=1)
        rings.append(ring)
    top = mesh.pt(origin, tint(color, 1.02))
    for i in range(13):
        mesh.face(top, ring[i - 1], ring[i], slot=1)
    if not engraved:
        return
    radius = min(width, depth) * 0.69
    metal = (0.96, 0.7, 0.29)
    for k in range(8):
        turn = axis + k * tau / 8
        rim = [origin + polar(turn + t * tau / 8, radius, 0.002) for t in [-0.43 + j * 0.086 for j in range(11)]]
        mesh.tube(rim, [0.004] * len(rim), metal, 5)
        arc = []
        for j in range(25):
            t = tau * j / 24
            radial = polar(turn, radius * (0.48 - 0.40 * cos(t)))
            side = polar(turn + tau / 4, radius * 0.118 * sin(t) * (1 - 0.33 * cos(t)), 0.003)
            arc.append(origin + radial + side)
        mesh.tube(arc, [0.004] * len(arc), metal, 5)
    mesh.ell(origin + Z * 0.003, (0.026, 0.026, 0.008), (0.5, 1.16, 1.43), 8, 3)


def garden_path(mesh, landscape):
    """从已有石径末端延伸至草地。沿地表插值摆放石片、贴地苔叶和落花。"""
    rng = random.Random(7603)
    rand = rng.uniform
    z = [p.co.z for p in landscape.vertices]

    def ground(x, y):
        u, v = (x + 62) / 1.04, (y + 112) / 1.04
        i = int(u) + 243 * int(v)
        a, b = u % 1, v % 1
        elevation = ((1 - a) * z[i] + a * z[i + 1]) * (1 - b) + ((1 - a) * z[i + 243] + a * z[i + 244]) * b
        return Vector((x, y, elevation))

    for j in range(12):
        x = 8.18 + j * 1.08
        center = 1.6 * sin(0.144 * x)
        y = center + (0.27 if j % 2 else -0.27) + rand(-0.09, 0.09)
        angle = 0.22 * cos(0.144 * x) + rand(-0.12, 0.12)
        size = min(1, (14 - j) * 0.22)
        root = ground(x, y) + Z * rand(0.019, 0.041)
        stone_border(mesh, root, angle, 0.52 * size, rand(0.62, 0.81) * size, rng, j in (0, 4, 8))
        for _ in range(8):
            turn = rand(0, tau)
            pos = root + polar(turn, rand(0.22, 0.39) * size, 0.004)
            mesh.leaf(pos, polar(turn + 1.27, 0.067, 0.009), polar(turn - 0.3, 0.02),
                      rng.choice(((0.93, 0.79, 0.55), (0.41, 0.63, 0.85), (0.74, 0.56, 0.81))), 0.009)
        for sign in (-1, 1):
            edge = center + sign * rand(0.96, 1.41)
            stone_border(mesh, ground(x, edge) + Z * 0.016, angle + 1.47, rand(0.13, 0.27), rand(0.16, 0.38), rng, False)
    for _ in range(510):
        x = rand(1.3, 22.0)
        y = 1.6 * sin(0.144 * x) + rng.choice((-1, 1)) * rand(0.78, 2.26)
        base = ground(x, y) - Z * 0.006
        hue = mix((0.021, 0.14, 0.085), (0.3, 0.6, 0.24), rng.random())
        for j in range(9):
            a = j * 2.4
            mesh.leaf(base, polar(a, rand(0.06, 0.18), rand(0.03, 0.12)), polar(a + tau / 4, 0.034), hue, 0.019)
        if rng.random() < 0.36:
            meadow_floret(mesh, base, rand(0, tau), rand(0.43, 1.1), (0.81, 1.08, 1.64))


def _build_field(part_class, landscape):
    """沿场地边缘和草浪生成花岛，短叶保留在场心，长茎退到两侧。"""
    rng = random.Random(12077)
    uniform = rng.uniform
    mesh = part_class('SM_Moonfield', 'Moonflower+Rock')
    pigments = [(0.49, 0.82, 1.5), (0.91, 0.73, 1.43), (1.3, 1.09, 0.58), (0.94, 1.2, 1.28)]
    for _ in range(4900):
        a = uniform(0, tau)
        r = 44.8 * sqrt(rng.random())
        x, y = 62 + r * cos(a), r * sin(a)
        flow = y + 3.1 * sin(0.139 * x + 0.057 * y) + 1.34 * sin(0.31 * x - 0.11 * y)
        ridge = 0.55 * sin(0.89 * flow) + 0.36 * cos(x * 0.32 - 0.13 * y) + 0.27 * sin(1.98 * y - 1.16 * x)
        belt = abs(r - 38 - 2.8 * sin(6 * a)) < 1.85
        bloom = belt or (ridge > 0.48 and r > 6.3)
        if not bloom and (ridge < -0.28 or rng.random() < 0.41):
            continue
        center = Vector((x, y, -0.009))
        axis = 0.58 * sin(0.51 * x - 0.24 * y) + 0.33 * cos(0.62 * y)
        hue = rng.choices(pigments, [4, 2, 1, 4])[0]
        size = uniform(0.57, 1.0) * (1.34 if belt else 1.0)
        for j in range(rng.randint(3, 7)):
            root = center + polar(axis, uniform(-1.02, 1.02)) + polar(axis + tau / 4, uniform(-0.42, 0.42))
            leaf = mix((0.032, 0.171, 0.151), (0.33, 0.59, 0.17), uniform(0.0, 0.87))
            for k in range(5):
                az = k * 2.4 + axis + 0.37 * j
                length = uniform(0.10, 0.25) * size
                blade = polar(az, length * 0.85, length * uniform(0.37, 0.79)) + polar(axis, length * 0.43)
                width = polar(az + tau / 4, length * uniform(0.09, 0.21))
                mesh.leaf(root, blade, width, tint(leaf, uniform(0.72, 1.28)), length * 0.18)
            if bloom and (j == 0 or rng.random() < 0.46):
                meadow_floret(mesh, root, uniform(0, tau), size * uniform(0.71, 1.21), hue)
    garden_path(mesh, landscape)
    mesh.finish()


def moonfield(part_class, landscape):
    """共享网格工具的花心扰动使用独立种子，单独导出和整场制作得到相同的模型。"""
    state = random.getstate()
    random.seed(148)
    try:
        _build_field(part_class, landscape)
    finally:
        random.setstate(state)


def turf_masks(destination):
    """离线绘制无缝的草叶明暗、落瓣和叶脊高度。按 sRGB 编码以便和普通颜色贴图同样导入。"""
    import numpy as np
    from paint_sky import png

    rng = np.random.default_rng(9921)
    n = 1024
    v, u = np.mgrid[:n, :n].astype('f') / n
    value = np.full_like(v, 0.33)
    height = np.zeros_like(v)
    petals = np.zeros_like(v)
    curl = 0.49 * np.sin(tau * (2 * v + u)) + 0.31 * np.cos(tau * (3 * u - v))
    for index, cells in enumerate((19, 27, 38, 43, 54, 41, 62, 74, 12)):
        x, y = (u * cells + 0.347 * index), (v * cells + 0.467 * index)
        randoms = rng.random((cells, cells, 4), dtype='f')
        a, b, c, e = randoms[y.astype(int) % cells, x.astype(int) % cells].transpose(2, 0, 1)
        x = x % 1 - 0.5 + (a - 0.5) * 0.17
        y = y % 1 - 0.5 + (b - 0.5) * 0.21
        angle = curl + (e - 0.5) * 1.84
        cs, sn = np.cos(angle), np.sin(angle)
        axial = (cs * x + sn * y) / (0.24 + 0.156 * b)
        along = np.maximum(0.0, 1.0 - axial * axial)
        lateral = -sn * x + cs * y + (b - 0.5) * 0.19 * along
        if index == 8:
            petals += (c > 0.42) * np.clip(6 * (1 - (axial * 3.2)**2 - (lateral * 19)**2), 0, 1)
            continue
        rib = np.maximum(0, along - np.abs(lateral) / (0.057 + 0.079 * c))
        paint = np.clip(rib * 5, 0, 1)
        value += (0.08 + 0.58 * a + 0.15 * (lateral > 0) - value) * paint
        height = np.maximum(height * 0.97, rib)
    data = np.stack((value, petals, height), axis=2)
    png(destination, np.round(255.0 * np.clip(data, 0, 1) ** (1 / 2.2)))
