"""@file eden_arbor.py
@brief 星庭古树的生长截面、板根、节疤与叶片。模型空间为米，纹理沿局部生长轴展开。
"""

from math import cos, pi, sin, tau
from random import Random

import numpy as np
from mathutils import Vector


def smooth_point(values, i, t):
    a, b, c, d = values[max(i-1, 0)], values[i], values[i+1], values[min(i+2, len(values)-1)]
    return b + ((c-a) + (2*a-5*b+4*c-d)*t + (-a+3*b-3*c+d)*t*t)*(.5*t)


def ring_paths(points, radii, steps):
    stations = []
    for i in range(len(points)-1):
        for j in range(steps):
            t = j/steps
            stations.append((smooth_point(points, i, t), smooth_point(radii, i, t)))
    return stations+[(points[-1], radii[-1])]


def sculpt_wood(part, points, radii, gain, root=False):
    """平行运输截面。按最粗处选精度，环向整次平铺，长度用弧长，尖端收窄时逐渐压低沟槽。"""
    thick = max(radii)
    trunk = thick > 4.
    if trunk:
        sides, steps = 160, 9
    elif root:
        sides, steps = (48, 5) if thick > .7 else (16, 2)
    else:
        sides, steps = (48, 4) if thick > 1. else (20, 2)
    kind = ('root' if thick > .7 else 'fork') if root else (
        'stem' if trunk else 'limb' if thick > 1. else 'bough')
    if not hasattr(part, 'charts'):
        part.charts = []
    paths = ring_paths(points, radii, steps)
    part.charts.append((kind, len(part.v), len(paths), sides, len(part.rings)))
    phase = points[0].x*.31 + points[-1].y
    rng = Random(int(phase*8192))
    # 疤结沿树身错落，压低中央死结，两旁纹理绕开，外侧有不等高的愈合组织。
    knots = [(rng.uniform(0., tau), rng.uniform(.11, .76), rng.uniform(.065, .21),
              rng.uniform(.62, 1.31)) for _ in range(19 if trunk else 4 if thick > 1 else 0)]
    if trunk:
        knots.extend([(1.86, .242, .23, .89), (2.94, .325, .168, .79), (4.72, .19, .205, 1.03)])
    # 在低频曲折上叠加纵向裂隙。近根略宽，避免主干和树根看成一圈等粗的管道。
    theta = np.arange(sides)*tau/sides
    distance = 0.
    repeat = max(1, round(tau*thick*1.74*.69/2.12))
    previous = None
    for j, (center, radius) in enumerate(paths):
        t = j/(len(paths)-1)
        axis = (paths[min(j+1, len(paths)-1)][0]-paths[max(0, j-1)][0]).normalized()
        if previous is None:
            u = axis.orthogonal().normalized()
        else:
            distance += (center-previous).length
        previous = center
        v = axis.cross(u).normalized()
        u = v.cross(axis).normalized()
        k = distance/max(.75, thick)
        ang = theta + .069*k + .081*np.sin(k*1.42+theta*3.+phase) + .029*np.sin(theta*7.-k*1.81)
        ang += .017*np.sin(theta*12.+.76*k+phase)*np.sin(2.2*k+theta)
        burl = np.zeros(sides)
        shadow = np.zeros(sides)
        warp = np.zeros(sides)
        for a, level, width, stretch in knots:
            y = (t-level)*len(points)*.89/stretch
            if abs(y) > 2.3:
                continue
            lateral = ((theta-a+pi)%tau-pi)/width + .26*y
            r = np.sqrt(lateral*lateral+y*y+.0001)
            eye = np.exp(-r*r*3.3)
            ridge = np.exp(-((r-.85-.06*np.sin(lateral*3.))/.32)**2)
            burl += .069*ridge - .089*eye
            shadow += .44*eye+.26*np.exp(-((r-.56)/.14)**2)-.11*ridge
            warp += width*lateral*np.exp(-.69*r*r)*1.87
        grain = ang-warp*.55
        p = grain*13.+phase+.66*np.sin(grain*5.+phase-k*1.27)
        crevice = (.5+.5*np.cos(p))**5
        split = (.5+.5*np.sin(grain*29.+1.37*np.sin(2.24*k+5.*theta)))**7
        flare = .12*np.sin(grain*5.+phase) + .056*np.cos(8.*ang-k*.64)
        ribs = .037*np.cos(17.*grain+.73*np.sin(k*2.+theta*5.))
        ribs += .018*np.cos(37.*grain+np.sin(2.45*k+theta*3.))
        relief = flare+ribs-.067*crevice-.032*split+burl
        radial = np.cos(theta)[:,None]*np.asarray(u)+np.sin(theta)[:,None]*np.asarray(v)
        if root:
            # 向侧面伸出的板根上窄下宽，低处向两侧摊开。
            upright = np.clip(radial[:,2], -1., 1.)
            radial[:,:2] *= (.90-.15*upright[:,None])
            radial[:,2] *= 1.19-.11*t
        size = radius*(1.+relief*min(1., radius*6.))
        co = np.asarray(center)+radial*size[:,None]
        light = .79+.16*np.sin(6.*grain+.55*k)+.11*np.cos(17.*grain)-.33*crevice-.13*split-shadow
        light *= .82+.23*t
        warmth = np.clip(.47*light+.075*np.cos(7.*grain), .02, .82)
        shade = np.array((.049, .017, .012))+warmth[:,None]*np.array((.229, .118, .057))
        if root:
            shade *= np.clip(.80+.22*upright[:,None], .32, 1.)
        start = len(part.v)
        for pos, color in zip(co, shade*gain):
            part.pt(pos, tuple(color))
        # 每个环只在接缝处分开 UV。几何法线仍在同一组顶点上连续。
        uv = np.empty((sides+1, 2), dtype='f')
        uv[:-1, 0] = ((grain+warp*.08)/tau)*repeat + phase%1
        uv[:-1, 1] = distance*1.74/4.4 + .026*np.sin(3.*theta+phase)+phase%1
        uv[-1] = uv[0]+(repeat, 0.)
        if j:
            part.rings.append((len(part.f), last, uv))
            for i in range(sides):
                a, b = start+i, start+(i+1)%sides
                part.face(a-sides, b-sides, b, a)
        last = uv
    part.face(*range(start, start+sides))


