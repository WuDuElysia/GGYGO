"""独立制作入口。只使用 Niagara 内建模板，在局部空间一次性生成蓝火刀弧与余烬。"""
import json
import math
import runpy
import sys
from pathlib import Path
import unreal as ue

HERE = Path(__file__).resolve().parent
if str(HERE.parent) not in sys.path:
    sys.path.insert(0, str(HERE.parent))
from zzz_fx_niagara_ue import DEFAULT_SYSTEM, EMPTY_EMITTER, NS, TYPES, NiagaraBuilder

assets = runpy.run_path(str(HERE / 'materials.py'))
FX = assets['FX']
LIB = ue.GGYGONiagaraCompileLibrary
NAME = 'NS_BlueArc'
enum, num = NiagaraBuilder.enum, NiagaraBuilder.num
EU, PS, PU = 'EmitterUpdateScript', 'ParticleSpawnScript', 'ParticleUpdateScript'


def tool(group, name, **args):
    r = ue.ToolsetRegistry.execute_tool(group, name, json.dumps(args))
    if not r.is_complete or r.error:
        raise RuntimeError(name + ' ' + str(r.error))
    return json.loads(r.value or '{}').get('returnValue')


def checked(status):
    if not status.succeeded:
        raise RuntimeError(status.error)
    return status


def stack(name, count):
    def module(script, path, **inputs):
        return dict(kind='Module', emitterName=name, scriptName=script,
                    moduleAsset={'refPath': '/Niagara/Modules/' + path + '.' + path.rsplit('/', 1)[1]},
                    inputs=[dict(namePath=[k], inputData=v) for k, v in inputs.items()])

    def assign(script, **values):
        return dict(kind='Assignments', emitterName=name, scriptName=script, assignments=[
            dict(name='Particles.' + k, type={'classStructOrEnum': {'refPath': TYPES[typ]}},
                 hlslExpression=expr) for k, (typ, expr) in values.items()])

    arc = name in ('Edge','Wake')
    spawn = dict(Position=('Position','float3(0.,0.,0.)'), Lifetime=('Float','.39'),
                 Color=('LinearColor','float4(0.,0.,0.,0.)'))
    if arc:
        spawn.update(Scale=('Vector','float3(1.,1.,1.)'), MeshOrientation=('Quat','float4(0.,0.,0.,1.)'))
    else:
        spawn.update(Seed=('Vector4','frac((float(Particles.UniqueID)+.5)*float4(.754877666,.569840296,.43857902,.328173))'),
                     SpriteSize=('Vector2','float2(1.,1.)'), SpriteRotation=('Float','0.'))
    work = [module(EU, 'Emitter/EmitterState', **{
        'Life Cycle Mode':enum('/Niagara/Enums/ENiagaraEmitterLifeCycleMode.ENiagaraEmitterLifeCycleMode','NewEnumerator1','Self'),
        'Loop Behavior':enum('/Niagara/Enums/ENiagara_EmitterStateOptions.ENiagara_EmitterStateOptions','NewEnumerator1','Once'),
        'Loop Duration':num('Float',0.4)}),
        module(EU,'Emitter/SpawnBurst_Instantaneous', **{'Spawn Time':num('Float',0), 'Spawn Count':num('Int32',count)}),
        assign(PS, **spawn), module(PU,'Update/Lifetime/ParticleState')]
    if arc:
        return work + [assign(PU, Color=('LinearColor','float4(Particles.NormalizedAge,0.,0.,1.)'))]

    # 每个火星在扫到该角度时出现，从外刃向外飞，沿切线稍微落后于剑。
    curve = assets['arc']
    origin, x, y, normal = (curve['vec'](curve[k]) for k in ('ORIGIN','X','Y','N'))
    start = math.radians(curve['START'])
    span = math.radians(curve['SPAN'])
    birth = curve['ramp']('Particles.Seed.x', True)
    phase = assign(PS, Angle=('Float',f'{start:.7f}+{span:.7f}*Particles.Seed.x'),
        Start=('Float',f'{birth}+.013*Particles.Seed.w'))
    basis = assign(PS,
        Radial=('Vector',f'cos(Particles.Angle)*{x}+sin(Particles.Angle)*{y}'),
        Tangent=('Vector',f'cos(Particles.Angle)*{y}-sin(Particles.Angle)*{x}'))
    launch = assign(PS,
        Origin=('Vector',f"{origin}+Particles.Radial*({curve['RADIUS']:.4f}-6.+12.*Particles.Seed.z)"),
        Scatter=('Vector',f"""Particles.Radial*(430.+650.*Particles.Seed.y)
            -Particles.Tangent*(115.+380.*Particles.Seed.w)+{normal}*(65.+425.*Particles.Seed.z)"""))
    motion = assign(PU,
        Drift=('Float','max(Particles.Age-Particles.Start,0.)'),
        Bright=('Float','saturate(Particles.Drift/.01)*(1.-saturate((Particles.Drift-.024)/(.058+.125*Particles.Seed.z)))*saturate((.38-Particles.Age)/.045)'),
        Length=('Float','(7.+Particles.Seed.y*Particles.Seed.y*26.)*(.22+Particles.Bright)'))
    render = assign(PU,
        Position=('Position','Particles.Origin+Particles.Scatter*Particles.Drift*(1.-1.9*Particles.Drift)'),
        SpriteSize=('Vector2', 'float2(.44,1.34)*Particles.Length'),
        SpriteAlignment=('Vector','normalize(Particles.Scatter)'),
        Color=('LinearColor','float4(Particles.Seed.x,Particles.Seed.y,Particles.Seed.z,Particles.Bright)'))
    return work + [phase, basis, launch, motion, render]


