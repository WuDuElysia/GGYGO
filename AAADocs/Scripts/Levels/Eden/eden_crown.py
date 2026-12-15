"""@file eden_crown.py
@brief 伊甸神树外冠。Blender 制作共用叶簇及承托分枝，UE 依同一布局摆放。尺寸为米。"""

from math import cos, pi, sin
from random import Random


def bowers():
    """围绕最低叶缘缩放外冠。旧枝、果实、主干和地面阻挡不参与变换。"""
    scale = 2. / 3.
    edge = 15.759
    for x, y, z, yaw, sx, sy, sz in crown_layout():
        yield (x*scale, y*scale, edge+(z-edge)*scale, yaw, sx*scale, sy*scale, sz*scale)


def crown_layout():
    """以主干为原点。各层交错下垂，顶冠偏左，入口方向为负 X。"""
    rng = Random(23771)
    rand = rng.uniform
    # 半径、层高、簇数、叶展倍率、叶层厚度和首簇相位。分散垂枝的末端高度。
    layers = [
        (24, 22, 10, .76, .81, .22),
        (43, 27, 13, .90, .89, .04),
        (62, 35, 15, 1.04, 1.06, .26),
        (84, 44, 17, 1.22, 1.19, .02),
        (104, 47, 18, 1.23, 1.22, .19),
        (85, 61, 14, 1.39, 1.44, .23),
        (57, 68, 10, 1.49, 1.46, -.19),
        (29, 79, 6, 1.48, 1.59, .26),
    ]
    for layer, (radius, level, count, size, thickness, phase) in enumerate(layers):
        for i in range(count):
            a = phase + 2*pi*i/count + rand(-.068, .068)
            lobe = .58*cos(3*a+.56) + .29*sin(7*a) + .13*cos(5*a)
            r = radius*(1 + .068*lobe) + rand(-3.6, 3.6)
            x = r*cos(a)
            y = r*sin(a)
            # 外圈压低两翼，露出层叠的顶部。低处收拢，让果枝和主干仍有透光缝。
            if layer >= 4:
                y += 3.2 - (layer-4)*3.1
            z = level + (3 if layer<2 else 11)*lobe + (3 if layer<4 else 8)*sin(a+.27)
            z += rand(-2.9, 3.9)
            # 靠果实的两圈留出能看见透光果枝的窄缝。入口正面的叶缘向上拱。
            front = max(0., -cos(a))**4
            if layer < 2:
                z = max(23.8, z+3.7+front*2.8)
            elif layer <= 5:
                z += front*(7. + 8.*sin(a*3+.9)**2) + 3.4*sin(5*a-.4)
            else:
                z += 5.2 + 7.1*sin(a*2+.97)
            yield (x*1.0404, y*1.0174, z, a+rand(-.81, .82), size*rand(.87, 1.12),
                   size*rand(.97, 1.27), thickness*rand(.84, 1.13))

    # 单独塑造高低冠脊和斜向缺口，避免从远处看成等高圆盘。
    yield (-11, -18, 119, -.43, 1.85, 2.20, 2.06)
    yield (7, -35, 105, 1.36, 1.53, 1.77, 1.65)
    yield (-4, 14, 104, 1.49, 1.29, 1.61, 1.41)
    yield (-17, 49, 96, .61, 1.34, 1.45, 1.46)
    yield (-42, -66, 88, 1.51, 1.57, 1.38, 1.44)
    yield (-76, 46, 69, 2.87, 1.29, 1.38, 1.42)
    yield (-51, -90, 39, 2.27, .96, 1.21, 1.04)
    yield (-41, 80, 34, -.11, 1.22, 1.31, 1.23)


# 一片叶共用两枚脉心，叶缘由四对叶肩收尖。参数同时定义网格位置和高模叶脉图上的采样点。
SHOULDERS = ((.14, .48), (.36, .93), (.59, .97), (.81, .58))
BLADE_UV = ((.5, 0.), (.5, 1.)) + tuple(
    (.5 + sign * .34 * size, t) for sign in (-1, 1) for t, size in SHOULDERS
) + ((.5, .34), (.5, .66))


def bower_leaf(part, root, axis, wing, pigment, length, up):
    """叶柄和尖端保持原位置。两翼沿中脉卷曲，曲率和扭角由叶序决定，不改变枝梢的随机序列。"""
    part.leaf_count += 1
    twist = sin(part.leaf_count * 2.39996)
    curl = cos(part.leaf_count * 1.117)
    arch = .072 + .043 * curl

    def point(t, side, gain):
        bend = 4. * t * (1. - t)
        hollow = abs(side) * (.116 + .046 * twist * side)
        roll = (.088 * curl + .16 * twist * (t - .5)) * side
        position = root + t * axis + (side + .126 * twist * bend) * wing
        position += up * (length * (bend * arch - hollow + roll))
        return part.pt(position, tuple(gain * v for v in pigment))

    base = point(0., 0., .46)
    point(1., 0., 1.29)
    for sign in (-1, 1):
        for t, span in SHOULDERS:
            u = t + sign * (.021 * twist + .016 * curl * (1. - t))
            breadth = span * (1. + .06 * sign * twist + .13 * curl * (.5 - u))
            point(u, sign * breadth, (.52 + .72*u) * (1. + sign * .073))
    point(.34, 0., .91)
    point(.66, 0., 1.08)
    for a, b, c in ((0,2,10), (2,3,10), (3,4,10), (10,4,11), (4,5,11), (5,1,11)):
        part.face(base+a, base+b, base+c)
        # 对侧要保持同一正面。叶柄、尖端和中脉共用顶点。
        part.face(*(base + (v+4 if 2 <= v <= 5 else v) for v in (c,b,a)))


