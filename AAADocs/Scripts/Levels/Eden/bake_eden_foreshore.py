"""@file bake_eden_foreshore.py
@brief 在 Eden_Arbor.blend 内存副本中沿三池等高线细分湿岸，合入原有无碰撞的岸石 Nanite 网格。
"""

import sys
from pathlib import Path

import bpy
import numpy as np
from mathutils.bvhtree import BVHTree

sys.path.insert(0, str(Path(__file__).resolve().parent))
from eden_reflections import PONDS
from bake_eden_waterlilies import export, positions

WATER = -.16
DIVISIONS = 16


def ramp(x):
    t = np.clip(x, 0., 1.)
    return t*t*(3.-2.*t)


def distance(x, y):
    """Blender 空间的 Y 与庭园相反。只取原有三处池塘，排除周边山脚。"""
    fields = []
    for a, b, w, h in PONDS:
        u, v = (x-a)/w, (-y-b)/h
        phase = np.arctan2(v, u)
        edge = 1. + .063*np.sin(4*phase) + .087*np.cos(3*phase) + .034*np.cos(7*phase)
        fields.append((np.hypot(u, v)-edge)*h)
    return np.minimum.reduce(fields)


def relief(grid):
    """只细分池缘。两种三角剖分的低面用作收边，末圈沉入地表，不给浮层留垂直断口。"""
    step = DIVISIONS
    nz, nx = grid.shape[:2]
    stride = (nx-1)*step+1
    x, y, z = grid.transpose(2, 0, 1)
    if not (np.allclose(np.diff(x, axis=1), 1.04, atol=.0001) and
            np.allclose(np.diff(y, axis=0), -1.04, atol=.0001)):
        raise ValueError("原地表网格间距变化")
    j, i = np.where(np.abs(distance(x[:-1,:-1]+.52, y[:-1,:-1]-.52)) < 2.6)
    sub_y, sub_x = np.indices((step, step))
    first = (j*stride+i)[:,None]*step + (sub_y*stride+sub_x).ravel()
    a = first.ravel()
    faces = np.concatenate((np.stack((a,a+stride,a+1),1),np.stack((a+1,a+stride,a+stride+1),1)))
    ids, remap = np.unique(faces.ravel(),return_inverse=True)
    faces = remap.reshape(-1,3)
    j, i = np.divmod(ids,stride)
    u, v = (i%step)/step, (j%step)/step
    i, j = i//step, j//step
    px, py = x[j,i]+1.04*u, y[j,i]-1.04*v
    h = z[j,i]
    plane = h + (z[j,i+1]-h)*u + (z[j+1,i]-h)*v
    cross = z[j+1,i+1]-z[j+1,i]-z[j,i+1]+h
    t = plane+cross*np.minimum(u,v)
    s = plane+cross*np.maximum(0.,u+v-1.)
    low, high = np.minimum(t,s), np.maximum(t,s)
    # 两种尺度的冲积舌在低洼处相交。较陡的外缘先隐入池底，石台不改变常驻碰撞。
    d = distance(px, py)
    tongue = np.sin(px*3.76+py*2.4+np.sin(6.1*py)) + .66*np.cos(py*5.83-px*2.74)
    crack = np.sin(13.7*px+6.52*py+.9*tongue) + .73*np.cos(16.1*py-10.1*px)
    grit = np.cos(24.1*px+31.4*py)*np.sin(33.*px-16.1*py)
    wet = ramp((low-WATER+.235)/.15)*ramp((.03-high)/.133)*ramp((1.03-np.abs(d))/.26)
    # 水线两侧保留深浅不同的缺口，已露出草根的一侧迅速回到原坡面。
    lift = np.clip(.048+.043*tongue+.026*crack+.014*grit,-.012,.124)
    # 正式涉水路线只留很浅的起伏，以免脚趾被装饰层盖住。
    lane = ramp((np.abs(px-65.53)+np.abs(py+50.56)-.7)/1.3)
    cap = .017 + .058*lane
    height = low-.056 + wet*(.056+cap*np.tanh((lift*(.35+.65*lane) + .39*(high-low))/cap))
    xyz = np.stack((px,py,height),1)
    faces = faces[(height-low)[faces].max(axis=1)>-.021]
    used, remap = np.unique(faces.ravel(),return_inverse=True)
    print("EDEN_DEPOSIT", len(used), len(faces), "max_cm", round((height-low).max()*100,2),flush=True)
    rooted = xyz.copy()
    rooted[:,2] = np.maximum(low,height)
    return xyz[used], remap.reshape(-1,3), rooted[high-low < .055], d[high-low < .055]


