"""@file apply_pyrios_combo_source_curves.py
@brief 将普攻 Prefab 的旋转、分层寿命及材质动画写入 Pyrios 连段所用 Niagara 系统。
"""
import json
import math
import sys
from pathlib import Path

import unreal as ue

ROOT = Path(ue.Paths.convert_relative_path_to_full(ue.Paths.project_dir()))
sys.path.insert(0, str(ROOT / 'AAADocs/Scripts'))

from pyrios_blade_reach import update_slash_inputs
from refine_pyrios_blade import tool
from refine_pyrios_combat import systems
from restore_pyrios_exported_fx import emitters, read_plans, renderers
from zzz_fx_niagara import anim_curve_h, curve_h
from zzz_fx_niagara_ue import COMPILE, NS, TYPES, NiagaraBuilder

SOURCE = ROOT / 'Saved/Codex/PyriosFXDetails'
SLASHES = {'01_01_Trail', '02_01_Trail', '03_03_MeleeTrail', '03_05_MeleeTrail',
           '03_09_MeleeTrail', '03_11_Trail', '03_12_Trail', '03_14_Trail'}
LIB = ue.GGYGONiagaraCompileLibrary


def read_source(name):
    return json.loads((SOURCE / name).read_bytes())


def rotation_expression(clip, spec):
    tracks = [track for track in clip.get('m_RotationCurves', [])
              if spec['path'].startswith(track['path'] + '/')]
    if not tracks:
        return None
    if len(tracks) != 1:
        raise ValueError('刀面继承了多条旋转轨 ' + spec['path'])
    track = tracks[0]
    keys = [{'time': k['time'], **{dst: [k[src][axis] for axis in 'XYZW'] for dst, src in
             [('value', 'value'), ('in', 'inSlope'), ('out', 'outSlope')]}} for k in track['curve']['m_Curve']]
    # affine 刀面保留原来的矩阵链。两种网格都只替换层级链上的局部旋转输入。
    values = ', '.join(anim_curve_h(keys, i, 'System.Age') for i in range(4))
    expr = 'normalize(float4(' + values + '))'
    if 'project_phase' in spec:
        start = spec['project_phase']['start_seconds']
        expr = expr.replace('System.Age', f'max(0.0, System.Age - {start:.17g})')
    return expr


def script_parameters(item, spec, material, lifetime):
    keys = item['curves'][0]['keys']
    # 原脚本键为局部坐标。工程按该层原寿命播放完整区间，主纹理沿 U 平移。
    start = float(spec['delay']) + OPENINGS.get(item['node'].split('/')[1], 0.0)
    age = f'saturate((System.Age - {start:.9f}) / {lifetime:.9f})'
    sample = f'({keys[0]["time"]:.9f} + {age} * {keys[-1]["time"] - keys[0]["time"]:.9f})'
    value = curve_h({'m_Curve': keys}, sample)
    params = material['params']
    if item['storedParameter'] == '_AlphaFade':
        return '_AlphaFade', 'Emitter.BladeOpacity', 'Float', f'({params["_AlphaFade"]["value"]:.9f} * {value})'
    st = params['_MainTex_ST']['value']
    return '_MainTex_ST', 'Emitter.BladeMainTexST', 'Vector4', (
        f'float4({st[0]:.9f}, {st[1]:.9f}, {st[2]:.9f} + {value}, {st[3]:.9f})')


def ensure_emitter_input(ref, emitter, attribute, kind, expression, work):
    changed = False
    for stage in ('EmitterSpawnScript', 'EmitterUpdateScript'):
        loc = dict(system=ref, emitterName=emitter, scriptName=stage)
        stack = tool(NS + 'GetScriptStackTopology', scriptRef=loc)
        if any(any(v['name'] == attribute for v in m.get('inputs', [])) for m in stack['modules']):
            changed |= update_slash_inputs(tool, loc, {attribute: expression})
        else:
            work.append(dict(kind='Assignments', emitterName=emitter, scriptName=stage, assignments=[dict(
                name=attribute, type={'classStructOrEnum': {'refPath': TYPES[kind]}}, hlslExpression=expression)]))
            changed = True
    return changed