def buttress(part, foot, j, angle, length, curve, gain):
    """树基沿地形弯折，再分出伏地的须根。独立种子不扰动上方苹果、藤与光点。"""
    rng = Random(4800+j)
    reach = min(9.1, length*(1.05+.1*cos(3*j)))
    mass = .78+.35*(.5+.5*cos(j*2.43))
    def offset(a, r, z):
        return Vector((cos(a)*r, sin(a)*r, z))

    root = []
    for i, (r, z) in enumerate(((.15, 8.4), (.33, 6.47), (.44, 4.38), (.535, 2.35),
                                (.642, 1.12), (.741, .49), (.827, .32), (.94, .066), (1., -.245))):
        turn = angle+curve*r*.76 + .088*sin(r*9.+j*.39)
        radius = max(r*reach, min(5.06, 1.2+i*.915))
        if i < 3:
            radius *= .66+.12*i+.015*sin(j*2.1)
        root.append(foot+offset(turn, radius, z*mass))
    widths = [mass*k for k in (.29, .89, 1.20, 1.33, 1.04, .73, .42, .206, .047)]
    sculpt_wood(part, root, widths, gain, True)
    for side, index in ((1, 4), (-1, 5), (1, 6)):
        yaw = angle+side*rng.uniform(.45, 1.04)
        dist = rng.uniform(1.37, 2.8)
        anchor = root[index]
        forks = [anchor]
        for t in (.21, .44, .64, .84, 1.):
            q = anchor + offset(yaw+side*.27*sin(t*6.), t*dist, 0.)
            q.z = anchor.z*(1.-t)**2+.19*sin(5.*t)-.085*t
            forks.append(q)
        sculpt_wood(part, forks, [w*mass for w in (.39, .345, .252, .167, .089, .023)], gain, True)


def crown_leaf(part, origin, forward, width, pigment, fold):
    """叶缘由两对错位肩点弯向叶尖，左右半叶共用中脉，保持每片四个三角面。"""
    part.leaf_count += 1
    up = Vector((0., 0., 1.))
    base = part.pt(origin, tuple(.52*c for c in pigment))
    part.pt(origin+forward, tuple(1.22*c for c in pigment))
    for sign in (-1, 1):
        for t, span, weight in ((.30, .78, .77), (.65, .89, 1.08)):
            position = origin+forward*(t+.023*sign)+width*(sign*span)-up*fold*(.6+.13*sign)
            part.pt(position, tuple(weight*(1.+sign*.09)*c for c in pigment))
    for a,b,c in ((0,2,3), (0,3,1), (0,1,5), (0,5,4)):
        part.face(base+a,base+b,base+c)