def stones(roots, rng):
    """倾斜的圆砾露出不同弧度的石肩，底环埋在坡内。线性色沿竖向提亮。"""
    count = len(roots)
    radius = .023+.119*rng.random(count)**2
    angle = rng.uniform(-np.pi,np.pi,count)
    alpha = np.arange(8)[None,:]*np.pi/4 + rng.uniform(-.154,.154,(count,8))
    a = np.cos(alpha)*rng.uniform(.92,1.06,alpha.shape)
    b = np.sin(alpha)*rng.uniform(.53,.93,(count,1))
    c,s = np.cos(angle)[:,None],np.sin(angle)[:,None]
    rock = np.stack((a*c-b*s, a*s+b*c),axis=2)
    crown = rng.uniform(.38,.77,(count,1))
    grades = rng.random((count,1))
    tint = (.095,.141,.16) + grades*np.array([.27,.16,.057])
    points, colors, triangles = [], [], []
    for ring, (width, level, light) in enumerate(((.74,-.92,.24),(1.,.04,.61),(.7,.74,.96),(.32,.96,1.12))):
        rows = rock*width
        z = np.full_like(a,level) if not ring else level*crown+.12*a+.047*b
        points.append(np.dstack((rows,z)))
        colors.append(tint[:,None,:]*light*rng.uniform(.94,1.07,(count,8,1)))
        k = 8*ring
        for j in range(8):
            left, right = k+j, k+(j+1)%8
            if ring:
                triangles.extend(((left-8,right-8,left),(left,right-8,right)))
            if ring == 3 and 1 <= j < 7:
                triangles.append((k,left,right))
    xyz = roots[:,None,:]+np.concatenate(points,1)*radius[:,None,None]
    tris = np.array(triangles)[None,:,:]+32*np.arange(count)[:,None,None]
    return xyz.reshape(-1,3), tris.reshape(-1,3), np.concatenate(colors,1).reshape(-1,3)


def sedge(roots, rng):
    """低矮莎草与铺开的阔叶交错，根尖色差与叶脉沿 UV0 顺着中脊展开。"""
    n = len(roots)
    spread = rng.uniform(0.,2*np.pi,n)
    wide = rng.random(n)<.27
    length = rng.uniform(.095,.33,n)
    palette = rng.uniform(0.,1.,(n,1))
    pigment = np.array([.05,.23,.136]) + palette*np.array([.26,.22,-.066])
    clump = np.repeat(np.arange(n),rng.integers(5,10,n))
    count = len(clump)
    turn = spread[clump]+2.39996*np.arange(count)+rng.uniform(-.24,.24,count)
    side = np.stack((-np.sin(turn),np.cos(turn)),1)
    axis = np.stack((np.cos(turn),np.sin(turn)),1)
    size = (length[clump]*rng.uniform(.56,1.19,count))[:,None]
    is_broad = wide[clump,None]
    width = size*np.where(is_broad,.124,.041)*rng.uniform(.81,1.26,(count,1))
    bend = rng.uniform(.28,1.05,(count,1))
    tint = pigment[clump]*rng.uniform(.8,1.12,(count,1))
    xyz, colors, uv = [], [], []
    for t, w in ((0.,0.),(.26,.59),(.55,1.),(.80,.71),(1.,0.)):
        for sign in ((-1,0,1) if w else (0,)):
            arch = np.sin(np.pi*t)
            offset = axis*size*bend*(.47*t+.47*t*t)+side*width*(w*sign+.35*arch)
            z = size*(t*(1.1-.7*bend)+arch*.285)-abs(sign)*width*w*.29
            xyz.append(roots[clump]+np.column_stack((offset,z)))
            colors.append(tint*(.22+1.02*t+.18*arch))
            uv.append((.5+.5*w*sign,t))
    shape = [(0,1,2),(0,2,3)]
    for row in (1,4):
        for j in (row,row+1):
            shape.extend(((j,j+3,j+1),(j+1,j+3,j+4)))
    shape.extend(((7,10,8),(8,10,9)))
    tris = np.asarray(shape)[None,:,:]+len(uv)*np.arange(count)[:,None,None]
    charts = np.tile(.015625+.46875*np.asarray(uv),(count,1))
    return np.stack(xyz,1).reshape(-1,3), tris.reshape(-1,3), np.stack(colors,1).reshape(-1,3), charts


def clear_root(root, rocks):
    """草根避开岩顶投影，在卵石侧面留出展叶空间。"""
    x,y,z = root
    for tree in rocks:
        hit = tree.ray_cast((x,y,z+4.),(0.,0.,-1.),4.018)[0]
        if hit is not None or tree.find_nearest((x,y,z+.04),.08)[0] is not None:
            return False
    return True


