"""按原片触地姿态校准二段地面层，清理实打隔离确认的二、三段额外绘制。"""
import json

import unreal as ue

from configure_pyrios_normal03_phases import STAGES, emitter_changes, expression, number
from refine_pyrios_blade import tool
from refine_pyrios_combat import systems
from restore_pyrios_exported_fx import LIB, UNMATCHED_COMBO_LAYERS, emitters, read_plans, renderers
from zzz_fx_niagara_ue import NS

GROUND = 'Eff_Pyrois_Attack_Normal_02_04_Decal'
CONTACT = 'User.Normal02_GroundContactSeconds'
# 原片起步时无地面爆闪，上挑前剑刃触地时才出现。宿主时点按姿态拟合。
CONTACT_SECONDS = 0.10


# 原地面组的根在角色前方 2.01 米。按上挑擦地处拟合宿主，源节点之间的距离保持不变。
GROUND_OWNER = 'Engine.Owner.Position'
LOCAL_SHIFT = 'float3(0.0, -120.0 * Engine.Owner.Scale.y, 0.0)'
CONTACT_ORIGIN = ('(' + GROUND_OWNER + ' + ' + LOCAL_SHIFT + ' + 2.0 * cross(Engine.Owner.Rotation.xyz, '
                  'cross(Engine.Owner.Rotation.xyz, ' + LOCAL_SHIFT + ') + Engine.Owner.Rotation.w * '
                  + LOCAL_SHIFT + '))')
FLARE_SIZE = {'root/Hit_Glow02_di': 'float3(0.65, 0.65, 1.0)',
              'root/Hit_Glow02_di/Hit_Glow02_di (1)': 'float3(0.65, 0.38, 1.0)'}


def fit_contact_draw(emitter, stacks, spec):
    if spec['local_space']:
        raise ValueError('上挑地面层需要世界空间 ' + spec['path'])
    changed = False
    for stage, modules in stacks.items():
        for module in modules:
            for item in module['inputs']:
                value = item['value'].get('value', {}).get('hlslExpression')
                if not value:
                    continue
                fitted = value
                if GROUND_OWNER in value and CONTACT_ORIGIN not in value:
                    fitted = value.replace(GROUND_OWNER, CONTACT_ORIGIN)
                if item['name'] == 'Particles.UStartSize' and spec['path'] in FLARE_SIZE:
                    original = next(expr for key, _, expr in spec['spawn'] if key == item['name'])
                    fitted = '(' + original + ' * ' + FLARE_SIZE[spec['path']] + ')'
                if fitted != value:
                    ref = dict(emitter, scriptName=stage, moduleName=module['moduleName'], inputNameStack=[item['name']])
                    data = expression(fitted)
                    if tool(NS + 'SetStackInputData', stackInputRef=ref, inputData=data) != data:
                        raise RuntimeError('地面挂点写后读回不符 ' + spec['path'])
                    changed = True
    return changed


def set_contact_clock(ref, name, spec):
    emitter = dict(system=ref, emitterName=name, rendererIndex=-1)
    stacks = {stage: tool(NS + 'GetScriptStackInputValues', scriptRef=dict(
        emitter, scriptName=stage, moduleName='', inputNameStack=[])) for stage in STAGES}
    edits = emitter_changes(emitter, stacks, None, spec, parameter=CONTACT)
    for edit in edits:
        stored = tool(NS + 'SetStackInputData', stackInputRef=edit['ref'], inputData=edit['after'])
        if stored != edit['after']:
            raise RuntimeError('地面层时钟写后读回不符 ' + name)
    if edits:
        stacks = {stage: tool(NS + 'GetScriptStackInputValues', scriptRef=dict(
            emitter, scriptName=stage, moduleName='', inputNameStack=[])) for stage in STAGES}
    return fit_contact_draw(emitter, stacks, spec) or bool(edits)


def apply():
    plans, _ = read_plans()
    found = set()
    selected_ground = set()
    for path in systems():
        if 'NS_Pyrios_Normal02' not in path and 'NS_Pyrios_Normal03' not in path:
            continue
        table = plans[path.rsplit('/', 1)[-1]]
        members = {name: (prefab, spec) for name, (prefab, spec, _) in table.items()
                   if prefab == GROUND or spec['path'] in UNMATCHED_COMBO_LAYERS.get(prefab, ())}
        if not members:
            continue
        system = ue.load_asset(path)
        ref = {'refPath': system.get_path_name()}
        changed = False
        if any(prefab == GROUND for prefab, _ in members.values()):
            variables = tool(NS + 'GetUserVariables', system=ref)['userVariables']
            existing = next((v for v in variables if v['name'] == CONTACT), None)
            if existing is None or abs(existing['defaultValue']['value']['value'] - CONTACT_SECONDS) > 1e-6:
                variable = dict(name=CONTACT, type={'classStructOrEnum': {'refPath': '/Script/Niagara.NiagaraFloat'}},
                                defaultValue=number('Float', CONTACT_SECONDS), description='上挑触地时点（秒）')
                tool(NS + 'AddUserVariables', system=ref, variablesToAdd=[variable])
                changed = True
        for name in sorted(emitters(system)):
            member = members.get(name.removesuffix('_UEFX'))
            if not member:
                continue
            prefab, spec = member
            if prefab == GROUND:
                changed |= set_contact_clock(ref, name, spec)
                selected_ground.add(spec['path'])
            if spec['path'] in UNMATCHED_COMBO_LAYERS.get(prefab, ()):
                draws = renderers(system, name)
                if not draws:
                    raise RuntimeError('缺少待核绘制槽 ' + name)
                for _, index, props in draws:
                    if props.get('bIsEnabled', True):
                        result = LIB.authoring_set_renderer_data(system, name, index, json.dumps({'bIsEnabled': False}))
                        if not result.succeeded:
                            raise RuntimeError(result.error)
                        changed = True
                found.add((prefab, spec['path']))
        if changed:
            state = LIB.compile_authoring_batch(system)
            if not state.native_ready or not state.system_valid:
                raise RuntimeError(LIB.read_system_compile_diagnostics(system).export_text())
            if not ue.EditorAssetLibrary.save_loaded_asset(system, False):
                raise RuntimeError('保存失败 ' + path)
            ue.log('普攻绘制校准已保存 ' + path)
    expected = {(p, leaf) for p, leaves in UNMATCHED_COMBO_LAYERS.items() for leaf in leaves}
    if expected != found or len(selected_ground) != 11:
        raise RuntimeError('未覆盖约定的源节点 ' + str(expected - found))