def build(meshes, materials, folder=FX, make_stack=stack):
    group = NS.rstrip('.')
    path = folder + '/' + NAME
    system = assets['load_owned'](path)
    if not system:
        tool(group, 'CreateNiagaraSystem', assetName=NAME, assetPath=folder, templateSystem={'refPath':DEFAULT_SYSTEM})
        system = ue.load_asset(path)
    ref = {'refPath':system.get_path_name()}
    for old in tool(group, 'GetSystemSummary', system=ref)['emitters']:
        tool(group, 'RemoveEmitter', emitterRef=dict(system=ref, emitterName=old['emitterName'],rendererIndex=-1))
    layers = [('Edge',1),('Wake',1),('Ember',146)]
    work = []
    for name, count in layers:
        checked(LIB.authoring_add_emitter(system,ue.load_asset(EMPTY_EMITTER),name))
        props = dict(bLocalSpace=True, CalculateBoundsMode='Dynamic')
        if name == 'Ember':
            props['AttributesToPreserve'] = ['Particles.UniqueID']
        checked(LIB.authoring_set_emitter_data(system,name,json.dumps(props)))
        work += make_stack(name,count)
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
            configure(dict(Material=materials[name].get_path_name(), FacingMode='FaceCamera', Alignment='CustomAlignment',
                PositionBinding=bind('Particles.Position'), ColorBinding=bind('Particles.Color'),
                SpriteSizeBinding=bind('Particles.SpriteSize'), SpriteAlignmentBinding=bind('Particles.SpriteAlignment')))
    state = LIB.force_compile(system)
    if not state.native_ready or not state.system_valid:
        raise RuntimeError(LIB.read_system_compile_diagnostics(system).export_text())
    return assets['save'](system)


def author(wake_only=False):
    if wake_only:
        # 调整外焰时原样复用已验收的月牙，不重新保存刃面或共享材质。
        current = {name:assets['load_owned'](FX+'/'+name) for name in (
            'SM_BlueArc_Edge', 'M_BlueArc_Edge', 'M_BlueArc_Ember', 'SM_BlueArc_Wake', 'M_BlueArc_Wake', NAME)}
        missing = [name for name,obj in current.items() if not obj]
        if missing:
            raise RuntimeError('更新首刀外焰缺少资产 '+', '.join(missing))
        meshes = {'Edge':current['SM_BlueArc_Edge'], 'Wake':assets['surface'](True)}
        mats = {'Edge':current['M_BlueArc_Edge'], 'Wake':assets['material']('Wake'), 'Ember':current['M_BlueArc_Ember']}
        return build(meshes,mats)
    meshes = {k:assets['surface'](k=='Wake') for k in ('Edge','Wake')}
    mats = {k:assets['material'](k) for k in ('Edge','Wake')}
    # 其余五招也在使用这份火屑材质，仅在首次创建时写入。
    mats['Ember'] = assets['load_owned'](FX+'/M_BlueArc_Ember') or assets['material']('Ember')
    return build(meshes,mats)


if __name__ == '__main__':
    author()