def scatter(roots,d,bank):
    """以池岸距离和坡面干湿形成连续群落。给浅水试走入口留出可见的泥滩。"""
    rng = np.random.default_rng(7341)
    x,y,z = roots.T
    growth = .50+.26*np.sin(1.23*x+1.48*y)+.23*np.cos(3.61*x-3.82*y+.6*np.sin(5.*y))
    lanes = ramp((np.abs(x-65.53)+np.abs(y+50.56)-.52)/.73)
    gravel = (np.abs(z-WATER)<.114) & (np.abs(d)<.86)
    wet_clay = (z > WATER-.018) & (z<.03) & (d<1.35) & (d>-.26)
    shelves = (.22+.78*(1.-growth))*(.55+.45*np.sin(x*7.02+y*4.6))
    picks = gravel & (rng.random(len(z)) < (.008+.083*shelves)*lanes)
    sprouts = wet_clay & (rng.random(len(z)) < (.008+.091*growth**1.7)*lanes*ramp((z-WATER+.018)/.13))
    if not picks.any() or not sprouts.any():
        raise ValueError("三池湿岸未检测到贴地落点")
    stone = stones(roots[picks]-(0.,0.,.009),rng)
    rocks = (BVHTree.FromObject(bank,bpy.context.evaluated_depsgraph_get()),
             BVHTree.FromPolygons(stone[0],stone[1],all_triangles=True))
    plants = np.asarray([p for p in roots[sprouts] if clear_root(p,rocks)])
    if not len(plants):
        raise ValueError("避让岸石后无可用草根落点")
    print("EDEN_RIPARIAN", "pebbles", picks.sum(), "sedges", len(plants),
          "avoid", sprouts.sum()-len(plants), flush=True)
    return stone, sedge(plants-(0.,0.,.018),rng)


def layer(name, xyz, faces, tint=None, chart=None):
    """使用原岸石的三个 UV 通道，图案与两组线性色采用相同坐标约定。"""
    mesh = bpy.data.meshes.new(name)
    mesh.materials.append(bpy.data.materials.get(name) or bpy.data.materials.new(name))
    mesh.vertices.add(len(xyz))
    mesh.vertices.foreach_set("co",xyz.astype("f").ravel())
    indices = faces.astype("i").ravel()
    mesh.loops.add(len(indices))
    mesh.loops.foreach_set("vertex_index",indices)
    mesh.polygons.add(len(faces))
    mesh.polygons.foreach_set("loop_start",np.arange(0,len(indices),3,dtype="i"))
    mesh.polygons.foreach_set("use_smooth",np.ones(len(faces),bool))
    uv = chart if chart is not None else xyz[:,:2]
    rgb = tint if tint is not None else np.zeros_like(xyz)
    for channel, data in (("UVMap",uv),("Eden0",rgb[:,:2]),("Eden1",np.column_stack((rgb[:,2],np.ones(len(xyz)))))):
        coord = data[indices].astype("f")
        coord[:,1] = 1.-coord[:,1]
        mesh.uv_layers.new(name=channel,do_init=False).data.foreach_set("uv",coord.ravel())
    mesh.update(calc_edges=True)
    if mesh.validate() or not np.isfinite(xyz).all() or not np.isfinite(rgb).all():
        raise ValueError(name+" 岸线数据异常")
    obj = bpy.data.objects.new("Wet_"+name,mesh)
    bpy.context.scene.collection.objects.link(obj)
    return obj


def bake():
    scene = bpy.context.scene
    bank = scene.objects["SM_Banks"]
    original = positions(bank.data)
    if [mat.name for mat in bank.data.materials] != ["Rock"]:
        raise ValueError("请在原始 Eden_Arbor.blend 中制作")
    grid = positions(scene.objects["SM_Meadow"].data).reshape(215,243,3).astype(float)
    skin, tri, roots, d = relief(grid)
    stone, leaves = scatter(roots,d,bank)
    additions = [layer("Turf",skin,tri),layer("Rock",*stone),layer("Rosette",*leaves)]
    bpy.ops.object.select_all(action="DESELECT")
    for obj in [bank,*additions]:
        obj.select_set(True)
    bpy.context.view_layer.objects.active = bank
    bpy.ops.object.join()
    mesh = bank.data
    if not np.array_equal(positions(mesh)[:len(original)],original):
        raise ValueError("原入口石与池岩发生变化")
    if len(mesh.uv_layers) != 3 or [m.name for m in mesh.materials] != ["Rock","Turf","Rosette"]:
        raise ValueError("岸坡槽或 UV 顺序变化")
    mesh.calc_loop_triangles()
    print("EDEN_WETBANK",len(mesh.vertices),len(mesh.loop_triangles),[m.name for m in mesh.materials],flush=True)
    folder = Path(__file__).resolve().parents[4]/"Saved/Codex/Eden/FBX/WaterPlants"
    folder.mkdir(parents=True,exist_ok=True)
    export(bank,folder)


