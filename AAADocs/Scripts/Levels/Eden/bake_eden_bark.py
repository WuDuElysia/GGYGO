"""@file bake_eden_bark.py
@brief 从本棵树的真实网格制作独立的高模，以共用参数面烘焙切线法线、裂隙和木色。仅在 Blender 后台运行。

先执行 sculpt_eden.py -- --export，由它交付同次生成的 FBX 和截面。每段高低模使用同一对
环向、纵向参数，直接从低模的采样点定位高模。相交处不向其它分枝寻交。
"""

from pathlib import Path
import sys

import bpy
import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parent))
from eden_arbor import ATLAS, BORDER

ROOT = Path(__file__).resolve().parents[4] / 'Saved/Codex/Eden'


def unit(v):
    return v / np.maximum(1.e-9, np.sqrt(np.sum(v*v, axis=-1, keepdims=True)))


def resample(points, n, loop):
    """沿一根轴做 Catmull-Rom 加密，圆周首尾相接，长度端点只用本枝。"""
    size = len(points)
    p = np.linspace(0, size if loop else size-1, n, endpoint=not loop, dtype='f')
    k = p.astype('i')
    t = (p-k.astype('f'))[:, None, None]
    a, b, c, d = [points[(k+i)%size if loop else (k+i).clip(0, size-1)] for i in (-1, 0, 1, 2)]
    return b+(.5*t)*((c-a)+t*((2*a-5*b+4*c-d)+t*(-a+3*b-3*c+d)))


def noise(x, y, nx, ny, seed):
    """环向接缝连续的局部色斑。每枝独立采样，沿长度方向不循环。"""
    table = seed.uniform(-1, 1, (ny+4, nx)).astype('f')
    u, v = x*nx, (y*ny+1).clip(0, ny+2)
    i, j = np.floor(u).astype('i'), np.floor(v).astype('i')
    u, v = u-i.astype('f'), v-j.astype('f')
    u, v = u*u*(3.-2.*u), v*v*(3.-2.*v)
    i0, i1 = i%nx, (i+1)%nx
    top = table[j, i0]*(1.-u)+table[j, i1]*u
    bot = table[j+1, i0]*(1.-u)+table[j+1, i1]*u
    return top*(1.-v)+bot*v


# 主视面旧伤口在模型的弧段上定位，锚点保持在朝外的树皮上。圆周、长度、半宽、半高、倾斜。
WOUNDS = {
    'root_08': [(.092, .368, .032, .046, -.32)],
    'root_09': [(.111, .455, .027, .085, .25)],
    'root_10': [(.184, .448, .061, .072, .36), (.048, .596, .018, .035, -.56)],
    'root_06': [(.185, .305, .031, .061, -.11)],
    'root_12': [(.047, .280, .043, .051, .23)],
    'stem_00': [(.346, .105, .013, .027, -.26), (.303, .419, .028, .044, .36)],
    'limb_01': [(.211, .31, .051, .035, -.15)],
    'limb_03': [(.517, .39, .034, .042, .51)],
}


