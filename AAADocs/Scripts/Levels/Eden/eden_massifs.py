"""@file eden_massifs.py
@brief 在 Blender 中烘焙三道山岭。UE 用同一份环形展开坐标读取月光、残雪和沟谷。
"""

from math import tau

import numpy as np

from eden_reflections import write_texture


# 半径、参考坡高、最高可用海拔（米），图集纵向分配、环向分段数与坡面分段数。
# 只在峰顶沿轮廓加密，山腰细节保留在烘焙图。每道山岭上下各留八个像素。
RANGES = (
    (123., 15., 30., 192, 512, 7),
    (151., 29., 50., 320, 864, 9),
    (184., 45., 78., 512, 1280, 12),
)
WIDTH = 8192
HEIGHT = 1024
MARGIN = 8
BASE = -5.5


def smooth(lo, hi, value):
    k = np.clip((value-lo)/(hi-lo), 0., 1.)
    return k*k*(3.-2.*k)


def terrain_noise(s, z, length, width, height, seed):
    """横向按环周取整数周期，保证首尾在每个海拔的值和切线连续。"""
    count = round(length / width)
    u = s * (count / length)
    v = z / height
    x = np.floor(u).astype(np.int32)
    y = np.floor(v).astype(np.int32)
    i = smooth(0., 1., u-x.astype(np.float32))
    j = smooth(0., 1., v-y.astype(np.float32))
    lut = np.random.default_rng(seed).uniform(-1., 1., (256, count)).astype(np.float32)
    x0, x1 = x % count, (x+1) % count
    a = lut[y % 256, x0]*(1.-i) + lut[y % 256, x1]*i
    b = lut[(y+1) % 256, x0]*(1.-i) + lut[(y+1) % 256, x1]*i
    return a*(1.-j) + b*j


def skyline(layer, s, length):
    """前山留缺口，中山错开鞍部，雪山让出神树两侧和主轴上方的天空。"""
    rng = np.random.default_rng(465+layer)
    phase = s*tau/length
    peaks = np.zeros_like(s)
    count = (21, 28, 22)[layer]
    for n in range(count):
        centre = (n+rng.uniform(-.32, .32))*length/count
        distance = (s-centre+length*.5) % length - length*.5
        left, right = rng.uniform(.32, 1.16, 2)*length/count
        foot = np.maximum(0., 1.-np.abs(distance)/np.where(distance < 0., left, right))
        peaks = np.maximum(peaks, rng.uniform(.44, 1.)*foot**rng.uniform(.75, 1.5))
    noise = sum(terrain_noise(s, np.float32(.5), length, width, 1., 135+layer+j*8)*strength
                for j, (width, strength) in enumerate(((58., .21), (23., .13), (8., .081),
                                                      (3.2, .037), (1.25, .021), (.62, .012))))
    gap = .56+.44*smooth(.03, .52, np.abs(np.sin(phase)))
    summit = (.55+.98*peaks+1.20*noise)*RANGES[layer][1]*gap
    return np.clip(summit, 5., RANGES[layer][2]-1.)


def fractures(s, z, length, layer):
    """沿互不等距的软岩带刻局部节理；断口深浅沿走向变化，只在暴露岩层出现。"""
    weather = terrain_noise(s, z, length, 26., 14., 208+layer)
    shear = terrain_noise(s+.5*z, z, length, 12., 9., 229+layer)
    vein = terrain_noise(s-.72*z+3.9*weather, z, length, 9.3, 4.8, 250+layer)
    pocket = terrain_noise(s+.26*z+2.1*shear, z, length, 4.8, 3.1, 273+layer)
    fracture = (1.-smooth(.024, .25, np.abs(vein))) * smooth(-.13, .51, shear+.4*weather)
    return -.66*fracture, pocket, weather


def carve(layer, s, z, length):
    """在真实弧长和高度上刻蚀山体。长坡随各自岩层偏斜，支沟沿主沟汇拢。"""
    def field(x, y, width, height, seed):
        return terrain_noise(x, y, length, width, height, seed+layer*100)

    fold = field(s, z, 39., 62., 1)
    twist = field(s, z, 17., 24., 2)
    chip = field(s, z, 4.1, 5.9, 3)
    # 位移按米限幅，岩脊不会随高度被扭成细长丝带。沟口与层面分别沿两种走向。
    course = s+.27*z+4.1*fold+1.8*twist
    main = field(course, z, 17., 22., 4)
    cut = field(s-.43*z+2.1*twist+1.3*main, z, 6.8, 8.2, 5)
    face = 4.2*fold + 2.2*twist + 6.6*np.abs(main) + 2.8*np.abs(cut)
    flutes = field(course-1.4*cut, z, 3.2, 4.7, 6)
    ledge = field(course, z-.43*course+1.7*twist, 4.3, 1.8, 7)
    # 斜向断层在首尾处同样需要闭合。
    join = smooth(0., 12., np.minimum(s, length-s))
    ribs = 1.15*np.abs(flutes) + .45*chip + .27*ledge*join
    grain = field(s-.14*z+.64*twist, z, 1.1, 1.6, 8)
    fleck = field(s+.16*grain, z, .60, .79, 9)
    joint, pocket, weather = fractures(s, z, length, layer)
    radius = RANGES[layer][0]+.69*z+face+.60*ribs+joint
    micro = radius + .52*np.abs(grain) + .23*fleck + .38*pocket
    return radius, micro, cut, grain, fleck, weather


