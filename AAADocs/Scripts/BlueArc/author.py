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

    # 角度与弧面相同，余火从已经扫过的区域向上飞散。
    curve = assets['arc']
    start = math.radians(curve['START'])
    span = math.radians(curve['SPAN'])
    birth = curve['ramp']('Particles.Seed.x', True)
    phase = assign(PU, Angle=('Float',f'{start:.7f}+{span:.7f}*Particles.Seed.x'),
        Elapsed=('Float',f'Particles.Age-{birth}-.017*Particles.Seed.w'),
        Drift=('Float','max(Particles.Elapsed,0.)'))
    motion = assign(PU, Radius=('Float',f"{curve['RADIUS']:.4f}-34.*Particles.Seed.z+Particles.Drift*(Particles.Seed.y*294.-120.)"),
        Phi=('Float','Particles.Angle+Particles.Drift*(1.+Particles.Seed.w*3.)'),
        Bright=('Float','saturate(Particles.Elapsed/.016)*(1.-saturate((Particles.Elapsed-.035)/(.065+.14*Particles.Seed.z)))'),
        Length=('Float','(5.+Particles.Seed.y*Particles.Seed.y*19.)*(.22+Particles.Bright)'),
        XArc=('Float','Particles.Radius*cos(Particles.Phi)'),
        YArc=('Float','Particles.Radius*sin(Particles.Phi)'))
    render = assign(PU, Position=('Position',curve['ember_position']()),
        SpriteSize=('Vector2', 'float2(.52,1.25)*Particles.Length'),
        SpriteRotation=('Float','(Particles.Seed.z-.5)*105.+Particles.Drift*135.'),
        Color=('LinearColor','float4(Particles.Seed.x,Particles.Seed.y,Particles.Seed.z,Particles.Bright)'))
    return work + [phase, motion, render]


def build(meshes, materials):
    group = NS.rstrip('.')
    path = FX + '/' + NAME
    system = assets['load_owned'](path)
    if not system:
        tool(group, 'CreateNiagaraSystem', assetName=NAME, assetPath=FX, templateSystem={'refPath':DEFAULT_SYSTEM})
        system = ue.load_asset(path)
    ref = {'refPath':system.get_path_name()}
    for old in tool(group, 'GetSystemSummary', system=ref)['emitters']:
        tool(group, 'RemoveEmitter', emitterRef=dict(system=ref, emitterName=old['emitterName'],rendererIndex=-1))
    layers = [('Edge',1),('Wake',1),('Ember',105)]
    work = []
    for name, count in layers:
        checked(LIB.authoring_add_emitter(system,ue.load_asset(EMPTY_EMITTER),name))
        props = dict(bLocalSpace=True, CalculateBoundsMode='Dynamic')
        if name == 'Ember':
            props['AttributesToPreserve'] = ['Particles.UniqueID']
        checked(LIB.authoring_set_emitter_data(system,name,json.dumps(props)))
        work += stack(name,count)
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


def author():
    meshes = {k:assets['surface'](k=='Wake') for k in ('Edge','Wake')}
    mats = {k:assets['material'](k) for k in ('Edge','Wake')}
    # 其余五招也在使用这份火屑材质，仅在首次创建时写入。
    mats['Ember'] = assets['load_owned'](FX+'/M_BlueArc_Ember') or assets['material']('Ember')
    return build(meshes,mats)


if __name__ == '__main__':
    author()