def grow_canopy(part, foot, limbs):
    """从原枝梢伸出上下交错、向外下垂的叶扇。新增枝条留在冠层网格中。"""
    rng = Random(30281)
    rand = rng.uniform
    twigs = []

    def radial(a, r, h=0.):
        return Vector((cos(a)*r, sin(a)*r, h))

    def spray(anchor, center, azimuth, spread, light):
        mid = anchor.lerp(center, .56)+radial(azimuth+1.57, rand(-1.8, 1.8), 1.36)
        twigs.append(([anchor, mid, center], [.164, .085, .028], 6))
        tint = rand(.72, 1.13)
        for group in range(10):
            turn = azimuth + group*2.39996 + rand(-.31, .31)
            d = ((group+.36)/10)**.49
            tip = center + radial(turn, d*spread, spread*(.3-.52*d+rand(-.26, .25)))
            joint = center.lerp(tip, .55) + radial(turn+.8, .16, spread*.19)
            twigs.append(([center, joint, tip], [.073, .038, .009], 4))
            # 下层叶偏翡翠色，上层透光叶偏黄绿。外缘分成几簇疏密不同的锯齿。
            band = light+.12*rand(-1.,1.)-.21*d
            scale = rand(1.1, 1.55)*min(1.19, spread*.27)
            for fan in range(9):
                angle = turn+fan*2.39996+rand(-.25, .25)
                rise = (fan-4)*.135+rand(-.14, .14)
                fan_tip = tip+radial(angle, scale*rand(.66, 1.39), rise*scale)
                for j in range(8):
                    opening = angle+rand(.21, 1.46)*(1 if j%2 else -1)
                    t = (j+.23)/8
                    start = tip.lerp(fan_tip, t)
                    length = rand(.53,.93)*scale
                    blade = radial(opening, length, length*(rise*.5+rand(-.64,.31)))
                    width = radial(opening+pi*.5, length*rand(.26, .46), length*rand(-.21,.21))
                    tone = max(.0, min(1., band+.49*rise+.16*t+rand(-.16, .16)))
                    pigment = (.014+.126*tone*tone, .154+.61*tone, .044+.098*tone)
                    crown_leaf(part, start, blade, width, tuple(c*tint for c in pigment), length*.157)
    for i, (joint, tip) in enumerate(limbs):
        offset = tip-foot
        forward = Vector((offset.x, offset.y, .0)).normalized()
        side = Vector((-forward.y, forward.x, .0))
        # 保留树下原有的通行高度。下层外探，中层错开填隙，上层向树心隆起。
        azimuth = np.arctan2(forward.y, forward.x)
        for n, side_step in enumerate((-.54, .18, .69, -.13)):
            radius = rand(4.9, 6.3)
            reach = (rand(6.8, 10.7) if i < 9 else rand(5.2, 9.3)) if n != 3 else .4
            center = tip+reach*forward+side_step*rand(7., 10.)*side
            center.z = max(17.4, tip.z+(1.6, .4, 3.1, 5.9)[n]+rand(-1.4, 1.5))
            spray(tip if n != 3 else joint, center, azimuth, radius, .47+.029*n+.009*i)
    for k in range(16):
        theta = k*2.39996
        r = 3.+(k/16)**.63*14.
        center = foot + radial(theta, r, 38.7-.32*r+rand(-.93,.9))
        anchor = foot + radial(theta, 1., 27.4)
        spray(anchor, center, theta, rand(4.7, 5.85), .82)
    # 叶片连续排在前面，两条 UV 色彩通道仍可区分小枝和叶片。
    for path, widths, sides in twigs:
        part.tube(path, widths, (.073, .033, .016), sides)
    print('EDEN_CANOPY', part.leaf_count, len(twigs), flush=True)


