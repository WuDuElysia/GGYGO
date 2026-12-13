"""@file sculpt_eden.py
@brief 制作星庭的分层网格、玻璃踏面、天幕与 Blender 预览。单位为米，前进方向 +X。
"""

import random
import sys
from math import atan2, cos, exp, hypot, pi, sin, sqrt
from pathlib import Path

import bpy
import numpy as np
from mathutils import Vector as V
from mathutils import noise

sys.path.insert(0, str(Path(__file__).resolve().parent))
from eden_route import (
    COUNT,
    FIRST_X,
    FIRST_Z,
    GOAL_X,
    GOAL_Z,
    PILLARS,
    RISE,
    STRIDE,
    VISIBLE,
    step_for_slot,
)

ROOT = Path(__file__).resolve().parents[4] / 'Saved/Codex/Eden'
OUT = ROOT / 'FBX'
random.seed(148)
R = random.uniform
U = random.random
pick = random.choice
TAU = 2 * pi
Z = V((0, 0, 1))
X = V((1, 0, 0))
Y = V((0, 1, 0))


def radial(a, r=1, h=0):
    return V((r * cos(a), r * sin(a), h))


def tint(c, k):
    return tuple(v * k for v in c)


def blend(a, b, t):
    return tuple(x + (y - x) * t for x, y in zip(a, b))


def clamp(x):
    return max(0, min(1, x))


def smooth(t):
    t = clamp(t)
    return t * t * (3 - 2 * t)


def meter(p):
    return (p[0], -p[1], p[2])


def rgba(v):
    return (*v, 1)


def fbm(x, y, i=3):
    return sum(noise.noise(V((x * 2**j, y * 2**j, 13.7)), noise_basis='PERLIN_ORIGINAL') / 2**j for j in range(i))


bpy.ops.wm.read_factory_settings(use_empty=True)
scene = bpy.context.scene
scene.unit_settings.system = 'METRIC'
scene.render.engine = 'CYCLES'
scene.cycles.samples = 5
scene.cycles.use_denoising = True
scene.cycles.max_bounces = 2
scene.cycles.transparent_max_bounces = 10
scene.cycles.use_adaptive_sampling = True
scene.cycles.sample_clamp_indirect = 2
scene.render.resolution_x = 1504
scene.render.resolution_y = 846
scene.render.resolution_percentage = 100
scene.render.image_settings.file_format = 'PNG'
scene.view_settings.view_transform = 'AgX'
scene.view_settings.look = 'AgX - Medium High Contrast'
scene.view_settings.exposure = 0.48
scene.world = bpy.data.worlds.new('Night')
scene.world.use_nodes = True
back = scene.world.node_tree.nodes.get('Background')
back.inputs[0].default_value = (0.15, 0.26, 0.63, 1)
back.inputs[1].default_value = 0.33
scene.use_nodes = True
tree = scene.node_tree
tree.nodes.clear()
render = tree.nodes.new('CompositorNodeRLayers')
glare = tree.nodes.new('CompositorNodeGlare')
glare.glare_type = 'FOG_GLOW'
glare.quality = 'HIGH'
glare.threshold = 0.96
glare.size = 7
glare.mix = -0.28
output = tree.nodes.new('CompositorNodeComposite')
tree.links.new(render.outputs['Image'], glare.inputs['Image'])
tree.links.new(glare.outputs[0], output.inputs[0])
mats = {}


