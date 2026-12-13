"""星庭高模部件。独立种子保证修形不会改变其它物种和路线。"""

import math
import random
from math import cos, pi, sin, tau

from mathutils import Vector as V

Z = V((0, 0, 1))


def polar(a, r, z=0):
    return V((r * cos(a), r * sin(a), z))


def tint(c, k):
    return tuple(v * k for v in c)


def mix(a, b, t):
    t = min(1.0, max(0.0, t))
    return tuple(x + (y - x) * t for x, y in zip(a, b))


def silver_fir(part, rng, slender):
    """独立枝轮、下垂的侧枝、折脊针叶簇。PCG 实例复用整棵树。"""
    r = rng.uniform
    height = 12.8 if slender else 8.9
    lean = polar(r(0, tau), 0.54)

    def stem(t):
        return Z * (height * t - 0.22) + lean * t * t

    part.tube(
        [stem(i / 21) for i in range(22)],
        [0.019 * height * (1 - i / 21) ** 1.3 + 0.008 for i in range(22)],
        (0.082, 0.047, 0.034),
        13,
        rib=0.044,
    )
    rings = 20 if slender else 16
    for j in range(rings):
        f = j / rings
        z = 0.105 + 0.89 * f
        branches = 6 + (j % 3)
        for b in range(branches):
            a = b * tau / branches + j * 2.39996 + r(-0.18, 0.18)
            origin = stem(z + r(-0.015, 0.015))
            radius = (0.25 + (2.05 if slender else 2.65) * (1 - f) ** 0.78) * r(0.77, 1.22)
            up = r(0.03, 0.32) + 0.35 * f

            def at(t):
                return origin + polar(a + 0.09 * t, radius * t, radius * (up * t**3 - 0.22 * sin(pi * t)))

            part.tube(
                [at(i / 5) for i in range(6)], [0.038 * (1 - i / 6) for i in range(6)], (0.031, 0.054, 0.041), 5
            )
            base = mix((0.006, 0.035, 0.040), (0.049, 0.195, 0.161), r(0.05, 0.56) + 0.39 * f)
            for i in range(9):
                t = 0.12 + 0.10 * i
                for side in (-1, 1):
                    p = at(t)
                    direct = a + side * (0.99 - 0.32 * t + r(-0.2, 0.22))
                    length = (0.14 + 0.24 * radius) * (1.13 - 0.57 * t) * r(0.68, 1.24)
                    normal = polar(direct + pi * 0.5, length * 0.20)
                    col = tint(base, r(0.63, 1.13))
                    # 枝尖分裂的轮廓在背光中留出缝隙。
                    for k in range(6):
                        u = k / 5
                        mid = p + polar(
                            direct, length * u, length * (0.29 * sin(pi * u) - 0.60 * u * u + 0.11 * u)
                        )
                        for m in (-1, 0, 1):
                            v = mid + normal * m * (0.05 + 0.91 * sin(pi * (0.06 + 0.91 * u)) ** 0.65)
                            if m:
                                v -= Z * length * (0.16 + r(0.01, 0.15)) * (1 - 0.49 * u)
                                v += polar(direct, length * r(-0.10, 0.19))
                            idx = part.pt(v, tint(col, (0.61 + 0.79 * u) * (1.32 if not m else 0.85)))
                            if k and m > -1:
                                part.face(idx - 4, idx - 3, idx, idx - 1)
                        if k in (1, 3):
                            for m in (-1, 1):
                                sub = polar(direct + m * 0.76, 0.41 * length, -length * r(0.16, 0.51))
                                part.leaf(mid, sub, normal * 0.43, tint(col, 1.4), 0.037)
    for k in range(13):
        part.leaf(
            stem(0.91 + k * 0.006),
            polar(k * 2.4, 0.24, 0.58),
            polar(k * 2.4 + 1.57, 0.1),
            (0.051, 0.19, 0.18),
            0.05,
        )


def ridges(mesh, fbm):
    """沿山体坡度计算残雪、岩壁受光和沟壑颜色，远层降低对比度。"""
    n = 1512
    for layer in range(3):
        prev = []
        for j in range(43):
            t = j / 42
            ring = []
            for i in range(n):
                angle = i * tau / n
                x, y = cos(angle), sin(angle)
                mass = fbm(x * 4.2 + layer * 8.2, y * 4.2, 5)
                ridge = fbm(x * 18 + layer * 3 + t * 0.9, y * 18 + t * 0.36, 5)
                crack = fbm(x * 66 - t * 2, y * 66 + layer, 3)
                valley = 0.64 + 0.36 * min(1, abs(y) * 2.8)
                elevation = (15 + layer * 12.5 + mass * 22 + 10 * ridge + crack * 2.3) * valley
                u = abs(ridge + crack * 0.15)
                radius = 116 + layer * 31 + t * 43 + mass * 8 + ridge * 11 + crack * 2.0
                altitude = -5.5 + (max(7, elevation) - 5.4 * u) * t**1.35
                p = V((62, 0, 0)) + polar(angle, radius, altitude)
                shade = fbm(x * 24 + 0.24, y * 24 + t * 0.77 + layer * 2.94, 4)
                shadow = (0.011, 0.024, 0.064)
                blue = (0.085, 0.185, 0.255)
                c = mix(shadow, blue, 0.29 * layer + 0.22 * shade - 0.33 * u + 0.14 * crack)
                snow = (altitude - 24 - 6 * shade - 2 * crack - 7 * u) * 0.123
                c = mix(c, (0.30, 0.49, 0.58), max(0, snow) * (0.66 + 0.62 * ridge))
                c = tint(c, 0.78 + 0.38 * ridge + 0.31 * crack + 0.13 * math.sin(27 * x))
                ring.append(mesh.pt(p, c))
            if prev:
                for i in range(n):
                    mesh.face(prev[i - 1], ring[i - 1], ring[i], prev[i])
            prev = ring


