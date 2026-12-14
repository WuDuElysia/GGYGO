"""生成小型生态模型和贴地种植候选。Blender 与 UE PCG 使用同一份地形采样。"""

import csv
import math
import random

import bpy
from mathutils import Vector

UP = Vector((0, 0, 1))


def direction(angle, length, rise=0):
    return Vector((math.cos(angle) * length, math.sin(angle) * length, rise))


def color(rgb, energy):
    return tuple(x * energy for x in rgb)


def blade(part, origin, angle, width, reach, rise, droop, pigment, segments):
    """叶片带折脊。长度、倾角和叶梢下垂分别控制。"""
    lateral = direction(angle + math.pi * 0.5, width)
    for i in range(segments + 1):
        t = i / segments
        p = origin + direction(angle, reach * t**1.45, rise * t - droop * t * t)
        span = math.sin((0.07 + 0.92 * t) * math.pi) ** 0.78
        for side in (-1, 0, 1):
            v = p + lateral * side * span + UP * (1 - abs(side)) * width * 0.32 * span
            k = part.pt(v, color(pigment, (0.48 + 0.78 * t) * (1.18 if not side else 0.95)))
            if i and side > -1:
                part.face(k - 4, k - 3, k, k - 1)


def tussock(part, rng, rush):
    r = rng.uniform
    for i in range(30 if rush else 22):
        a = i * 2.39996
        p = direction(a, r(0.015, 0.21), -0.042)
        h = r(0.46, 1.34) if rush else r(0.12, 0.38)
        pigment = (r(0.05, 0.18), r(0.21, 0.46), r(0.08, 0.18))
        blade(part, p, a, r(0.009, 0.018), r(0.07, 0.36), h, h * r(0.09, 0.57), pigment, 4 if rush else 2)
        if rush and i % 8 == 2:
            top = p + direction(a, 0.13, h + 0.31)
            part.tube([p, top], [0.008, 0.005], (0.15, 0.33, 0.059), 5)
            part.tube(
                [top + UP * z for z in (-0.048, -0.03, 0.122, 0.147, 0.19)],
                [0.008, 0.026, 0.026, 0.006, 0.002],
                (0.26, 0.103, 0.035),
                8,
            )


def bells(part, rng, warm):
    r = rng.uniform
    for i in range(8):
        a = i * 2.39996
        foot = direction(a, r(0.06, 0.34), -0.055)
        h = r(0.34, 0.64)
        path = [foot + direction(a, 0.16 * t * t, t * h) for t in (0, 0.36, 0.72, 1)]
        part.tube(path, [0.008, 0.006, 0.005, 0.003], (0.059, 0.216, 0.088), 5)
        for j in range(4):
            blade(part, foot, a + j * 1.56, 0.031, 0.113, h * 0.61, 0.114, (0.078, 0.29, 0.116), 4)
        # 两轮弧形花冠和略高于花心的花药。
        top = path[-1]
        hue = (1.0, 0.74, 0.39) if warm else (0.35, 0.34, 1.0)
        for j in range(10):
            theta = a + j * math.pi / 5
            blade(
                part,
                top,
                theta,
                0.022,
                0.052 if j % 2 else 0.078,
                0.085,
                0.021 if j % 2 else 0.058,
                color(hue, r(0.71, 1.06)),
                3,
            )
        part.ell(top + UP * 0.043, (0.027, 0.027, 0.025), (1.0, 0.51, 0.056), 8, 4)
        for j in range(5):
            p = top + direction(j * 1.257, 0.024, 0.048)
            part.tube([p, p + UP * 0.034], [0.002, 0.003], (1.0, 0.77, 0.24), 3)


def fern(part, rng):
    for j in range(9):
        angle = j * 2.39996
        length = rng.uniform(0.46, 1.02)
        midrib = []
        for k in range(14):
            t = k / 13
            p = direction(angle, length * t**1.38, length * (1.78 * t - 1.26 * t * t) - 0.05)
            midrib.append(p)
            if k < 2:
                continue
            span = 0.20 * length * math.sin(math.pi * (0.067 + 0.91 * t))
            for side in (-1, 1):
                blade(
                    part,
                    p,
                    angle + side * 1.15,
                    span * 0.19,
                    span,
                    0.055,
                    0.036,
                    color((0.082, 0.395, 0.109), 0.55 + 0.62 * t),
                    3,
                )
        part.tube(midrib, [0.009 - 0.00051 * i for i in range(14)], (0.16, 0.37, 0.073), 4)


