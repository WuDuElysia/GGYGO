"""@file bake_eden_sward.py
@brief 在 Blender 生成星庭低草和星辉百合。每个原型的三档共享生长轴，近景沿用叶脉与烘焙法线图集。
"""

import math
import random
from pathlib import Path

import bpy
import numpy as np
from mathutils import Vector

UP = Vector((0, 0, 1))


def ray(angle):
    return Vector((math.cos(angle), math.sin(angle), 0.))


class Herb:
    """UV0 的右上区放草叶，左下区放花瓣。UV1、UV2 保留未截断的线性颜色。"""

    def __init__(self, lod):
        self.lod = lod
        self.vertices = []
        self.faces = []
        self.pigment = []
        self.texels = []

    def point(self, p, tint, u=.5, t=.5, *, petal=False):
        self.vertices.append((p.x, -p.y, p.z))
        self.pigment.append((*tint, 1.))
        x, y = (0., .5) if petal else (.5, 0.)
        self.texels.append((x + .015625 + .46875*u, y + .015625 + .46875*t))
        return len(self.vertices)-1

    def face(self, *corners):
        self.faces.append(corners[::-1])

    def object(self, key):
        # 各 FBX 独立导入指定档位，无需让 Interchange 在一个文件内自动合并 LOD 组。
        name = "SM_Eden_" + key + ("", "_Mid", "_Far")[self.lod]
        mesh = bpy.data.meshes.new(name)
        mesh.from_pydata(self.vertices, [], self.faces)
        mesh.update()
        mesh.calc_loop_triangles()
        if mesh.validate() or any(tri.area < 1.e-9 for tri in mesh.loop_triangles):
            raise ValueError(name + " 退化面或拓扑错误")
        mesh.polygons.foreach_set("use_smooth", np.ones(len(mesh.polygons), dtype=bool))
        rgba = np.asarray(self.pigment, dtype="f")
        attr = mesh.color_attributes.new(name="EdenTint", type="FLOAT_COLOR", domain="POINT")
        attr.data.foreach_set("color", rgba.ravel())
        indices = np.empty(len(mesh.loops), dtype="i")
        mesh.loops.foreach_get("vertex_index", indices)
        for layer, pairs in (("UVMap", self.texels), ("Eden0", rgba[:, :2]), ("Eden1", rgba[:, 2:])):
            values = np.asarray(pairs, dtype="f")[indices]
            values[:, 1] = 1. - values[:, 1]
            mesh.uv_layers.new(name=layer, do_init=False).data.foreach_set("uv", values.ravel())
        mesh.materials.append(bpy.data.materials.get("Reeds") or bpy.data.materials.new("Reeds"))
        obj = bpy.data.objects.new(name, mesh)
        bpy.context.scene.collection.objects.link(obj)
        print("EDEN_SWARD", name, len(mesh.vertices), len(mesh.loop_triangles), flush=True)
        return obj


def tufts():
    """四叶共根。内两片新叶较直，外叶向外拱起，老叶回落贴土。"""
    rng = random.Random(933)
    r = rng.uniform
    for i in range(42):
        a = i*2.399963 + r(-.18, .18)
        radius = .76*math.sqrt((i+r(.1, .95))/42.)
        root = ray(a)*radius - UP*.024
        height = r(.18, .327)
        # 同簇从相近方向展叶，局部顺风，簇间改变斜向。外圈长梢往回长，限制原型包围盒。
        yaw = r(-math.pi, math.pi) if radius < .63 else a+math.pi+r(-.7, .7)
        warmth = r(.08, .93)
        for j in range(4):
            phi = yaw + (0., 1.85, -1.36, 3.25)[j] + r(-.47, .47)
            base = root + ray(phi)*r(.006, .031)
            reach = r(.8, 1.2)*(.106, .154, .204, .249)[j]
            rise = height*(1.12, .965, .79, .43)[j]*r(.92, 1.08)
            curl = r(.76, 1.16)*(.26, .48, .76, .99)[j]
            width = r(.73, 1.16)*(.011, .015, .018, .022)[j]
            hue = min(1., max(0., warmth + r(-.25, .25)))
            yield j, base, phi, reach, rise, curl, width, hue, r(-.91, .91)


