"""@file study_eden_meadow.py
@brief 在独立 Blender 中看同一块战斗草地。只生成布景候选和对照图，运行不需要 Unreal。
"""

import csv
import math
import random
import sys
from collections import Counter
from pathlib import Path
from tempfile import NamedTemporaryFile

import bpy
import numpy as np
from mathutils import Vector

sys.path.insert(0, str(Path(__file__).resolve().parent))
from eden_planting import INNER_LAYERS, LAYERS, study_planting


def load_regions(source):
    """按非颜色数据读回四个通道。草地大部分 alpha 为零，不能进行预乘。"""
    image = bpy.data.images.load(str(source / "T_EdenSoilRegions.png"))
    image.alpha_mode = "CHANNEL_PACKED"
    image.colorspace_settings.name = "Non-Color"
    if tuple(image.size) != (2048, 2048) or image.channels != 4:
        raise ValueError("地表分区尺寸或通道不对")
    pixels = np.empty((2048, 2048, 4), dtype=np.float32)
    image.pixels.foreach_get(pixels.ravel())
    return image, pixels[::-1]


def compare(rows, candidate):
    """核对预算、场外零改动、根部与图层对应关系。"""

    def active(data):
        return Counter(r["Layer"] for r in data if float(r["Density"]) >= LAYERS[r["Layer"]][1])

    before, after = active(rows), active(candidate)
    if (
        len(rows) != len(candidate)
        or before["Lilies"] != after["Lilies"]
        or not 0 < after["Sward"] < before["Sward"]
    ):
        raise ValueError(f"实例预算不符 {before} / {after}")

    def xyz(row):
        return row["X"], row["Y"], row["Z"]

    roots = {xyz(r) for r in candidate if r["Layer"] == "Sward" and float(r["Density"]) >= LAYERS["Sward"][1]}
    for old, new in zip(rows, candidate):
        if old == new:
            continue
        if old["Layer"] not in INNER_LAYERS or new["Layer"] != old["Layer"] or new["Seed"] != old["Seed"]:
            raise ValueError(f"误改场外物种或种子 {new}")
        for r in (old, new):
            if math.hypot(float(r["X"]) - 6200, float(r["Y"])) >= 4000:
                raise ValueError(f"越过草场样件范围 {new}")
        if new["Layer"] == "Lilies" and xyz(new) not in roots:
            raise ValueError(f"花簇没有对应的草根 {new}")
    print(
        f"EDEN_STUDY Sward {before['Sward']} -> {after['Sward']} Lilies {before['Lilies']} -> {after['Lilies']} other layers unchanged",
        flush=True,
    )


def material(name):
    mat = bpy.data.materials.new(name)
    mat.use_nodes = True
    nodes, link = mat.node_tree.nodes, mat.node_tree.links.new
    bsdf = nodes.get("Principled BSDF")
    bsdf.inputs["Roughness"].default_value = 0.82
    return mat, nodes.new, link, bsdf


