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

from align_pyrios_combo_light_and_impact import DIRECTORY as BLADE_LIGHT_DIRECTORY
from pyrios_blade_reach import update_slash_inputs
from pyrios_source_slashes import save_authored_material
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



# 原包只提供 Prefab 局部曲线。首刀的父变换按起刀、横扫和收弧时的亮头位置拟合。
# 依次是 UE Mesh 局部四元数 XYZW、源刀面旋转中心 cm、总位移 cm（含足底偏移）。
HOST_FIT = {
    '01_01_Trail': ((-.021021, .034576, -.297799, .953771), (0, 0, 119), (54.8, 10.85, -72.0)),
    '03_03_MeleeTrail': ((-.122415, -.146807, .055055, .980016), (-198, 87, 139), (-16, -48, -113)),
    '03_05_MeleeTrail': ((-.172245, .015750, -.008974, .984887), (29, -9, 169), (-6, -20, -135)),
    '03_09_MeleeTrail': ((-.184696, .084487, -.019615, .978961), (264, 125, 113), (-91, -251, -79)),
}


def hlsl_vector(values):
    return 'float3(' + ','.join(f'{v:.9f}' for v in values) + ')'


def rotation_matrix(q):
    length = math.sqrt(sum(v * v for v in q))
    x, y, z, w = (v / length for v in q)
    rows = (1-2*(y*y+z*z), 2*(x*y-z*w), 2*(x*z+y*w),
            2*(x*y+z*w), 1-2*(x*x+z*z), 2*(y*z-x*w),
            2*(x*z-y*w), 2*(y*z+x*w), 1-2*(x*x+y*y))
    return 'float3x3(' + ','.join(f'{v:.9f}' for v in rows) + ')'


def host_inputs(spec, stage, fit, start):
    src = {k: value for k, _, value in spec[stage]}
    affine = spec['renderer'].get('mesh_affine')
    out = {}
    if affine and start:
        for key, expr in src.items():
            if key.startswith('Particles.DynamicMaterialParameter') and expr.startswith('float4(System.Age,'):
                out[key] = expr.replace('System.Age', f'max(0.0, System.Age - {start:.9f})', 1)
    if not fit or not spec['local_space'] or spec['renderer']['kind'] != 'mesh':
        return out
    q, pivot, shift = fit
    # 从源表达式恢复父节点。挂点校正只作用于最终刀面，避免对子链重复旋转。
    for key in ('Particles.UAffine0', 'Particles.UChain2Q'):
        if key in src:
            out[key] = src[key]
    key = 'Particles.Position'
    if key in src:
        destination = [c + d for c, d in zip(pivot, shift)]
        out[key] = f'({hlsl_vector(destination)} + mul({rotation_matrix(q)}, ({src[key]}) - {hlsl_vector(pivot)}))'
    key = 'Particles.MeshOrientation'
    if key in src and not affine:
        base = '(' + src[key] + ')'
        v, w = hlsl_vector(q[:3]), q[3]
        out[key] = (f'normalize(float4({w:.9f}*{base}.xyz+{base}.w*{v}+cross({v},{base}.xyz),'
                    f'{w:.9f}*{base}.w-dot({v},{base}.xyz)))')
    return out


def apply_affine_frame(path, material, fit, completed):
    # 这类网格在材质中从原始非均匀缩放重建刀面；中心、顶点与法线须用同一父变换。
    name = material['master']
    if name in completed:
        if completed[name] != fit:
            raise ValueError('刀面校正意外共享母材质 ' + name)
        return
    master = ue.load_asset(path).get_editor_property('parent')
    if not master or master.get_name() != name:
        raise ValueError('刀面材质与原制作记录不符 ' + path)
    prefix = master.get_path_name()
    anchor = 'float3x3 FXRootInv = DFToFloat3x3(GetPrimitiveData(Parameters).WorldToLocal);'
    marker = '// PyriosBladeFrame'
    found = 0
    changed = False
    for node in ue.ObjectIterator(ue.MaterialExpressionCustom):
        if not node.get_path_name().startswith((prefix + ':', prefix + '.')):
            continue
        code = node.get_editor_property('code')
        if anchor not in code:
            continue
        lines = [line for line in code.splitlines() if marker not in line]
        basis = f'FXRoot = mul(transpose({rotation_matrix(fit[0])}), FXRoot); {marker}'
        updated = chr(10).join(lines).replace(anchor, anchor + chr(10) + basis)
        found += 1
        if updated != code:
            node.modify()
            node.set_editor_property('code', updated)
            changed = True
    if not found:
        raise ValueError('找不到刀面母材质的仿射顶点表达式 ' + prefix)
    save_authored_material(master, changed)
    completed[name] = fit


