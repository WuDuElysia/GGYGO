"""@file eden_cattail.py
@brief 用同一组叶根和穗轴制作水岸香蒲的三档网格。Blender 单位为米，FBX 使用星庭原坐标。
"""

import csv
import math
import random
from pathlib import Path

import bpy
import numpy as np
from mathutils import Vector

Z = Vector((0, 0, 1))
NAME = "SM_Eden_Cattail"


def horizontal(angle):
    return Vector((math.cos(angle), math.sin(angle), 0))


def layout(rng):
    """与星庭原型共用落点、长度及随机数顺序，避免牵动后续 PCG 物种。"""
    r = rng.uniform
    for i in range(30):
        angle = i * 2.39996
        p = horizontal(angle) * r(.015, .21) - Z * .042
        height = r(.46, 1.34)
        dye = (r(.05, .18), r(.21, .46), r(.08, .18))
        yield i, p, angle, height, dye, r(.009, .018), r(.07, .36), height * r(.09, .57)


class Canes:
    """UV0 存表面纹理，UV1 与 UV2 存线性颜色和绒面权重。每档单截面。"""

    def __init__(self, lod):
        self.lod = lod
        self.vertices = []
        self.faces = []
        self.colors = []
        self.uv = []

    def vertex(self, point, color, nap=0.):
        self.vertices.append((point.x, -point.y, point.z))
        self.colors.append((*color, nap))
        return len(self.vertices)-1

    def face(self, vertices, uv):
        # Y 轴翻转同时反转绕序。穗筒的接缝只分 UV，保留共顶点的平滑法线。
        self.faces.append(vertices[::-1])
        self.uv.extend(uv[::-1])

    def section(self, a, b, u0, u1, v0, v1, closed=False):
        n = len(a) if closed else len(a)-1
        for j in range(n):
            k = (j+1) % len(a)
            left, right = (u0+(u1-u0)*i/n for i in (j, j+1))
            self.face((a[j], a[k], b[k], b[j]), ((left, v0), (right, v0), (right, v1), (left, v1)))

    def leaf(self, i, base, a, h, dye, width, reach, droop):
        if self.lod == 2 and i % 2:
            return
        count = (8, 3, 1)[self.lod]
        prior = []
        for j in range(count+1):
            t = j/count
            phi = a + .28*math.sin(i*4.9)*t*t
            tangent = horizontal(phi)
            side = horizontal(phi+math.pi/2)
            center = base + tangent * (reach*t**1.45) + Z * (h*t-droop*t*t)
            half = width * (.1+.9*math.sin((.06+.93*t)*math.pi)**.6)
            fold = .88*math.sin(i*7.6)*t
            edge = side*math.cos(fold) + tangent*math.sin(fold)
            green = Vector(dye) * (.45+.78*t)
            green.x *= .82
            green.z *= 1.36
            if i % 7 == 1:
                green = green.lerp(Vector((.49, .36, .098)), t**3*.88)
            row = []
            for s in ((-1, 0, 1) if self.lod == 0 else (-1, 1)):
                pos = center + half*(edge*s+tangent*(.34*abs(s)))
                row.append(self.vertex(pos, green*(.97 + .12*(1-abs(s)))))
            if prior:
                self.section(prior, row, .776, .976, .025+.95*(t-1/count), .025+.95*t)
            prior = row

    def sweep(self, curve, sides, spike, phase=0.):
        prior, previous = [], 0.
        for center, radius, tone, t in curve:
            ring = []
            for j in range(sides):
                a = math.tau*j/sides + phase
                ripple = 1.+(.024*math.sin(5*a+12*t)+.018*math.cos(3*a-8*t) if spike else 0)
                ring.append(self.vertex(center + horizontal(a)*radius*ripple, tone, .85 if spike else 0.))
            if prior:
                left, right = (.016, .734) if spike else (.815, .93)
                self.section(prior, ring, left, right, .025+.95*previous, .025+.95*t, True)
            if spike and not prior:
                self.cap(ring, True)
            prior, previous = ring, t
        self.cap(ring, False)

    def cap(self, ring, bottom):
        n = len(ring)
        uv = [(.3+.04*math.cos(math.tau*j/n), .58+.04*math.sin(math.tau*j/n)) for j in range(n)]
        self.face(ring[::-1] if bottom else ring, uv[::-1] if bottom else uv)

    def seed_head(self, i, p, a, h):
        """茎顶与原始植株锚点重合。收肩、花轴和纤维各有轮廓。"""
        side = horizontal(a)
        top = p + side*.13 + Z*(h+.31)
        lean = horizontal(a+1.24)*(.08+.065*math.cos(4*i))
        wet = Vector((.04, .105, .055))
        lime = Vector((.34, .49, .118))
        stem = []
        count = (5, 2, 1)[self.lod]
        for j in range(count+1):
            t = j/count
            pos = p.lerp(top, t) + side*(.022*math.sin(t*math.pi))
            stem.append((pos, .008-.002*t, wet.lerp(lime, t**.74), t))
        self.sweep(stem, (8, 4, 3)[self.lod], False)

        axis = Z+lean
        radius = .024*(1+.1*math.cos(i*1.8))
        length = .196+.012*math.sin(2*i)
        root = top - axis*.054
        color = Vector((.43, .141, .046)).lerp(Vector((.61, .298, .096)), .5+.43*math.sin(i))
        shade = Vector((.162, .048, .027))
        sun = Vector((.86, .539, .196))
        def shape(t):
            center = root + axis*length*t + side*(.0032*math.sin(math.pi*t))
            shoulder = max(0., 1.-(2*t-1.)**10)**.52
            size = radius*(.16+.84*shoulder)*(1.055-.11*t)
            return center, size

        profile = (
            (0., .009, .026, .06, .103, .21, .37, .58, .73, .86, .929, .967, .99, 1.),
            (0., .076, .49, .92, 1.),
            (.03, .945),
        )[self.lod]
        nodes = []
        for t in profile:
            center, size = shape(t)
            tint = shade.lerp(color, min(1., t*3.5)).lerp(sun, .48*t**3)
            # 每根穗绕轴错开，纵向分布略变，避免同一片色斑排成一线。
            nodes.append((center, size, tint, t**(1.+.155*math.sin(i))))
        if self.lod < 2:
            nodes.append((root + axis*(length+.005), .0016, shade*1.28, 1.008))
            nodes.append((root + axis*(length+.026+.009*math.cos(i)), .00058, sun*.78, 1.019))
        self.sweep(nodes, (18, 6, 4)[self.lod], True, 1.86*i)
        if self.lod:
            return
        # 小簇丝毛打散边缘。固定在穗面内侧，使用实体三角面，不需要半透明排序。
        rng = random.Random(9031+i)
        for j in range(198):
            t = rng.uniform(.052, .994)
            center, size = shape(t)
            angle = j*2.39996 + rng.random()*.32
            out, around = horizontal(angle), horizontal(angle+math.pi/2)
            foot = center + out*(size-.0018)
            end = foot + out*rng.uniform(.0023, .0049) + axis*rng.uniform(.002, .0068)
            width = around*rng.uniform(.00032, .0011)
            hue = color.lerp(sun, rng.uniform(.37, .89)) * (.63+.37*t)
            pts = (self.vertex(foot-width, color, .85), self.vertex(foot+width, color, .85),
                   self.vertex(end, hue, 1.))
            self.face(pts, ((.5, t), (.507, t), (.504, t+.012)))

    def object(self):
        name = NAME if not self.lod else f"{NAME}_LOD{self.lod}"
        mesh = bpy.data.meshes.new(name)
        mesh.from_pydata(self.vertices, [], self.faces)
        mesh.update()
        if mesh.validate():
            raise ValueError("香蒲网格拓扑异常")
        mesh.polygons.foreach_set("use_smooth", np.ones(len(mesh.polygons), dtype=bool))
        colors = np.asarray(self.colors, dtype="f")
        rgba = mesh.color_attributes.new(name="EdenTint", type="FLOAT_COLOR", domain="POINT")
        rgba.data.foreach_set("color", colors.ravel())
        indices = np.empty(len(mesh.loops), dtype="i")
        mesh.loops.foreach_get("vertex_index", indices)
        for layer, uv in (("UVMap", self.uv), ("Eden0", colors[indices, :2]), ("Eden1", colors[indices, 2:])):
            data = np.array(uv, dtype="f")
            data[:, 1] = 1-data[:, 1]
            mesh.uv_layers.new(name=layer, do_init=False).data.foreach_set("uv", data.ravel())
        mesh.materials.append(bpy.data.materials.get("Reeds") or bpy.data.materials.new("Reeds"))
        obj = bpy.data.objects.new(name, mesh)
        bpy.context.scene.collection.objects.link(obj)
        mesh.calc_loop_triangles()
        print("EDEN_CATTAIL", name, len(mesh.vertices), len(mesh.loop_triangles), flush=True)
        return obj

