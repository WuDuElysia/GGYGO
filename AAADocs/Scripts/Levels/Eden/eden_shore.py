"""在 Blender 里切出岸石的层面、断面和覆苔的上表面。"""

import numpy as np


def weather_rocks(mesh, count, stride):
    """处理连续生成的岸石顶点组。每组首末顶点是上下两极，不动其后的铺路石。"""
    rng = np.random.default_rng(3208)
    verts = np.empty((len(mesh.vertices), 3), dtype='f')
    mesh.vertices.foreach_get('co', verts.ravel())
    colors = np.empty((len(verts), 4), dtype='f')
    field = mesh.color_attributes['EdenTint']
    field.data.foreach_get('color', colors.ravel())
    n = count * stride
    blocks = verts[:n].reshape(count, stride, 3)
    center = (blocks[:, :1] + blocks[:, -1:]) / 2
    half = (blocks.max(axis=1, keepdims=True) - blocks.min(axis=1, keepdims=True)) / 2
    assert np.all(half > 0.01)
    q = (blocks - center) / half
    # 三个方向的斜切平面保留原石足迹。边缘略带风蚀层，顶面向岸边倾斜。
    slope = rng.uniform(-0.29, 0.29, (count, 1, 2))
    tilt = np.sum(slope * q[:, :, :2], axis=2)
    plane = rng.uniform(0.50, 0.83, (count, 1)) + tilt
    z = q[:, :, 2]
    z[:] = np.minimum(z, plane) + 0.05 * z
    phase = rng.uniform(0, 6.28, (count, 1))
    for side in (0, 1):
        face = q[:, :, side]
        cut = rng.uniform(0.59, 0.92, (count, 1)) - 0.22 * z + 0.12 * q[:, :, 1 - side]
        face[:] = np.minimum(face, cut) + 0.032 * np.sin(z * 15 + face * 6 + phase)
    blocks[:] = center + q * half
    tones = colors[:n, :3].reshape(count, stride, 3)
    bands = np.sin(phase + 13 * (z - tilt))
    moss = np.clip((z - tilt - 0.43 + bands * 0.13) * 2.5, 0.0, 1.0)
    moss *= rng.uniform(0.22, 0.85, (count, 1))
    tones *= (0.74 + bands * 0.12)[:, :, None]
    tones += (np.array((0.069, 0.155, 0.073)) - tones) * moss[:, :, None]
    mesh.vertices.foreach_set('co', verts.ravel())
    field.data.foreach_set('color', colors.ravel())
    mesh.update()
    mesh.set_sharp_from_angle(angle=0.83)
    loops = np.empty(len(mesh.loops), dtype='i')
    mesh.loops.foreach_get('vertex_index', loops)
    for j in (0, 1):
        uv = colors[loops, 2 * j : 2 * j + 2].copy()
        uv[:, 1] = 1.0 - uv[:, 1]
        mesh.uv_layers['Eden' + str(j)].data.foreach_set('uv', uv.ravel())
    mesh.update()