def silkgrass(part):
    for j, base, phi, reach, rise, curl, width, hue, twist in tufts():
        if part.lod and j >= 2:
            continue
        # 中景每簇仍有两片相交的弯叶，远景两片三角叶。保留主叶尖，以宽度补侧叶投影。
        shape = ((0., .37), (.31, .96), (.61, .91), (.84, .51))
        if part.lod == 1:
            shape = ((0., .78), (.56, 1.))
            width *= 1.70
        elif part.lod == 2:
            shape = ((0., 1.),)
            width *= 2.57
        # 两片直立叶取代了较暗的侧叶。补回它们的平均色调，避免过渡带吃到两遍提亮。
        tint = Vector((.78, .885, .87)) if part.lod else Vector((1., 1., 1.))
        along = ray(phi)
        across = ray(phi + math.pi*.5)
        # 按弧长等比例取点，保持相邻截面的转角平缓，所有层级仍在同一叶尖收束。
        slope = math.atan2(rise, reach)
        radius = math.hypot(reach, rise)/(2.*math.sin(curl))
        for section, (t, span) in enumerate(shape):
            phase = slope + curl*(1.-t)
            chord = 2.*radius*math.sin(curl*t)
            bend = base + chord*(along*math.cos(phase) + UP*math.sin(phase))
            bend += across*(twist*reach*.34*t*t)
            side = (across - along*twist*.52*t + UP*twist*.44*t).normalized()*span*width
            value = (.385 + .94*t) * (1.-.025*j)
            if part.lod == 2:
                value += .15
            pigment = Vector((.081 + .168*hue, .355 + .195*hue, .198 - .136*hue))*tint
            k = part.point(bend - side, pigment*value, 0., t)
            part.point(bend + side, pigment*value*1.14, 1., t)
            if section:
                part.face(k-2, k-1, k+1, k)
        tip = base + along*reach + across*(twist*reach*.34) + UP*rise
        dew = Vector((.255+hue*.28, .701+hue*.15, .343-hue*.21))*tint
        end = part.point(tip, dew*(1.-j*.042), .5, 1.)
        part.face(k, k+1, end)


def blossoms():
    """从花苞、半开到外瓣回卷，花托的倾角同时作用于花蕊和花冠。"""
    rng = random.Random(934)
    r = rng.uniform
    for j, opening in enumerate((.93, .57, 1., .18, .78, .96, .42)):
        angle = j * 2.39996
        root = ray(angle)*r(.04, .45) - UP*.019
        height = r(.275, .44)
        head = root + ray(angle)*.13 + UP*height
        normal = (UP + ray(angle+.85)*r(.12, .68)).normalized()
        size = r(.062, .088) * (.76+.34*opening)
        yield root, head, angle, normal, size, opening


def stalk(part, base, head, angle):
    across = ray(angle+math.pi/2)
    if not part.lod:
        prev = None
        for t in (0., .54, 1.):
            p = base.lerp(head, t) + across*(.038*math.sin(math.pi*t))
            ring = [part.point(p + ray(angle+i*math.tau/3)*(.005-.002*t), (.105, .28+.16*t, .11), i*.5, t)
                    for i in range(3)]
            if prev:
                for i in range(3):
                    part.face(prev[i-1], prev[i], ring[i], ring[i-1])
            prev = ring
    else:
        k = part.point(base - across*.006, (.1, .22, .09), 0., 0.)
        part.point(base + across*.006, (.1, .22, .09), 1., 0.)
        part.point(head + across*.004, (.13, .33, .11), 1., 1.)
        part.point(head - across*.004, (.13, .33, .11), 0., 1.)
        part.face(k, k+1, k+2, k+3)
    if part.lod == 2:
        return
    for i in range(3):
        phi = angle + i*2.094
        root = base.lerp(head, .34 if i == 0 else .07)
        if not part.lod:
            root += across*(.024 if i == 0 else .005)
        side = ray(phi + math.pi/2)*.023
        stem = root + ray(phi)*.087 + UP*.099
        k = part.point(root, (.072, .19, .09), .5, 0.)
        part.point(stem-side, (.145, .39, .13), 0., .55)
        part.point(stem+side, (.092, .38, .19), 1., .55)
        part.face(k, k+1, k+2)
        if not part.lod:
            part.point(root + ray(phi)*.18 + UP*(.13+.05*math.cos(phi)), (.26, .56, .16), .5, 1.)
            part.face(k+1, k+3, k+2)