def bake_slope(layer, length, height, rows):
    """从高密度坡面求法线和坡间遮蔽。RGB 分别存受光、留雪和远近层次。"""
    s = (np.arange(WIDTH, dtype='f')[None, :]+.5)*(length/WIDTH)
    z = BASE + (np.arange(rows, dtype='f')[:, None]+.5)*((height-BASE)/rows)
    radius, micro, cut, grain, fleck, weather = carve(layer, s, z, length)
    aspect = s*(tau/length)
    dx, dz = length/WIDTH, (height-BASE)/rows
    # 岩壁在半径较小的一侧朝向庭园。把月光投到各处的局部切线空间。
    tangent = -.837*np.sin(aspect)-.427*np.cos(aspect)
    sun = -.837*np.cos(aspect)+.427*np.sin(aspect)
    slope = np.gradient(micro, dz, axis=0)
    side = (np.roll(micro, -1, axis=1)-np.roll(micro, 1, axis=1))/(2.*dx)
    normal = 1./np.sqrt(1.+side*side+slope*slope)
    direct = (sun+side*tangent+.342*slope)*normal
    # 月光可显出碎棱。积雪取相邻数米的承雪面，避免随每条细纹翻转成黑白斑。
    span = max(1, round(1.25 / dx))
    rise = max(1, round(1.2 / dz))
    broad = (.25*np.roll(radius, span, axis=1)+.5*radius+.25*np.roll(radius, -span, axis=1))
    padded = np.pad(broad, ((rise, rise), (0, 0)), mode='edge')
    plane = (padded[2*rise:] - padded[:-2*rise])/(2.*rise*dz)
    tilt = (np.roll(broad, -span, axis=1)-np.roll(broad, span, axis=1))/(2.*span*dx)
    gentle = plane/np.sqrt(1.+tilt*tilt+plane*plane)
    # 远山暗面由冷天光托底。大尺度的凸缘和阴沟先分开，再加石纹。
    shade = np.zeros_like(micro)
    for step in (1.2, 4.8, 12.):
        u = round(step/dx)
        shade += np.clip((2.*radius-np.roll(radius, u, axis=1)-np.roll(radius, -u, axis=1))/step, -1., 1.)
    sunlit = smooth(-.34, .63, direct)
    light = .24+.43*sunlit+.10*gentle-.10*shade+.082*grain+.052*fleck
    shelf = smooth(.10, .76, gentle+.20*weather+.07*grain-.054*shade)
    snowline = z+5.5*cut+5.8*weather+1.45*grain+.62*fleck
    snow = smooth(20., 52., snowline)*(.12+.88*shelf)
    tint = .13+.34*layer+.15*(1.-smooth(1., height*.55, z))
    packed = np.stack((light, snow, np.broadcast_to(tint, light.shape), np.ones_like(light)), axis=2)
    if not np.isfinite(packed).all():
        raise ValueError('山坡烘焙产生了无效值')
    return np.rint(255*np.clip(packed, 0., 1.)).astype('u1')


def ridges(mesh, destination):
    """按与烘焙一致的米制坐标写 UV0。只复制一列接缝顶点，不跨图集画面插值。"""
    atlas = np.empty((HEIGHT, WIDTH, 4), dtype='u1')
    first = 0
    for layer, (toe, mean, maximum, strip, columns, steps) in enumerate(RANGES):
        rows = strip-2*MARGIN
        length = tau*(toe+.34*mean)
        slope = bake_slope(layer, length, maximum, rows)
        # 图像第一行在上方。半径的零度接缝使用贴图横向循环。
        atlas[first:first+strip] = np.pad(slope[::-1], ((MARGIN, MARGIN), (0, 0), (0, 0)), mode='edge')
        u = np.arange(columns, dtype='f')/columns
        top = skyline(layer, u*length, length)
        z = BASE + (top-BASE)*np.linspace(0., 1., steps+1, dtype='f')[:, None]
        radius = carve(layer, u*length, z, length)[0]
        for j in range(steps+1):
            for i in range(columns+1):
                k = i % columns
                r = radius[j, k]
                h = z[j, k]
                v = (maximum-h)/(maximum-BASE)
                # 给 Blender 预览和池心射线保留独立颜色，UE 网格只需一个 UV 通道。
                lum, snow, depth = slope[min(rows-1, int((1.-v)*rows)), k*WIDTH//columns, :3]/255.
                color = (.028+.06*depth+.16*snow, .042+.09*depth+.18*snow, .095+.15*depth+.25*snow)
                p = (float(62.+r*np.cos(tau*u[k])), float(r*np.sin(tau*u[k])), float(h))
                index = mesh.pt(p, tuple(c*(.58+.77*lum) for c in color))
                mesh.uv.append((i/columns, 1.-(first+MARGIN+v*rows)/HEIGHT))
                if j and i:
                    mesh.face(index-columns-2, index-1, index, index-columns-1)
        first += strip
        print('EDEN_RANGE', layer, 'height_m', np.round(np.percentile(top, [0, 50, 100]), 2),
              'radius_m', float(radius.min()), float(radius.max()), flush=True)
    if first != HEIGHT:
        raise ValueError('图集分区高度不符')
    if destination:
        write_texture(destination/'T_EdenMassifs.png', atlas)
    return mesh.finish(True)