def prototype(source, name):
    """还原雕刻脚本写入两个辅助 UV 的线性植被色。"""
    mesh_dir = source / "Sward" if name in ("Silkgrass", "StarLily") else source
    path = mesh_dir / ("SM_Moonfield.fbx" if name == "Moonfield" else f"SM_Eden_{name}.fbx")
    bpy.ops.import_scene.fbx(filepath=str(path))
    (obj,) = bpy.context.selected_objects
    mesh = obj.data
    color = np.ones((len(mesh.loops), 4), dtype=np.float32)
    pair = np.empty((len(mesh.loops), 2), dtype=np.float32)
    for i in range(2):
        mesh.uv_layers[f"Eden{i}"].data.foreach_get("uv", pair.ravel())
        color[:, i * 2] = pair[:, 0]
        color[:, i * 2 + 1] = 1 - pair[:, 1]
    tint = mesh.color_attributes.new(name="EdenTint", type="FLOAT_COLOR", domain="CORNER")
    tint.data.foreach_set("color", color.ravel())
    mat, node, link, bsdf = material(name)
    attr = node("ShaderNodeVertexColor")
    attr.layer_name = tint.name
    if name == "Moonfield":
        # 已有低草、花、叶屑与碎石作为共同参照。它们没有丝草的叶脉 UV。
        link(attr.outputs["Color"], bsdf.inputs["Base Color"])
        mesh.materials.clear()
        mesh.materials.append(mat)
        return mesh
    # UV0 的叶脉图和切线法线使用原烘焙数据。样件用真实叶面方向，UE 的风和距离衰减另验。
    veins = node("ShaderNodeTexImage")
    veins.image = bpy.data.images.load(str(source / "T_EdenVenation.png"), check_existing=True)
    veins.image.colorspace_settings.name = "Non-Color"
    ink = node("ShaderNodeSeparateXYZ")
    link(veins.outputs[0], ink.inputs[0])
    dye = node("ShaderNodeMixRGB")
    dye.blend_type = "MULTIPLY"
    dye.inputs[0].default_value = 0.77
    link(attr.outputs[0], dye.inputs[1])
    scale = node("ShaderNodeMath")
    scale.operation = "MULTIPLY_ADD"
    scale.inputs[1].default_value = 1.2
    scale.inputs[2].default_value = 0.29
    link(ink.outputs["Y"], scale.inputs[0])
    link(scale.outputs[0], dye.inputs[2])
    link(dye.outputs[0], bsdf.inputs["Base Color"])
    baked = node("ShaderNodeTexImage")
    baked.image = bpy.data.images.load(str(source / "T_EdenVenation_N.png"), check_existing=True)
    baked.image.colorspace_settings.name = "Non-Color"
    normal = node("ShaderNodeNormalMap")
    link(baked.outputs[0], normal.inputs["Color"])
    link(normal.outputs[0], bsdf.inputs["Normal"])
    # 草叶与花瓣略微透光，所有镜头共用此材质。
    translucent = node("ShaderNodeBsdfTranslucent")
    link(dye.outputs[0], translucent.inputs["Color"])
    link(normal.outputs[0], translucent.inputs["Normal"])
    mix = node("ShaderNodeMixShader")
    mix.inputs[0].default_value = 0.29
    link(bsdf.outputs[0], mix.inputs[1])
    link(translucent.outputs[0], mix.inputs[2])
    link(mix.outputs[0], mat.node_tree.nodes.get("Material Output").inputs[0])
    mesh.materials.clear()
    mesh.materials.append(mat)
    bpy.data.objects.remove(obj, do_unlink=True)
    return mesh


def floor_material(source, regions):
    """只比较干地草土混合和落点。沿用原两张扫描底色，省略水岸、碎石、天气和 UE 后处理。"""
    mat, node, link, bsdf = material("Ground")
    xyz = node("ShaderNodeNewGeometry").outputs["Position"]

    def coordinates(scale, offset=(0.0, 0.0, 0.0)):
        mapping = node("ShaderNodeMapping")
        link(xyz, mapping.inputs["Vector"])
        mapping.inputs["Scale"].default_value = scale
        mapping.inputs["Location"].default_value = offset
        return mapping.outputs[0]

    mask = node("ShaderNodeTexImage")
    mask.image = regions
    link(coordinates((1 / 256, 1 / 256, 1.0), (0.25, 0.5, 0.0)), mask.inputs[0])
    split = node("ShaderNodeSeparateXYZ")
    link(mask.outputs[0], split.inputs[0])
    factor = node("ShaderNodeMapRange")
    factor.interpolation_type = "SMOOTHSTEP"
    factor.inputs["From Min"].default_value = 0.28
    factor.inputs["From Max"].default_value = 0.71
    link(split.outputs["Z"], factor.inputs[0])
    turf = node("ShaderNodeMixRGB")
    link(factor.outputs[0], turf.inputs[1])
    turf.inputs[2].default_value = (0.93, 0.93, 0.93, 1.0)
    blend = node("ShaderNodeMixRGB")
    link(turf.outputs[0], blend.inputs[0])
    relief = node("ShaderNodeMixRGB")
    link(turf.outputs[0], relief.inputs[0])
    for i, (name, meters, gain) in enumerate(
        (("Loam", 2.18, (1.62, 1.43, 1.1, 1.0)), ("Sod", 1.87, (0.68, 1.05, 0.74, 1.0))), 1
    ):
        tex = node("ShaderNodeTexImage")
        tex.image = bpy.data.images.load(str(source / f"T_Eden{name}_BC.jpg"))
        uv = coordinates((1 / meters, 1 / meters, 1.0))
        link(uv, tex.inputs[0])
        baked = node("ShaderNodeTexImage")
        baked.image = bpy.data.images.load(str(source / f"T_Eden{name}_N.png"))
        baked.image.colorspace_settings.name = "Non-Color"
        link(uv, baked.inputs[0])
        link(baked.outputs[0], relief.inputs[i])
        mult = node("ShaderNodeMixRGB")
        mult.blend_type = "MULTIPLY"
        mult.inputs[0].default_value = 1
        mult.inputs[2].default_value = gain
        link(tex.outputs[0], mult.inputs[1])
        if name == "Sod":
            # 与 UE 共用草地色调，避免把裸露的扫描底色误判为泥面。
            moss = node("ShaderNodeMixRGB")
            moss.inputs[0].default_value = 0.44
            moss.inputs[2].default_value = (0.09, 0.23, 0.132, 1.0)
            link(mult.outputs[0], moss.inputs[1])
            link(moss.outputs[0], blend.inputs[i])
        else:
            link(mult.outputs[0], blend.inputs[i])
    normal = node("ShaderNodeNormalMap")
    normal.inputs[0].default_value = 0.57
    link(relief.outputs[0], normal.inputs["Color"])
    link(normal.outputs[0], bsdf.inputs["Normal"])
    link(blend.outputs[0], bsdf.inputs["Base Color"])
    bpy.ops.mesh.primitive_plane_add(size=90, location=(62, 0, 0))
    bpy.context.object.data.materials.append(mat)
    return turf.inputs[0]