def sculpt_bower(part):
    """在隆起的冠面和下缘分别生长叶束。叶尖沿各自的坡面向外下垂。"""
    from mathutils import Vector

    rng = Random(10453)
    rand = rng.uniform
    tau = 2*pi
    up = Vector((0, 0, 1))
    part.leaf_count = 0
    part.leaf_chart = BLADE_UV
    stems = []

    def radial(a, length, height=0.):
        return Vector((length*cos(a), length*sin(a), height))

    # 六根上扬、外端下弯的侧梢共同托住一簇树冠。
    for i in range(6):
        a = i*tau/6+.27
        branch = [up*(-2.2), radial(a-.26, 4., 1.7), radial(a, 9., 3.1), radial(a+.27, 14, .6)]
        stems.append((branch, [.56, .36, .22, .09], 7))

    for i in range(248):
        under = i >= 166
        t = ((i-166+.5)/82 if under else (i+.5)/166)**.5
        a = i*2.399963+rand(-.08, .08)
        lobes = .55*sin(3*a-.43)+.26*cos(5*a)+.19*sin(9*a)
        radius = t*(16.6+2.07*lobes)
        h = (1.4-3.7*t if under else 10.8-10.7*t**1.76)+1.36*t*lobes
        center = radial(a, radius, h+rand(-1.07, 1.17))
        center.y *= .83
        holder = stems[round((a-.27)*6/tau)%6][0][1+round(2*t)]
        stems.append(([holder, holder.lerp(center, .56)+up*1.13, center], [.13, .078, .021], 4))
        mass = rand(.83, 1.16)
        brightness = rand(-.09, .09) + (0.10 if under else .91-.65*t*t)
        for k in range(7):
            turn = k*2.399963 + a + rand(-.34, .34)
            reach = rand(1.31, 3.46)*mass
            tip = center+radial(turn, reach, rand(-.63, 1.7)-max(0., cos(turn-a))*t*1.6)
            for j in range(8):
                u = (j+rand(.16, .78))/8
                start = center.lerp(tip, u)
                angle = turn+(1 if j%2 else -1)*rand(.32, 1.18)
                direction = (radial(angle, 1.)+radial(a, t*.77)).normalized()
                length = mass*rand(1.26, 2.33)
                droop = rand(-.48,.49)-.61*t-.23*u
                forward = (direction+up*droop)*length
                width = (up.cross(direction)*rand(.23,.41)+up*rand(-.16,.16))*length
                tone = max(.0,min(1., brightness+.057*(tip.z-center.z)+rand(-.16,.19)))
                pigment = (.006+.051*tone**2, .096+.506*tone, .031+.124*tone)
                bower_leaf(part, start, forward, width, pigment, length, up)

    for points, radii, sides in stems:
        part.tube(points, radii, (.068,.034,.015), sides)
    print('EDEN_BOWER_LEAVES', part.leaf_count, flush=True)
    return part.finish(True)

def sculpt_branches(part, tips, foot):
    """从原来十九条大枝的真实端点续接。内层在原枝梢下垂，外层逐级分杈。"""
    from mathutils import Vector

    rng = Random(94887)
    sources = [((p-foot)*1.74, .99) for _,p in tips]
    up = Vector((0, 0, 1))
    offset = Vector((126, 2, 0))
    # 由近至远，每处新分枝都从已有枝上的实际截面起生。
    ends = [Vector((x,y,z-2.2*sz)) for x,y,z,_,_,_,sz in bowers()]
    for end in sorted(ends, key=lambda p: p.length):
        base, radius = min(sources, key=lambda pair: (pair[0]-end).length)
        axis = end-base
        span = axis.length
        normal = axis.cross(up).normalized()
        sway = rng.uniform(-.13,.13)*span
        width = min(radius, .26+span*.022)
        path = []
        colors = []
        radii = []
        for j in range(13):
            t = j/12.
            p = base+t*axis+sin(pi*t)*(sway*normal-up*(.09*span))
            p += sin(2*pi*t)*(.023*span)*up
            path.append(p+offset)
            colors.append((.101-.036*t, .048-.016*t, .019))
            radii.append(width*(1.-.69*t))
            if j in (6,9,11):
                sources.append((p,min(.82, radii[-1]*.96)))
        part.tube(path,radii,colors,10,rib=.062)
    return part.finish(True)


def preview_bowers(obj):
    """Blender 预览和水面烘焙使用与 UE 同源的实例变换。"""
    import bpy

    for index, (x,y,z,a,sx,sy,sz) in enumerate(bowers()):
        item = obj.copy() if index else obj
        if index:
            bpy.context.scene.collection.objects.link(item)
        item.location = (126+x, -2-y, z)
        item.rotation_euler.z = -a
        item.scale = (sx,sy,sz)
    bpy.context.view_layer.update()
