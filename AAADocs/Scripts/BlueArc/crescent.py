"""首刀在角色 Mesh 空间的圆弧、剑身扫角和点燃时刻。长度为厘米，时间为秒。"""
import math


# 正式左键慢放的剑轴拟合平面。坐标轴正交，倾斜不改变半径。
ORIGIN = (0., 35., 49.9444)
X = (.96093314, 0., -.27678059)
Y = (-.01092909, .99922011, -.03794385)
N = (.27656473, .03948646, .96018372)
RADIUS = 162.226 * 1.2

# 剑身投影射线与定半径圆的交点角，展开过零点。按蒙太奇时刻插值。
SWEEP = (
    (.096708, -153.850), (.099541, -140.964), (.105208, -109.450),
    (.110874, -79.768), (.116541, -51.612), (.122208, -12.541),
    (.127874, 30.760), (.133541, 77.470), (.139208, 119.938),
    (.144874, 163.773), (.147708, 184.328), (.150541, 200.307),
)
START = SWEEP[0][1]
SPAN = SWEEP[-1][1] - START


def ramp(value, inverse=False):
    """材质用时间求扫角，余烬用角度反求出生时间。两者共用同一张表。"""
    keys = [(t, (a - START) / SPAN) for t, a in SWEEP]
    if inverse:
        keys = [(u, t) for t, u in keys]
    terms = [f'{keys[0][1]:.8f}']
    for (x, y), (end, target) in zip(keys, keys[1:]):
        terms.append(f'{target-y:.8f}*saturate(({value}-{x:.8f})/{end-x:.8f})')
    return '(' + '+'.join(terms) + ')'


def point(u, v, side):
    """上下面共用内外刃口，中间隆起。side 为零时生成向内卷起的火焰面。"""
    angle = math.radians(START + SPAN*u)
    taper = max(.001, math.sin(math.pi*u)) ** .62
    if side == 2:
        # 起光时从剑身向外沿过渡。向内回斜，顺着起手时的剑轴。
        radius = RADIUS - 67.*v
        angle += .225*v
        height = -4.*v
    elif side:
        radius = RADIUS - 79.*v*taper
        height = side * 15.*taper * (math.sin(math.pi*v) ** .68) * (1.38 - .83*v)
    else:
        radius = RADIUS - (11. + 57.*v*v)*taper
        height = (3. + 71.*v)*taper
        angle -= .19*v*v
    x, y = radius*math.cos(angle), radius*math.sin(angle)
    return tuple(o + i*x + j*y + n*height for o, i, j, n in zip(ORIGIN, X, Y, N))


def ember_position():
    def vec(values):
        return 'float3(' + ','.join(f'{v:.8f}' for v in values) + ')'
    return (f'{vec(ORIGIN)}+Particles.XArc*{vec(X)}+Particles.YArc*{vec(Y)}'
            f'+Particles.Drift*(130.+510.*Particles.Seed.w-350.*Particles.Drift)*{vec(N)}')