def layered_grass(original):
    """同一丛的四片叶分为直立、侧展和贴地层。保留原根、面、烘焙 UV 与顶点着色。"""
    mesh = original.copy()
    mesh.name = "SM_Eden_Silkgrass_Study"
    if len(mesh.vertices) != 42 * 4 * 9 or len(mesh.polygons) != 42 * 4 * 4:
        raise ValueError("丝草不再是每簇四叶、每叶九顶点的原型")
    rng = random.Random(5042)
    for blade in range(42 * 4):
        start = blade * 9
        if tuple(mesh.polygons[blade * 4].vertices) != (start + 2, start + 3, start + 1, start):
            raise ValueError("丝草 FBX 的横截面顺序已变化")
        nodes = mesh.vertices[start : start + 9]
        root = (nodes[0].co + nodes[1].co) * 0.5
        tip = nodes[8].co - root
        axis = Vector((tip.x, tip.y, 0)).normalized()
        side = Vector((-axis.y, axis.x, 0))
        if (nodes[1].co - nodes[0].co).dot(side) < 0:
            side = -side
        # 保留每簇两片直立叶。其余沿原朝向展开，叶肩托起，梢部下垂。
        if blade % 4 < 2:
            continue
        low = blade % 4 == 3
        span = rng.uniform(0.17, 0.31) if low else rng.uniform(0.12, 0.22)
        rise = rng.uniform(0.06, 0.105) if low else rng.uniform(0.13, 0.23)
        width = rng.uniform(0.021, 0.039) if low else rng.uniform(0.011, 0.024)
        curve = rng.uniform(-0.32, 0.32)
        for section, (t, w) in enumerate(((0.0, 0.29), (0.31, 0.89), (0.61, 1.0), (0.84, 0.53), (1.0, 0.0))):
            mid = root + axis * (span * t**1.23) + side * (curve * span * t * t)
            mid.z += rise * (t + 0.6 * math.sin(t * math.pi)) + 0.016 * t
            across = (side - axis * (curve * 1.6 * t) + Vector((0, 0, 0.27 * math.sin(t * 4)))) * width * w
            nodes[section * 2].co = mid - across
            if section < 4:
                nodes[section * 2 + 1].co = mid + across
    mesh.update()
    if len(mesh.loop_triangles) != len(original.loop_triangles) or any(p.area < 1e-8 for p in mesh.polygons):
        raise ValueError("样件改变面数或产生退化叶片")
    print(f"EDEN_BLADE {len(original.loop_triangles)} -> {len(mesh.loop_triangles)} triangles", flush=True)
    return mesh