def bind_material(system, emitter, slot, properties, attribute, kind, parameter):
    parameters = properties['MaterialParameters']
    var = {'name': attribute, 'typeDefHandle': {'classStructOrEnum': {'refPath': TYPES[kind]}}}
    resolved = dict(var, name=attribute.replace('Emitter.', emitter + '.', 1))
    bindings = parameters['attributeBindings']
    for binding in bindings:
        if binding['materialParameterName'] == parameter:
            if binding['niagaraVariable']['name'] != attribute:
                raise RuntimeError('已有其它材质动画驱动 ' + parameter)
            return False
    bindings.append(dict(materialParameterName=parameter, niagaraVariable=var, resolvedNiagaraVariable=resolved))
    result = LIB.authoring_set_renderer_data(system, emitter, slot, json.dumps({'MaterialParameters': parameters}))
    if not result.succeeded:
        raise RuntimeError(result.error)
    return True



# 原包缺运行时调用者。以下只校正 UE 骨架挂点到原片刀面的父变换，子节点继续用原曲线。
# 64 cm 是本角色 Mesh 挂点与足底的实测差。角度沿用原片斩向标定。
HOST_FIT = {
    '01_01_Trail': ((0, 1, 0), 180),
    '03_03_MeleeTrail': ((0, 0, 1), -28),
    '03_05_MeleeTrail': ((0, 0, 1), -38),
    '03_09_MeleeTrail': ((0, 0, 1), -12),
}


def host_inputs(prefab, spec, stage):
    fit = HOST_FIT.get(prefab.removeprefix('Eff_Pyrois_Attack_Normal_'))
    if not fit or not spec['local_space'] or spec['renderer']['kind'] != 'mesh':
        return {}
    src = {k: value for k, _, value in spec[stage]}
    if 'Particles.Position' not in src:
        return {}
    axis, angle = fit
    radians = math.radians(angle) * .5
    xyz = [a * math.sin(radians) for a in axis]
    w = math.cos(radians)

    def left_multiply(q, vector):
        vec = 'float3(' + ','.join(f'{v:.12f}' for v in vector) + ')'
        return (f'float4({w:.12f}*({q}).xyz+({q}).w*{vec}+cross({vec},({q}).xyz),'
                f'{w:.12f}*({q}).w-dot({vec},({q}).xyz))')

    out = {'Particles.Position': '(' + src['Particles.Position'] + ' + float3(0,0,-64))'}
    if 'Particles.UAffine0' in src:
        key = 'Particles.UAffine0'
        out[key] = left_multiply(src[key], xyz)
    elif 'Particles.UChain2Q' in src:
        key = 'Particles.UChain2Q'
        out[key] = left_multiply(src[key], xyz)
    elif 'Particles.MeshOrientation' in src:
        key = 'Particles.MeshOrientation'
        out[key] = left_multiply(src[key], [-xyz[0], xyz[2], xyz[1]])
    return out


# 头两段普攻由同一个系统承载多个 Prefab。制作记录中的起刀点相对 Montage，
# 原包 burst 的时间则相对 Prefab 激活。发射窗口和粒子出生必须使用同一个时钟。
OPENINGS = {'Eff_Pyrois_Attack_Normal_01_01_Trail': .083,
            'Eff_Pyrois_Attack_Normal_02_01_Trail': .133}


def restore_burst_clock(ref, emitter, spec, start):
    if spec['bursts'] != [[0, 1]] or spec['rate'] or spec['loop']:
        raise ValueError('未识别的普攻单次发射 ' + emitter)
    loc = dict(system=ref, emitterName=emitter, scriptName='EmitterUpdateScript')
    changed = False
    for mod, targets in (
            ('EmitterState', [('UseLoopDelay', 'Bool', True), ('Loop Delay', 'Float', start + spec['delay'])]),
            ('SpawnBurst_Instantaneous', [('Spawn Time', 'Float', 0.0)])):
        module = dict(loc, moduleName=mod)
        for name, kind, desired in targets:
            inputs = tool(NS + 'GetModuleInputValues', moduleRef=module)['inputs']
            actual = next(v for v in inputs if v['name'] == name)['value']['value']['value']
            if kind == 'Bool':
                actual = bool(actual)
            if abs(actual - desired) <= 1e-6:
                continue
            tool(NS + 'SetStackInputData', stackInputRef=dict(module, inputNameStack=[name]),
                 inputData=NiagaraBuilder.num(kind, int(desired) if kind == 'Bool' else desired))
            changed = True
    return changed


