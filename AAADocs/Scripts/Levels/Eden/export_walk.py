"""@file export_walk.py
@brief 在 Blender 中从伊甸星庭源文件导出本地漫游页，保留踏板槽位与顶点颜色。"""

import base64
import csv
import gzip
import json
import sys
from pathlib import Path

import bpy
import numpy as np

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
from eden_route import (
    BEHIND,
    COUNT,
    FIRST_X,
    FIRST_Z,
    PILLARS,
    RISE,
    STRIDE,
    VISIBLE,
    position,
    step_for_slot,
)


def encode(data):
    return base64.b64encode(data).decode('ascii')


def check_stairs(scene):
    """检查保存后重新打开的关键帧，包含所有上行及下行边界。"""
    steps = sorted([o for o in scene.objects if o.name.startswith('SM_PrismStep')], key=lambda o: o.name)
    assert len(steps) == VISIBLE
    for frame in range(801):
        scene.frame_set(frame)
        at = (400 - abs(frame - 400)) / 4
        current = min(COUNT - 1, int(at))
        for i, step in enumerate(steps):
            slot = step_for_slot(current, i)
            expected = list(position(slot))
            dist = max(slot - max(9, at), min(at, 89) - slot)
            fraction = min(1, max(0, (dist - 6) / 4.6))
            expected[2] += (-240 if any(abs(slot - n) <= 1 for n in PILLARS) else 240) * fraction**3
            assert abs(slot - current) > 5 or expected[2] == position(slot)[2]
            assert all(abs(step.location[k] * 100 - v) < 0.01 for k, v in enumerate(expected)), (
                frame,
                i,
                tuple(step.location),
                expected,
            )
    scene.frame_set(1)
    print('EDEN_BLENDER_STEPS_OK frames=801 linked=20')


def vector_data(seq, prop, size=3, kind='f'):
    out = np.empty((len(seq), size), kind)
    seq.foreach_get(prop, out.ravel())
    return out


