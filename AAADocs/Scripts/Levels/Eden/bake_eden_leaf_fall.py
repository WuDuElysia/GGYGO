"""@file bake_eden_leaf_fall.py
@brief Blender 后台制作四种叶缘的分区遮罩和顺中脉内收的落叶网格。"""

from math import pi
from pathlib import Path

import bpy
import numpy as np


def bake_lamina(output):
    # 四块都使用同一张烘焙法线的叶脉基准。红为轮廓，绿为透光，蓝为细脉和叶缘。
    width = 1024
    t, x = (np.mgrid[:width, :width].astype('f') + 0.5) / width
    atlas = np.ones((2 * width, 2 * width, 4), 'f')
    for i, (spread, peak, tilt, lobes) in enumerate(
        ((0.67, 0.52, 0.030, 21), (0.75, 0.39, -0.082, 16), (0.54, 0.44, 0.121, 23), (0.68, 0.62, -0.056, 18))
    ):
        u = np.clip((t - 0.034) / 0.932, 0.0, 1.0)
        arch = np.maximum(0.0, np.sin(pi * u))
        # 图块 0 也供树上已折叠的六顶点叶片用，柄与叶尖延伸到网格端点。
        if i == 0:
            u = t
            arch = np.sin(pi * t)
        center = (x - 0.5) * 2.0 - tilt * arch * np.cos(u * pi)
        side = np.sign(center)
        width_at = spread * arch ** (0.78 + 0.07 * i) * (1.0 + (peak - 0.5) * (u - 0.5) * 4.0)
        phase = u * lobes + 0.24 * side + 0.16 * np.sin(27.0 * u)
        teeth = (phase % 1.0) ** 2 * 0.067
        width_at *= 1.0 - teeth + 0.034 * np.sin(u * 18.0 + side * 1.9)
        if i == 0:
            # 收掉六边形的直角，保证边缘在实际三角形里面。
            width_at = np.minimum(width_at, np.minimum(1.94 * t, 1.79 * (1.0 - t)))
        edge = width_at - np.abs(center)
        shaft = 0.016 - np.abs(center)
        mask = np.maximum(edge, np.minimum(shaft, 0.15 - t))
        f = u - 0.31 * np.abs(center) - 0.18 * center**2 + 0.035 * side + 0.011 * np.sin(22.0 * u)
        veins = 0.33 * np.exp(-np.square(np.sin(pi * f * 9.0) / 0.14)) + 0.66 * np.exp(-np.square(center / 0.024))
        capillary = np.sin(67.0 * center + 4.0 * np.sin(51.0 * f) + 9.0 * u)
        light = (
            0.47
            + 0.21 * u
            + 0.13 * side
            + 0.064 * capillary
            + 0.12 * np.sin(f * 58.0)
            + 0.053 * np.sin(91.0 * center + u * 117.0)
        )
        rim = np.exp(-np.square((edge - 0.01) / 0.024))
        tile = np.stack((np.clip(128.0 * mask + 0.5, 0.0, 1.0), light, 0.66 * rim + veins), axis=-1)
        y, col = divmod(i, 2)
        atlas[y * width : (y + 1) * width, col * width : (col + 1) * width, :3] = np.clip(tile, 0.0, 1.0)
    image = bpy.data.images.new('EdenLamina', width=2048, height=2048, alpha=False)
    image.colorspace_settings.name = 'Non-Color'
    image.pixels.foreach_set(atlas[::-1].copy().ravel())
    image.filepath_raw = str(output / 'T_EdenLamina.png')
    image.file_format = 'PNG'
    image.save()
    bpy.data.images.remove(image)


def folded_leaf(output):
    # 24 个三角面，实际尺寸 38 × 23 cm。沿中脉折弯，两端翘起，左右叶片扭转方向相反。
    verts, faces, uv = [], [], []
    for j in range(7):
        t = j / 6.0
        for side in (-1.0, 0.0, 1.0):
            verts.append(
                (
                    0.115 * side,
                    0.38 * (t - 0.5),
                    0.033 * abs(side) + 0.068 * (t - 0.36) ** 2 + 0.031 * side * (t - 0.5),
                )
            )
            uv.append((0.5 + 0.5 * side, 1.0 - t))
            k = len(verts) - 1
            if j and side > -1:
                faces.extend(((k - 4, k - 3, k), (k - 4, k, k - 1)))
    mesh = bpy.data.meshes.new('SM_EdenLeaf')
    mesh.from_pydata(verts, [], faces)
    mesh.update()
    layer = mesh.uv_layers.new()
    for loop in mesh.loops:
        layer.data[loop.index].uv = uv[loop.vertex_index]
    for face in mesh.polygons:
        face.use_smooth = True
    obj = bpy.data.objects.new(mesh.name, mesh)
    bpy.context.collection.objects.link(obj)
    bpy.ops.object.select_all(action='DESELECT')
    obj.select_set(True)
    bpy.context.view_layer.objects.active = obj
    bpy.ops.export_scene.fbx(
        filepath=str(output / 'SM_EdenLeaf.fbx'),
        use_selection=True,
        object_types={'MESH'},
        apply_unit_scale=True,
        axis_forward='Y',
        axis_up='Z',
        mesh_smooth_type='FACE',
        bake_anim=False,
        colors_type='NONE',
    )
    bpy.data.objects.remove(obj, do_unlink=True)


def bake(output):
    bake_lamina(output)
    folded_leaf(output)


if __name__ == '__main__':
    bake(Path(__file__).resolve().parents[4] / 'Saved/Codex/Eden/FBX')