def apply():
    """读取本机导出与制作计划，只保存有差异且编译通过的生产系统。"""
    lib = read_source('materials_and_resources.json')
    scripts = {i['node']: i for i in read_source('material_animation_payloads.json')
               if i['storedParameter'] in ('_MainTex', '_AlphaFade')}
    source = {}
    for suffix in SLASHES:
        name = 'Eff_Pyrois_Attack_Normal_' + suffix
        nodes = read_source('Prefabs/' + name + '.json')['nodes']
        clips = [lib[n['animation']['defaultClip']] for n in nodes if n.get('animation')]
        source[name] = ({n['path'].split('/', 2)[-1]: n for n in nodes}, clips[0] if clips else {})
    plans, _ = read_plans()
    matched = set()
    for path in (p for p in systems() if 'NS_Pyrios_Normal' in p):
        system = ue.load_asset(path)
        members = plans[system.get_name()]
        ref = {'refPath': system.get_path_name()}
        work, verify = [], []
        changed = False
        for emitter in sorted(emitters(system)):
            member = members.get(emitter, members.get(emitter.removesuffix('_UEFX')))
            if not member or member[0] not in source:
                continue
            prefab, spec, materials = member
            if spec['renderer']['kind'] not in ('mesh', 'billboard', 'sprite', 'mesh_affine'):
                continue
            node = source[prefab][0].get(spec['path'])
            if not node or not node['activeHierarchy'] or not node.get('ParticleSystemRenderer', {}).get('m_Enabled'):
                continue
            start = OPENINGS.get(prefab, 0.0)
            if start:
                changed |= restore_burst_clock(ref, emitter, spec, start)
            life = node['modules']['InitialModule']['startLifetime']
            spawn = {}
            if life['minMaxState'] == 0:
                spawn['Particles.Lifetime'] = str(life['scalar'])
            rot = rotation_expression(source[prefab][1], spec)
            if start and rot:
                rot = rot.replace('System.Age', f'max(0.0, System.Age - {start:.9f})')
            for stage, inputs in [('spawn', spawn), ('update', {})]:
                inputs.update(host_inputs(prefab, spec, stage))
                if rot:
                    pins = [n for n, t, code in spec[stage] if t == 'Quat' and 'System.Age' in code
                            and code.startswith('normalize(float4(')]
                    if len(pins) == 1:
                        inputs[pins[0]] = rot
                    elif pins or spec['local_space'] and stage == 'update':
                        raise ValueError(f'{emitter} 的局部旋转输入与原层级不符')
                if inputs:
                    loc = dict(system=ref, emitterName=emitter, scriptName='Particle'+stage.title()+'Script')
                    changed |= update_slash_inputs(tool, loc, inputs)
            matched.add(prefab)
            item = scripts.get(node['path'])
            if not item:
                continue
            material = spec['renderer']['material']
            if life['minMaxState'] != 0:
                raise ValueError('材质脚本缺少单一生存期 ' + emitter)
            parameter, attr, kind, expr = script_parameters(item, spec, materials[material], life['scalar'])
            changed |= ensure_emitter_input(ref, emitter, attr, kind, expr, work)
            slots = [row for row in renderers(system, emitter) if row[2].get('bIsEnabled', True)
                     and any((s.get('explicitMat') or {}).get('refPath', '').split('.')[0] == material
                             for s in row[2].get('OverrideMaterials', []))]
            if not slots:
                raise ValueError('找不到原网格材质绘制槽 ' + emitter)
            for _, index, props in slots:
                changed |= bind_material(system, emitter, index, props, attr, kind, parameter)
                verify.append((emitter, index, parameter, attr))
        if work:
            result = tool(COMPILE + 'ApplyAuthoringStackBatch', system=ref, workItems=work)
            if not result.get('bApplied'):
                raise RuntimeError(str(result.get('error')))
        if changed:
            state = LIB.compile_authoring_batch(system)
            if not state.native_ready or not state.system_valid:
                raise RuntimeError(LIB.read_system_compile_diagnostics(system).export_text())
            for emitter, index, param, attr in verify:
                props = renderers(system, emitter)[index][2]
                if not any(b['materialParameterName'] == param and b['resolvedNiagaraVariable']['name']
                           == attr.replace('Emitter.', emitter + '.', 1) for b in props['MaterialParameters']['attributeBindings']):
                    raise RuntimeError('编译后材质绑定丢失 ' + emitter)
            if not ue.EditorAssetLibrary.save_loaded_asset(system, False):
                raise RuntimeError('Niagara 保存失败 ' + path)
        ue.log(f'[PyriosCurve] {system.get_name()} 材质轨 {len(verify)}，写入 {changed}')
    if matched != set(source):
        raise RuntimeError('未接入的原刀面 ' + str(set(source) - matched))



if __name__ == '__main__':
    apply()
