"""一招一个系统。时间和轨迹由网格和粒子属性携带，不向角色加入计时器。"""
import json
import runpy
from pathlib import Path
import unreal as ue

HERE=Path(__file__).resolve().parent
geometry=runpy.run_path(str(HERE/'surfaces.py'))
base=runpy.run_path(str(HERE.parent/'author.py'))
FX=geometry['FX']
assets=geometry['base']
attacks=geometry['attacks']
tool,checked,LIB=base['tool'],base['checked'],base['LIB']
NS,DEFAULT_SYSTEM,EMPTY_EMITTER=base['NS'],base['DEFAULT_SYSTEM'],base['EMPTY_EMITTER']
NiagaraBuilder,TYPES=base['NiagaraBuilder'],base['TYPES']
PS,PU=base['PS'],base['PU']


def vector(v):
    return 'float3('+','.join('%.4f'%x for x in v)+')'


def stack(name, count, strokes):
    work=base['stack'](name,count)[:4]
    lifetime=max(s.end+.26*s.burn for s in strokes)+.03
    work[0]['inputs'][-1]['inputData']=NiagaraBuilder.num('Float',lifetime+.01)
    for field in work[2]['assignments']:
        if field['name']=='Particles.Lifetime':
            field['hlslExpression']='%.6f'%lifetime
    def assign(script, **values):
        return dict(kind='Assignments', emitterName=name, scriptName=script, assignments=[
            dict(name='Particles.' + k, type={'classStructOrEnum': {'refPath': TYPES[typ]}},
                 hlslExpression=expr) for k, (typ, expr) in values.items()])

    if name!='Ember':
        # 粒子年龄与网格 UV1 内的各次点燃时刻都用秒。
        return work+[assign(PU,Color=('LinearColor','float4(Particles.Age,0.,0.,1.)'))]
    seed='Particles.Seed.x'
    def select(options):
        expr=options[-1]
        for j in reversed(range(len(options)-1)):
            expr='(Particles.Seed.z<%.7f ? %s : %s)'%((j+1)/len(options),options[j],expr)
        return expr

    # 用同一曲线的十段折线采样散出的火屑。属性只在出生时计算。
    parts=10
    work.append(assign(PS, Start=('Float',select(['%.6f+%.6f*%s'%(s.start,s.end-s.start,seed) for s in strokes])),
        Scatter=('Float',select(['%.4f'%s.width for s in strokes])),
        Burn=('Float',select(['%.4f'%s.burn for s in strokes])),
        Origin=('Vector',select([vector(s.path[0]) for s in strokes]))))
    for i in range(parts):
        delta=select([vector([b-a for a,b in zip(s.sample(i/parts),s.sample((i+1)/parts))]) for s in strokes])
        work.append(assign(PS,Origin=('Vector',f'Particles.Origin+{delta}*saturate({parts}.*{seed}-{i}.)')))
    motion=assign(PU,
        Drift=('Float','max(0.,Particles.Age-Particles.Start-.021*Particles.Seed.w)'),
        Bright=('Float','saturate(Particles.Drift/.015)*(1.-saturate((Particles.Drift-.027)/((.075+.13*Particles.Seed.y)*Particles.Burn)))'),
        Length=('Float','(6.+Particles.Seed.w*Particles.Seed.w*25.)*(.23+Particles.Bright)*Particles.Scatter'))
    render=assign(PU,
        Position=('Position',"""Particles.Origin+Particles.Drift*float3(435.*(Particles.Seed.w-.5),
            460.*(Particles.Seed.y-.5),150.+514.*Particles.Seed.z-345.*Particles.Drift)"""),
        SpriteSize=('Vector2','float2(.53,1.28)*Particles.Length'),
        SpriteRotation=('Float','(Particles.Seed.y-.5)*105.+Particles.Drift*140.'),
        Color=('LinearColor','float4(Particles.Seed.x,Particles.Seed.z,Particles.Seed.y,Particles.Bright)'))
    return work+[motion,render]


def build(action):
    strokes=attacks[action]
    NAME='NS_BlueArc_'+action
    saved=assets['load_owned'](FX+'/'+NAME)
    if saved:
        return saved
    meshes={k:geometry['surface'](action,k) for k in ('Edge','Wake')}
    materials={k:geometry['material'](k) for k in meshes}
    materials['Ember']=ue.load_asset(assets['FX']+'/M_BlueArc_Ember')
    group = NS.rstrip('.')
    path = FX + '/' + NAME
    system = assets['load_owned'](path)
    if not system:
        tool(group, 'CreateNiagaraSystem', assetName=NAME, assetPath=FX, templateSystem={'refPath':DEFAULT_SYSTEM})
        system = ue.load_asset(path)
    ref = {'refPath':system.get_path_name()}
    for old in tool(group, 'GetSystemSummary', system=ref)['emitters']:
        tool(group, 'RemoveEmitter', emitterRef=dict(system=ref, emitterName=old['emitterName'],rendererIndex=-1))
    layers = [('Edge',1),('Wake',1),('Ember',min(570,78*len(strokes)+46))]
    work = []
    for name, count in layers:
        checked(LIB.authoring_add_emitter(system,ue.load_asset(EMPTY_EMITTER),name))
        props = dict(bLocalSpace=True, CalculateBoundsMode='Dynamic')
        if name == 'Ember':
            props['AttributesToPreserve'] = ['Particles.UniqueID']
        checked(LIB.authoring_set_emitter_data(system,name,json.dumps(props)))
        work += stack(name,count,strokes)
    status = tool('GGYGOEditor.GGYGONiagaraCompileLibrary','ApplyAuthoringStackBatch', system=ref, workItems=work)
    if not status.get('bApplied'):
        raise RuntimeError(status.get('error','模块写入失败'))
    for name, _ in layers:
        def configure(props):
            checked(LIB.authoring_set_renderer_data(system, name, renderer.renderer_index, json.dumps(props)))
        if name != 'Ember':
            renderer = checked(LIB.authoring_add_renderer(system,name,ue.NiagaraMeshRendererProperties))
            configure(dict(bOverrideMaterials=True))
            configure(dict(Meshes=[dict(Mesh=meshes[name].get_path_name())],OverrideMaterials=[dict(ExplicitMat=materials[name].get_path_name())]))
        else:
            renderer = checked(LIB.authoring_add_renderer(system,name,ue.NiagaraSpriteRendererProperties))
            bind = NiagaraBuilder.attribute_binding
            configure(dict(Material=materials[name].get_path_name(), FacingMode='FaceCameraPlane', Alignment='Unaligned',
                PositionBinding=bind('Particles.Position'), ColorBinding=bind('Particles.Color'),
                SpriteSizeBinding=bind('Particles.SpriteSize'), SpriteRotationBinding=bind('Particles.SpriteRotation')))
    state = LIB.force_compile(system)
    if not state.native_ready or not state.system_valid:
        raise RuntimeError(LIB.read_system_compile_diagnostics(system).export_text())
    return assets['save'](system)
