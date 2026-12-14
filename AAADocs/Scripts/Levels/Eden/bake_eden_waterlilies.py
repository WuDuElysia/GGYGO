"""@file bake_eden_waterlilies.py
@brief 从星庭合批原稿提取池面锚点，分别输出陆地残部和共用的睡莲、浮叶三档网格。
"""

import csv
import math
import random
import sys
from pathlib import Path

import bmesh
import bpy
import numpy as np
from mathutils import Vector

sys.path.insert(0, str(Path(__file__).resolve().parent))
from eden_pad_occlusion import PADS
from bake_eden_banks import merge_ponds, refine_bushes, take_buds

Z = Vector((0, 0, 1))


def direction(angle):
    return Vector((math.cos(angle), math.sin(angle), 0))


def export(obj, folder):
    bpy.ops.object.select_all(action="DESELECT")
    obj.select_set(True)
    bpy.context.view_layer.objects.active = obj
    bpy.ops.export_scene.fbx(
        filepath=str(folder / (obj.name + ".fbx")), use_selection=True, object_types={"MESH"},
        apply_unit_scale=True, axis_forward="Y", axis_up="Z", mesh_smooth_type="FACE",
        bake_anim=False, colors_type="NONE",
    )
    obj.select_set(False)


def positions(mesh):
    data = np.empty((len(mesh.vertices), 3), "f")
    mesh.vertices.foreach_get("co", data.ravel())
    return data


def separate(folder, banks_only=False):
    """三池各 78 个叶心，每隔三株有一朵花。先核对合批原稿，再在内存中删除完整连通片。"""
    scene = bpy.context.scene
    pads, petals, hearts = [scene.objects["SM_"+key] for key in ("Rosettes", "Starlilies", "Fireflies")]
    leaves, flowers, bulbs = [positions(obj.data) for obj in (pads, petals, hearts)]
    # 叶心接 48 个三角面，外加 6 圈各 49 个顶点。用原稿高度和连续拓扑共同排除岸草。
    indices = np.flatnonzero(leaves[:, 2] == np.float32(-.14))
    if len(indices) != 234 or not np.all(np.diff(indices.reshape(3, 78)) == 295):
        raise ValueError("三池浮叶的落点或拓扑发生变化")
    anchors = leaves[indices]
    bloom = anchors[::3]
    base = np.flatnonzero(np.isclose(bulbs[:, 2], -.077, atol=1.e-6))
    if len(base) != 78 or not np.allclose(bulbs[base, :2], bloom[:, :2], atol=1.e-5):
        raise ValueError("金色花心与叶心不匹配")
    starts = []
    for point in bloom[::26]:
        dist = np.linalg.norm(flowers[:, :2] - point[:2], axis=1)
        first = np.flatnonzero((dist < .018) & (abs(flowers[:, 2]+.11) < .01))[0]
        starts.extend(first+np.arange(26)*1350)
    ids = np.array(starts)[:, None] + np.arange(1350)
    if np.max(np.linalg.norm(flowers[ids, :2]-bloom[:, None, :2], axis=2)) > .23:
        raise ValueError("合批花瓣与锚点不匹配")
    cases = ((pads, indices, 295, 288), (petals, starts, 1350, 960), (hearts, base, 7, 10))
    for obj, start, count, faces in cases:
        mesh = obj.data
        mask = np.zeros(len(mesh.vertices), bool)
        mask[np.array(start)[:, None]+np.arange(count)] = True
        bm = bmesh.new()
        bm.from_mesh(mesh)
        if any(mask[a.index] != mask[b.index] for a, b in (edge.verts for edge in bm.edges)):
            raise ValueError(obj.name + " 陆地与水面仍有相连边")
        bmesh.ops.delete(bm, geom=[v for v in bm.verts if mask[v.index]], context="VERTS")
        if len(bm.faces) != len(mesh.polygons)-faces*len(start):
            raise ValueError(obj.name + " 陆地面数变化")
        bm.to_mesh(mesh)
        bm.free()
        mesh.update()
        mesh.calc_loop_triangles()
        print("EDEN_LAND", obj.name, len(mesh.vertices), len(mesh.loop_triangles), flush=True)
    refine_bushes(pads, take_buds(petals))
    pond = scene.objects["SM_Springs"]
    merge_ponds(pond)
    for obj in (pond, petals, pads):
        export(obj, folder)
    if banks_only:
        return
    export(hearts, folder)
    # 原稿 Blender Y 轴与 UE 相反。新原型以水面为原点，原来的 2 cm 花托高度归入模型。
    with (folder / "WaterPlants.csv").open("w", newline="", encoding="utf8") as stream:
        writer = csv.writer(stream)
        writer.writerow(("Layer", "X", "Y", "Z", "Density", "Seed"))
        for i, (x, y, _) in enumerate(anchors):
            writer.writerow(("Pads" if i % 3 else "Waterlilies", round(x*100, 2), round(-y*100, 2),
                             -16, 1, 19073+i*157))