def material(name):
    if name in mats:
        return mats[name]
    m = bpy.data.materials.new(name)
    mats[name] = m
    m.use_nodes = True
    nodes = m.node_tree.nodes
    links = m.node_tree.links
    nodes.clear()

    def node(t, x, y):
        n = nodes.new('ShaderNode' + t)
        n.location = (x, y)
        return n

    def wire(o, k, i, j):
        links.new(o.outputs[k], i.inputs[j])

    out = node('OutputMaterial', 700, 0)
    if name == 'Firmament':
        lights = []
        for j, tex in enumerate(['T_EdenSky.png', 'T_EdenStars.png']):
            a = node('TexImage', -600, -320 * j)
            a.image = bpy.data.images.load(str(OUT / tex))
            a.image.pack()
            lights.append(a)
        add = node('MixRGB', -140, 0)
        add.blend_type = 'ADD'
        add.inputs[0].default_value = 4.0
        wire(lights[0], 0, add, 1)
        star = node('VectorMath', -260, -300)
        star.operation = 'SCALE'
        star.inputs['Scale'].default_value = 5.0
        wire(lights[1], 0, star, 0)
        wire(star, 0, add, 2)
        # 相机高度控制穿云时天幕的蓝霞，进入庭院或升至高处时露出星河。
        geo = node('NewGeometry', -1100, 660)
        path = node('LightPath', -1100, 330)
        at = node('VectorMath', -850, 650)
        at.operation = 'SCALE'
        wire(geo, 'Incoming', at, 0)
        wire(path, 'Ray Length', at, 'Scale')
        cp = node('VectorMath', -620, 580)
        cp.operation = 'ADD'
        wire(geo, 'Position', cp, 0)
        wire(at, 0, cp, 1)
        sep = node('SeparateXYZ', -400, 630)
        wire(cp, 0, sep, 0)

        def ramp(y, lo, hi, start, end):
            value = node('MapRange', -190, y)
            wire(sep, 2, value, 0)
            for k, v in enumerate([lo, hi, start, end], 1):
                value.inputs[k].default_value = v
            return value

        dawn = node('Math', 30, 535)
        dawn.operation = 'MULTIPLY'
        wire(ramp(850, 80, 89, 0, 1), 0, dawn, 0)
        dawn.inputs[1].default_value = 1.0
        haze = node('MixRGB', 190, 235)
        wire(dawn, 0, haze, 0)
        wire(add, 0, haze, 1)
        dawnAngle = node('SeparateXYZ', -415, 1100)
        wire(geo, 'Incoming', dawnAngle, 0)
        grad = node('MapRange', -150, 1230)
        wire(dawnAngle, 2, grad, 0)
        grad.inputs[1].default_value = -0.66
        grad.inputs[2].default_value = 0.015
        dusk = node('MixRGB', 140, 1010)
        wire(grad, 0, dusk, 0)
        dusk.inputs[1].default_value = (0.005, 0.062, 0.26, 1)
        dusk.inputs[2].default_value = (0.96, 0.375, 0.277, 1)
        deep = node('MixRGB', 180, 1270)
        deep.blend_type = 'ADD'
        deep.inputs[1].default_value = (0.001, 0.004, 0.023, 1.0)
        wire(star, 0, deep, 2)
        space = ramp(1620, 103.53, 114.22, 0, 1)
        power = node('Math', -37, 1510)
        power.operation = 'POWER'
        power.inputs[1].default_value = 2.7
        wire(space, 0, power, 0)
        wire(power, 0, deep, 0)
        blendSky = node('MixRGB', 436, 870)
        wire(space, 0, blendSky, 0)
        wire(dusk, 0, blendSky, 1)
        wire(deep, 0, blendSky, 2)
        wire(blendSky, 0, haze, 2)
        emit = node('Emission', 445, 0)
        wire(haze, 0, emit, 0)
        emit.inputs[1].default_value = 1.08
        wire(emit, 0, out, 0)
        return m
    a = node('Attribute', -660, 0)
    a.attribute_name = 'EdenTint'
    if name in ('Radiance', 'Shaft', 'Underglow'):
        red = node('SeparateXYZ', -430, 0)
        wire(a, 0, red, 0)
        trans = node('BsdfTransparent', -20, 140)
        emit = node('Emission', -45, -30)
        emit.inputs[0].default_value = (1, 0.88, 0.69, 1) if name == 'Radiance' else (1, 0.79, 0.53, 1)
        emit.inputs[1].default_value = 4.9 if name == 'Radiance' else 1.7
        if name == 'Underglow':
            emit.inputs[0].default_value = (0.67, 0.84, 1.0, 1.0)
        mix = node('MixShader', 390, 70)
        if name == 'Radiance':
            camera = node('CameraData', -975, -390)
            arrival = node('MapRange', -710, -440)
            wire(camera, 'View Distance', arrival, 0)
            for k, v in enumerate([9.0, 24.0, 1.0, 0.007], 1):
                arrival.inputs[k].default_value = v
            factor = node('Math', -207, -305)
            factor.operation = 'MULTIPLY'
            wire(red, 0, factor, 0)
            wire(arrival, 0, factor, 1)
            wire(factor, 0, mix, 0)
        else:
            wire(red, 0, mix, 0)
        wire(trans, 0, mix, 1)
        wire(emit, 0, mix, 2)
        wire(mix, 0, out, 0)
        return m
    if name == 'Cloudbank':
        emit = node('Emission', -130, 0)
        wire(a, 0, emit, 0)
        emit.inputs[1].default_value = 1.21
        clear = node('BsdfTransparent', -130, 190)
        geometry = node('NewGeometry', -450, 200)
        mix = node('MixShader', 390, 70)
        wire(geometry, 'Backfacing', mix, 0)
        wire(emit, 0, mix, 1)
        wire(clear, 0, mix, 2)
        wire(mix, 0, out, 0)
        return m
    if name in ['Fire', 'Trail', 'Mist', 'PetalStars', 'Iridescence']:
        emit = node('Emission', 140, 0)
        wire(a, 0, emit, 0)
        if name == 'Iridescence':
            obj = node('ObjectInfo', -1030, 220)
            sep = node('SeparateXYZ', -800, 260)
            wire(obj, 'Location', sep, 0)
            shift = node('Math', -548, 265)
            shift.operation = 'MULTIPLY'
            shift.inputs[1].default_value = 0.065
            wire(sep, 0, shift, 0)
            palette = node('HueSaturation', -300, 215)
            palette.inputs['Color'].default_value = (1.0, 0.55, 0.61, 1)
            wrap = node('Math', -520, 460)
            wrap.operation = 'FRACT'
            wire(shift, 0, wrap, 0)
            wire(wrap, 0, palette, 0)
            wire(palette, 0, emit, 0)
        emit.inputs[1].default_value = {'Iridescence': 2.4, 'Fire': 4, 'Trail': 2, 'Mist': 1, 'PetalStars': 1.55}[
            name
        ]
        wire(emit, 0, out, 0)
        return m
    base = node('BsdfPrincipled', 130, 0)
    wire(a, 0, base, 'Base Color')
    base.inputs['Roughness'].default_value = 0.84
    wire(a, 0, base, 'Emission Color')
    base.inputs['Emission Strength'].default_value = {
        'Blossom': 0.36,
        'Glass': 0.36,
        'Reeds': 0.16,
        'Water': 0.33,
        'Turf': 0.22,
        'Bark': 0.11,
    }.get(name, 0.18)
    if name in ('Turf', 'Bark', 'Water', 'Rock', 'Reeds'):
        coord = node('TexCoord', -820, -320)
        n = node('TexNoise', -510, -290)
        wire(coord, 'Object', n, 'Vector')
        n.inputs['Scale'].default_value = {'Water': 2.65, 'Bark': 3.25, 'Reeds': 2.0}.get(name, 1.6)
        n.inputs['Detail'].default_value = 4
        bump = node('Bump', -110, -250)
        wire(n, 0, bump, 'Height')
        bump.inputs['Strength'].default_value = 0.32
        bump.inputs['Distance'].default_value = 0.048 if name == 'Water' else 0.12
        wire(bump, 0, base, 'Normal')
        if name == 'Turf':
            mult = node('MixRGB', -200, 190)
            mult.blend_type = 'MULTIPLY'
            mult.inputs[0].default_value = 0.72
            wire(a, 0, mult, 1)
            wire(n, 0, mult, 2)
            wire(mult, 0, base, 'Base Color')
    if name == 'Water':
        # 低角度处对水面倒影轻微压缩，映出高处的星带。
        g = node('NewGeometry', -1380, -690)
        direction = node('VectorMath', -1100, -710)
        direction.operation = 'MULTIPLY'
        wire(g, 'Incoming', direction, 0)
        direction.inputs[1].default_value = (-1, -1, 2.85)
        vec = node('VectorMath', -810, -740)
        vec.operation = 'ADD'
        wire(direction, 0, vec, 0)
        wave = node('VectorMath', -1040, -1060)
        wave.operation = 'SCALE'
        wave.inputs['Scale'].default_value = 0.046
        wire(n, 'Color', wave, 0)
        wire(wave, 0, vec, 1)
        skyimage = node('TexEnvironment', -520, -750)
        skyimage.image = bpy.data.images['T_EdenSky.png']
        glitters = node('TexEnvironment', -520, -1050)
        glitters.image = bpy.data.images['T_EdenStars.png']
        wire(vec, 0, skyimage, 0)
        wire(vec, 0, glitters, 0)
        combo = node('MixRGB', -200, -740)
        combo.blend_type = 'ADD'
        combo.inputs[0].default_value = 1.0
        wire(skyimage, 0, combo, 1)
        wire(glitters, 0, combo, 2)
        wire(combo, 0, base, 'Emission Color')
        base.inputs['Emission Strength'].default_value = 0.67
        base.inputs['Roughness'].default_value = 0.085
        base.inputs['Metallic'].default_value = 0.52
        base.inputs['IOR'].default_value = 1.34
    if name == 'Bark':
        # 沿树干拉伸纹理，宽沟、纤维和淡色树皮层共享同一套表面方向。
        stretch = node('VectorMath', -1430, -460)
        stretch.operation = 'MULTIPLY'
        stretch.inputs[1].default_value = (1.0, 1.0, 0.145)
        wire(coord, 'Object', stretch, 0)
        wire(stretch, 0, n, 0)
        n.inputs['Scale'].default_value = 2.8
        n.inputs['Detail'].default_value = 6
        n.inputs['Distortion'].default_value = 0.35
        tones = node('ValToRGB', -630, -850)
        ramp = tones.color_ramp
        ramp.elements[0].position = 0.29
        ramp.elements[0].color = (0.054, 0.023, 0.017, 1)
        ramp.elements[1].position = 0.69
        ramp.elements[1].color = (0.95, 0.86, 0.64, 1)
        for pos, v in [(0.414, 0.13), (0.459, 0.63), (0.50, 0.31), (0.56, 0.83), (0.59, 0.45)]:
            e = ramp.elements.new(pos)
            e.color = (v, v * 0.94, v * 0.84, 1)
        wire(n, 0, tones, 0)
        grain = node('MixRGB', -165, 233)
        grain.blend_type = 'MULTIPLY'
        grain.inputs[0].default_value = 0.94
        wire(a, 0, grain, 1)
        wire(tones, 0, grain, 2)
        wire(grain, 0, base, 'Base Color')
        wire(grain, 0, base, 'Emission Color')
        wire(tones, 0, bump, 'Height')
        bump.inputs['Distance'].default_value = 0.044
        bump.inputs['Strength'].default_value = 0.48
    if name == 'Orchard':
        coord = node('TexCoord', -1350, -330)
        freckles = node('TexNoise', -1070, -490)
        wire(coord, 'Object', freckles, 0)
        freckles.inputs['Scale'].default_value = 94.0
        freckles.inputs['Detail'].default_value = 3.0
        dots = node('ValToRGB', -810, -560)
        wire(freckles, 0, dots, 0)
        dots.color_ramp.elements[0].position = 0.681
        dots.color_ramp.elements[1].position = 0.722
        peach = node('MixRGB', -465, -215)
        wire(dots, 0, peach, 0)
        wire(a, 0, peach, 1)
        peach.inputs[2].default_value = (0.95, 0.47, 0.17, 1)
        wire(peach, 0, base, 'Base Color')
        wire(peach, 0, base, 'Emission Color')
        peel = node('Bump', -380, -600)
        wire(freckles, 0, peel, 'Height')
        wire(peel, 0, base, 'Normal')
        peel.inputs['Strength'].default_value = 0.19
        peel.inputs['Distance'].default_value = 0.0022
        base.inputs['Emission Strength'].default_value = 0.55
        base.inputs['Roughness'].default_value = 0.28
    if name == 'Glass':
        base.inputs['Roughness'].default_value = 0.066
        base.inputs['Metallic'].default_value = 0.63
        gloss = node('BsdfTransparent', 70, 440)
        gloss.inputs[0].default_value = (0.83, 0.95, 0.99, 1)
        mix = node('MixShader', 460, 180)
        mix.inputs[0].default_value = 0.38
        wire(gloss, 0, mix, 1)
        wire(base, 0, mix, 2)
        wire(mix, 0, out, 0)
    else:
        wire(base, 0, out, 0)
    return m