def walk():
    scene = bpy.context.scene
    check_stairs(scene)
    for name in ('Meadow', 'Banks', 'Heartwood', 'Springs', 'Rosettes', 'BlushingCrown'):
        points = vector_data(scene.objects['SM_' + name].data.vertices, 'co')
        radii = np.hypot(points[:, 0] - 62, points[:, 1])
        print('EDEN_SHAPE', name, 'inner_m', radii.min(), 'height_m', points[:, 2].max())
        if name == 'Meadow':
            assert np.max(np.abs(points[radii < 45.5, 2])) < 0.001
            print('EDEN_LEVEL_GROUND', np.sum(radii < 45.5))
        else:
            # 只筛除完整位于战斗区上方的面片。用其余三角面的外包矩形作保守净空检查。
            mesh = scene.objects['SM_' + name].data
            mesh.calc_loop_triangles()
            corners = points[vector_data(mesh.loop_triangles, 'vertices', 3, 'i')]
            lower = corners.min(axis=1)
            upper = corners.max(axis=1)
            dx = np.maximum(0, np.maximum(lower[:, 0] - 62, 62 - upper[:, 0]))
            dy = np.maximum(0, np.maximum(lower[:, 1], -upper[:, 1]))
            near = np.hypot(dx, dy) < 44
            floor = lower[near, 2].min(initial=np.inf)
            print('EDEN_CLEARANCE', name, 'height_in_arena_m', floor)
            assert floor > 8, name
    root = Path(bpy.data.filepath).parent
    chunks = []
    ranges = []
    offset = 0
    for obj in sorted(scene.objects, key=lambda v: v.name):
        if obj.type != 'MESH' or not obj.name.startswith('SM_') or '.' in obj.name or obj.name == 'SM_Sky':
            continue
        mesh = obj.data
        mesh.calc_loop_triangles()
        indices = vector_data(mesh.loop_triangles, 'vertices', 3, 'i')
        slots = vector_data(mesh.loop_triangles, 'material_index', 1, 'i').ravel()
        points = vector_data(mesh.vertices, 'co')
        points[:, 1] *= -1
        scale = 64 if obj.name == 'SM_Spires' else 128
        assert np.abs(points).max() * scale < 32767, obj.name
        rgb = vector_data(mesh.color_attributes['EdenTint'].data, 'color', 4)[:, :3]
        normals = vector_data(mesh.vertices, 'normal')
        shade = np.clip(normals @ np.array([-0.56, 0.43, 0.70], 'f'), 0, 1)
        for slot in np.unique(slots):
            material = mesh.materials[int(slot)].name.split('.')[0]
            bright = {
                'Fire': 2.55,
                'PetalStars': 1.75,
                'Trail': 2.3,
                'Mist': 1.0,
                'Iridescence': 1.65,
                'Cloudbank': 1.2,
                'Orchard': 1.6,
                'Water': 1.2,
                'Glass': 1.08,
            }.get(material)
            light = bright if bright else (0.44 + 0.66 * shade[:, None])
            if material in ('Bark', 'Blossom'):
                light = light + 0.37 * np.exp(-np.sum((points - [125, 2, 16]) ** 2, axis=1)[:, None] / 365)
            color = (
                rgb
                if material in ('Radiance', 'Shaft', 'Underglow')
                else np.power(np.maximum(rgb * light, 0), 1 / 2.2)
            )
            data = np.zeros((len(points), 5), '<i2')
            data[:, :3] = np.rint(points * scale)
            data.view('u1')[:, 6:9] = np.rint(np.minimum(color, 1) * 255)
            draw = data[indices[slots == slot].ravel()]
            ranges.append([obj.name[3:], int(slot), offset, len(draw)])
            offset += len(draw)
            chunks.append(draw.tobytes())
        if obj.name == 'SM_Meadow':
            assert len(points) == 243 * 215
            heights = encode(np.rint(points[:, 2] * 1000).astype('<i2').tobytes())
    # 仅离线预览复用候选点，UE 的姿态、剔除与花种权重由图求值。
    variants = {
        'Grass': ['MeadowRush'],
        'Sward': ['Silkgrass'],
        'Lilies': ['StarLily'],
        'Fern': ['RoyalFern'],
        'Bloom': ['StarBell', 'SunCup'],
        'Stone': ['RiverPebbles'],
        'Reed': ['Cattail'],
        'Fir': ['SilverFir', 'BlueSpruce'],
    }
    flora = {'Eden_' + mesh: [] for names in variants.values() for mesh in names}
    parts = {r[0] for r in ranges}
    expected = set(flora) | {
        'PrismStep', 'Pillar', 'SolarGate', 'CloudSea', 'DawnDust',
        'Heartwood', 'BlushingCrown', 'CrownBower', 'CrownBranches',
        'Wisteria', 'HangingStars', 'Apples', 'Sunshaft', 'Meadow', 'Springs',
        'Ripples', 'Banks', 'Rosettes', 'WildGrass', 'Starlilies', 'Fireflies', 'Spires', 'Moonfield',
    }
    assert parts == expected, parts ^ expected
    with (root / 'FBX/EdenPlanting.csv').open(encoding='utf8', newline='') as f:
        for row in csv.DictReader(f):
            if float(row['Density']) < 0.32:
                continue
            options = variants[row['Layer']]
            seed = int(row['Seed'])
            dest = flora['Eden_' + options[seed % len(options)]]
            dest.extend([float(row[k]) / 100 for k in ('X', 'Y', 'Z')] + [seed * 2.39996 % 6.28318])
    samples = {k: encode(np.asarray(v, '<f4').tobytes()) for k, v in flora.items()}
    template = (HERE / 'walk.html').read_text('utf-8')
    cfg = dict(
        pillars=PILLARS,
        count=COUNT,
        visible=VISIBLE,
        back=BEHIND,
        stride=STRIDE / 100,
        rise=RISE / 100,
        x=FIRST_X / 100,
        z=FIRST_Z / 100,
    )
    # 共用一份叶簇顶点，按源场景里每个实例的实际变换绘制。Blender 的 Y 轴与关卡相反。
    crowns = [
        [o.location.x, -o.location.y, o.location.z, -o.rotation_euler.z, *o.scale]
        for o in scene.objects if o.name.startswith('SM_CrownBower')
    ]
    values = {
        'CROWNS': json.dumps(crowns),
        'PLANTS': json.dumps(samples),
        'SKY': encode((root / 'FBX/T_EdenSky.png').read_bytes()),
        'STARS': encode((root / 'FBX/T_EdenStars.png').read_bytes()),
        'RANGES': json.dumps(ranges),
        'PARAMS': json.dumps(cfg),
        'HEIGHTS': heights,
        'MESHES': encode(gzip.compress(b''.join(chunks), compresslevel=3)),
    }
    for name, value in values.items():
        assert template.count('@@' + name + '@@') == 1
        template = template.replace('@@' + name + '@@', value)
    dest = root / 'Eden_Walk.html'
    dest.write_text(template, encoding='utf-8')
    print('EDEN_WALK_READY', len(ranges), offset // 3, dest.stat().st_size)


if __name__ == '__main__':
    walk()