class Plant:
    """UV0 复用星庭的叶脉、蜜标图集。UV1、UV2 存线性底色和花器标记。"""

    def __init__(self, lod):
        self.lod = lod
        self.points = []
        self.faces = []
        self.tint = []
        self.coord = []

    def vertex(self, p, color, kind, u, t):
        self.points.append((p.x, -p.y, p.z))
        self.tint.append((*color, kind))
        self.coord.append((.016+.468*u, (.516 if kind > .4 else .016)+.468*t))
        return len(self.points)-1

    def face(self, *ids):
        self.faces.append(ids[::-1])

    def pad(self, center, radius, angle, shade, under=False):
        """每片浮叶留下心形缺口，主脉由叶柄辐射，翘边与卷曲按叶片变化。"""
        rings = (7, 3, 1)[self.lod]
        sides = (72, 30, 12)[self.lod]
        root = self.vertex(center, shade*(.24 if under else .58), 0., .5, .02)
        prev = []
        for j in range(1, rings+1):
            t = j/rings
            row = []
            for k in range(sides+1):
                a = .135+(math.tau-.27)*k/sides
                veins = math.cos(a*11+.26*math.sin(a*5))
                span = 1.+.032*math.cos(5*a)+.018*math.sin(10*a)-.12*abs(math.cos(.5*a))**22
                lip = .016+.009*math.sin(5*a+angle)+.004*math.cos(a*9)
                p = center+direction(a+angle)*(radius*t*span)
                p.z += radius*(lip*3.2*t**5+.014*t*(1.+veins)+.008*math.cos(3*a)*t)
                tone = shade*(.84+.34*t+.07*veins+.09*math.sin(4*a+5*t))
                if under:
                    tone *= .28+.72*min(1., t**2*1.48)
                if j == rings and rings > 1:
                    tone = tone.lerp(Vector((.34, .49, .16)), .26)
                row.append(self.vertex(p, tone, 0., .5+.49*math.sin(a)*t, .5+.49*math.cos(a)*t))
                if k:
                    if prev:
                        self.face(prev[k-1], row[k-1], row[k], prev[k])
                    else:
                        self.face(root, row[k-1], row[k])
            prev = row

    def petal(self, angle, reach, height, width, layer, curl):
        rows, columns = ((9, 6), (4, 2), (2, 1))[self.lod]
        root = Vector((.61, .026, .164))
        ivory = Vector((1., .705, .81))
        prev = []
        for j in range(rows+1):
            t = j/rows
            out = direction(angle+curl*t)
            tangent = direction(angle+curl*t+math.pi*.5)
            w = math.sin(math.pi*(.022+.975*t))**.59
            row = []
            for i in range(columns+1):
                s = i*2/columns-1.
                pt = out*(.009+reach*t) + tangent*(width*w*s)
                pt.z += .024+height*(.17*t+.83*t**1.57)+width*w*.43*s*s
                pt.z += .1*s*width*t+.012*math.sin(math.pi*t)*(layer-1)
                pigment = root.lerp(ivory, min(1., .05+.12*layer+.68*t+.12*abs(s)))
                pigment *= (.43+.63*t**.61)*(.94+.11*abs(s))
                row.append(self.vertex(pt, pigment, .55, .50+.49*s*w, t))
                if i and prev:
                    self.face(prev[i-1], row[i-1], row[i], prev[i])
            prev = row

    def gold(self, p, radius, height, n, tilt):
        """弯曲花药和圆钝花托。远景只保留花心色块。"""
        amber = Vector((.89, .205, .017))
        honey = Vector((1., .70, .121))
        pol = Vector((1., .91, .41))
        bottom = self.vertex(p-Z*height-tilt, amber, 1., .5, .16)
        top = self.vertex(p+Z*height+tilt, pol, 1., .5, .94)
        prev = []
        for y in ((-.74, 0., .72) if self.lod == 0 else (0.,)):
            center = p+Z*height*y+tilt*y
            tone = amber.lerp(honey, (1.+y)*.56)
            row = []
            for j in range(n):
                axis = direction(math.tau*j/n)
                pos = center+axis*radius*math.sqrt(1.-y*y)
                row.append(self.vertex(pos, tone*(.91+.10*axis.y), 1., .5+.43*axis.x, .50+y*.19+.035*axis.y))
            for j, ix in enumerate(row):
                if prev:
                    self.face(prev[j-1], prev[j], ix, row[j-1])
                else:
                    self.face(bottom, ix, row[j-1])
            prev = row
        for a, b in zip(prev, prev[1:]+prev[:1]):
            self.face(top, a, b)

    def blossom(self):
        rng = random.Random(8832)
        for layer, count in enumerate(((13, 10, 8), (12, 9, 7), (9, 6))[self.lod]):
            for i in range(count):
                a = math.tau*i/count+.31*layer+rng.uniform(-.075, .075)
                self.petal(a, (.204-.052*layer)*rng.uniform(.86, 1.11),
                           (.064+.042*layer)*rng.uniform(.89, 1.13), .050-.007*layer, layer,
                           rng.uniform(-.21, .21))
        self.gold(Z*.110, .036, .019, (16, 9, 5)[self.lod], Vector((0., 0., 0.)))
        if self.lod == 0:
            for i in range(34):
                a = i*2.39996
                p = direction(a)*rng.uniform(.029, .055)+Z*rng.uniform(.121, .148)
                self.gold(p, rng.uniform(.0027, .0042), rng.uniform(.0065, .009), 6, direction(a)*.0034)
                d = direction(a+math.pi/2)*.00195
                v = [self.vertex(q, (1., .59, .064), 1., u, t) for q, u, t in
                     ((p*.52-d, .41, .2), (p*.52+d, .59, .2), (p, .5, .92))]
                self.face(*v)

    def save(self, folder, key):
        name = "SM_Eden_" + key + (f"_LOD{self.lod}" if self.lod else "")
        mesh = bpy.data.meshes.new(name)
        mesh.from_pydata(self.points, [], self.faces)
        mesh.update()
        if mesh.validate():
            raise ValueError(name+" 存在无效拓扑")
        mesh.polygons.foreach_set("use_smooth", np.ones(len(mesh.polygons), dtype=bool))
        ids = np.empty(len(mesh.loops), "i")
        mesh.loops.foreach_get("vertex_index", ids)
        c = np.array(self.tint, "f")
        for field, data in (("UVMap", self.coord), ("Eden0", c[:, :2]), ("Eden1", c[:, 2:])):
            uv = np.asarray(data, "f")[ids]
            uv[:, 1] = 1.-uv[:, 1]
            mesh.uv_layers.new(name=field, do_init=False).data.foreach_set("uv", uv.ravel())
        mesh.materials.append(bpy.data.materials.get("Reeds") or bpy.data.materials.new("Reeds"))
        obj = bpy.data.objects.new(name, mesh)
        bpy.context.scene.collection.objects.link(obj)
        mesh.calc_loop_triangles()
        print("EDEN_WATERLILY", name, len(mesh.vertices), len(mesh.loop_triangles), flush=True)
        export(obj, folder)
        bpy.data.objects.remove(obj, do_unlink=True)


def build(folder):
    folder.mkdir(exist_ok=True)
    if "--banks" in sys.argv:
        separate(folder, banks_only=True)
        return
    separate(folder)
    for lod in range(3):
        for key, pads in PADS.items():
            plant = Plant(lod)
            for index, (center, radius, angle, shade) in enumerate(pads):
                plant.pad(Vector(center), radius, angle, Vector(shade), key == "WaterLily" and index == 0)
            if key == "WaterLily":
                plant.blossom()
            plant.save(folder, key)


if __name__ == "__main__":
    build(Path(bpy.data.filepath).parent / "FBX" / "WaterPlants")