def arrange(scene, collection, rows, meshes):
    for row in rows:
        layer = row["Layer"]
        if layer not in meshes or float(row["Density"]) < LAYERS[layer][1]:
            continue
        x, y, z = (float(row[k]) / 100 for k in ("X", "Y", "Z"))
        if abs(x - 46) > 15 or abs(y - 4) > 16:
            continue
        obj = bpy.data.objects.new(layer + row["Seed"], meshes[layer])
        collection.objects.link(obj)
        obj.location = (x, -y, z)
        # 复用 PCG 的缩放区间，随机序列只用于两个样件之间的同种子比较。
        rng = random.Random(int(row["Seed"]))
        obj.rotation_euler.z = rng.uniform(-math.pi, math.pi)
        scale = rng.uniform(*LAYERS[layer][2:4])
        obj.scale = (scale,) * 3
    scene.collection.children.link(collection)


def setup():
    bpy.ops.wm.read_factory_settings(use_empty=True)
    scene = bpy.context.scene
    scene.render.engine = "CYCLES"
    scene.cycles.samples = 16
    scene.cycles.use_denoising = True
    scene.cycles.max_bounces = 3
    scene.render.resolution_x, scene.render.resolution_y = 1280, 720
    scene.render.resolution_percentage = 100
    scene.render.image_settings.file_format = "PNG"
    scene.world = bpy.data.worlds.new("Day")
    scene.world.use_nodes = True
    sky = scene.world.node_tree.nodes["Background"]
    sky.inputs[0].default_value = (0.56, 0.74, 1.0, 1.0)
    sky.inputs[1].default_value = 0.84
    bpy.ops.object.light_add(type="SUN")
    sun = bpy.context.object
    sun.data.energy = 4.2
    sun.data.color = (1.0, 0.84, 0.56)
    sun.data.angle = 0.16
    sun.rotation_euler = Vector((-0.75, -0.4, -0.8)).to_track_quat("-Z", "Y").to_euler()
    bpy.ops.object.camera_add()
    scene.camera = bpy.context.object
    return scene


def prepare_planting(source, path):
    """按实际烘焙的地表分区生成正式点表，保留原始点表用于重新制作和对照。"""
    with (source / "EdenPlanting.csv").open(encoding="utf8", newline="") as f:
        rows = list(csv.DictReader(f))
    mask, regions = load_regions(source)
    candidate = study_planting(rows, regions)
    compare(rows, candidate)
    with NamedTemporaryFile(mode="w", encoding="utf8", newline="", dir=path.parent, delete=False) as f:
        temporary = Path(f.name)
        writer = csv.DictWriter(f, rows[0].keys())
        writer.writeheader()
        writer.writerows(candidate)
    temporary.replace(path)
    return mask, rows, candidate


def run(source, out):
    scene = setup()
    mask, rows, candidate = prepare_planting(source, out / "EdenPlanting.csv")
    meshes = {layer: prototype(source, next(iter(LAYERS[layer][-1]))) for layer in sorted(INNER_LAYERS)}
    prototype(source, "Moonfield")
    layered = dict(meshes, Sward=layered_grass(meshes["Sward"]))
    uniformity = floor_material(source, mask)
    for label, data, weight, plants in [
        ("Before", rows, 0.94, meshes),
        ("Study", candidate, 0.56, meshes),
        ("Layered", candidate, 0.56, layered),
    ]:
        group = bpy.data.collections.new(label)
        arrange(scene, group, data, plants)
        uniformity.default_value = weight
        for take, eye, focus, lens in [
            ("Field", (37, -4, 12), (46, -4, 0), 28),
            ("Near", (43, -4, 1.45), (45.5, -4, 0.1), 38),
        ]:
            camera = scene.camera
            camera.data.lens = lens
            camera.location = eye
            camera.rotation_euler = (Vector(focus) - Vector(eye)).to_track_quat("-Z", "Y").to_euler()
            scene.render.filepath = str(out / f"{label}_{take}.png")
            bpy.ops.render.render(write_still=True)
        scene.collection.children.unlink(group)
    print("EDEN_STUDY_OK", out)


if __name__ == "__main__":
    root = Path(__file__).resolve().parents[4] / "Saved/Codex/Eden"
    if "--planting-only" in sys.argv:
        prepare_planting(root / "FBX", root / "FBX/EdenMeadow.csv")
    else:
        run(root / "FBX", Path(sys.argv[sys.argv.index("--") + 1]).resolve())
