"""首刀在角色 Mesh 空间的圆弧、剑身扫角和点燃时刻。长度为厘米，时间为秒。"""
import math


# 正式左键慢放的剑轴拟合平面。坐标轴正交，倾斜不改变半径。
ORIGIN = (0., 35., 49.9444)
X = (.96093314, 0., -.27678059)
Y = (-.01092909, .99922011, -.03794385)
N = (.27656473, .03948646, .96018372)
RADIUS = 162.226 * 1.2

# 剑身投影射线与定半径圆的交点角。按蒙太奇时刻插值，角度连续跨过一圈。
FINISH_ANGLE = 233.93
FOLLOW_THROUGH = 12.
VISIBLE_ANGLE = 183.45
SWEEP = (
    (.083333, -218.75), (.087500, -198.43), (.091667, -177.97),
    (.096708, -153.850), (.099541, -140.964), (.105208, -109.450),
    (.110874, -79.768), (.116541, -51.612), (.122208, -12.541),
    (.127874, 30.760), (.133541, 77.470), (.139208, 119.938),
    (.144874, 163.773), (.147708, 184.328), (.150000, 199.80),
    (.158333, 207.21), (.166667, 214.94), (.183333, 225.36),
    # 收势时剑身逐渐减速，光先穿过最终剑位，继续滑行后收尖。
    (.200000, 231.72 + .21*FOLLOW_THROUGH),
    (.216667, FINISH_ANGLE + .71*FOLLOW_THROUGH),
    (.225000, FINISH_ANGLE + .93*FOLLOW_THROUGH),
    (.233333, FINISH_ANGLE + FOLLOW_THROUGH),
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
    """月牙两面共用外沿。外焰从刃口分成贴弧和扬起的两层。"""
    angle = math.radians(START + SPAN*u)
    taper = max(.001, math.sin(math.pi*u)) ** .48
    if side in (0, 3):
        # 两层都从外刃根部向外展开，越远越落后于挥剑方向。
        raised = side == 3
        radius = RADIUS - 7. + (72. if raised else 116.)*v
        height = 1. + v*((91. if raised else 39.) + 10.*math.sin(13.*angle + 2.*v))
        angle -= v*((.10 if raised else .16) + .16*v)
    elif side == 2:
        # 刚转入横扫时剑身还在下落。只在引光上做高度过渡，圆弧始终在同一平面。
        entry = max(0., 1. - (SPAN*u)/83.)
        reach = (67. + 67.*entry)*v
        skew = math.radians(31.-14.*entry)
        along = RADIUS - reach*math.cos(skew)
        across = reach*math.sin(skew)
        radius = math.hypot(along, across)
        angle += math.atan2(across, along)
        height = v*(38.*entry**1.72 - 2.)
    else:
        radius = RADIUS - 79.*v*taper
        height = side * 15.*taper * (math.sin(math.pi*v) ** .68) * (1.38 - .83*v)
    x, y = radius*math.cos(angle), radius*math.sin(angle)
    return tuple(o + i*x + j*y + n*height for o, i, j, n in zip(ORIGIN, X, Y, N))


def vec(values):
    return 'float3(' + ','.join(f'{v:.8f}' for v in values) + ')'