def relief(name, width, height, seed):
    """木纤维在断枝痕周围绕流，断口留深色软心，外缘有不对称的愈合唇。单位为米。"""
    x = np.arange(width, dtype='f')[None, :]/width
    y = np.linspace(0, 1, height, dtype='f')[:, None]
    stem = name.startswith('stem')
    root = name.startswith('root')
    nx = max(4, round(width/56))
    ny = max(3, round(height/158))
    body = noise(x, y, nx, ny, seed)
    drift = noise(x, y, max(3, nx//2), max(2, ny//2), seed)
    dry = noise(x, y, nx*3, ny*4, seed)
    grain = noise(x, y, nx*6, ny*14, seed)
    # 粗裂口和细纤维在节疤两侧错开。有的伤口已闭合，有的仍露出浅色心材。
    u = x + (.45*drift+.23*body+.046*dry+.011*grain)/nx
    scar = np.zeros_like(body)
    cut = np.zeros_like(body)
    lip = np.zeros_like(body)
    core = np.zeros_like(body)
    count = 15 if stem else 2 if root else 3 if name.startswith('limb') else 1
    fixed = WOUNDS.get(name, ())
    for k in range(count+len(fixed)):
        cx = seed.random()
        cy = seed.uniform(.11, .86)
        span = seed.uniform(.53, 1.09)/nx
        length = seed.uniform(.37, 1.04)/ny
        if root and k == 0:
            # 根的上侧借自身弯曲形成的旧茬，位置在每条根上分别取样。
            cy = seed.uniform(.33, .69)
        lean = seed.uniform(-.55, .55)
        if k >= count:
            cx, cy, span, length, lean = fixed[k-count]
        band = slice(max(0, int((cy-2.4*length)*height)), int((cy+2.4*length)*height)+1)
        v = (y[band]-cy)/length
        a = ((x-cx+.5)%1.-.5)/span + lean*v + .118*body[band]
        r = np.sqrt((a*(1.+.15*v))**2+(v*(.96+.09*dry[band]))**2+.0001)
        theta = np.arctan2(v, a)
        r *= 1.+.063*np.sin(3.*theta+.7)+.027*np.cos(theta*6.-v)
        u[band] -= span*(a+.16*v)*np.exp(-.72*r*r)*1.85
        rings = np.cos(r*24.+.42*np.sin(theta*3.)-theta+.41*grain[band])
        core[band] += np.exp(-r*r*2.35)*(.75-.45*rings)+.23*np.exp(-((r-1.2)/.23)**2)*rings
        seam = np.exp(-((r-.64-.06*a-.05*grain[band])/.138)**2)
        heart = np.exp(-3.7*r*r)
        collar = np.exp(-((r-1.)/.305)**2)
        lip[band] += collar*(.94+.34*body[band])
        cut[band] += 1.32*seam+.86*heart
        scar[band] += heart*(.42+.58*np.sin(28.*r+4.*dry[band]))-.73*seam+.32*collar
    # 断续的长沟。仅在稀疏老裂隙里露出浅色边缘，避开均匀的鳞片和横向接缝。
    burl = noise(u, y, nx*2, ny, seed)
    strand = noise(u, y, nx*5, ny*2, seed)
    wisps = noise(u, y, max(9, width//5), ny*5, seed)
    channel = noise(u, y, nx*3, ny*2, seed)
    fissure = np.exp(-((channel+.15*burl+.045*grain)/.119)**2)*np.clip(.72+.82*strand, .0, 1.)
    grooves = np.exp(-((strand-.35)/.14)**2)*(.58+.4*dry)
    # 每条长裂口都在不同高度收尖，破面与两侧翘起的旧皮分别雕刻。
    # 中等宽度的木束在高低模之间至少占数个采样，远处仍有明显明暗转折。
    vein = u+(.11*burl+.059*strand+.024*grain)/nx
    fibre = noise(vein, y, max(16, width//6), ny*8, seed)
    split = np.zeros_like(body)
    ridge_lip = np.zeros_like(body)
    for k in range(max(3, width//12)):
        cx, cy = seed.random(), seed.uniform(.05, .95)
        length = seed.uniform(.038, .29)
        band = slice(max(0, int((cy-length)*height)), int((cy+length)*height)+1)
        v = (y[band]-cy)/length
        a = ((vein[band]-cx+.5)%1.-.5)*width + seed.uniform(-6.,6.)*v
        taper = np.clip(1.-v*v, .0, 1.)
        edge = a/(.43+seed.uniform(.84, 3.25)*taper)
        strength = taper*seed.uniform(.68, 1.33)
        split[band] = np.maximum(split[band], strength*np.exp(-1.28*edge*edge))
        ridge_lip[band] += strength*np.exp(-((edge-1.46-.23*grain[band])/.79)**2)
    ridge = .60*burl+.37*strand+.23*body+.27*wisps+.21*fibre+.34*ridge_lip
    worn = np.clip(.38+.8*drift-.51*dry+.24*body, 0, 1)
    depth = (.17 if stem else .089 if root else .11 if name.startswith('limb') else .022)
    profile = (.66*ridge-.63*fissure-.47*grooves-1.15*cut+1.12*lip+.34*scar-.66*core-1.11*split+.061*grain)
    profile *= depth*(1.-.60*y*y)*(.89+.19*worn)
    cavity = np.clip(.86+.21*ridge-.69*fissure-.47*grooves-.56*cut-.43*core-.94*split+.18*lip, .045, 1.)
    timber = np.clip(.39+.44*ridge+.19*worn+.12*scar+.21*lip-.31*cut-.32*split-.11*core+.098*grain, 0, 1)
    patina = np.clip(.39+.45*body-.32*dry+.22*grain+.13*wisps, .0, 1.)
    return profile.astype('f'), np.stack((cavity, timber, patina), axis=-1).astype('f')


def frame(points):
    # Blender 里的 Y 已为 UE 镜像过，截面按反向绕序连接。
    du = np.roll(points, -1, axis=1)-np.roll(points, 1, axis=1)
    dv = np.gradient(points, axis=0)
    normal = unit(np.cross(dv, du))
    tangent = unit(du)
    return normal, tangent, np.cross(tangent, normal)


def project(name, cage, width, height, seed):
    """每个高模顶点和低模 UV 中的一个采样点配对。按实际几何导数投到低模切线基底。"""
    axis = resample(cage, height, False)
    surface = resample(axis.swapaxes(0, 1), width, True).swapaxes(0, 1).copy()
    normal, tangent, up = frame(surface)
    profile, pigment = relief(name, width, height, seed)
    # 限制末梢尖端的浮雕深度，避免薄枝穿过对面。
    center = surface.mean(axis=1, keepdims=True)
    radius = np.linalg.norm(surface-center, axis=2)
    high = surface+normal*np.clip(profile, -.12*radius, .12*radius)[:, :, None]
    # 用低模自身的法线插值，补进高模平滑曲面与低模的截面差异。
    lo_n = frame(cage)[0]
    lo = unit(resample(resample(lo_n, height, False).swapaxes(0, 1), width, True).swapaxes(0, 1))
    tangent = unit(tangent-lo*np.sum(tangent*lo, axis=2, keepdims=True))
    # UE 的 V 从图像上边向下，正方向与截面序号一致。BC5 存切线 X、Y。
    up = np.cross(tangent, lo)
    sculpted = frame(high)[0]
    xy = np.stack([np.sum(sculpted*v, axis=2) for v in (tangent, up)], axis=2)
    xy *= np.minimum(1., .92/np.maximum(.01, np.linalg.norm(xy, axis=2)))[:, :, None]
    z = np.sqrt(np.maximum(0., 1.-np.sum(xy*xy, axis=2)))
    encoded = .5+.5*np.dstack((xy, z))
    if not np.isfinite(encoded).all() or xy.std() < .01:
        raise ValueError(name+' 高模投射异常')
    return high, encoded, pigment


def sculpt_object(name, points):
    """保留可供 Blender 检查的整棵实体高模，环向缝合，分枝各自命名。"""
    mesh = bpy.data.meshes.new(name)
    h, w = points.shape[:2]
    starts = np.arange((h-1)*w, dtype='i')
    next_col = np.where(starts%w == w-1, starts-w+1, starts+1)
    quads = np.stack((starts+w, next_col+w, next_col, starts), axis=1)
    mesh.vertices.add(w*h)
    mesh.vertices.foreach_set('co', np.ascontiguousarray(points, dtype='f').ravel())
    mesh.loops.add(quads.size)
    mesh.loops.foreach_set('vertex_index', quads.ravel())
    mesh.polygons.add(len(starts))
    mesh.polygons.foreach_set('loop_start', starts*4)
    mesh.polygons.foreach_set('use_smooth', np.ones(len(starts), dtype=bool))
    mesh.update(calc_edges=True)
    obj = bpy.data.objects.new(name, mesh)
    bpy.context.scene.collection.objects.link(obj)
    return len(mesh.polygons)*2


def pack(target, x, y, values):
    # U 接缝两侧同点，左右扩边从对侧取，纵向延伸最近的截面。
    h, w = values.shape[:2]
    pad = BORDER
    extended = np.pad(values, ((0, 0), (pad, pad+1), (0, 0)), mode='wrap')
    chart = np.pad(extended, ((pad, pad), (0, 0), (0, 0)), mode='edge')
    target[y:y+h+2*pad, x:x+w+1+2*pad] = np.rint(chart.clip(0, 1)*255).astype('uint8')


def save_texture(name, rgb):
    image = bpy.data.images.new(name, width=ATLAS, height=ATLAS, alpha=False)
    image.colorspace_settings.name = 'Non-Color'
    rgba = np.ones((ATLAS, ATLAS, 4), 'f')
    rgba[:, :, :3] = rgb[::-1]/np.float32(255.)
    image.pixels.foreach_set(rgba.ravel())
    image.filepath_raw = str(ROOT/'FBX'/(name+'.png'))
    image.file_format = 'PNG'
    image.save()
    bpy.data.images.remove(image)


def bake():
    bpy.ops.wm.read_factory_settings(use_empty=True)
    bpy.context.preferences.filepaths.save_version = 0
    normal = np.full((ATLAS, ATLAS, 3), (128, 128, 255), 'uint8')
    masks = np.full_like(normal, (220, 118, 54))
    used = np.zeros((ATLAS, ATLAS), 'bool')
    triangles = 0
    with np.load(ROOT/'Eden_Heartwood_Cage.npz') as data:
        names = [key for key in data.files if not key.endswith('_rect')]
        for index, name in enumerate(names):
            x, y, w, h = map(int, data[name+'_rect'])
            if x < 0 or y < 0 or x+w > ATLAS or y+h > ATLAS or used[y:y+h, x:x+w].any():
                raise ValueError(name+' 图块越界或重叠')
            used[y:y+h, x:x+w] = True
            seed = np.random.default_rng(27189+index*127)
            high, encoded, pigment = project(name, data[name], w-2*BORDER-1, h-2*BORDER, seed)
            triangles += sculpt_object(name, high)
            pack(normal, x, y, encoded)
            pack(masks, x, y, pigment)
            if name.startswith('stem') or index%16 == 0:
                print('EDEN_CHART', index, name, high.shape, triangles, flush=True)
            del high, encoded, pigment
    save_texture('T_EdenHeartwood_N', normal)
    save_texture('T_EdenHeartwood_Age', masks)
    print('EDEN_ATLAS', len(names), triangles, ATLAS, normal[:, :, :2].std(), flush=True)
    bpy.ops.wm.save_as_mainfile(filepath=str(ROOT/'Eden_Heartwood_High.blend'), compress=True)


if __name__ == '__main__':
    bake()