# 曲线在出刃时从原包零键起播。首刀粒子提前一个模拟步出生，
# 让第一次可绘制更新能显示右前方的入刃，随后各层一起沿原旋转轨横扫。
FIRST_SWEEP = 'Eff_Pyrois_Attack_Normal_01_01_Trail'
OPENINGS = {FIRST_SWEEP: 5 / 60,
            'Eff_Pyrois_Attack_Normal_02_01_Trail': 6 / 60}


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


def bind_first_sweep_visibility(system, ref, emitter, start, work):
    # 粒子提前出生做首次更新；所有刀面只在原曲线起播时一起显影。
    attribute = 'Emitter.FirstSweepVisible'
    changed = ensure_emitter_input(ref, emitter, attribute, 'Bool', f'System.Age >= {start - 0.0001:.9f}', work)
    resolved = emitter + '.FirstSweepVisible'
    binding = dict(RootName='FirstSweepVisible', DataSetName='FirstSweepVisible', BindingSourceMode='ExplicitEmitter',
                   ParamMapVariable={'Name': resolved}, CachedDisplayName=attribute)
    for _, index, props in renderers(system, emitter):
        if not props.get('bIsEnabled', True):
            continue
        current = props.get('RendererEnabledBinding', {}).get('paramMapVariable', {}).get('name')
        if current == resolved:
            continue
        if current not in (None, 'None'):
            raise RuntimeError('首刀绘制槽已有独立显隐条件 ' + emitter)
        result = LIB.authoring_set_renderer_data(system, emitter, index, json.dumps({'RendererEnabledBinding': binding}))
        if not result.succeeded:
            raise RuntimeError(result.error)
        changed = True
    return changed


def apply(suffixes=SLASHES):
    """读取本机导出与制作计划，只保存有差异且编译通过的生产系统。"""
    lib = read_source('materials_and_resources.json')
    scripts = {i['node']: i for i in read_source('material_animation_payloads.json')
               if i['storedParameter'] in ('_MainTex', '_AlphaFade')}
    source = {}
    for suffix in suffixes:
        name = 'Eff_Pyrois_Attack_Normal_' + suffix
        nodes = read_source('Prefabs/' + name + '.json')['nodes']
        clips = [lib[n['animation']['defaultClip']] for n in nodes if n.get('animation')]
        source[name] = ({n['path'].split('/', 2)[-1]: n for n in nodes}, clips[0] if clips else {})
    plans, _ = read_plans()
    matched = set()
    affine_masters = {}
    for path in (p for p in systems() if 'NS_Pyrios_Normal' in p):
        members = plans[path.rsplit('/', 1)[-1]]
        if not any(prefab in source for prefab, _, _ in members.values()):
            continue
        system = ue.load_asset(path)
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
            fit = HOST_FIT.get(prefab.removeprefix('Eff_Pyrois_Attack_Normal_'))
            if fit and spec['local_space'] and spec['renderer'].get('mesh_affine'):
                path_mat = spec['renderer']['material']
                apply_affine_frame(path_mat, materials[path_mat], fit, affine_masters)
            if start:
                birth = start - 1 / 60 if prefab == FIRST_SWEEP else start
                changed |= restore_burst_clock(ref, emitter, spec, birth)
            if prefab == FIRST_SWEEP and spec['local_space']:
                changed |= bind_first_sweep_visibility(system, ref, emitter, start, work)
            life = node['modules']['InitialModule']['startLifetime']
            spawn = {}
            if life['minMaxState'] == 0:
                spawn['Particles.Lifetime'] = str(life['scalar'])
            rot = rotation_expression(source[prefab][1], spec)
            if start and rot:
                rot = rot.replace('System.Age', f'max(0.0, System.Age - {start:.9f})')
            for stage, inputs in [('spawn', spawn), ('update', {})]:
                inputs.update(host_inputs(spec, stage, fit, start))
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
            # 截面受光版沿用原实例的动态参数，曲线也应绑定到它当前使用的绘制槽。
            accepted = {material, BLADE_LIGHT_DIRECTORY + '/MI_Relief_' + material.rsplit('/', 1)[-1]}
            slots = [row for row in renderers(system, emitter) if row[2].get('bIsEnabled', True)
                     and any((s.get('explicitMat') or {}).get('refPath', '').split('.')[0] in accepted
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
