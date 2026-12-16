"""仅在开发者目录生成手绘第一段的独立预览，沿用蓝焰材质与 Niagara 结构。"""
import runpy
from pathlib import Path
import unreal as ue

HERE = Path(__file__).resolve().parent
Trail = runpy.run_path(str(HERE/'trail.py'))['Trail']
base = runpy.run_path(str(HERE.parent/'author.py'))
assets = base['assets']


def stack(trail, name, count):
    work = base['stack'](name, count)
    if name != 'Ember':
        return work
    # 火屑从外沿等时间采样后向外飞。仅在出生时计算位置。
    seed = 'Particles.Seed.x'
    parts = 32
    vector = assets['arc']['vec']
    origin = vector(trail.rows[0])
    for i in range(parts):
        a,b = trail.sample(i/parts),trail.sample((i+1)/parts)
        delta = vector([y-x for x,y in zip(a,b)])
        origin += f'+{delta}*saturate({parts}.*{seed}-{i}.)'
    center = vector(trail.center)
    assignments = {a['name']:a for item in work for a in item.get('assignments',[])}
    def put(key, expr):
        assignments['Particles.'+key]['hlslExpression'] = expr
    put('Start',f'{trail.begin/60:.8f}+{(trail.end-trail.begin)/60:.8f}*{seed}+.006*Particles.Seed.w')
    # 第一组赋值存起点，下一组再取径向。
    work[4]['assignments'].remove(assignments['Particles.Angle'])
    work[6]['assignments'].remove(assignments['Particles.Origin'])
    work[4]['assignments'].append(assignments['Particles.Origin'])
    put('Origin',origin)
    put('Radial',f'normalize((Particles.Origin-{center})*float3(1.,1.,0.))')
    put('Tangent',f'normalize(cross(float3(0.,0.,1.),Particles.Origin-{center}))')
    put('Scatter','Particles.Radial*(580.+980.*Particles.Seed.y)-Particles.Tangent*(165.+410.*Particles.Seed.w)+float3(0.,0.,85.+670.*Particles.Seed.z)')
    put('Bright',f'saturate(Particles.Drift/.005)*(saturate(1.-(Particles.Drift-.015)/(.040+.024*Particles.Seed.z)))*(saturate(({trail.fade/60:.8f}-Particles.Age)/{(trail.fade-trail.end)/60:.8f}))')
    return work


def make(trail, version):
    if not version.isdigit():
        raise ValueError('使用本机草图的数字版本号')
    folder = '/Game/Developers/FXSketch/Arc'+version
    meshes = {k:assets['surface'](k=='Wake',folder,trail) for k in ('Edge','Wake')}
    materials = {k:assets['material'](k,folder,trail) for k in ('Edge','Wake')}
    materials['Ember'] = ue.load_asset(assets['FX']+'/M_BlueArc_Ember')
    if not materials['Ember']:
        raise RuntimeError('未找到共享火屑材质')
    return base['build'](meshes, materials, folder, lambda name,count: stack(trail,name,count))
