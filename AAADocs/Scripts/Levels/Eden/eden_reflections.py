"""从 Blender 的实际岸线烘焙三处池塘的静态环境倒影，运行时不需要场景捕获。"""

import struct
import zlib
from math import cos, pi, sin, tau
from pathlib import Path

import bpy
import numpy as np
from mathutils import Vector
from mathutils.bvhtree import BVHTree

PONDS = [(32, -68, 50, 20), (68, 72, 54, 21), (119, -60, 32, 15)]


def write_texture(path, rgba):
    """逐行写入直通 alpha 的 sRGB PNG。天空像素由材质计算，透明处不写入天空亮度。"""

    def chunk(name, data):
        return struct.pack('>I', len(data)) + name + data + struct.pack('>I', zlib.crc32(name + data))

    size = struct.pack('>2I5B', rgba.shape[1], rgba.shape[0], 8, 6, 0, 0, 0)
    raw = b''.join(b'\x00' + r.tobytes() for r in rgba)
    path.write_bytes(
        b'\x89PNG\r\n\x1a\n' + chunk(b'IHDR', size) + chunk(b'IDAT', zlib.compress(raw, 6)) + chunk(b'IEND', b'')
    )


def bake_ponds(ponds, destination):
    """用原场景的古树、岸石、灌木和山体求交。Blender 的 Y 轴与关卡坐标相反。"""
    graph = bpy.context.evaluated_depsgraph_get()
    geometry = []
    for name in ('Heartwood', 'BlushingCrown', 'Spires', 'Banks', 'Rosettes', 'Apples'):
        obj = bpy.context.scene.objects['SM_' + name]
        mesh = obj.data
        rgb = np.empty((len(mesh.vertices), 4), 'f')
        mesh.color_attributes['EdenTint'].data.foreach_get('color', rgb.ravel())
        indices = np.empty(len(mesh.loops), 'i')
        mesh.loops.foreach_get('vertex_index', indices)
        first = np.empty(len(mesh.polygons), 'i')
        mesh.polygons.foreach_get('loop_start', first)
        base = rgb[indices[first], :3]
        geometry.append((BVHTree.FromObject(obj, graph), base))
    width, rows = 1024, 256
    pixels = np.zeros((rows * 4, width, 4), dtype='f')
    rays = [(cos((k + 0.5) * tau / width - pi), -sin((k + 0.5) * tau / width - pi)) for k in range(width)]
    moonlight = Vector((0.84, 0.426, 0.32)).normalized()
    for i, (x, y, _, _) in enumerate(ponds):
        origin = Vector((x, -y, 0.065))
        for j in range(rows):
            elevation = (j + 0.5) * pi / (rows * 2)
            level = cos(elevation)
            z = sin(elevation)
            for k, (dx, dy) in enumerate(rays):
                ray = Vector((dx * level, dy * level, z))
                nearest = 235.0
                value = None
                for tree, colors in geometry:
                    _, normal, face, distance = tree.ray_cast(origin, ray, nearest)
                    if face is not None:
                        nearest = distance
                        value = colors[face] * (0.32 + max(0, normal.dot(moonlight)) * 0.97)
                if value is not None:
                    pixel = pixels[i * rows + j, k]
                    pixel[:3] = value + np.array([0.065, 0.099, 0.186]) * min(1.0, nearest * 0.012)
                    pixel[3] = 1
        print('EDEN_WATER_PROBE', i, int(pixels[rows * i : rows * (i + 1), :, 3].sum()), flush=True)
    pixels[:, :, :3] = np.power(pixels[:, :, :3], 1 / 2.2)
    write_texture(destination / 'T_EdenShore.png', np.rint(np.clip(pixels, 0, 1) * 255).astype('u1'))


if __name__ == '__main__':
    bake_ponds(PONDS, Path(bpy.data.filepath).parent / 'FBX')