class Part:
    def __init__(self, name, mat):
        self.name = name
        self.mat = mat
        self.v = []
        self.c = []
        self.f = []
        self.uv = []
        self.slots = []

    def pt(self, p, c):
        self.v.append(meter(p))
        self.c.append(c)
        return len(self.v) - 1

    def face(self, *v, slot=0):
        self.f.append(v[::-1])
        self.slots.append(slot)

    def finish(self, smooth=False):
        mesh = bpy.data.meshes.new(self.name)
        mesh.from_pydata(self.v, [], self.f)
        mesh.update()
        o = bpy.data.objects.new(self.name, mesh)
        scene.collection.objects.link(o)
        for n in self.mat.split('+'):
            mesh.materials.append(material(n))
        if '+' in self.mat:
            mesh.polygons.foreach_set('material_index', np.array(self.slots, 'i'))
        if smooth:
            mesh.polygons.foreach_set('use_smooth', np.ones(len(self.f), dtype=bool))
        colors = np.ones((len(self.v), 4), dtype='f')
        colors[:, :3] = self.c
        field = mesh.color_attributes.new(name='EdenTint', type='FLOAT_COLOR', domain='POINT')
        field.data.foreach_set('color', colors.ravel())
        # 将线性着色值保存在两个 UV 通道，避免导入器对顶点颜色重复执行 sRGB 转换。
        indices = np.empty(len(mesh.loops), dtype='i')
        mesh.loops.foreach_get('vertex_index', indices)
        if self.uv:
            mesh.uv_layers.new(name='UVMap', do_init=False).data.foreach_set(
                'uv', np.asarray(self.uv, dtype='f')[indices].ravel()
            )
        else:
            # UV0 保留可计算切线的等比例局部投影。着色辅助数据独占 UV1、UV2。
            normals = np.empty(len(mesh.polygons) * 3, dtype='f')
            mesh.polygons.foreach_get('normal', normals)
            lengths = np.empty(len(mesh.polygons), dtype='i')
            mesh.polygons.foreach_get('loop_total', lengths)
            planes = np.repeat(np.argmax(np.abs(normals.reshape((-1, 3))), axis=1), lengths)
            verts = np.array(self.v, dtype='f')
            surface = np.empty((len(indices), 2), dtype='f')
            for k in range(3):
                selection = planes == k
                surface[selection] = verts[indices[selection]][:, [(k + 1) % 3, (k + 2) % 3]]
            mesh.uv_layers.new(name='UVMap', do_init=False).data.foreach_set('uv', surface.ravel())
            for j, pair in enumerate(((0, 1), (2, 3))):
                rgba = colors[indices][:, pair].copy()
                rgba[:, 1] = 1 - rgba[:, 1]
                mesh.uv_layers.new(name='Eden' + str(j), do_init=False).data.foreach_set('uv', rgba.ravel())
        if self.mat in [
            'Firmament',
            'Fire',
            'Trail',
            'PetalStars',
            'Mist',
            'Radiance',
            'Shaft',
            'Cloudbank',
            'Underglow',
        ]:
            o.visible_shadow = False
        if self.mat == 'Firmament':
            o.visible_diffuse = False
        print(self.name, len(self.v), len(self.f), flush=True)
        self.v.clear()
        self.c.clear()
        self.f.clear()
        self.uv.clear()
        self.slots.clear()
        return o

    def tube(self, pts, rs, c, sides=7, slot=0, rib=0):
        pts = list(map(V, pts))
        u = None
        for j, p in enumerate(pts):
            axis = (pts[min(j + 1, len(pts) - 1)] - pts[max(0, j - 1)]).normalized()
            if u is None:
                u = axis.orthogonal().normalized()
            v = axis.cross(u).normalized()
            u = v.cross(axis).normalized()
            for i in range(sides):
                t = TAU * i / sides
                r = rs[j] * (1 + rib * (sin(6 * t + 0.56 * j) + 0.6 * sin(9 * t - 0.51 * j)))
                normal = u * cos(t) + v * sin(t)
                col = c[j] if isinstance(c, list) else c
                a = self.pt(p + normal * r, tint(col, 1 + rib * 1.9 * sin(6 * t + 0.56 * j)))
                if j:
                    b = a + 1 if i + 1 < sides else a - sides + 1
                    self.face(a - sides, b - sides, b, a, slot=slot)
        self.face(*range(a - sides + 1, a + 1), slot=slot)

    def ell(self, p, dim, c, n=8, rings=5, jitter=0.1, angle=0):
        p = V(p)
        dx, dy, dz = dim
        bottom = self.pt(p - Z * dz, tint(c, 0.5))
        phase = R(0, TAU)
        for j in range(1, rings):
            lat = pi * (j / rings - 0.5)
            for i in range(n):
                a = TAU * i / n + 0.18 * (j % 2)
                d = (1 + R(-jitter, jitter)) * cos(lat)
                q = (
                    p
                    + radial(angle, dx * cos(a) * d)
                    + radial(angle + pi / 2, dy * sin(a) * d)
                    + Z * dz * (sin(lat) + R(-jitter, jitter) * 0.45)
                )
                v = self.pt(q, tint(c, (0.88 + 0.36 * sin(lat) + 0.09 * cos(a + phase)) * R(0.92, 1.11)))
                nxt = v + 1 if i + 1 < n else v + 1 - n
                if j == 1:
                    self.face(bottom, nxt, v)
                else:
                    self.face(v - n, nxt - n, nxt, v)
        tip = self.pt(p + Z * dz, tint(c, 1.24))
        for i in range(n):
            self.face(tip - n + i, tip - n + (i + 1) % n, tip)

    def leaf(self, p, d, w, c, fold=0.07):
        a = self.pt(p, tint(c, 0.61))
        b = self.pt(p + d * 0.48 + w, c)
        v = self.pt(p + d, tint(c, 1.24))
        e = self.pt(p + d * 0.44 - w, tint(c, 0.84))
        m = self.pt(p + d * 0.43 + Z * fold, c)
        for i, j in ((a, b), (b, v), (v, e), (e, a)):
            self.face(i, j, m)

    def tri(self, p, d, w, c):
        a = self.pt(p - w, tint(c, 0.42))
        b = self.pt(p + w, tint(c, 0.54))
        v = self.pt(p + d, c)
        self.face(a, b, v)


# 天球的接缝在后方。反向法线使玩家位于内侧。
sky = Part('SM_Sky', 'Firmament')
for j in range(81):
    b = (j / 80 - 0.5) * (pi - 0.0002)
    for i in range(161):
        a = (i / 160 - 0.5) * TAU
        ix = sky.pt(radial(a, cos(b), sin(b)) * 890, (1, 1, 1))
        sky.uv.append((i / 160, j / 80))
        if i * j:
            sky.face(ix - 162, ix - 1, ix, ix - 161)
sky.finish(True)

# 高处星阶。玻璃切角，前缘两道亮线，金色镶嵌与菱形棱镜。
step = Part('SM_PrismStep', 'Glass+Iridescence+Underglow')
ice = (0.58, 0.81, 0.99)
gold = (1, 0.83, 0.66)
outline = [
    (-0.295, -2.25),
    (-0.20, -2.42),
    (0.20, -2.42),
    (0.295, -2.25),
    (0.295, 2.25),
    (0.20, 2.42),
    (-0.20, 2.42),
    (-0.295, 2.25),
]
for h, dx, dy in [(-0.117, 0.90, 0.986), (-0.094, 1, 1), (-0.017, 1, 1), (0, 0.944, 0.994)]:
    for i, (x, y) in enumerate(outline):
        a = step.pt((x * dx, y * dy, h), tint(ice, 0.48 + U() * 0.48))
        b = a + 1 if i < 7 else a - 7
        if a >= 8:
            step.face(a - 8, b - 8, b, a, slot=int(h == 0))
step.face(*range(24, 32))
step.face(*range(7, -1, -1))
# 双道细边顺着玻璃轮廓走。切面把发光边压在透明主体里。
for z, scale, radius in [(-0.021, 0.999, 0.008), (-0.084, 0.997, 0.0048)]:
    loop = [V((x * scale, y * scale, z)) for x, y in outline + outline[:1]]
    step.tube(loop, [radius] * len(loop), ice, 7, 1)
for sign in [-1, 1]:
    for j in [-1, 1]:
        line = []
        for i in range(18):
            t = i / 17
            line.append(V((j * 0.166 * sin(pi * t) ** 1.7, sign * (0.29 + t * 1.77), 0.002)))
        step.tube(line, [0.0017 + 0.0027 * sin(k * pi / 17) for k in range(18)], gold, 5, 1)

for y in (-1, 1):
    for inset in [1.84, 2.14]:
        q = [V((-0.276, y * inset, 0.002)), V((0, y * (inset + 0.22), 0.002)), V((0.276, y * inset, 0.002))]
        step.tube(q, [0.009, 0.015, 0.009], gold, 5, 1)
    for x in (-0.24, 0.24):
        step.tube([V((x, y * 0.04, 0.002)), V((x, y * 1.83, 0.002))], [0.006, 0.009], ice, 5, 1)
    step.tube(
        [V((0, y * 2.30, 0.03)), V((0, y * 2.30, -0.065)), V((0, y * 2.30, -0.26))],
        [0.014, 0.097, 0.003],
        gold,
        5,
        1,
    )
    step.tube(
        [
            V((0, 0, 0.003)),
            V((0.09, y * 0.12, 0.003)),
            V((0, y * 0.47, 0.003)),
            V((-0.09, y * 0.12, 0.003)),
            V((0, 0, 0.003)),
        ],
        [0.008] * 5,
        gold,
        4,
        1,
    )
