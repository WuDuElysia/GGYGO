"""@file bake_eden_banks.py
@brief 在 Blender 原稿的内存副本中拼接水面，沿岸灌木仍使用原有落位、枝条和叶脉图集。
"""

import math
from collections import Counter

import bmesh
import bpy
import numpy as np
from mathutils import Vector, geometry

from eden_reflections import PONDS


def vertex_fields(mesh):
    positions = np.empty((len(mesh.vertices), 3), "f")
    mesh.vertices.foreach_get("co", positions.ravel())
    tint = np.empty((len(positions), 4), "f")
    mesh.color_attributes["EdenTint"].data.foreach_get("color", tint.ravel())
    return positions, tint[:, :3]


def rebuild(obj, xyz, tint, chart, faces):
    """UV0 按叶形展开，UV1 和 UV2 继续保存原材质的线性色。"""
    mesh = bpy.data.meshes.new(obj.name+"_Banks")
    mesh.materials.append(obj.data.materials[0])
    mesh.vertices.add(len(xyz))
    mesh.vertices.foreach_set("co", xyz.astype("f").ravel())
    indices = faces.astype("i").ravel()
    mesh.loops.add(len(indices))
    mesh.loops.foreach_set("vertex_index", indices)
    mesh.polygons.add(len(faces))
    mesh.polygons.foreach_set("loop_start", np.arange(0, len(indices), 3, dtype="i"))
    mesh.polygons.foreach_set("use_smooth", np.ones(len(faces), bool))
    for key, coord in (("UVMap", chart), ("Eden0", tint[:, :2]),
                       ("Eden1", np.column_stack((tint[:, 2], np.ones(len(tint)))))):
        uv = coord[indices].astype("f")
        uv[:, 1] = 1.-uv[:, 1]
        mesh.uv_layers.new(name=key, do_init=False).data.foreach_set("uv", uv.ravel())
    mesh.update(calc_edges=True)
    if mesh.validate() or not np.isfinite(xyz).all() or not np.isfinite(tint).all():
        raise ValueError(obj.name+" 网格异常")
    obj.data = mesh
    print("EDEN_BANK_MESH", obj.name, len(xyz), len(faces), flush=True)


def merge_ponds(obj):
    """原等高水面用外轮廓做约束三角化。两池重合处只保留一层，浓度跟随较深一侧。"""
    xyz, _ = vertex_fields(obj.data)
    rings = xyz.reshape(3, 18, 96, 3)
    if not np.allclose(rings[:, :, :, 2], -.16):
        raise ValueError("池面不再等高")
    points, contours = [], []
    for layers, (x, y, _, _) in zip(rings, PONDS):
        points.append(Vector((x, -y)))
        for index, layer in enumerate(layers[1:], 1):
            stride = 8 if index <= 2 else 4 if index <= 5 else 2 if index <= 10 else 1
            points.extend(Vector(v[:2]) for v in layer[::stride])
        contours.append(list(reversed(range(len(points)-96, len(points)))))
    # 两南池之间的狭口多加一排样点，旧网格两侧的岸线颜色不再在同一像素争夺深度。
    for x in np.arange(86.5, 90., .45):
        for y in np.arange(61., 71., .5):
            points.append(Vector((x, y)))
    vertices, _, triangles, _, _, regions = geometry.delaunay_2d_cdt(points, [], contours, 0, .0001)
    faces = [t for t, group in zip(triangles, regions) if group]
    if not any(len(group) == 2 for group in regions):
        raise ValueError("南池相交范围发生变化")
    edge_counts = Counter(tuple(sorted((a, b))) for face in faces for a, b in zip(face, face[1:]+face[:1]))
    # 南池和北池各为一个无孔连通面。
    if max(edge_counts.values()) != 2 or len(set(i for f in faces for i in f))-len(edge_counts)+len(faces) != 2:
        raise ValueError("水面有孔隙或重复面")
    used, indices = np.unique(faces, return_inverse=True)
    xy = np.asarray(vertices, dtype="f")[used]
    distance = np.ones(len(xy))
    for x, y, rx, ry in PONDS:
        u, v = (xy[:, 0]-x)/rx, (-xy[:, 1]-y)/ry
        a = np.arctan2(v, u)
        radius = 1.+.063*np.sin(4*a)+.087*np.cos(3*a)+.034*np.cos(7*a)+.43/ry
        distance = np.minimum(distance, np.hypot(u, v)/radius)
    tint = np.array([.02, .026, .146])+distance[:, None]**3*np.array([.005, .264, .214])
    rebuild(obj, np.column_stack((xy, np.full(len(xy), -.16))), tint, xy, indices.reshape(-1, 3))
    if any(p.normal.z < .999 for p in obj.data.polygons):
        raise ValueError("水面法线异常")
    print("EDEN_POND_UNION", sum(len(g) == 2 for g in regions), "inside", len(faces), flush=True)