def stone(part, rng):
    for _ in range(8):
        a = rng.uniform(0, 2 * math.pi)
        center = direction(a, rng.uniform(0, 0.47), -0.008)
        w = rng.uniform(0.05, 0.27)
        part.ell(
            center, (w, w * 0.69, w * 0.56), color((0.18, 0.22, 0.23), rng.uniform(0.48, 1.36)), 12, 7, 0.088, a
        )


def silkgrass(part, rng):
    """丛生的弧叶。根部埋在土里，宽叶多留一节，远处交给网格 LOD。"""
    r = rng.uniform
    for i in range(42):
        a = rng.random() * math.tau
        root = direction(a, .78 * math.sqrt(rng.random()), -.029)
        height = r(.14, .32)
        for j in range(4):
            az = a + j * 2.4 + r(-.49, .49)
            base = root + direction(az, r(.006, .064))
            h = height * r(.67, 1.23)
            width = r(.0095, .021)
            aside = direction(az + math.pi / 2, width)
            tip = direction(az, r(.23, .91) * h, 0)
            t = rng.random()
            leaf = (.065 + .125*t, .32 + .23*t, .205 - .118*t)
            # 近看时沿生长方向连续收尖，远处让 LOD 折叠中间截面。
            for section, (f, span, energy) in enumerate(((0., .53, .29), (.31, .93, .57),
                                                         (.61, .89, .89), (.84, .51, 1.08))):
                bend = base + tip*f**2 + UP*h*f
                offset = aside*span + UP*(f*width*(t-.44))
                k = part.pt(bend-offset, color(leaf, energy))
                part.pt(bend+offset, color(leaf, energy*1.21))
                if section:
                    part.face(k-2, k-1, k+1, k)
            end = part.pt(base + tip + UP*h, (.27 + t*.26, .66 + t*.14, .32 - t*.135))
            part.face(k, k+1, end)


def star_lily(part, rng):
    """金蕊白花。不同开度和倾向保留完整花冠，叶片共用草甸的弯折材质。"""
    r = rng.uniform
    for j in range(7):
        a = j * 2.39996
        root = direction(a, r(.04, .45), -.019)
        h = r(.245, .455)
        head = root + direction(a, .13, h)
        part.tube([root, head], [.006, .003], (.145, .38, .133), 3)
        for i in range(3):
            blade(part, root, a + 2.09*i, .022, r(.091, .172), h*.66, h*.12, (.16,.42,.16), 2)
        size = r(.054, .088)
        opening = r(.15, .78)
        for i in range(6):
            phi = i * math.pi / 3 + a
            v = direction(phi, size, size * (opening + .38*math.sin(phi-a)))
            side = direction(phi + math.pi/2, size*.26)
            # 只用少量横截面保留圆弧轮廓。卷边和细褶随烘焙法线在远处淡出。
            base = part.pt(head, (1.2, .75, .26))
            for section, (t, span) in enumerate(((.23, .53), (.54, 1.), (.81, .88), (.958, .46))):
                center = head + v*t + UP*size*(.29*t*t-.21*t)
                for sign in (-1, 0, 1):
                    q = center + side*span*sign + UP*size*(.086*span*abs(sign)+.025*sign*t)
                    tint = (1.05+.49*t, .84+.71*t, .52+.93*t)
                    k = part.pt(q, color(tint, 1.+sign*.069))
                    if sign != -1:
                        if section == 0:
                            part.face(base, k-1, k)
                        else:
                            part.face(k-4, k-1, k, k-3)
            tip = part.pt(head + v + UP*size*.10, (1.68, 1.64, 1.5))
            part.face(tip-3, tip, tip-2)
            part.face(tip-2, tip, tip-1)
        # 花心压低。六枚细蕊错落在蜜标上，分别用一段花丝和一枚有折面的花药保留剪影。
        part.ell(head + UP*.006, (.009, .009, .0075), (1.5, .60, .055), 8, 3)
        for i in range(6):
            phi = i*math.pi/3 + a + .26
            center = head + direction(phi, .0095, .016+.004*math.sin(3.1*i+a))
            axis = direction(phi, .0035, .0021)
            side = direction(phi+math.pi/2, .00185)
            stem = head + direction(phi, .004, .005)
            k = part.pt(stem-side*.55, (1.14, .42, .08))
            part.pt(stem+side*.55, (1.13, .61, .09))
            part.pt(center+side, (1.75, .68, .072))
            part.pt(center-side, (1.81, .94, .102))
            part.face(k, k+1, k+2, k+3)
            part.pt(center-axis, (1.53, .46, .05))
            part.pt(center+axis, (2.47, 1.34, .17))
            part.pt(center+UP*.0024, (2.96, 1.94, .37))
            for first, second in ((4, 2), (2, 5), (5, 3), (3, 4)):
                part.face(k+first, k+second, k+6)


