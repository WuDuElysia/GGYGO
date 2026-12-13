"""@file eden_meadow.py
@brief 制作星庭泥土分区、贴地花叶和池岸砾石，单位为米，不改变地形或落脚面。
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


def curved_blade(mesh, root, axis, width, colour, lift):
    """三段弧形叶脉，叶尖向外回弯。根部收窄，防止远看像一排菱形色块。"""
    base = mesh.pt(root, tint(colour, .21))
    first = root + axis * .34 + Z * (lift * .91)
    mid = root + axis * .69 + Z * lift
    a = mesh.pt(first - width * .93, tint(colour, .51))
    b = mesh.pt(first + Z * (.23 * lift), tint(colour, .82))
    c = mesh.pt(first + width * .94, tint(colour, .66))
    d = mesh.pt(mid - width * .76, tint(colour, .72))
    e = mesh.pt(mid + Z * (.17 * lift), tint(colour, 1.14))
    f = mesh.pt(mid + width * .64, tint(colour, .93))
    tip = mesh.pt(root + axis - width * .45, tint(colour, 1.26))
    mesh.face(base, b, a)
    mesh.face(base, c, b)
    mesh.face(a, b, e, d)
    mesh.face(b, c, f, e)
    mesh.face(d, e, tip)
    mesh.face(e, f, tip)


def pebble(mesh, root, axis, size, colour, rng, depth=.004):
    """六片错位的石肩及石顶。底圈埋入泥层，坡岸按石块大小留出埋深。"""
    uniform = rng.uniform
    base, rim = [], []
    for j in range(6):
        phase = j * tau / 6 + uniform(-.18, .18)
        side = polar(axis, size * cos(phase)) + polar(axis + tau / 4, size * .71 * sin(phase))
        side *= uniform(.83, 1.09)
        base.append(mesh.pt(root + side - Z * depth, tint(colour, .29)))
        rim.append(mesh.pt(root + side * .72 + Z * size * uniform(.18, .36),
                           tint(colour, uniform(.67, 1.21))))
    top = mesh.pt(root + Z * size * .44, tint(colour, 1.16))
    for j in range(6):
        mesh.face(base[j - 1], base[j], rim[j], rim[j - 1], slot=1)
        mesh.face(top, rim[j - 1], rim[j], slot=1)


def waterline(mesh, landscape, regions):
    """取地面网格与水面相交的轮廓。按岸坡和疏密分布半浸水砾石，避开完整的石圈。"""
    level = -.16
    rng = random.Random(90413)
    cuts = {}
    for edge in landscape.edges:
        u, v = (landscape.vertices[i].co for i in edge.vertices)
        if (u.z < level) == (v.z < level):
            continue
        point = u.lerp(v, (level - u.z) / (v.z - u.z))
        # 远山也可能低于水面，只取三池湿岸。坐标从 Blender 的 Y 翻回关卡方向。
        if regions[int((128 - point.y) * 8), int((point.x + 64) * 8), 3] >= 128:
            cuts[edge.key] = Vector((point.x, -point.y, level))
    if not cuts:
        raise RuntimeError('未找到地表与水面的交线')
    for face in landscape.polygons:
        if not any(k in cuts for k in face.edge_keys):
            continue
        points = [cuts[k] for k in face.edge_keys if k in cuts]
        for a, b in zip(points[::2], points[1::2]):
            span = b - a
            if span.length < .008:
                continue
            across = Vector((-span.y, span.x, 0)).normalized()
            # 从面法线求横向坡度，让每簇石头的高度随岸坡变化。
            n = face.normal
            climb = (across.y * n.y - across.x * n.x) / n.z
            phase = 1.31 * a.x - .87 * a.y
            shoal = .52 + .32 * sin(phase) + .20 * cos(a.x * 3.9 + a.y * 2.6)
            count = int(span.length * (2.7 + 6.5 * shoal) + rng.random())
            for i in range(count):
                pos = a.lerp(b, (i + rng.random()) / count)
                size = rng.uniform(.045, .139) * (.83 + .42 * shoal)
                colour = mix((.105, .115, .116), (.49, .394, .275), rng.random())
                for k in range(1 + int(rng.random() + shoal * 1.7)):
                    radius = size / (1 + k * .59)
                    shift = rng.uniform(-.38, .67) * size
                    if k:
                        shift += (.08 + .082 * k) * (1 if climb > 0 else -1)
                    base = pos + across * shift + Z * (shift * climb - .035 * radius)
                    pebble(mesh, base, rng.random() * tau, radius, colour, rng, radius * .56)


def ground_litter(mesh, regions):
    """只在战斗平地内生成无碰撞的碎石和落叶，按地表分区取样，网格底部埋入地面。"""
    rng = random.Random(32091)
    uniform = rng.uniform
    for _ in range(3900):
        distance = 43.5 * sqrt(rng.random())
        center = Vector((62, 0, 0)) + polar(uniform(0, tau), distance)
        grit, petals, grass, _wet = regions[int((center.y + 128) * 8), int((center.x + 64) * 8)] / 255.
        if rng.random() < .64 * grass:
            continue
        bearing = uniform(0, tau)
        if rng.random() < .22 + .6 * grit:
            colour = mix((.074, .059, .049), (.31, .251, .191), rng.random())
            for k in range(rng.randint(2, 5)):
                root = center + polar(bearing, uniform(-.41, .41)) + polar(bearing + tau / 4, uniform(-.13, .13))
                size = uniform(.026, .078) / (1 + .32 * k)
                axis = uniform(0, tau)
                pebble(mesh, root, axis, size, colour, rng)
        if rng.random() < .24 + .65 * petals:
            for j in range(rng.randint(2, 5)):
                root = center + polar(uniform(0, tau), uniform(.01, .54), .003)
                az = bearing + uniform(-1.4, 1.4)
                size = uniform(.054, .139)
                pigment = mix((.16, .069, .018), (.46, .267, .053), rng.random())
                curved_blade(mesh, root, polar(az, size, uniform(.001, .012)),
                             polar(az + tau / 4, .18 * size), pigment, size * .071)


def _build_field(part_class, landscape, regions):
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
            leaf = mix((0.027, 0.092, 0.043), (0.225, 0.33, 0.082), uniform(0.0, 0.87))
            for k in range(5):
                az = k * 2.4 + axis + 0.37 * j
                length = uniform(0.10, 0.25) * size
                blade = polar(az, length * 0.85, length * uniform(0.37, 0.79)) + polar(axis, length * 0.43)
                width = polar(az + tau / 4, length * uniform(0.045, 0.112))
                curved_blade(mesh, root, blade, width, tint(leaf, uniform(0.72, 1.28)), length * 0.21)
            if bloom and (j == 0 or rng.random() < 0.46):
                meadow_floret(mesh, root, uniform(0, tau), size * uniform(0.71, 1.21), hue)
    garden_path(mesh, landscape)
    ground_litter(mesh, regions)
    waterline(mesh, landscape, regions)
    mesh.finish()


def moonfield(part_class, landscape, regions):
    """共享网格工具的花心扰动使用独立种子，单独导出和整场制作得到相同的模型。"""
    state = random.getstate()
    random.seed(148)
    try:
        _build_field(part_class, landscape, regions)
    finally:
        random.setstate(state)


def soil_regions(destination):
    """按真实池岸和踏石中线烘焙泥砾、落瓣、低草、湿度。覆盖 256 米见方，每像素 12.5 厘米。"""
    import numpy as np
    from eden_reflections import PONDS, write_texture

    def ease(t):
        a = np.clip(t, 0, 1)
        return a * a * (3 - 2 * a)

    lattice = np.random.default_rng(52309).uniform(-1, 1, (1024, 1024)).astype('f')

    def noise(u, v):
        i = np.floor(u).astype('i')
        j = np.floor(v).astype('i')
        a, b = ease(u - i), ease(v - j)
        row = lattice[j % 1024, i % 1024] * (1 - a) + lattice[j % 1024, (i + 1) % 1024] * a
        nxt = lattice[(j + 1) % 1024, i % 1024] * (1 - a) + lattice[(j + 1) % 1024, (i + 1) % 1024] * a
        return row * (1 - b) + nxt * b

    regions = np.empty((2048, 2048, 4), dtype='u1')
    x = (np.arange(2048, dtype='f')[None, :] + .5) / 8 - 64
    for row in range(0, 2048, 64):
        y = (np.arange(row, row + 64, dtype='f')[:, None] + .5) / 8 - 128
        # 与 sculpt_eden 的地形、石径和池塘共用平面坐标，避免在岩岸上产生规整的椭圆。
        shore = np.full((64, 2048), 512., dtype='f')
        for cx, cy, rx, ry in PONDS:
            u, v = (x - cx) / rx, (y - cy) / ry
            a = np.arctan2(v, u)
            edge = 1 + .063 * np.sin(4 * a) + .087 * np.cos(3 * a) + .034 * np.cos(7 * a)
            shore = np.minimum(shore, (np.hypot(u, v) - edge) * ry)
        flow = y + 3.1 * np.sin(.139 * x + .057 * y) + 1.34 * np.sin(.31 * x - .11 * y)
        u = x + 1.72 * noise(y * .18, x * .16)
        v = flow + 1.27 * noise(x * .24, y * .17)
        bed = noise(u * .10, v * .15)
        fine = noise(x * 1.32, y * 1.32) + .57 * noise(x * 4.13, y * 4.13)
        strata = .52 * bed + .37 * noise(u * .26, v * .45) + .22 * fine
        drive = np.abs(y - 1.6 * np.sin(.144 * x)) + .54 * strata
        path = ease((2.44 - drive) / 1.29) * ease((28 - x) / 10)
        arena = ease((37 + 6 * strata - np.hypot(x - 62, y)) / 24)
        wet = ease((5.3 + 2.1 * strata - shore) / 5)
        grit = ease((1.65 + 1.7 * strata - shore) / 3.4)
        grit += .79 * ease((noise(v * .12, u * .16) + .39 * strata - .28) * 1.72)
        grit += .41 * path + .16 * fine
        bloom = noise((u + 13) * .19, v * .37) + .4 * np.sin(flow * .89) + .15 * fine
        petals = ease(.22 + .76 * bloom + .25 * path) * (1 - .86 * wet)
        grass = ease(.69 - .39 * arena + .77 * strata + .15 * np.sin(.89 * flow))
        grass *= (1 - path) * (1 - .82 * wet)
        channels = np.stack((grit, petals, grass, wet), axis=-1)
        regions[row:row + 64] = np.rint(np.clip(channels, 0, 1) * 255).astype('u1')
    if destination is not None:
        write_texture(destination, regions)
    return regions