def petal(part, head, up, radial, size, opening, i, warmth):
    """相邻两层错开，半开花冠内侧投暖影。远景仍沿原花托逐瓣建面。"""
    side = up.cross(radial)
    outer = i % 2
    span = .12 + .86*opening + outer*.1
    lift = 1.13-.98*opening - .11*outer
    reach = size*(1.-.14*outer+.071*math.sin(i*3.87))
    def axis(t):
        bend = (.31*opening-.065)*math.sin(math.pi*t) - .14*outer*opening*t**3
        return head + reach*(radial*(span*t) + up*(lift*t + bend) + side*(.074*math.sin(i*7.2)*t*t))

    throat = (1.04, .48+.16*opening, .14)
    ivory = Vector((1.05, 1.12-.135*warmth, 1.42-.60*warmth))
    if part.lod == 2:
        center = axis(.67)
        width = side*reach*.395
        k = part.point(head, (1.01, .62, .28), .5, 0., petal=True)
        part.point(center-width, ivory, 0., .66, petal=True)
        part.point(center+width, ivory, 1., .66, petal=True)
        part.face(k, k+1, k+2)
        if outer:
            part.point(axis(1.), ivory, .5, 1., petal=True)
            part.face(k+1, k+3, k+2)
        return

    rows = ((.19, .49), (.43, .93), (.65, 1.), (.844, .81), (.954, .43))
    if part.lod:
        rows = ((.32, .70), (.74, 1.))
    prev = [part.point(head, throat, .5, 0., petal=True)]
    for t, width in rows:
        mid = axis(t)
        row = []
        for sign in ((-1, 1) if part.lod else (-1, 0, 1)):
            curl = (.075+.12*(1.-opening))*abs(sign) + sign*(.07*math.cos(i*4.6)+.06*t)
            q = mid + (side*sign*(.30+.046*outer) + up*curl)*width*reach
            tint = Vector(throat).lerp(ivory, min(1., t*1.42))
            # 保留花瓣在原材质中的分类红通道。花脊与两翼共用叶脉贴图。
            tint.y *= .84+.11*t+.093*abs(sign)
            tint.z *= .85+.16*abs(sign)-.11*outer+.12*t
            row.append(part.point(q, tint, .5+.5*width*sign, t, petal=True))
        for j in range(1, len(row)):
            if len(prev) == 1:
                part.face(prev[0], row[j-1], row[j])
            else:
                part.face(prev[j-1], row[j-1], row[j], prev[j])
        prev = row
    tip = part.point(axis(1.), ivory, .5, 1., petal=True)
    for j in range(1, len(prev)):
        part.face(prev[j-1], tip, prev[j])


def star_lily(part):
    for base, head, angle, normal, size, opening in blossoms():
        stalk(part, base, head, angle)
        frame = UP.rotation_difference(normal)
        for i in range(6):
            phi = angle + i*math.pi/3 + .044*math.sin(2.45*i)
            petal(part, head, normal, frame @ ray(phi), size, opening, i, .53+.42*math.cos(angle*4.))
        if part.lod:
            continue
        center = part.point(head+normal*.009, (1.82, .74, .09), .5, .3, petal=True)
        for i in range(6):
            phi = i*math.pi/3 + angle + .24
            v = frame @ ray(phi)
            side = normal.cross(v)*.0025
            root = head + v*.004 + normal*.005
            bud = head + v*(.007+.009*opening) + normal*(.022+.005*math.sin(2.5*i+angle))
            k = part.point(root-side*.49, (1.2, .39, .055), 0., .03)
            part.point(root+side*.49, (1.25, .55, .072), 1., .03)
            part.point(bud+side, (1.5, .64, .056), 1., .72)
            part.point(bud-side, (1.78, .72, .11), 0., .72)
            part.face(k, k+1, k+2, k+3)
            part.point(bud-v*.004, (1.08, .33, .042), .3, .45)
            part.point(bud+v*.004, (1.67, .66, .07), .7, .45)
            part.point(bud+normal*.003, (1.83, .91, .18), .5, 1.)
            for a, b in ((4, 2), (2, 5), (5, 3), (3, 4)):
                part.face(k+a, k+b, k+6)
            part.point(head+v*.0045+normal*.004, (1.13, .57, .176), .5, .05, petal=True)
        for i in range(6):
            part.face(center, center+8*(i+1), center+8*((i+1)%6+1))


def create(key, directory):
    author = {"Silkgrass": silkgrass, "StarLily": star_lily}[key]
    for lod in range(3 if directory else 1):
        part = Herb(lod)
        author(part)
        obj = part.object(key)
        if not lod:
            main = obj
        if directory:
            bpy.ops.object.select_all(action="DESELECT")
            obj.select_set(True)
            bpy.context.view_layer.objects.active = obj
            bpy.ops.export_scene.fbx(filepath=str(directory / (obj.name+".fbx")), use_selection=True,
                                     object_types={"MESH"}, apply_unit_scale=True, axis_forward="Y", axis_up="Z",
                                     mesh_smooth_type="FACE", bake_anim=False, colors_type="NONE")
            obj.select_set(False)
            if lod:
                bpy.data.objects.remove(obj, do_unlink=True)
    return main


if __name__ == "__main__":
    folder = Path(__file__).resolve().parents[4] / "Saved/Codex/Eden/FBX/Sward"
    folder.mkdir(parents=True, exist_ok=True)
    for species in ("Silkgrass", "StarLily"):
        create(species, folder)