def meadow_candidates(ground, beach):
    """低草在场心连片，靠近水面和踏石时退让，花簇沿弯曲的草带生长。"""
    rng = random.Random(93501)
    seed = 60000
    for j in range(-65, 66):
        for i in range(-78, 79):
            x = 62 + .86*i + rng.uniform(-.34, .34)
            y = .86*j + rng.uniform(-.34, .34)
            r = math.hypot(x - 62, y)
            if r > 55 and (x > 20 or abs(y) > 16):
                continue
            if beach(x, y) < 1.8 or (x < 22 and abs(y - 1.6*math.sin(.144*x)) < 1.43):
                continue
            flow = .25*x + .47*y + 1.53*math.sin(.29*x - .18*y)
            belt = math.sin(flow) + .47*math.cos(.25*x - .56*y) + .33*math.sin(1.25*y + .32*x)
            if r > 48 and belt < -.17:
                continue
            seed += 1
            z = ground(x, y)
            yield 'Sward', x, y, z, min(1., .735 + .175*belt + .12*rng.random()), seed
            # 让平地仍有清晰的近身视野，白花在两翼形成从石径向古树汇聚的花带。
            line = abs(abs(y) - (5.6 + 3.9*math.sin(.119*x) + 2.6*math.cos(.162*x)))
            chance = .029 + .24*max(0, belt - .53) + .56*max(0, 1 - line/2.5)
            if rng.random() < chance * (.37 if r < 8 else 1.):
                seed += 1
                yield 'Lilies', x, y, z, .85, seed


def planting_candidates(scene, beach):
    """树木与石块留在场外。战斗平地只补低矮、无碰撞的花草。"""
    rng = random.Random(5207)
    r = rng.uniform
    terrain = scene.objects['SM_Meadow'].data
    z = [p.co.z for p in terrain.vertices]

    def ground(x, y):
        # 与地表导出的四边形网格坐标一致，插值后根部仍略埋入地面。
        u, v = (x + 62) / 1.04, (y + 112) / 1.04
        i = int(u) + 243 * int(v)
        a, b = u % 1, v % 1
        return ((1 - a) * z[i] + a * z[i + 1]) * (1 - b) + ((1 - a) * z[i + 243] + a * z[i + 244]) * b

    def patch(x, y):
        return 0.52 + 0.24 * math.sin(0.8 * x + math.sin(y * 0.5)) + 0.18 * math.cos(0.46 * y + 0.21 * x)

    for j in range(51000):
        if j < 2700:
            x, y = r(-8, 18), r(-13, 13)
        elif j < 5200:
            x, y = r(107, 146), r(-20, 24)
        else:
            x, y = r(-33, 162), r(-98, 98)
        if math.hypot(x - 62, y) < 46 or math.hypot(x - 126, y - 2) < 9:
            continue
        if x < 20 and abs(y - 1.6 * math.sin(0.144 * x)) < 1.48:
            continue
        shore = beach(x, y)
        if shore < -0.27:
            continue
        choice = rng.random()
        if shore < 1.7:
            kind = 'Reed' if choice < 0.57 else 'Stone'
        elif shore < 5.5 or math.hypot(x - 126, y - 2) < 19:
            kind = 'Fern' if choice < 0.36 else 'Grass'
        elif choice < 0.16 and patch(x + 1, y) > 0.48:
            kind = 'Bloom'
        else:
            kind = 'Grass'
        density = 0.52 * rng.random() + 0.48 * patch(x, y)
        yield kind, x, y, ground(x, y), density, j + 1

    # 松林绕开主树和池岸，环带外侧树根降至山脚，不占用战斗区。
    for j in range(1560):
        a = r(0, math.tau)
        radius = r(99, 132)
        x, y = 62 + radius * math.cos(a), radius * math.sin(a)
        if (x > 120 and abs(y) < 30) or beach(x, y) < 2.6:
            continue
        elevation = ground(x, y) - 0.48 if -55 < x < 181 and abs(y) < 109 else -1.2
        yield 'Fir', x, y, elevation, 0.36 * patch(x * 0.26, y * 0.26) + 0.64 * rng.random(), 51001 + j
    yield from meadow_candidates(ground, beach)