# 柔光裙与承重踏板共用变换，光幕不增加踏面数。
for j, (down, opacity) in enumerate([(0.024, 0.39), (0.17, 0.16), (0.5, 0.045), (1.47, 0)]):
    for i in range(9):
        k = step.pt((-0.285, (i - 4) * 0.59, -down), (opacity * (0.72 if i in (0, 8) else 1.0), 0, 0))
        if i * j:
            step.face(k - 10, k - 9, k, k - 1, slot=2)
stair = step.finish()
pillar = Part('SM_Pillar', 'Marble+Iridescence')
# 立柱与踏面分离，只承担边缘升降演出，不产生额外碰撞。
for sign in [-1, 1]:
    base = V((0, sign * 1.86, -0.14))
    for j, (z, r) in enumerate(
        [
            (0, 0.54),
            (-0.095, 0.54),
            (-0.13, 0.46),
            (-0.21, 0.47),
            (-0.28, 0.38),
            (-0.52, 0.31),
            (-0.63, 0.34),
            (-0.68, 0.28),
            (-3, 0.27),
            (-6.1, 0.24),
            (-7.3, 0.016),
        ]
    ):
        for i in range(48):
            a = TAU * i / 48
            radius = r * (0.88 if j in (7, 8, 9) and i % 2 else 1.0)
            k = pillar.pt(
                base + radial(a, radius, z),
                tint((0.72, 0.84, 0.98), (0.63 + 0.33 * cos(a * 2)) * (0.4 if j == 10 else 1)),
            )
            nx = k + 1 if i < 47 else k - 47
            if j:
                pillar.face(k - 48, k, nx, nx - 48, slot=int(j in (1, 4, 6, 10)))
    for zz, r, w in [
        (-0.158, 0.464, 0.009),
        (-0.296, 0.365, 0.015),
        (-0.534, 0.314, 0.014),
        (-0.717, 0.28, 0.009),
        (-1.02, 0.28, 0.01),
    ]:
        ring = [base + radial(TAU * i / 48, r, zz) for i in range(49)]
        pillar.tube(ring, [w] * 49, gold, 6, 1)
    for i in range(12):
        a = i * pi / 6
        for turn in (-1, 1):
            scroll = [
                base + radial(a + 0.218 * turn * sin(t * pi), 0.37 + 0.075 * cos(t * pi), -0.249 - 0.297 * t)
                for t in [j / 10 for j in range(11)]
            ]
            pillar.tube(scroll, [0.013] * 11, ice, 5, 1)
        pillar.tube(
            [base + radial(a, 0.27, -0.72), base + radial(a, 0.265, -2.6), base + radial(a, 0.24, -5.8)],
            [0.018, 0.011, 0.003],
            ice,
            5,
            1,
        )
column = pillar.finish()
# 无实体门框。多层散射薄片由中心向外衰减，渐进至白色。
gate = Part('SM_SolarGate', 'Radiance')
for j in range(54):
    r = 0.01 + j * 0.36
    for i in range(120):
        a = i * TAU / 120
        intensity = (
            0.97 * exp(-((r / 4.3) ** 2))
            + 0.32 * exp(-((r / 10.1) ** 2))
            + 0.14 * exp(-r * 0.2) * (0.5 + 0.5 * cos(30 * a + sin(9 * a)))
        ) * smooth((19 - r) / 5)
        h = gate.pt((0.43 + r * 0.046, r * cos(a) * 1.42, 2.3 + r * sin(a)), (min(1, intensity), 0.94, 0.81))
        nxt = h + 1 if i != 119 else h - 119
        if j:
            gate.face(h - 120, h, nxt, nxt - 120)
gate.finish()

# 云海随阶梯向远处延展。云脊的明暗使用朝上照射与噪声的同一空间采样。
clouds = Part('SM_CloudSea', 'Cloudbank')
for j in range(211):
    for i in range(281):
        x = (i - 140) * 1.32
        y = (j - 105) * 1.32
        u = fbm(x * 0.055, y * 0.055, 5)
        v = fbm(x * 0.15 - 45, y * 0.15 + 55, 3)
        z = -6 + 4.6 * u + v + min(7, abs(y) * 0.17)
        tintCloud = blend((0.026, 0.068, 0.245), (0.48, 0.74, 0.99), smooth(0.55 + 0.94 * u + 0.32 * v))
        c = blend(tintCloud, (0.99, 0.52, 0.44), smooth(0.7 + v) * 0.66)
        h = clouds.pt((x, y, z), c)
        if i * j:
            clouds.face(h - 282, h - 281, h, h - 1)
cloud_cover = clouds.finish(True)
# 低空折光星屑，保留踏面的可读轮廓。
glints = Part('SM_DawnDust', 'Trail')
before_dust = random.getstate()
rng = random.Random(926)
for i in range(1260):
    x = rng.uniform(-6, 71)
    y = rng.choice([-1, 1]) * rng.uniform(2.55, 20)
    z = RISE / STRIDE * x + rng.uniform(-5, 14)
    size = rng.uniform(0.012, 0.064)
    p = V((x, y, z))
    c = (0.94, 0.87, 0.69) if i % 3 else (0.39, 0.87, 1.0)
    glints.ell(p, (size, size, size * 1.42), c, 4, 2)
    if i % 13 == 0:
        glints.tube([p - Z * 0.42, p, p + Z * 0.42], [0.002, 0.018, 0.002], c, 4)
        glints.tube([p - Y * 0.19, p, p + Y * 0.19], [0.002, 0.023, 0.002], c, 4)
glints.finish()
random.setstate(before_dust)

bark = Part('SM_Heartwood', 'Bark')
flowers = Part('SM_BlushingCrown', 'Blossom')
filigree = Part('SM_HangingStars', 'Fire')
willow = Part('SM_Wisteria', 'PetalStars')
fruit = Part('SM_Apples', 'Orchard')
foot = V((63, 1, 0))
wood = (0.174, 0.079, 0.035)


def bark_branch(pts, width, factor):
    # 平行运输局部截面。沟槽与主枝一起转向，保留宽阔的树瘤和细的次级裂隙。
    root = width[0]
    sides, subdivision = (160, 7) if root > 4 else ((56, 3) if root > 1 else (24, 2))
    paths = []

    def smooth_point(seq, i, u):
        a, b, c, d = seq[max(0, i - 1)], seq[i], seq[i + 1], seq[min(i + 2, len(seq) - 1)]
        return b + ((c - a) + (2 * a - 5 * b + 4 * c - d) * u + (-a + 3 * b - 3 * c + d) * u * u) * (0.5 * u)

    for i in range(len(pts) - 1):
        for j in range(subdivision):
            t = j / subdivision
            paths.append((smooth_point(pts, i, t), smooth_point(width, i, t)))
    paths.append((pts[-1], width[-1]))
    u = None
    seed = pts[0].x * 0.31 + pts[-1].y
    for j, (center, r) in enumerate(paths):
        k = j / subdivision
        axis = (paths[min(j + 1, len(paths) - 1)][0] - paths[max(0, j - 1)][0]).normalized()
        if u is None:
            u = axis.orthogonal().normalized()
        v = axis.cross(u).normalized()
        u = v.cross(axis).normalized()
        for i in range(sides):
            a = TAU * i / sides
            phase = a + 0.067 * k + 0.065 * sin(k * 0.9 + 3 * a) + 0.026 * cos(k * 0.35 - 6 * a)
            p = phase * 13 + seed + 0.58 * sin(phase * 5 + seed - k * 0.89)
            groove = (0.5 + 0.5 * cos(p)) ** 5
            crease = (0.5 + 0.5 * sin(phase * 31 + 1.85 * sin(k + 3 * a))) ** 6
            channel = (
                1
                + 0.102 * sin(5 * phase + seed)
                + 0.042 * cos(8 * a - k * 0.54)
                - 0.056 * groove
                - 0.021 * crease
            )
            axis_r = (u * cos(a) + v * sin(a)) * r * channel
            light = (
                0.82 + 0.27 * sin(6 * phase + 0.32 * k) + 0.09 * cos(23 * phase) - 0.33 * groove - 0.18 * crease
            )
            c = blend((0.074, 0.022, 0.012), (0.29, 0.153, 0.068), clamp(light * 0.82))
            vertex = bark.pt(center + axis_r, tint(c, factor * (0.8 + 0.39 * j / len(paths))))
            if j:
                nxt = vertex + 1 if i + 1 < sides else vertex - sides + 1
                bark.face(vertex - sides, nxt - sides, nxt, vertex)
    bark.face(*range(vertex - sides + 1, vertex + 1))