def bake_surface(folder):
    """以两倍边长雕出错排种粒、细绒和并行叶脉，烘焙成一张表面遮罩和一张切线法线。"""
    size = 1024
    y, x = np.mgrid[:size*2, :size*2].astype("f")/(size*2)
    u = (x-.016)/.718
    t = (y-.025)/.95
    # 同一张图的左侧绕穗一周，周期噪声与金色颗粒在接缝连续。
    rng = np.random.default_rng(718)
    def grain(sx, sy):
        field = rng.normal(size=(sy, sx)).astype("f")
        a, b = u*sx, t*sy
        i, j = np.floor(a).astype("i"), np.floor(b).astype("i")
        du, dv = a-i.astype("f"), b-j.astype("f")
        du, dv = du**2*(3-2*du), dv**2*(3-2*dv)
        def row(k):
            return (1-du)*field[k % sy, i % sx] + du*field[k % sy, (i+1) % sx]
        return (1-dv)*row(j) + dv*row(j+1)

    cloud, fine = grain(11, 15), grain(256, 191)
    grains = grain(73, 113)
    a = 2*math.pi
    ring = (t*123+1.32*np.sin(a*4*u+6*t)+.68*cloud)
    line = u*82+.5*np.floor(ring)+.17*grains
    oval = np.exp(-13*((ring % 1-.5)**2+.8*(line % 1-.5)**2))
    velvet = .52*oval+.21*grains+.12*fine+.13*cloud
    gaps = np.maximum(0., -cloud-.67)
    velvet -= .26*gaps
    silk = np.sin(a*(u*280-54*t+.82*grains))
    leaf = (x-.776)/.2
    rib = np.exp(-np.square((leaf-.5)*41))
    vein = .22*np.sin(a*(leaf*21+.05*cloud))+.08*np.sin(a*leaf*54)
    leaf_detail = rib+vein+.16*grain(125, 8)
    head = x < .75
    height = np.where(head, velvet+.07*silk, leaf_detail)
    dy, dx = np.gradient(height)
    normals = np.stack((-dx*2.9, -dy*2.9, np.ones_like(dx)), axis=-1)
    mask = np.stack((np.where(head, .46+.45*velvet+.074*silk, .49+.3*leaf_detail),
                     np.where(head, .078+.61*oval+.25*fine, rib),
                     np.where(head, .11+gaps*.58, .068+.074*cloud)), axis=-1)
    for key, detail in (("T_EdenCattail_Grain", mask), ("T_EdenCattail_N", normals)):
        reduced = detail.reshape(size, 2, size, 2, 3).mean((1, 3))
        if key.endswith("_N"):
            reduced = .5+.5*reduced/np.linalg.norm(reduced, axis=-1, keepdims=True)
        pixels = np.ones((size, size, 4), "f")
        pixels[:, :, :3] = np.clip(reduced[::-1], 0., 1.)
        image = bpy.data.images.new(key, width=size, height=size, alpha=False)
        image.colorspace_settings.name = "Non-Color"
        image.pixels.foreach_set(pixels.ravel())
        image.filepath_raw = str(folder / (key + ".png"))
        image.file_format = "PNG"
        image.save()
        bpy.data.images.remove(image)


def create(rng, directory):
    """场景整批制作和单独返修共用入口，返回用于预览的近景植株。"""
    stems = list(layout(rng))
    for lod in range(3 if directory else 1):
        model = Canes(lod)
        for spec in stems:
            model.leaf(*spec)
            if spec[0] % 8 == 2:
                model.seed_head(*spec[:4])
        obj = model.object()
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
    if directory:
        bake_surface(directory)
    return main


if __name__ == "__main__":
    source = Path(__file__).resolve().parents[4] / "Saved/Codex/Eden/FBX"
    # 复用整场预览中此前的低草原型和实例所消耗的随机序列。
    with (source / "EdenPlanting.csv").open(encoding="utf-8") as stream:
        samples = sum(row["Layer"] == "Grass" and float(row["Density"]) >= .32 for row in csv.DictReader(stream))
    rand = random.Random(735)
    for _ in range(22*8+samples*2):
        rand.random()
    folder = source / "Cattail"
    folder.mkdir(exist_ok=True)
    create(rand, folder)
    print("EDEN_CATTAIL_SOURCE_OK")
