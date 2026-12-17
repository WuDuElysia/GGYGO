"""用主挥段拟合圆，按草图时间分别平滑扫角与高度。坐标为角色局部厘米。"""
import bisect
import json
import math
from pathlib import Path


def fit_circle(points):
    x0,y0 = [sum(p[i] for p in points)/len(points) for i in (0,1)]
    pairs = [(x-x0,y-y0) for x,y,_ in points]
    xx = sum(x*x for x,y in pairs)
    yy = sum(y*y for x,y in pairs)
    xy = sum(x*y for x,y in pairs)
    xq = sum(x*(x*x+y*y) for x,y in pairs)/2
    yq = sum(y*(x*x+y*y) for x,y in pairs)/2
    d = xx*yy-xy*xy
    dx,dy = (xq*yy-yq*xy)/d, (yq*xx-xq*xy)/d
    return (x0+dx,y0+dy,0.), math.sqrt((xx+yy)/len(pairs)+dx*dx+dy*dy)


class Trail:
    shader_file = "Crescent.hlsl"

    def __init__(self, path):
        self.data = d = json.loads(Path(path).read_text(encoding='utf-8-sig'))
        if d['space'] != 'MeshLocal_cm' or d['fps'] != 60 or not d['sequence'].endswith('_Attack_Normal_01'):
            raise ValueError('请选择 60 Hz、角色局部坐标的第一段草图')
        visible = [a for a in d['areas'] if a['visible']]
        if len(visible) != 1 or visible[0]['shape'] != 'Trail':
            raise ValueError('样片需要一条可见的外沿轨迹')
        area = visible[0]
        if any(set(row) != {'F'} for row in area['maskRowsOuterToInner']):
            raise ValueError('这版样片仅支持未擦除的亮刃遮罩')
        keys = [k for k in area['points'] if not k['generated']]
        self.times = [k['frame'] for k in keys]
        self.points = [k['position'] for k in keys]
        self.width = area['width']
        self.begin, self.end, self.fade = area['start'], area['finish'], area['fade']
        if (len(keys)<2 or self.begin != self.times[0] or self.end != self.times[-1]
                or not self.end < self.fade <= .39*60 or self.times != sorted(set(self.times))):
            raise ValueError('缺少手绘端点或超出首刀的时间范围')
        if self.begin != 3.2 or self.end != 9.5 or len(keys) != 52:
            raise ValueError('这组拟合区间只用于首刀 F3.2 到 F9.5 的 52 点草图')
        self.center, self.radius = fit_circle([p for t,p in zip(self.times,self.points) if 6.6 <= t <= 8.9])
        cx,cy,_ = self.center
        # 起笔与下一点相距 213 cm。用同帧动画的实际剑尖确定起手方向，沿用手绘高度。
        self.angles = []
        for x,y,_ in [(9.68642,98.05982,123.16715)] + self.points[1:]:
            angle = math.atan2(y-cy,x-cx)
            if self.angles:
                angle += math.tau*round((self.angles[-1]-angle)/math.tau)
            self.angles.append(angle)
        self.heights = [p[2] for p in self.points]
        self.steps = round((self.end-self.begin)*100)
        self.rows = [self.sample(i/self.steps) for i in range(self.steps+1)]

    def filtered(self, f, values, sigma):
        # 按时间等距积分，避免手绘点越密集的区段权重越大。端部沿原斜率延拓。
        total = weight = 0.
        for j in range(-40,41):
            w = math.exp(-.5*(j*.1)**2)
            time = f + j*sigma*.1
            i = min(len(self.times)-2, max(0,bisect.bisect_right(self.times,time)-1))
            t = (time-self.times[i])/(self.times[i+1]-self.times[i])
            total += w*(values[i]+t*(values[i+1]-values[i]))
            weight += w
        return total/weight

    def sample(self, u):
        f = self.begin + (self.end-self.begin)*u
        angle = self.filtered(f,self.angles,.165)
        z = self.filtered(f,self.heights,.218)
        # 弥补低点滤波后的抬升，连续经过俯冲和上扬。
        z -= 7.4*math.exp(-.5*((f-7.5)/.5)**2)
        # 起势保持贴近武器，主挥段锁定正圆，收尾保留手绘终止角。
        a = min(1., max(0.,(f-4.18)/2.60))
        r = 74. + (self.radius-74.)*(a**3*(10.-15.*a+6.*a*a))
        return self.center[0]+r*math.cos(angle), self.center[1]+r*math.sin(angle), z

    def point(self, u, v, side):
        x,y,z = self.rows[round(u*self.steps)]
        rx,ry = x-self.center[0], y-self.center[1]
        r = math.hypot(rx,ry)
        rx,ry = rx/r,ry/r
        if side in (0,3):
            raised = side == 3
            radial = -3.5 + (51 if raised else 89)*v
            lag = (16 if raised else 34)*v*v
            height = v*((68 if raised else 28)+7*math.sin(87*u+2*v))
        else:
            taper = max(.0001, math.sin(math.pi*u))
            radial = -self.width*v*taper
            height = side*7*taper*math.sin(math.pi*v)**.78
            lag = 0
        return x+rx*radial+ry*lag, y+ry*radial-rx*lag, z+height

    def shader(self, source):
        start, end, fade = self.begin/60, self.end/60, self.fade/60
        header = f'#define SKETCH_START {start:.9f}\n#define SKETCH_END {end:.9f}\n#define SKETCH_FADE {fade:.9f}\n'
        return header + source.replace('SWEEP_FRONT',f'saturate((t-{start:.9f})/{end-start:.9f})').replace(
            'SWEEP_TIME',f'({start:.9f}+u*{end-start:.9f})').replace('VISIBLE_FRACTION','1.')