def bend_bank_grass():
    """只重塑湿岸的旧单面草叶，略过花梗和战斗区的多段草皮。"""
    grass = bpy.context.scene.objects["SM_WildGrass"]
    mesh = grass.data
    if [m.name for m in mesh.materials] != ["Reeds"] or len(mesh.uv_layers) != 3:
        raise ValueError("旧野草材质或 UV 已变化")
    points = positions(mesh)
    indices = np.empty(len(mesh.loops),"i")
    mesh.loops.foreach_get("vertex_index",indices)
    # 草皮含四边形及共用顶点，只有三个顶点各自独占的面才是旧版三角叶或花梗。
    shared = np.bincount(indices,minlength=len(points)) != 1
    starts = np.empty(len(mesh.polygons),"i")
    mesh.polygons.foreach_get("loop_start",starts)
    single = np.diff(np.append(starts,len(indices))) == 3
    triangles = indices[starts[single,None]+np.arange(3)]
    triangles = triangles[~shared[triangles].any(axis=1)]
    top,left,right = points[triangles].transpose(1,0,2)
    base = (left+right)*.5
    blade = top-base
    mask = (np.abs(distance(base[:,0],base[:,1]))<2.45) & (np.linalg.norm(blade[:,:2],axis=1)>.001)
    if not mask.any() or np.min(blade[mask,2]) <= 0. or np.max(np.abs(left[mask,2]-right[mask,2]))>.0001:
        raise ValueError("未能确认旧三角叶的根尖顺序")
    roots = base[mask]
    reach = blade[mask]
    side = (right[mask]-left[mask])*.5
    selected = triangles[mask]
    colours = np.empty((len(points),4),"f")
    mesh.color_attributes["EdenTint"].data.foreach_get("color",colours.ravel())
    tint = colours[selected[:,0],:3]
    # 保留原来的生长方向，叶尖向外舒展，叶根不占水面也不串到岸边的花梗。
    xyz, rgb, uv = [], [], []
    for t,w in ((0.,.34),(.37,.67),(.72,.46),(1.,0.)):
        center = roots+reach*np.array([.24*t+1.02*t*t,.24*t+1.02*t*t,1.42*t-.61*t*t])
        for sign in ((-1,1) if w else (0,)):
            xyz.append(center+sign*side*w)
            rgb.append(tint*(.46+.89*t+.06*sign))
            uv.append((.5+.5*w*sign,t))
    shape = [(0,1,2),(2,1,3),(2,3,4),(4,3,5),(4,5,6)]
    faces = np.asarray(shape)[None,:,:]+len(uv)*np.arange(len(selected))[:,None,None]
    leaves = layer("Reeds",np.stack(xyz,1).reshape(-1,3),faces.reshape(-1,3),
                   np.stack(rgb,1).reshape(-1,3),np.tile(uv,(len(selected),1)))
    bpy.ops.object.select_all(action="DESELECT")
    bpy.context.view_layer.objects.active = grass
    grass.select_set(True)
    bpy.ops.object.mode_set(mode="EDIT")
    bpy.ops.mesh.select_mode(type="VERT")
    bpy.ops.mesh.select_all(action="DESELECT")
    bpy.ops.object.mode_set(mode="OBJECT")
    remove = np.zeros(len(points),bool)
    remove[selected] = True
    mesh.vertices.foreach_set("select",remove)
    bpy.ops.object.mode_set(mode="EDIT")
    bpy.ops.mesh.delete(type="VERT")
    bpy.ops.object.mode_set(mode="OBJECT")
    if not np.array_equal(positions(mesh),points[~remove]):
        raise ValueError("非湿岸顶点或花梗发生变化")
    leaves.select_set(True)
    bpy.ops.object.join()
    if len(mesh.materials) != 1 or len(mesh.uv_layers) != 3:
        raise ValueError("湿岸野草合并错误")
    print("EDEN_BANK_GRASS",len(selected),"kept",int((~remove).sum()),"total",len(mesh.vertices),flush=True)
    folder = Path(__file__).resolve().parents[4]/"Saved/Codex/Eden/FBX/WaterPlants"
    folder.mkdir(parents=True,exist_ok=True)
    export(grass,folder)


if __name__ == "__main__":
    if "--grass" in sys.argv:
        bend_bank_grass()
    else:
        bake()
