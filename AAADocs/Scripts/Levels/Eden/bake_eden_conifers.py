"""@file bake_eden_conifers.py
@brief 星庭林带的针叶丛、树皮和双向远景投影。使用 Blender 自带 NumPy，输出 FBX 与同一份线性遮罩图集。
"""

import math
import random
from pathlib import Path

import bpy
import numpy as np
from mathutils import Vector

SPECIES = ("SilverFir", "BlueSpruce")
SIZE = 2048
ATLAS = "T_EdenConifer"
UP = Vector((0, 0, 1))


def direction(angle):
    return Vector((math.cos(angle), math.sin(angle), 0.0))


def branch_tile(index):
    return (index % 2 * 512, index // 2 * 592, 512, 592)


def portrait_tile(species, axis):
    return (1024 + 512 * axis, 1024 * species, 512, 1024)


def stroke(canvas, a, b, radius, color):
    """从茎到梢绘制渐细的线段，色值分别表示明暗、嫩梢和木质部分。"""
    ax, ay = a
    bx, by = b
    dx, dy = bx - ax, by - ay
    h, w = canvas.shape[:2]
    x0, y0 = int(max(0, min(ax, bx) - radius - 1)), int(max(0, min(ay, by) - radius - 1))
    x1, y1 = int(min(w, max(ax, bx) + radius + 2)), int(min(h, max(ay, by) + radius + 2))
    if x1 <= x0 or y1 <= y0:
        return
    y, x = np.ogrid[y0:y1, x0:x1]
    t = np.clip(((x - ax) * dx + (y - ay) * dy) / max(0.01, dx * dx + dy * dy), 0.0, 1.0)
    keep = (x - ax - t * dx) ** 2 + (y - ay - t * dy) ** 2 <= (radius * (1.0 - 0.72 * t)) ** 2
    canvas[y0:y1, x0:x1][keep] = (*color, 1.0)


def needle_spray(canvas, k):
    """每种枝叶分成主轴、羽状侧枝和针束。轮廓以两倍采样生成，覆盖率单独缩小。"""
    rng = random.Random(777 + k)
    r = rng.uniform
    h, w = canvas.shape[:2]
    side = np.zeros((h * 2, w * 2, 4), "f")
    phase = r(0.0, math.tau)

    def stem(t):
        return np.array((w + math.sin(t * 6 + phase) * 22 * t, (1.0 - t * 0.93) * h * 2))

    for j in range(20):
        stroke(side, stem(j / 20), stem((j + 1) / 20), 15.0 - j * 0.62, (0.46, 0.17, 0.96))
    for j in range(37):
        t = 0.025 + j * 0.0253
        sign = -1 if j % 2 else 1
        spread = (0.72 + 0.29 * math.sin(4.5 * t)) * (1.0 - t) ** 0.43 * r(0.58, 1.03)
        start = stem(t)
        span = np.array((sign * 476 * spread, -r(57, 205) * spread))
        point = start + span
        stroke(side, start, point, 11.0, (0.26 + 0.3 * t, 0.24, 0.8))
        for n in range(12):
            f = 0.06 + n * 0.079
            root = start + span * f
            scale = (0.51 + 0.55 * spread) * r(0.69, 1.18) * (1.0 - 0.37 * f)
            ang = sign * (r(0.06, 0.57) if n % 2 else r(1.18, 1.89))
            direct = np.array((math.sin(ang), -math.cos(ang)))
            normal = np.array((-direct[1], direct[0]))
            length = r(56, 119) * scale
            light = 0.21 + 0.24 * t + 0.22 * f + r(-0.07, 0.12)
            tip = 0.1 + 0.35 * t + 0.22 * f
            stroke(side, root, root + direct * length, 8.6 * scale, (light, tip, 0.05))
            for l in range(18):
                u = l / 18
                q = root + direct * length * u
                tangent = direct * r(0.62, 1.06) + normal * ((-1 if l % 2 else 1) * r(0.32, 0.86) * (1.0 - 0.54 * u))
                sh = light * (0.6 + 0.54 * u) * r(0.87, 1.21)
                stroke(side, q, q + tangent * r(27, 49) * scale, r(2.1, 4.8) * scale, (sh, tip + 0.26 * u, 0.0))
    # 让针束包住主轴，但保留深色分叉和末端透光。
    for j in range(100):
        t = 0.076 + j * 0.0091
        sign = -1 if j % 2 else 1
        origin = stem(t)
        tip = origin + np.array((sign * r(22, 70) * (1.34 - t), -r(38, 86)))
        stroke(side, origin, tip, 6.0, (r(0.26, 0.61) + t * 0.24, 0.44 + 0.32 * t, 0.0))
    side[:9] = 0
    # 与下方相邻的树皮留开距离，防止低分辨率 mip 跨片取色。
    side[-32:] = 0
    side[:, :8] = 0
    side[:, -8:] = 0
    canvas[:] = side.reshape(h, 2, w, 2, 4).mean(axis=(1, 3))
    canvas[:, :, :3] /= np.maximum(0.01, canvas[:, :, 3:])


def bark(canvas):
    """树干纵向细纹沿 U 展开，为连续的上下两段保留同一周期。"""
    y, x = np.mgrid[: canvas.shape[0], : canvas.shape[1]].astype("f")
    q = y + 0.84 * np.sin(x * 0.025 + y * 0.15) + 2.0 * np.sin(x * 0.009 + np.sin(y * 0.24))
    groove = np.abs(np.sin(q * 0.52 + 0.6 * np.sin(q * 0.66 + x * 0.017)))
    grain = np.random.default_rng(1229).random(x.shape)
    canvas[..., 0] = 0.24 + 0.26 * groove + 0.13 * grain + 0.075 * np.sin(q * 0.37 + x * 0.014)
    canvas[..., 1] = 0.14 + 0.2 * grain
    canvas[..., 2:] = 1.0


class Tree:
    def __init__(self, species, lod):
        self.species = species
        self.lod = lod
        self.vertices = []
        self.uv = []
        self.tint = []
        self.faces = []

    def put(self, p, atlas, u, v, light):
        x, y, w, h = atlas
        self.vertices.append((p.x, p.y, p.z))
        if h == 592:
            v *= 0.968
        self.uv.append(((x + u * w) / SIZE, (y + v * h) / SIZE))
        self.tint.append((light, self.species + 2 * self.lod))
        return len(self.vertices) - 1

    def ribbon(self, rows):
        for first, second in zip(rows, rows[1:]):
            for i in range(len(first) - 1):
                self.faces.append((first[i], second[i], second[i + 1], first[i + 1]))

    def trunk(self, stem, height):
        sides, n = ((13, 14), (9, 9), (6, 6))[self.lod]
        rings = []
        for j in range(n + 1):
            u = j / n
            base = stem(u)
            row = []
            for k in range(sides + 1):
                a = math.tau * k / sides
                radius = 0.014 + 0.018 * height * (1.0 - u) ** 1.29 * (
                    1.0 + 0.12 * math.sin(5 * a) + 0.44 * (1.0 - u) ** 16
                )
                p = base + direction(a) * radius
                row.append(
                    self.put(p, (0, 1776, 1024, 272), 0.012 + 0.976 * u, 0.055 + 0.89 * k / sides, 0.56 + 0.35 * u)
                )
            rings.append(row)
        self.ribbon(rings)

    def spray(self, tile, curve, angle, length, fold, value, n):
        """每枝沿主梗弯曲，两侧针叶向下垂，明暗随梢部距离变化。"""
        rows = []
        normal = direction(angle + math.pi * 0.5)
        for j in range(n + 1):
            f = j / n
            center = curve(f)
            row = []
            for half in (-1, 0, 1):
                offset = (normal * half - UP * abs(half) * fold) * length * (0.328 + 0.026 * f)
                brightness = value * (0.57 + 0.46 * f) * (1.02 if half else 1.0)
                row.append(self.put(center + offset, branch_tile(tile), 0.5 + half * 0.5, 1.0 - f, brightness))
            rows.append(row)
        self.ribbon(rows)

    def grow(self):
        rng = random.Random(32194 + self.species)
        r = rng.uniform
        height = (12.8, 8.9)[self.species]
        bend = direction(r(0.0, math.tau)) * 0.46

        def stem(t):
            sway = (1.14*t*t-.38*math.sin(math.pi*t)) if self.species == 0 else -.93*t**3
            return UP * (height * t - 0.35) + bend * sway

        self.trunk(stem, height)
        tiers = (20, 16)[self.species]
        for j in range(tiers):
            f = j / tiers
            count = 6 + j % 3
            for b in range(count):
                angle = j * 2.39996 + math.tau * b / count + r(-0.28, 0.28)
                pos = stem(0.122 + 0.864 * f + r(-0.029, 0.029))
                length = (0.19 + (2.36, 2.59)[self.species] * (1.0 - f) ** 0.72) * r(0.73, 1.24)
                # 冷杉枝轮分层并偏向背风面，云杉下冠外展。近中远档共用同一枝条轴线。
                flank = math.cos(angle - 1.1 - .8*f)
                if self.species == 0:
                    length *= (.76+.21*flank) * (.93+.13*math.cos(2.7*j))
                else:
                    length *= (1.0+.14*flank) * (.92+.16*math.sin(2.1*j+.8*flank))
                slope = r(-0.28, 0.09) + 0.24 * f + 0.3 * f**6
                slope += (.13 if self.species == 0 else -.23) * (1.-f)
                fold = r(0.52, 0.97)
                light = (0.76 + 0.4 * f) * r(0.75, 1.19)
                tile = rng.randrange(6)

                def at(t):
                    rise = slope * t - 0.048 * math.sin(math.pi * t) + 0.07 * t**5
                    return pos + length * (direction(angle + 0.17 * math.cos(angle * 11.0) * t) * t + UP * rise)

                self.spray(tile, at, angle, length, fold, light, (5, 3, 2)[self.lod])
                # 近、中两档都保留梢部的侧枝。
                if self.lod < 2:
                    for side in (-1, 1):
                        for t in ((0.33, 0.71) if self.lod == 0 else (0.71,)):
                            az = angle + side * (1.0 - t * 0.44)
                            start = at(t)
                            end = length * (0.49 - 0.22 * t) * (direction(az) - UP * (0.18 + 0.56 * math.sin(az*4.)**2))
                            row = []
                            for u in (0.0, 1.0):
                                p = start + end * u
                                axis = (direction(az + 1.57) + UP * side * 0.75) * length * 0.125
                                row.append(
                                    [
                                        self.put(
                                            p + axis * k,
                                            branch_tile((tile + 1) % 6),
                                            0.5 + 0.5 * k,
                                            1.0 - u,
                                            light * (0.48 + 0.48 * u),
                                        )
                                        for k in (-1, 1)
                                    ]
                                )
                            self.ribbon(row)
        for j in range(6):
            az = j * 2.39996

            def tip(t):
                return stem(0.938 + (0.045 + 0.011 * j) * t) + direction(az) * (0.28 * t * (1.5 - 0.2*j))

            self.spray(j, tip, az, 0.39, 0.46, 1.0, 2)

    def extent(self):
        # 投影范围同时约束低模顶点和烘焙窗口，避免过渡时树冠伸缩。
        return (3.55, 3.92)[self.species], -1.4, (13.56, 9.71)[self.species]

    def billboard(self):
        extent, bottom, top = self.extent()
        for axis in range(2):
            tile = portrait_tile(self.species, axis)
            rows = []
            for fraction, half in ((0.0, 1.0), (0.24, 1.0), (1.0, 0.205)):
                row = []
                for u in (-half, half):
                    p = UP * (bottom + (top - bottom) * fraction) + direction(axis * math.pi * 0.5) * extent * u
                    row.append(self.put(p, tile, 0.5 + 0.5 * u, 1.0 - fraction, 1.0))
                rows.append(row)
            self.ribbon(rows)

    def export(self, folder):
        name = "SM_Eden_" + SPECIES[self.species] + (f"_LOD{self.lod}" if self.lod else "")
        mesh = bpy.data.meshes.new(name)
        mesh.from_pydata([(x, -y, z) for x, y, z in self.vertices], [], [face[::-1] for face in self.faces])
        mesh.update()
        if mesh.validate():
            raise ValueError(name + " 存在无效几何")
        mesh.polygons.foreach_set("use_smooth", np.ones(len(mesh.polygons), dtype=bool))
        indices = np.empty(len(mesh.loops), dtype="i")
        mesh.loops.foreach_get("vertex_index", indices)
        for key, coords in (("UVMap", self.uv), ("Eden", self.tint)):
            uv = np.asarray(coords, "f")[indices]
            uv[:, 1] = 1.0 - uv[:, 1]
            mesh.uv_layers.new(name=key, do_init=False).data.foreach_set("uv", uv.ravel())
        mesh.materials.append(bpy.data.materials.get("Conifer") or bpy.data.materials.new("Conifer"))
        obj = bpy.data.objects.new(name, mesh)
        bpy.context.scene.collection.objects.link(obj)
        bpy.ops.object.select_all(action="DESELECT")
        obj.select_set(True)
        bpy.context.view_layer.objects.active = obj
        result = bpy.ops.export_scene.fbx(
            filepath=str(folder / (name + ".fbx")),
            use_selection=True,
            object_types={"MESH"},
            apply_unit_scale=True,
            axis_forward="Y",
            axis_up="Z",
            mesh_smooth_type="FACE",
            bake_anim=False,
            colors_type="NONE",
        )
        if "FINISHED" not in result:
            raise RuntimeError(name + " 无法导出")
        print(name, "三角面", 2 * len(self.faces))
        bpy.data.objects.remove(obj, do_unlink=True)
        bpy.data.meshes.remove(mesh)


def project(tree, atlas, axis):
    """双倍采样，在近景遮罩上作深度测试，保留树干、枝梢和光照分区。"""
    ox, oy, w, h = portrait_tile(tree.species, axis)
    extent, bottom, top = tree.extent()
    points = np.asarray(tree.vertices)
    xy = np.stack(((1.0 + points[:, axis] / extent) * w, (top - points[:, 2]) * (2 * h / (top - bottom))), axis=1)
    depth = points[:, 1 - axis] * (1.0 - 2.0 * axis)
    values = np.column_stack((np.asarray(tree.uv) * SIZE, np.asarray(tree.tint)[:, 0], depth))
    buffer = np.full((2 * h, 2 * w), -np.inf, "f")
    colors = np.zeros((2 * h, 2 * w, 4), "f")
    for i, j, k, l in tree.faces:
        for a, b, c in ((i, j, k), (i, k, l)):
            ax, ay = xy[a]
            bx, by = xy[b] - xy[a]
            cx, cy = xy[c] - xy[a]
            det = bx * cy - cx * by
            if abs(det) < 0.01:
                continue
            triangle = xy[[a, b, c]]
            x0, y0 = np.maximum(0, triangle.min(axis=0).astype(int))
            x1, y1 = np.minimum((w * 2, h * 2), triangle.max(axis=0).astype(int) + 1)
            if x0 >= x1 or y0 >= y1:
                continue
            y, x = np.ogrid[y0:y1, x0:x1]
            u = ((x + 0.5 - ax) * cy - (y + 0.5 - ay) * cx) / det
            v = ((y + 0.5 - ay) * bx - (x + 0.5 - ax) * by) / det
            sy, sx = np.where((u >= 0) & (v >= 0) & (u + v <= 1))
            if not len(sx):
                continue
            data = values[a] + u[sy, sx, None] * (values[b] - values[a]) + v[sy, sx, None] * (values[c] - values[a])
            sy += y0
            sx += x0
            texel = atlas[data[:, 1].astype(int), data[:, 0].astype(int)]
            keep = (texel[:, 3] >= 0.32) & (data[:, 3] > buffer[sy, sx])
            texel[:, 0] *= data[:, 2]
            texel[:, 3] = 1.0
            colors[sy[keep], sx[keep]] = texel[keep]
            buffer[sy[keep], sx[keep]] = data[keep, 3]
    tile = colors.reshape(h, 2, w, 2, 4).mean(axis=(1, 3))
    tile[:, :, :3] /= np.maximum(0.01, tile[:, :, 3:])
    if tile[..., 3].mean() < 0.08:
        raise ValueError("远景投影覆盖不足")
    atlas[oy : oy + h, ox : ox + w] = tile


def build(folder):
    folder = Path(folder)
    folder.mkdir(parents=True, exist_ok=True)
    atlas = np.zeros((SIZE, SIZE, 4), "f")
    for k in range(6):
        x, y, w, h = branch_tile(k)
        needle_spray(atlas[y : y + h, x : x + w], k)
    bark(atlas[1776:, :1024])
    for species in range(2):
        for lod in range(4):
            tree = Tree(species, lod)
            if lod == 3:
                tree.billboard()
            else:
                tree.grow()
            if lod == 0:
                for axis in range(2):
                    project(tree, atlas, axis)
            tree.export(folder)
    # 只外扩颜色，保留原始覆盖率，防止缩小后黑边污染针尖。
    valid = atlas[:, :, 3] > 0.0
    for _ in range(4):
        for axis in (0, 1):
            for offset in (-1, 1):
                dest = np.roll(valid, offset, axis) & ~valid
                atlas[dest, :3] = np.roll(atlas[:, :, :3], offset, axis)[dest]
                valid |= dest
    image = bpy.data.images.new(ATLAS, width=SIZE, height=SIZE, alpha=True)
    image.colorspace_settings.name = "Non-Color"
    image.alpha_mode = "CHANNEL_PACKED"
    image.pixels.foreach_set(atlas[::-1].copy().ravel())
    image.file_format = "PNG"
    image.filepath_raw = str(folder / (ATLAS + ".png"))
    image.save()
    bpy.data.images.remove(image)


if __name__ == "__main__":
    build(Path(__file__).resolve().parents[4] / "Saved/Codex/Eden/FBX/Conifers")