def branch(pts, width, factor=1):
    if width[0] > 0.25:
        bark_branch(pts, width, factor)
    else:
        bark.tube(pts, width, tint(wood, factor), 9, rib=0.052)
    # 维持树冠与小径各组的种子序列。
    if width[0] > 0.85:
        for _ in range(18):
            U()


fruit_centers = []


def apple(q, angle):
    # 五瓣起伏的萼窝，连接弯果柄和有中脉的叶子。
    n = 26
    for j in range(17):
        b = (j + 0.017) / 16.034 * pi - 0.5 * pi
        for i in range(n):
            a = TAU * i / n
            r = 0.204 * cos(b) * (1 + 0.143 * sin(b) + 0.038 * cos(5 * a + angle))
            h = 0.221 * sin(b) - 0.087 * exp(-(cos(b) ** 2) * 12) * sin(b) + 0.011 * sin(5 * a) * sin(b) ** 4
            sun = clamp(0.58 + 0.29 * sin(b) - 0.14 * cos(a) + 0.09 * sin(13 * a + b))
            c = blend((0.18, 0.004, 0.012), (0.99, 0.066, 0.019), sun)
            v = fruit.pt(q + radial(a, r, h), c)
            nxt = v + 1 if i + 1 < n else v + 1 - n
            if j:
                fruit.face(v - n, nxt - n, nxt, v)
    stalk = [q + Z * 0.12, q + Z * 0.215 + radial(angle, 0.018), q + Z * 0.326, q + Z * 0.37]
    bark.tube(stalk, [0.024, 0.021, 0.015, 0.009], (0.17, 0.059, 0.012), 8)
    start = stalk[1]
    spine = []
    for k in range(9):
        t = k / 8
        center = start + radial(angle, t * 0.34, 0.16 * sin(t * 2.35))
        spine.append(center)
        w = radial(angle + pi / 2, 0.094 * sin(pi * t) ** 0.85, 0.027 * sin(pi * t))
        for i in (-1, 0, 1):
            c = (0.15, 0.42, 0.046) if i == 0 else (0.021, 0.18, 0.048)
            v = bark.pt(center + w * i - Z * (abs(i) * 0.043 * sin(t * pi)), c)
            if k and i != -1:
                bark.face(v - 4, v - 3, v, v - 1)
    bark.tube(spine, [0.006 * (1 - 0.8 * k / 8) for k in range(9)], (0.32, 0.56, 0.107), 4)
    for i in (2, 4, 6):
        for side in (-1, 1):
            end = spine[i + 1] + radial(angle + pi / 2, 0.07 * side * sin(i * pi / 8), -0.022)
            bark.tube([spine[i], end], [0.0028, 0.0009], (0.23, 0.45, 0.071), 3)


def vine(p, length):
    dx = R(-0.9, 0.1)
    dy = R(-0.5, 0.5)
    a = R(0, 6)
    s = [
        p + V((dx * t**2 + 0.18 * sin(t * 4 + a), dy * t + 0.12 * cos(t * 7 + a), -length * t))
        for t in [j / 9 for j in range(10)]
    ]
    bark.tube(s, [0.035 * (1 - j / 11) for j in range(10)], (0.29, 0.13, 0.14), 4)
    for j in range(1, 10):
        t = j / 10
        base = s[j]
        c = blend((0.014, 0.056, 0.024), (0.11, 0.36, 0.088), t)
        for k in range(3):
            d = radial(j * 2 + k * 2, R(0.06, 0.38) * (1.14 - t), -R(0.16, 0.45))
            willow.leaf(base, d, radial(j * 2 + k * 2 + pi / 2, R(0.055, 0.16) * (1.2 - 0.7 * t)), c)
    if U() < 0.78:
        filigree.ell(s[-1] + Z * 0.64, (0.013, 0.013, 0.025), (0.97, 0.85, 0.41), 5, 3)
    if int(s[-1].x * 15) % 4 != 0:
        apple(s[-1] - Z * 0.29, a)
        fruit_centers.append(s[-1] - Z * 0.29)


def crown(p, r):
    hue = R(0, 0.98)
    low = blend((0.006, 0.056, 0.049), (0.012, 0.099, 0.055), hue)
    top = blend((0.064, 0.52, 0.117), (0.105, 0.68, 0.287), hue)
    # 蓬松树冠由重叠的小枝团组成，轮廓处布置独立叶片和下垂花穗。
    for k in range(13):
        a = 2.39996 * k
        d = sqrt(k / 13)
        pos = p + radial(a, d * r, r * (0.16 - d * 0.28 + R(-0.14, 0.22)))
        size = R(0.27, 0.58) * r
        R(0.28, 0.88)  # 沿用本场景的随机序列，实色按每片叶子所处的高度取样。
        # 树冠只使用带折脊的叶片。叶柄从向外分叉的木质小枝上长出，保留层间透光。
        for shoot in range(15):
            theta = shoot * 2.39996 + R(-0.21, 0.21)
            vertical = 1.0 - 2 * (shoot + 0.5) / 15
            ray = radial(theta, sqrt(1 - vertical * vertical), vertical * 0.65)
            tip = pos + ray * size * R(0.80, 1.12)
            base = pos - ray * 0.18 * size
            fork = base.lerp(tip, 0.55) + Z * size * 0.14
            bark.tube([base, fork, tip], [0.036 * size, 0.018 * size, 0.003], (0.089, 0.046, 0.021), 4)
            for n in range(8):
                turn = theta + (1 if n % 2 else -1) * R(0.21, 1.42)
                q = fork.lerp(tip, (n + 0.4) / 8)
                length = R(0.24, 0.51) * min(1.58, 0.68 * size + 0.33)
                tone = clamp(0.41 + 0.36 * vertical + 0.019 * n + R(-0.28, 0.27))
                col = tint(blend(low, top, tone), R(0.66, 1.35))
                blade = radial(turn, length * R(0.77, 1.19), length * (vertical * 0.56 + R(-0.72, 0.21)))
                width = radial(turn + pi / 2, length * R(0.22, 0.41), length * R(-0.17, 0.18))
                flowers.leaf(q, blade, width, col, length * 0.14)
        if k % 3 == 0:
            bark.tube([p, pos], [r * 0.041, r * 0.014], wood, 5)
        if k > 6 and U() < 0.35:
            vine(pos, R(2.2, 7.7))


for j in range(18):
    a = TAU * j / 18 + R(-0.07, 0.07)
    dist = R(6, 9.7)
    curve = R(-0.6, 0.6)
    points = [
        foot
        + radial(a + t * curve + 0.1 * sin(7 * t), 0.8 + dist * t, 5.8 * (1 - t) ** 5 + 0.76 * (1 - t) - 0.28 * t)
        for t in [k / 11 for k in range(12)]
    ]
    branch(
        points,
        [2.29 * (1 - i / 11) ** 1.45 * min(1.0, 0.075 + 0.35 * i) + 0.025 for i in range(12)],
        R(0.8, 1.22),
    )
    sub = [points[6] + radial(a + 1.04, t * dist * 0.44, -t * 0.66) for t in (0, 0.3, 0.52, 0.67, 1)]
    branch(sub, [0.48, 0.32, 0.24, 0.12, 0.024])
