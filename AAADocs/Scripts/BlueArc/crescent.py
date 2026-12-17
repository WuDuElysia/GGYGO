"""用已确认的首刀草绘外沿烘焙刀光。扫角决定月牙宽度，动画帧决定位置。"""
import json
import math
from pathlib import Path

SOURCE = Path(__file__).resolve().parents[2] / 'Assets/Pyrios/FX/BlueArc_Normal01.json'


class Crescent:
    shader_file = 'Moon.hlsl'

    def __init__(self):
        data = json.loads(SOURCE.read_text(encoding='utf8'))
        keys = data['frameXYZ']
        self.begin, self.end, self.fade = keys[0][0], keys[-1][0], data['fade']
        self.width = data['width']
        if (data['space'] != 'MeshLocal_cm' or data['fps'] != 60 or self.width <= 0 or
                not 0 <= self.begin < self.end < self.fade < .39*60 or
                any(abs(k[0]-self.begin-.1*i) > 1e-5 for i,k in enumerate(keys))):
            raise ValueError('首刀需要角色局部坐标、60 Hz、间隔 0.1 帧的圆滑外沿')
        self.points = [k[1:] for k in keys]
        self.steps = 10*(len(keys)-1)
        self.rows = [self.sample(i/self.steps) for i in range(self.steps+1)]
        # 圆心只决定向内铺刀面及火星方向，外沿直接穿过全部手绘控制点。
        self.center = (-7.75, 26.54, 0.)
        angles = []
        for x,y,_ in self.points:
            a = math.atan2(y-self.center[1],x-self.center[0])
            if angles:
                a += math.tau*round((angles[-1]-a)/math.tau)
            angles.append(a)
        self.sweep = [a-angles[0] for a in angles]

    def sample(self, u):
        # 等时三次插值。首尾延用原有切线，不平移、不二次滤波。
        last = len(self.points)-1
        i = min(int(u*last),last-1)
        t = u*last-i
        p,q = self.points[i:i+2]
        a = self.points[i-1] if i else [2*x-y for x,y in zip(p,q)]
        b = self.points[i+2] if i+1<last else [2*y-x for x,y in zip(p,q)]
        return tuple(x+.5*t*(y-l+t*(2*l-5*x+4*y-r+t*(3*x-3*y+r-l)))
                     for l,x,y,r in zip(a,p,q,b))

    def point(self, u, v, side):
        x,y,z = self.rows[round(u*self.steps)]
        dx,dy = x-self.center[0],y-self.center[1]
        radius = math.hypot(dx,dy)
        dx,dy = dx/radius,dy/radius
        if side in (0,3):
            # 焰根压在刃口上，两层沿外法线散开、沿切线后卷，迎面也能看到立焰。
            raised = side==3
            radial = -4.5+(56. if raised else 96.)*v
            lag = (23. if raised else 42.)*v*v
            height = 3. + v*((79. if raised else 37.)+6.*math.sin(67.*u+v))
        else:
            # 两片弧面共用外轮廓，内侧由材质按当前扫角收成月牙。
            radial = -self.width*v
            lag = 0.
            height = side*8.5*math.sin(math.pi*v)**.8
        return x+dx*radial+dy*lag, y+dy*radial-dx*lag, z+height

    def shader(self, source):
        # 每 0.3 帧一个角度节点，宽度按扫过的角度变化。亮刃位置仍由网格的时间 UV 精确控制。
        knots = list(range(0, len(self.sweep)-1, 3))+[len(self.sweep)-1]
        terms = [f'{self.sweep[j]-self.sweep[i]:.8f}*saturate((s-{i}.)/{j-i}.)'
                 for i,j in zip(knots,knots[1:])]
        return (source.replace('MOON_START',f'{self.begin/60:.9f}')
                      .replace('MOON_END',f'{self.end/60:.9f}')
                      .replace('MOON_FADE',f'{self.fade/60:.9f}')
                      .replace('ANGLE_STEPS',f'{len(self.points)-1}.')
                      .replace('ANGLE_RAMP',' + '.join(terms)))