def preview_instances(scene, source, positions, rng):
    """Blender 的实例只供预览，UE 使用相同候选点独立生成原生 PCG 实例。"""
    objname = 'Preview_' + source.name[3:]
    mesh = bpy.data.meshes.new(objname)
    vertices = []
    faces = []
    for x, y, z in positions:
        # 三角形面实例复用同一网格，面法线朝上，绕 Z 轴独立旋转。
        theta = rng.random() * math.tau
        pivot = Vector((x, -y, z))
        first = len(vertices)
        size = rng.uniform(0.77, 1.24) / (3**0.75 * 0.5)
        vertices.extend(pivot + direction(theta + i * math.tau / 3, size) for i in range(3))
        faces.append((first, first + 1, first + 2))
    mesh.from_pydata(vertices, [], faces)
    mesh.update()
    instancer = bpy.data.objects.new(objname, mesh)
    scene.collection.objects.link(instancer)
    instancer.instance_type = 'FACES'
    instancer.use_instance_faces_scale = True
    instancer.show_instancer_for_render = False
    instancer.show_instancer_for_viewport = False
    source.parent = instancer


def make_flora(part_class, scene, beach, directory, export):
    from eden_highland import silver_fir

    specimens = {
        'Grass': [('MeadowRush', lambda p, r: tussock(p, r, False))],
        'Reed': [('Cattail', lambda p, r: tussock(p, r, True))],
        'Fern': [('RoyalFern', fern)],
        'Stone': [('RiverPebbles', stone)],
        'Bloom': [('StarBell', lambda p, r: bells(p, r, False)), ('SunCup', lambda p, r: bells(p, r, True))],
        'Fir': [
            ('SilverFir', lambda p, r: silver_fir(p, r, True)),
            ('BlueSpruce', lambda p, r: silver_fir(p, r, False)),
        ],
        'Sward': [('Silkgrass', silkgrass)],
        'Lilies': [('StarLily', star_lily)],
    }
    candidates = list(planting_candidates(scene, beach))
    if export:
        with (directory / 'EdenPlanting.csv').open('w', encoding='utf8', newline='') as stream:
            writer = csv.writer(stream)
            writer.writerow(('Layer', 'X', 'Y', 'Z', 'Density', 'Seed'))
            for kind, x, y, z, density, seed in candidates:
                writer.writerow(
                    (kind, round(x * 100, 2), round(y * 100, 2), round(z * 100, 2), round(density, 5), seed)
                )
    rng = random.Random(735)
    for kind, variants in specimens.items():
        for variant, (name, author) in enumerate(variants):
            part = part_class('SM_Eden_' + name, 'Rock' if kind == 'Stone' else 'Reeds')
            # 单独修订花草原型时，与全场生成使用同一确定性种子。
            if name in ('Silkgrass', 'StarLily'):
                author(part, random.Random(933 if name == 'Silkgrass' else 934))
            else:
                author(part, rng)
            obj = part.finish(kind == 'Stone')
            if export:
                bpy.ops.object.select_all(action='DESELECT')
                obj.select_set(True)
                bpy.context.view_layer.objects.active = obj
                bpy.ops.export_scene.fbx(
                    filepath=str(directory / (obj.name + '.fbx')),
                    use_selection=True,
                    object_types={'MESH'},
                    apply_unit_scale=True,
                    axis_forward='Y',
                    axis_up='Z',
                    mesh_smooth_type='FACE',
                    bake_anim=False,
                    colors_type='NONE',
                )
                obj.select_set(False)
            samples = [
                (x, y, z)
                for layer, x, y, z, density, seed in candidates
                if layer == kind and density >= 0.32 and seed % len(variants) == variant
            ]
            print('EDEN_PREVIEW_LAYER', name, len(samples), flush=True)
            preview_instances(scene, obj, samples, rng)