trunk = [
    foot + V(t)
    for t in [
        (0, 0, -1.3),
        (-0.2, 0.4, 1),
        (0.4, 0.62, 3),
        (1, 0.1, 5),
        (0.6, -0.4, 7),
        (-0.3, -0.3, 9),
        (-1.1, 0.25, 11),
        (-0.8, 1.3, 13),
        (0.1, 2.1, 15),
        (0.5, 2.3, 17),
        (0.8, 2.12, 19),
        (1.1, 1.45, 22),
        (1, 1, 25),
        (0.35, 0.3, 28),
    ]
]
branch(trunk, [5.1, 4.5, 3.8, 3.31, 3, 2.88, 2.7, 2.45, 2.1, 1.9, 1.68, 1.18, 0.74, 0.18])
for i in range(19):
    a = i * 2.39996 + 0.8
    start = trunk[4 + i // 3]
    dist = R(18, 25) if i < 9 else R(10, 21)
    rise = R(6, 11) + (i // 6) * 1.85
    turn = R(-0.64, 0.64)
    points = []
    for j in range(12):
        t = j / 11
        h = t * rise + sin(t * TAU + 0.5) * min(1, t * 8) * 1.55
        points.append(
            start
            + radial(a + turn * t + 0.08 * sin(t * 7), dist * t, h)
            + V((R(-0.22, 0.22), R(-0.22, 0.22), R(-0.27, 0.27)))
        )
    branch(points, [R(1.68, 2.05) * (1 - j / 11) ** 1.37 + 0.13 for j in range(12)])
    crown(points[-1] + Z * 0.45, R(3.3, 5.2))
    for j in [4, 7, 9]:
        s = points[j]
        b = a + R(0.49, 1.27) * pick([-1, 1])
        r = R(3, 7.6)
        h = R(2.5, 6.5)
        off = [
            s + radial(b + 0.25 * sin(5 * t), t * r, t * h + 0.48 * sin(8 * t)) for t in [k / 6 for k in range(7)]
        ]
        branch(off, [0.70, 0.56, 0.44, 0.34, 0.21, 0.13, 0.05])
        crown(off[-1], R(2.6, 4.3))
        for idx in [2, 4]:
            way = b + pick([-1, 1]) * 1.26
            twig = [
                off[idx] + radial(way, t * 3.6, 2.6 * t + sin(6 * t) * 0.36) for t in [0, 0.29, 0.53, 0.73, 1]
            ]
            branch(twig, [0.23, 0.17, 0.102, 0.072, 0.01])
            if U() < 0.6:
                crown(twig[-1], R(1.3, 2.45))
for i in range(9):
    p = trunk[9 + i % 4]
    a = i * 2.4
    stems = [p + radial(a + 0.32 * t, 9 * t, 7 * t + sin(t * 7)) for t in (0, 0.16, 0.31, 0.52, 0.67, 0.85, 1)]
    branch(stems, [0.85, 0.65, 0.55, 0.4, 0.22, 0.11, 0.025])
    crown(stems[-1], R(4.0, 5.0))
crown(trunk[-1] + Z * 1.1, 5.5)
for i in range(10):
    a = i * TAU / 10
    pts = [trunk[j] + radial(a + j * 0.15, 4.3 - j * 0.252) for j in range(1, 11)]
    filigree.tube(pts, [R(0.003, 0.009) for _ in pts], (0.92, 0.38, 0.11), 4)
for i in range(920):
    p = foot + radial(U() * TAU, R(4, 24), R(0.52, 18))
    if i % 3 == 0:
        filigree.ell(p, (0.032, 0.032, 0.047), (0.98, 0.75, 0.41), 4, 2)
    else:
        willow.tri(p, radial(i, 0.22, -0.12), radial(i + pi / 2, 0.071, 0.056), (0.27, 0.76, 0.39))
# 原点保持在世界坐标，导出后五层能按同一变换装配。
for part in [bark, flowers, willow, filigree, fruit]:
    part.v = [(126 + (x - 63) * 1.74, -2 + (y + 1) * 1.74, z * 1.74) for x, y, z in part.v]
    part.finish(part in (bark, flowers, fruit))
# 星芒穿过树冠，薄片两侧和顶部淡出。
shafts = Part('SM_Sunshaft', 'Shaft')
for i in range(47):
    a = i * 2.39996
    radius = R(2, 37)
    wide = R(0.22, 2.05)
    q = V((126, 2, 0)) + radial(a, radius)
    axis = radial(a * 1.63, wide)
    energy = R(0.011, 0.063)
    for j, (h, f) in enumerate([(-1, 0), (2, 0.17), (18, 0.53), (36, 0.91), (55, 0.47), (94, 0)]):
        for k in range(5):
            p = q + V((-0.067 * h, 0.018 * h, h)) + axis * (k * 0.5 - 1) * (1 + h * 0.006)
            idx = shafts.pt(p, (energy * f * (1 - abs(k - 2) * 0.5) ** 2, 0.68, 0.31))
            if j * k:
                shafts.face(idx - 6, idx - 5, idx, idx - 1)
shafts.finish()

# 两弯浅池。岸线函数同时控制草皮下陷、草叶密度和临水鹅卵石。
ponds = [(32, -68, 50, 20), (68, 72, 54, 21), (119, -60, 32, 15)]


def shore(x, y, p):
    u = (x - p[0]) / p[2]
    v = (y - p[1]) / p[3]
    a = atan2(v, u)
    return (hypot(u, v) - (1 + 0.063 * sin(4 * a) + 0.087 * cos(3 * a) + 0.034 * cos(7 * a))) * p[3]


def beach(x, y):
    return min(shore(x, y, p) for p in ponds)


def poolpoint(p, a, d):
    k = 1 + 0.063 * sin(4 * a) + 0.087 * cos(3 * a) + 0.034 * cos(7 * a) + d / p[3]
    return p[0] + cos(a) * p[2] * k, p[1] + sin(a) * p[3] * k


def height(x, y):
    rim = smooth((hypot(x - 62, y) - 50) / 48)
    return rim * (0.85 + 0.77 * sin(0.14 * y + 0.07 * x) + 0.85 * fbm(x * 0.07, y * 0.07, 2)) * (
        smooth((beach(x, y) - 0.5) / 6)
    ) - 0.54 * smooth((0.55 - beach(x, y)) / 1.2)


def tone(x, y):
    n = 0.49 + 0.32 * fbm(0.19 * x, 0.19 * y) + 0.16 * fbm(0.93 * x, 0.93 * y, 2)
    grass = blend((0.019, 0.07, 0.071), (0.17, 0.42, 0.132), clamp(n))
    a = clamp(0.5 + 0.53 * fbm(x * 0.65, y * 0.65, 2))
    trail = 1 - smooth((abs(y - 1.6 * sin(x * 0.144)) + 1.5 * a - 1.0) / 1.65)
    trail *= 1 - smooth((x - 7) / 14)
    earth = blend(grass, (0.3, 0.245, 0.155), 0.86 * trail)
    earth = blend(earth, (0.12, 0.18, 0.147), 1 - smooth(abs(beach(x, y)) / 0.92))
    return tint(earth, 1 - 0.55 * exp(-((x - 126) ** 2 + (y - 2) ** 2) / 930))


land = Part('SM_Meadow', 'Turf')
for j in range(215):
    for i in range(243):
        x = i * 1.04 - 62
        y = j * 1.04 - 112
        k = land.pt((x, y, height(x, y)), tone(x, y))
        if i * j:
            land.face(k - 244, k - 243, k, k - 1)
land.finish(True)
pond = Part('SM_Springs', 'Water')
riffle = Part('SM_Ripples', 'PetalStars')
for p in ponds:
    for j in range(18):
        for i in range(96):
            a = i / 96 * TAU
            x, y = poolpoint(p, a, 0.43)
            t = (j + 0.01) / 17.01
            x = p[0] + t * (x - p[0])
            y = p[1] + t * (y - p[1])
            idx = pond.pt((x, y, -0.16), blend((0.02, 0.026, 0.146), (0.025, 0.29, 0.36), t**3))
            nxt = idx + 1 if i < 95 else idx - 95
            if j:
                pond.face(idx - 96, idx, nxt, nxt - 96)
    for j in range(255):
        a = U() * TAU
        x, y = poolpoint(p, a, -R(1, 9))
        l = R(0.04, 0.5)
        riffle.tri(V((x, y, -0.147)), Y * l, X * R(0.006, 0.021), tint((0.19, 0.57, 0.63), R(0.25, 1.2)))
pond.finish(True)
riffle.finish()


rock = Part('SM_Banks', 'Rock')
bush = Part('SM_Rosettes', 'Reeds')
grass = Part('SM_WildGrass', 'Reeds')
wild = Part('SM_Starlilies', 'PetalStars')
bulbs = Part('SM_Fireflies', 'Fire')


def boulder(p, r):
    colour = blend((0.076, 0.10, 0.145), (0.27, 0.27, 0.32), U())
    rock.ell(p, (r, r * R(0.58, 0.96), r * R(0.49, 1.1)), colour, 13, 7, 0.103, R(0, pi))


def sprig(p, r):
    base = blend((0.015, 0.115, 0.11), (0.106, 0.235, 0.06), U())
    for j in range(9):
        a = 2.39996 * j
        tip = p + radial(a, r * R(0.23, 0.78), r * R(0.40, 1.25))
        bush.tube([p - Z * 0.08, tip], [0.033 * r, 0.004 * r], (0.072, 0.056, 0.029), 4)
        for i in range(10):
            leaf_angle = a + sin(i * 1.9) * 1.72
            v = radial(leaf_angle, R(0.13, 0.45) * r, R(0.01, 0.32) * r)
            bush.leaf(
                p.lerp(tip, 0.20 + 0.083 * i),
                v,
                radial(leaf_angle + 1.57, r * 0.092),
                tint(base, 0.64 + 0.12 * i),
                0.047 * r,
            )
    for j in range(41):
        a = R(0, TAU)
        c = radial(a, R(0.41, 0.92) * r, R(0.21, 0.98) * r)
        bush.leaf(p + c * 0.29, c * 0.64, radial(a + 1.57, 0.086 * r), tint(base, R(1.03, 1.97)), 0.04 * r)
    if U() < 0.27:
        for i in range(8):
            wild.ell(p + radial(i * 2, 0.65 * r, 0.87 * r), (0.035, 0.035, 0.044), (0.91, 0.21, 0.38), 4, 2)


for p in ponds:
    for i in range(355):
        x, y = poolpoint(p, U() * TAU, R(-0.5, 1.5))
        s = V((x, y, height(x, y)))
        if U() < 0.25:
            sprig(s, R(0.26, 0.87))
        else:
            boulder(s, R(0.12, 0.68))
    for j in range(78):
        x, y = poolpoint(p, TAU * U(), R(-3, -0.85))
        q = V((x, y, -0.14))
        bush.ell(q, (0.26, 0.22, 0.016), (0.068, 0.27, 0.11), 8, 2)
        if j % 3:
            continue
        for i in range(9):
            wild.leaf(
                q, radial(i * TAU / 9, 0.12, 0.125), radial(i * TAU / 9 + 1.57, 0.043), (0.95, 0.42, 0.71), 0.012
            )
        bulbs.ell(q + Z * 0.11, (0.042, 0.042, 0.047), (0.97, 0.62, 0.19), 5, 2)
for i in range(500):
    a = R(0, TAU)
    d = R(53, 101)
    x = 62 + cos(a) * d
    y = sin(a) * d
    if abs(y) < 5 or beach(x, y) < 1:
        continue
    p = V((x, y, height(x, y)))
    if i % 4 == 0:
        boulder(p, R(0.48, 2.42))
    else:
        sprig(p, R(0.52, 1.77))
for i in range(42):
    x = R(-7, 7)
    y = pick([-1, 1]) * R(3.5, 12)
    p = V((x, y, height(x, y)))
    if i % 4 == 0:
        boulder(p, R(0.48, 1.46))
    else:
        sprig(p, R(0.36, 0.99))
shore_stride = 2 + 13 * (7 - 1)
shore_count = len(rock.v) // shore_stride
for i in range(42):
    x = R(-4, 8)
    y = 1.6 * sin(x * 0.144) + R(-1.5, 1.5)
    rock.ell(V((x, y, height(x, y))), (R(0.27, 0.97), R(0.25, 0.78), 0.049), (0.31, 0.29, 0.31), 8, 2, 0.16)
# 低矮三角叶随草坡铺开，战斗区中央保留清晰的落脚面。
for i in range(41400):
    x = R(-24, 155)
    y = R(-88, 88)
    if i < 6500:
        x = R(-5, 24)
        y = R(-14, 14)
    if beach(x, y) < 0.33 or (x < 16 and abs(y - 1.6 * sin(x * 0.144)) < R(0.72, 2.15)):
        continue
    r = hypot(x - 62, y)
    t = smooth((r - 30) / 20)
    if U() > 0.28 + 0.72 * t:
        continue
    z = height(x, y)
    h = R(0.09, 0.29) * (0.35 + 1.15 * t)
    colour = blend(
        (0.027, 0.154, 0.073), (0.31, 0.57, 0.21), clamp(0.45 + R(-0.2, 0.18) + fbm(0.22 * x, 0.22 * y, 2) * 0.45)
    )
    for j in range(7):
        a = U() * TAU
        base = V((x, y, z - 0.025)) + radial(a, U() * 0.23)
        grass.tri(
            base,
            radial(a, R(0.08, 0.55) * h, h * R(0.73, 1.32)) + Y * 0.045,
            radial(a + 1.57, R(0.012, 0.033)),
            tint(colour, R(0.8, 1.3)),
        )
    if U() < 0.057 * t:
        c = pick(
            [(0.98, 0.73, 0.28), (0.93, 0.69, 0.85), (0.31, 0.39, 0.99), (0.86, 0.42, 0.79), (0.89, 0.88, 0.73)]
        )
        for j in range(3):
            q = V((x, y, z)) + radial(j * 2.1, R(0.1, 0.41), h * R(1.1, 1.64))
            grass.tri(q - Z * q.z + Z * (z - 0.02), Z * (q.z - z + 0.02), X * 0.013, colour)
            for k in range(5):
                a = k * TAU / 5
                wild.tri(q + radial(a, 0.028, 0.014), radial(a, 0.044, 0.051), radial(a + 1.57, 0.035), c)
            bulbs.ell(q + Z * 0.03, (0.022, 0.023, 0.022), (0.91, 0.53, 0.075), 4, 2)
for i in range(1380):
    x = R(-4, 128)
    y = R(-74, 74)
    z = R(0.15, 3.4)
    if hypot(x - 62, y) < 35 and U() < 0.75:
        continue
    d = R(0.007, 0.029) if x > 4 or abs(y) > 4 else 0.002
    bulbs.ell(
        (x, y, z), (d, d, d * 1.48), pick([(0.36, 0.89, 0.79), (0.98, 0.69, 0.15), (0.94, 0.27, 0.31)]), 4, 2
    )
# 池岸和树根前用小簇蕨叶接住地形，叶片从枝梢逐次变短。
state = random.getstate()
for i in range(117):
    if i < 68:
        a = R(0, TAU)
        x, y = poolpoint(pick(ponds), a, R(0.7, 2.4))
    elif i < 88:
        x, y = R(-1, 9), pick([-1, 1]) * R(2.2, 4.8)
    else:
        a = R(1.5, 4.8)
        x, y = 126 + 14 * cos(a), 2 + 14 * sin(a)
    if hypot(x - 62, y) < 45:
        continue
    origin = V((x, y, height(x, y) - 0.055))
    for j in range(7):
        a = TAU * j / 7 + R(-0.18, 0.18)
        size = R(0.57, 1.37)
        stem = []
        for k in range(12):
            t = k / 11
            p = origin + radial(a, size * t**1.45, size * (1.49 * t - 1.02 * t * t))
            stem.append(p)
            if k < 2:
                continue
            for side in [-1, 1]:
                length = size * (0.24 - 0.16 * t) * sin(t * 2.65)
                d = radial(a + side * 1.16, length, length * 0.31)
                c = blend((0.009, 0.092, 0.04), (0.215, 0.57, 0.13), t**1.3)
                bush.leaf(p, d, radial(a + side * 1.16 + pi / 2, length * 0.215), c, 0.014)
        bush.tube(stem, [size * (0.009 - 0.00068 * k) for k in range(12)], (0.077, 0.25, 0.033), 4)
random.setstate(state)
for p in (rock, bush, grass, wild, bulbs):
    p.finish(p == rock)
from eden_shore import weather_rocks

weather_rocks(scene.objects['SM_Banks'].data, shore_count, shore_stride)

# 山脊以不同海拔和着色形成空气透视，溪谷外缘用针叶林收边。
forest = Part('SM_Spires', 'Mist')
# 连续山脊保留河谷开口。山麓、小支脊和峰顶分别使用不同的噪声尺度。
for layer in range(3):
    n = 1224
    last = []
    for j in range(13):
        t = j / 12
        ring = []
        for i in range(n):
            a = i * TAU / n
            x = cos(a)
            y = sin(a)
            spine = fbm(x * 5.3 + layer * 3, y * 5.3, 5)
            lines = fbm(x * 21 + layer * 18 + t * 0.41, y * 21 + t * 0.53, 3)
            valley = 0.53 + 0.47 * smooth((abs(y) - 0.19) / 0.58)
            high = (14 + layer * 12 + 7 * cos(3 * a + layer) + spine * 14 + lines * 4) * valley
            r = 118 + layer * 28 + t * 36 + 6 * spine + lines * 9
            p = V((62, 0, -5.5)) + radial(a, r, max(8, high) * t**1.17 + R(-0.43, 0.43) * t)
            col = blend((0.008, 0.023, 0.052), (0.05, 0.113, 0.19), layer * 0.42)
            c = tint(col, (1.2 - t * 0.29 + lines * 0.31 + R(-0.07, 0.07)))
            c = blend(c, (0.173, 0.27, 0.34), 0.43 * smooth((p.z - 24 - lines * 8) / 15))
            ring.append(forest.pt(p, c))
        if last:
            for i in range(n):
                forest.face(last[i - 1], ring[i - 1], ring[i], last[i])
        last = ring

# 松枝向外伸展、末梢下垂；同一片林内保留错落的树龄和疏密。
for j in range(2020):
    a = U() * TAU
    r = R(102, 131)
    x = 62 + r * cos(a)
    y = r * sin(a)
    if (abs(y) < 27 and x > 100) or beach(x, y) < 2:
        continue
    patch = fbm(x * 0.047, y * 0.047)
    if patch < -0.3 and U() < 0.61:
        continue
    pos = V((x, y, height(x, y) - 0.6))
    sz = R(3.8, 9.6) * (1 + 0.48 * patch)
    colour = blend((0.009, 0.029, 0.045), (0.033, 0.129, 0.119), U())
    colour = blend(colour, (0.042, 0.096, 0.157), 0.61 * smooth((r - 104) / 26))
    lean = radial(R(0, TAU), sz * R(0.02, 0.10), sz)
    forest.tube([pos, pos + lean * 0.83], [sz * 0.025, sz * 0.009], tint(colour, 0.55), 5)
    width = R(0.132, 0.214) * sz
    for k in range(6):
        t = k / 6
        origin = pos + lean * (0.102 + t * 0.759)
        length = width * (1 - 0.83 * t) * R(0.80, 1.14)
        phase = U() * TAU
        c = tint(colour, 0.71 + 0.56 * t)
        peak = forest.pt(origin + lean * (0.34 - t * 0.095), tint(c, 1.4))
        base = forest.pt(origin + lean * 0.005, tint(c, 0.56))
        skirt = []
        for l in range(16):
            tip = l % 2 == 0
            q = origin + radial(
                phase + l * TAU / 16,
                length * R(0.78, 1.22) * (1 if tip else 0.61),
                sz * (R(-0.062, 0.015) if tip else R(0.022, 0.074)) * (1 - 0.51 * t),
            )
            skirt.append(forest.pt(q, tint(c, R(0.67, 1.12) if tip else 0.78)))
        for l in range(16):
            forest.face(peak, skirt[l - 1], skirt[l])
            forest.face(base, skirt[l], skirt[l - 1])
forest.finish()


# 每类网格保留一个本地原点，供 UE 独立编辑和替换。
def export_meshes():
    bpy.ops.object.select_all(action='DESELECT')
    for obj in list(scene.objects):
        if obj.type != 'MESH':
            continue
        obj.select_set(True)
        bpy.context.view_layer.objects.active = obj
        bpy.ops.export_scene.fbx(
            filepath=str(OUT / (obj.name + '.fbx')),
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


if '--export' in sys.argv:
    export_meshes()

from eden_flora import make_flora

make_flora(Part, scene, beach, OUT, '--export' in sys.argv)


def light(name, kind, loc, color, power, size):
    d = bpy.data.lights.new(name, kind)
    d.color = color
    d.energy = power
    o = bpy.data.objects.new(name, d)
    scene.collection.objects.link(o)
    o.location = meter(loc)
    if kind == 'SUN':
        d.angle = 0.22
        o.rotation_euler = (0.57, -0.65, -0.7)
    else:
        d.shadow_soft_size = size
    return o


light('Moon', 'SUN', (0, 0, 50), (0.43, 0.61, 1), 1.08, 1)
light('Heart', 'POINT', (114, -5, 15), (1, 0.56, 0.32), 11200, 6)
light('Dew', 'POINT', (7, -5, 3), (0.24, 0.81, 1), 580, 3)
light('Pool', 'POINT', (40, -56, 6), (0.09, 0.86, 1), 6900, 5)
light('Halo', 'POINT', (96, 22, 28), (1, 0.74, 0.35), 28000, 10)
# 预览轨道使用 20 个共享网格。帧 1–400 上行，401–800 下行。
stairOrigin = V((FIRST_X * 0.01, 0, FIRST_Z * 0.01))


# 把前进、折返的制作预览烘焙成普通关键帧。游戏由玩家位置驱动。
def stair_samples(slot, frame):
    at = (400 - abs(frame - 400)) * 0.25
    current = min(COUNT - 1, int(at))
    index = step_for_slot(current, slot)
    direction = -1 if any(abs(index - i) <= 1 for i in PILLARS) else 1
    z_offset = direction * 2.4 * clamp((max(index - max(9, at), min(89, at) - index) - 6) / 4.6) ** 3
    return (FIRST_X + index * STRIDE) * 0.01, (FIRST_Z + index * RISE) * 0.01 + z_offset


def animate(obj, prop, index, values):
    if not obj.animation_data:
        obj.animation_data_create().action = bpy.data.actions.new(obj.name + '_Ascent')
    fc = obj.animation_data.action.fcurves.new(prop, index=index)
    fc.keyframe_points.add(len(values))
    fc.keyframe_points.foreach_set('co', np.column_stack((np.arange(len(values)), values)).astype('f').ravel())
    for key in fc.keyframe_points:
        key.interpolation = 'CONSTANT'
    fc.update()


for i in range(VISIBLE):
    o = stair if i == 0 else stair.copy()
    if i != 0:
        o.animation_data_clear()
        scene.collection.objects.link(o)
    xs, zs = zip(*(stair_samples(i, f) for f in range(801)))
    animate(o, 'location', 0, xs)
    animate(o, 'location', 2, zs)
for n, idx in enumerate(PILLARS):
    piece = column if n == 0 else column.copy()
    if n:
        piece.animation_data_clear()
        scene.collection.objects.link(piece)
    piece.location.x = (FIRST_X + STRIDE * idx) * 0.01
    distance = [abs(idx - min(89, max(9, (400 - abs(frame - 400)) * 0.25))) for frame in range(801)]
    animate(
        piece, 'location', 2, [(FIRST_Z + RISE * idx) * 0.01 - 2.4 * clamp((d - 6) / 4.6) ** 3 for d in distance]
    )
    for j in range(3):
        animate(piece, 'scale', j, [clamp(10.5 - d) for d in distance])
scene.objects['SM_DawnDust'].location = meter(stairOrigin)
scene.objects['SM_CloudSea'].location = (-169, 0, 90)
scene.objects['SM_SolarGate'].location = ((GOAL_X + 86) * 0.01, 0, GOAL_Z * 0.01)
for frame in (0, 200, 296, 504, 600, 800):
    high = min(1, max(0, (400 - abs(frame - 400) - 200) / 96))
    clouds_mat = cloud_cover.data.materials[0]
    emission = next(n for n in clouds_mat.node_tree.nodes if n.type == 'EMISSION')
    emission.inputs[1].default_value = 1.18 * (1 - high) + 0.009 * high
    emission.inputs[1].keyframe_insert('default_value', frame=frame)
scene.frame_end = 800
scene.frame_set(1)


def camera(name, loc, aim, fov):
    d = bpy.data.cameras.new(name)
    d.angle = fov * pi / 180
    d.clip_end = 1600
    cam = bpy.data.objects.new(name, d)
    scene.collection.objects.link(cam)
    cam.location = meter(loc)
    cam.rotation_euler = (V(meter(aim)) - cam.location).to_track_quat('-Z', 'Y').to_euler()
    return cam


camera('Bluebells', (3, -0.32, 0.65), (6, -2.8, 0.34), 63)
camera('Waterline', (54, 46, 1.35), (65, 53, 1.6), 75)
scene.camera = camera('Garden', (-2, -0.5, 1.65), (120, 0, 25), 77)
camera('Reflection', (20, -46, 2.16), (103, 8, 18), 92)
hero = min(fruit_centers, key=lambda p: p.x + 0.16 * p.z)
apple_at = V((126 + (hero.x - 63) * 1.74, 2 + (hero.y - 1) * 1.74, hero.z * 1.74))
camera('Apple', apple_at + V((-2.18, -1.35, 1.19)), apple_at + Z * 0.12, 60)
camera('Roots', (100, -7, 2.4), (125, 3.5, 9), 81)
camera('Column', (-193, -5.8, 92), (-191, 0, 92.4), 68)
camera('Ascent', (-205.2, 1.32, 91.65), (-178, 0, 99.3), 76)
camera('Lake', (72, 50, 2.48), (75, 114, 8), 84)
camera('Tree', (98, -15, 2.1), (126, 0, 10), 91)
camera('Grove', (71, 5, 2.1), (119, 0, 20), 91)
camera('Vista', (-17, -29, 27), (84, 0, 18), 87)
bpy.context.preferences.filepaths.save_version = 0
bpy.ops.wm.save_as_mainfile(filepath=str(ROOT / 'Eden.blend'), compress=True)
print('EDEN_MODEL_READY', flush=True)