def take_buds(petals):
    """从旧野花网格提取每簇八朵花的原始落点，野花三角面留在原包。"""
    mesh = petals.data
    xyz, tint = vertex_fields(mesh)
    starts = np.flatnonzero(np.linalg.norm(tint-np.array([.455, .105, .19]), axis=1) < 1.e-5)
    indices = starts[:, None]+np.arange(6)
    if len(starts) != 1016 or not np.allclose(xyz[starts+5]-xyz[starts], (0., 0., .088), atol=1.e-5):
        raise ValueError("花托位置或数量变化")
    centers = (xyz[starts]+xyz[starts+5])*.5
    bm = bmesh.new()
    bm.from_mesh(mesh)
    bm.verts.ensure_lookup_table()
    bmesh.ops.delete(bm, geom=[bm.verts[i] for i in indices.ravel()], context="VERTS")
    if len(bm.faces) != len(mesh.polygons)-8*len(starts):
        raise ValueError("岸花与草地野花仍然相连")
    bm.to_mesh(mesh)
    bm.free()
    mesh.update()
    return centers


def flower_mesh(centers, branches):
    """粉色花瓣归入 Nanite 灌木的受光材质，每朵的花梗接回本株最靠近的枝干。"""
    xyz, rgb, uv, faces = [], [], [], []
    rng = np.random.default_rng(260415)
    up = Vector((0., 0., 1.))
    roots = branches[:, :, 0].mean(axis=1)
    # 以八朵中的前两朵倒算原 sprig 的根和尺寸。原稿导出前翻转了世界 Y 轴。
    groups = centers.reshape(-1, 8, 3)
    spread = (groups[:, 0, 0]-groups[:, 1, 0])/(1.-math.cos(2.))
    base = groups[:, 0].copy()
    base[:, 0] -= spread
    base[:, 2] -= .08+spread*.87/.65
    distances = np.linalg.norm(base[:, None]-roots, axis=2)
    if distances.min(axis=1).max() > .001:
        raise ValueError("未找到原灌木根")
    owners = np.repeat(distances.argmin(axis=1), 8)

    def add(point, color, u=.5, v=.5, petal=False):
        xyz.append(tuple(point))
        rgb.append(color)
        origin = (.25, .75) if petal else (.75, .75)
        uv.append((origin[0]+(u-.5)*.46, origin[1]+(v-.5)*.46))
        return len(xyz)-1

    for point, owner in zip(centers, owners):
        head = Vector(point)
        root = Vector(roots[owner])
        facing = head-root
        facing.z = 0.
        facing.normalize()
        scale = rng.uniform(.76, 1.16)
        axis = (up+facing*rng.uniform(.25, 1.35)).normalized()
        x = axis.orthogonal().normalized()
        y = axis.cross(x)
        angle = rng.uniform(0., math.tau)

        def radial(a):
            return x*math.cos(a)+y*math.sin(a)

        # 花梗由实际枝干中心线伸出，花托在旧落点下方。
        foot = head-axis*(.015*scale)
        # 将投影限在原枝段上，避免延长线处悬空。
        attach = min((Vector(a).lerp(Vector(b), min(1., max(0., geometry.intersect_point_line(
            foot, Vector(a), Vector(b))[1]))) for a, b in branches[owner]), key=lambda v: (foot-v).length)
        spine = (foot-attach).normalized()
        u = spine.orthogonal().normalized()
        v = spine.cross(u)
        start = len(xyz)
        for origin, radius in ((attach, .0035), (foot, .0026)):
            for k in range(3):
                a = math.tau*k/3.
                add(origin+(u*math.cos(a)+v*math.sin(a))*radius, (.06, .18, .044), k/3., float(origin == foot))
        for k in range(3):
            j, l = start+k, start+(k+1)%3
            faces.extend(((j, l, j+3), (l, l+3, j+3)))

        # 宽瓣边缘回卷，中脉收暗。花瓣共用原叶脉图集左下的花瓣格。
        count = int(rng.integers(5, 8))
        blush = rng.uniform(.83, 1.16)
        for k in range(count):
            a = angle+math.tau*k/count
            along, side = radial(a), radial(a+math.pi*.5)
            r = rng.uniform(.033, .044)*scale
            lift = rng.uniform(.011, .026)*scale
            p = add(foot, (.37, .033, .098), .5, 0., True)
            for t, width, h in ((.51, .46, .31), (.86, .43, .83)):
                for sign in (-1, 0, 1):
                    pos = foot+along*(t*r)+side*(width*r*sign)+axis*(lift*h+.004*abs(sign))
                    color = (.68+.26*t, (.067+.23*t+.067*abs(sign))*blush, .185+.29*t)
                    add(pos, color, .5+.45*sign, t, True)
            add(foot+along*r+axis*lift, (1.15, .46*blush, .66), .5, 1., True)
            faces.extend(tuple(p+i for i in tri) for tri in (
                (0, 1, 2), (0, 2, 3), (1, 4, 2), (4, 5, 2), (2, 5, 3), (5, 6, 3), (4, 7, 5), (5, 7, 6)))
        tip = add(foot+axis*(.019*scale), (1.36, .84, .18))
        for k in range(8):
            a = math.tau*k/8.
            add(foot+radial(a)*(.009*scale)+axis*(.011*scale), (.96, .38, .047),
                .5+.4*math.cos(a), .5+.4*math.sin(a))
            faces.append((tip, tip+1+k, tip+1+(k+1)%8))
    return tuple(np.asarray(a) for a in (xyz, rgb, uv, faces))