# 统一给生产网格与高模烘焙器使用。每块四周各留 12 像素，保证低阶 mip 仍有接缝扩边。
ATLAS = 4096
BORDER = 12
# 起点、单格尺寸、每排数量、本树实际数量。主要视角集中在板根和主干。
LAYOUT = {
    'stem': (0, 0, 1536, 2048, 1, 1),
    'limb': (1536, 0, 256, 1024, 10, 19),
    'root': (0, 2048, 448, 784, 9, 18),
    'fork': (0, 3616, 68, 240, 60, 54),
    'bough': (0, 3616, 68, 240, 60, 66),
}


def tree_islands(part):
    counts = dict.fromkeys(LAYOUT, 0)
    for kind, start, rows, sides, first in part.charts:
        x, y, w, h, columns, limit = LAYOUT[kind]
        index = counts[kind]
        if index >= limit:
            raise ValueError('古树图集格数不足 '+kind)
        counts[kind] += 1
        name = f'{kind}_{index:02d}'
        if kind == 'bough':
            index += LAYOUT['fork'][-1]
        rect = (x+w*(index%columns), y+h*(index//columns), w, h)
        yield name, rect, start, rows, sides, first
    if any(counts[k] != v[-1] for k, v in LAYOUT.items()):
        raise ValueError('古树的实际分枝数发生变化 '+str(counts))


def export_cage(part, path):
    """给离线高模提供正式低模的每个截面和实际 UV 范围。"""
    points = np.asarray(part.v, dtype='f')
    sections = {}
    for name, rect, start, rows, sides, _ in tree_islands(part):
        sections[name] = points[start:start+rows*sides].reshape(rows, sides, 3)
        sections[name+'_rect'] = np.asarray(rect, dtype='i')
    np.savez_compressed(path, **sections)
    print('EDEN_CAGE', len(sections)//2, path, flush=True)


def map_wood(part, mesh, indices):
    """UV0 是独占图集，UV1 保留树色，UV2 只用于贴近时的柳皮微纤维。"""
    uv = np.empty((len(indices), 2), 'f')
    mesh.uv_layers[0].data.foreach_get('uv', uv.ravel())
    fibres = uv * (.47, .23)
    # 果柄、细梢和端盖用空白格内的中性法线，仍有各自的顶点明暗。
    uv[:] = (.966, 1.-.372)
    uv += np.sin(fibres)*.009
    starts = np.empty(len(mesh.polygons), dtype='i')
    mesh.polygons.foreach_get('loop_start', starts)
    for _, (x, y, w, h), _, rows, n, first in tree_islands(part):
        us = np.linspace(x+BORDER+.5, x+w-BORDER-.5, n+1, dtype='f')/ATLAS
        vs = 1.-np.linspace(y+BORDER+.5, y+h-BORDER-.5, rows, dtype='f')/ATLAS
        for j, (face, prev, cur) in enumerate(part.rings[first:first+rows-1]):
            start = starts[face]
            loops = fibres[start:start+n*4].reshape(n, 4, 2)
            loops[:,0], loops[:,1] = cur[:-1], cur[1:]
            loops[:,2], loops[:,3] = prev[1:], prev[:-1]
            island = uv[start:start+n*4].reshape(n, 4, 2)
            island[:,0,0] = island[:,3,0] = us[:-1]
            island[:,1,0] = island[:,2,0] = us[1:]
            island[:,:2,1] = vs[j+1]
            island[:,2:,1] = vs[j]
    mesh.uv_layers[2].data.foreach_set('uv', fibres.astype('f').ravel())
    mesh.uv_layers[0].data.foreach_set('uv', uv.ravel())


def map_tree(part, mesh, indices):
    if getattr(part, 'rings', None):
        map_wood(part, mesh, indices)
        return
    if not getattr(part, 'leaf_count', 0):
        return
    data = mesh.uv_layers[0].data
    uv = np.empty((len(indices), 2), 'f')
    data.foreach_get('uv', uv.ravel())
    # 左上图块为阔叶，另留空白处给飞落的小叶片。
    simple = ((.5,0.),(.5,1.),(.211,.29),(.166,.64),(.837,.32),(.806,.67))
    coords = np.array(getattr(part, 'leaf_chart', simple), 'f')
    coords = coords*.46875+.015625
    coords[:,1] = 1.-coords[:,1]
    chart = indices < len(coords)*part.leaf_count
    uv[chart] = coords[indices[chart]%len(coords)]
    uv[~chart] = (.75,.25)+.11*np.sin(uv[~chart])
    data.foreach_set('uv', uv.ravel())