def waterlily(pads, blossom, q, seed):
    """圆盾形起伏叶缘、开缝和放射叶脉。三轮花瓣各有自己的曲率。"""
    rng = random.Random(seed)
    r = rng.uniform
    phase = r(0, tau)
    radius = r(0.215, 0.373)
    center = pads.pt(q, (0.047, 0.16, 0.083))
    for j in range(1, 7):
        t = j / 6
        for k in range(49):
            a = phase + 0.10 + k * (tau - 0.22) / 48
            point = q + polar(
                a, radius * t * (1 + 0.055 * sin(7 * a)), 0.004 + t**4 * (0.019 + 0.012 * sin(9 * a))
            )
            vein = 0.045 if k % 4 == 0 else 0
            v = pads.pt(point, (0.036 + 0.036 * t + vein, 0.174 + 0.157 * t + vein, 0.076 + 0.03 * t + vein))
            if k:
                if j == 1:
                    pads.face(center, v - 1, v)
                else:
                    pads.face(v - 50, v - 49, v, v - 1)
    if not blossom:
        return
    for layer in range(3):
        n = 12 - layer * 2
        for i in range(n):
            a = phase + i * tau / n + layer * 0.36
            length = (0.187 - 0.046 * layer) * r(0.84, 1.08)
            h = (0.093 + 0.046 * layer) * r(0.91, 1.17)
            for j in range(9):
                t = j / 8
                curve = sin((0.03 + 0.95 * t) * pi) ** 0.81
                for k in range(-2, 3):
                    bend = k * 0.5
                    p = q + polar(a, 0.012 + t * length, 0.03 + t**1.8 * h + 0.026 * curve * bend * bend)
                    p += polar(a + pi / 2, bend * curve * (0.047 - layer * 0.006))
                    col = mix(
                        (0.57, 0.072, 0.23), (1.0, 0.8, 0.87), 0.14 + (0.77 + 0.11 * layer) * t + 0.13 * abs(bend)
                    )
                    v = blossom.pt(p, col)
                    if j and k > -2:
                        blossom.face(v - 6, v - 5, v, v - 1)


def short_meadow(ground):
    """战斗区的低矮草皮只有渲染面，脚下仍使用原平地。"""
    rng = random.Random(8771)
    r = rng.uniform
    for i in range(22800):
        a = r(0, tau)
        distance = 46 * math.sqrt(rng.random())
        x, y = 62 + distance * cos(a), distance * sin(a)
        grain = sin(x * 1.2 + sin(y * 0.67)) + 0.67 * sin(y * 2.1 + x * 0.62) + 0.46 * cos(x * 5 - y)
        if grain < -0.95:
            continue
        height = r(0.045, 0.116) * (1 + 0.24 * grain)
        col = mix((0.024, 0.103, 0.069), (0.165, 0.351, 0.104), 0.39 + 0.12 * grain + r(-0.24, 0.24))
        for k in range(6):
            turn = a + 2.4 * k
            start = V((x, y, -0.008)) + polar(turn, r(0.01, 0.25))
            side = polar(turn + pi * 0.5, r(0.006, 0.016))
            sway = polar(turn, height * 0.49) + V((0.008, 0.031, 0))
            rise = Z * height * r(0.68, 1.06)
            mid = start + rise * 0.65 + sway * 0.26
            v = ground.pt(start - side, tint(col, 0.38))
            ground.pt(start + side, tint(col, 0.38))
            ground.pt(mid + side * 0.76, tint(col, 0.98))
            ground.pt(mid - side * 0.76, tint(col, 0.98))
            ground.pt(start + rise + sway, tint(col, 1.77))
            ground.face(v, v + 1, v + 2, v + 3)
            ground.face(v + 3, v + 2, v + 4)


def prism_engraving(step):
    """踏面两端的花窗和细包边，刻线避开中心落脚点。"""
    for hand in (-1, 1):
        for k in range(8):
            a = k * tau / 8
            curve = []
            for j in range(33):
                t = j * tau / 32
                x = 0.094 * (1 - cos(t))
                y = 0.029 * sin(t) * (1 + 0.34 * cos(t))
                curve.append(V((x * cos(a) - y * sin(a), hand * (1.71 + y * cos(a) + x * sin(a)), 0.004)))
            step.tube(curve, [0.0029] * 33, (0.76, 0.89, 1.0), 6, 1)
        for side in (-1, 1):
            arc = []
            for j in range(57):
                t = j / 56
                arc.append(
                    V(
                        (
                            side * (0.151 + 0.027 * cos(t * 3 * tau)),
                            hand * (0.56 + 1.17 * t),
                            -0.052 - 0.018 * sin(3 * t * tau),
                        )
                    )
                )
            step.tube(arc, [0.0024] * 57, (1.0, 0.79, 0.42), 6, 1)