def refine_bushes(obj, centers):
    """保留枝条和原叶尖。用弧形轮廓、折脊及扭转替换菱形叶，按形状重铺叶脉。"""
    mesh = obj.data
    xyz, tint = vertex_fields(mesh)
    branch_ids = np.flatnonzero(np.linalg.norm(tint-[.072, .056, .029], axis=1) < 1.e-5)
    branches = xyz[branch_ids].reshape(-1, 9, 2, 4, 3).mean(axis=3)
    heads, colors, flower_chart, petals = flower_mesh(centers, branches)
    mesh.calc_loop_triangles()
    triangles = np.empty((len(mesh.loop_triangles), 3), "i")
    mesh.loop_triangles.foreach_get("vertices", triangles.ravel())
    # 旧叶为四个共用中脉点的三角面。逐面核对原稿的叶根和绕序，以免误处理枝干。
    roots = triangles[:-3, 2]
    candidates = np.flatnonzero((triangles[:-3, 0] == roots+4) & (triangles[:-3, 1] == roots+1))
    rows = candidates[:, None]+np.arange(4)
    pattern = [[4, 1, 0], [4, 2, 1], [4, 3, 2], [4, 0, 3]]
    rows = rows[(triangles[rows]-roots[candidates, None, None] == pattern).all(axis=(1, 2))]
    starts = roots[rows[:, 0]]
    if len(starts) < 514*131:
        raise ValueError("未能定位原叶片")
    keep = np.ones(len(triangles), bool)
    keep[rows] = False
    ids, remap = np.unique(triangles[keep], return_inverse=True)
    sticks = xyz[ids]
    # 茎只取叶脉图集的空白格，避免沿茎出现整片叶脉。
    sticks_uv = .75+.18*np.sin(sticks[:, :2]*np.array([9., 11.])+sticks[:, 2:3]*np.array([4., 5.]))
    origin = xyz[starts]
    tip = xyz[starts+2]
    axis = tip-origin
    across = xyz[starts+1]-origin-.48*axis
    fold = xyz[starts+4]-origin-.43*axis
    verts, shades, chart = [origin], [tint[starts]], [(.5, 0.)]
    twist = np.sin(13.*origin[:, 0]+7.*tip[:, 1])[:, None]
    for t, width in ((.26, .67), (.49, .97), (.78, .58)):
        curve = math.sin(math.pi*t)
        mid = origin+t*axis+curve*(.77*fold+.15*twist*across)
        for sign in (1, 0, -1):
            bend = .61*abs(sign)+.27*twist*sign
            verts.append(mid+sign*width*across-curve*bend*fold)
            shades.append(tint[starts+1]*(.61+.62*t+.09*curve*(1.-abs(sign))))
            chart.append((.5-.5*width*sign, t))
    verts.append(tip)
    shades.append(tint[starts+2])
    chart.append((.5, 1.))
    shape = [(0, 2, 1), (0, 3, 2)]
    for n in (1, 2, 4, 5):
        shape.extend(((n, n+1, n+3), (n+3, n+1, n+4)))
    shape.extend(((7, 8, 10), (8, 9, 10)))
    leaves = np.stack(verts, axis=1).reshape(-1, 3)
    rgb = np.stack(shades, axis=1).reshape(-1, 3)
    charts = np.tile(.015625+.46875*np.asarray(chart), (len(origin), 1))
    faces = np.asarray(shape)+len(ids)+np.arange(len(starts))[:, None, None]*len(chart)
    rebuild(obj, np.vstack((sticks, leaves, heads)), np.vstack((tint[ids], rgb, colors)),
            np.vstack((sticks_uv, charts, flower_chart)),
            np.vstack((remap.reshape(-1, 3), faces.reshape(-1, 3), petals+len(ids)+len(leaves))))
    print("EDEN_SHORE", len(centers), "flowers", len(starts), "leaves", len(sticks), "stem vertices", flush=True)
