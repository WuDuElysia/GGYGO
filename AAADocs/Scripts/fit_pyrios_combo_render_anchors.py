"""从导出的 Prefab 与对应的转换计划恢复佩洛伊斯二、三段的几何输入。"""
import json
import re
import struct
import sys
from functools import lru_cache
from pathlib import Path

import unreal as ue

sys.path.insert(0, str(Path(__file__).resolve().parent))
from apply_pyrios_combo_source_curves import SOURCE, read_source
from bind_pyrios_combo_motion import particle_inputs
from pyrios_source_slashes import save_authored_material
from refine_pyrios_blade import tool
from refine_pyrios_combat import systems
from restore_pyrios_exported_fx import (
    LIB, MOUNT, SKILL, SOURCE_PROJECT, drawing_changes, emitters, read_plans, renderers, source_slots,
)
from zzz_fx_niagara_ue import NS, NiagaraBuilder

PREFIX = 'Eff_Pyrois_Attack_Normal_'
TRAILS = {'02_01_Trail', '03_03_MeleeTrail', '03_05_MeleeTrail', '03_09_MeleeTrail',
          '03_11_Trail', '03_12_Trail', '03_14_Trail'}
HITS = {'03_02_Hit', '03_07_Hit', '03_08_Hit'}
PREFABS = TRAILS | HITS | {'03_17_Flash'}
GEOMETRY = {'Particles.Position', 'Particles.Velocity', 'Particles.MeshOrientation', 'Particles.Scale',
            'Particles.UEFX_DrawSize', 'Particles.SpriteSize', 'Particles.SpriteRotation', 'Particles.USize',
            'Emitter.UEFX_ComponentPosition', 'Emitter.UEFX_ComponentOrientation', 'Emitter.UEFX_ComponentScale'}
FITTED_INPUTS = {'Particles.' + key for key in (
    'UppercutDrawPosition', 'UppercutDrawScale', 'AirLineDrawPosition', 'AirLineDrawVelocity',
    'SpaceBladeDrawScale', 'SpaceBladeDrawPosition', 'EchoDrawPosition', 'JumpFlashDrawPosition',
)} | {'System.PyriosJumpBladeOrigin'}
STAGES = (('emitter_spawn', 'EmitterSpawnScript'), ('emitter_update', 'EmitterUpdateScript'),
          ('spawn', 'ParticleSpawnScript'), ('update', 'ParticleUpdateScript'))


@lru_cache(None)
def prefab_data(prefab):
    data = read_source('Prefabs/' + prefab + '.json')
    nodes = {}
    for node in data['nodes']:
        path = node['path'].removeprefix('/' + prefab).lstrip('/')
        nodes.setdefault(path, []).append(node)
    return data, nodes


def source_node(prefab, spec):
    data, nodes = prefab_data(prefab)
    candidates = nodes[spec['path'].strip('/')]
    if len(candidates) == 1:
        node, = candidates
    else:
        # 同名 Line (2) 可能有相反的缩放，必须按原 Transform 的 GameObject 指针区分。
        key = re.search(r'_Transform_(N?\d+)(?:_|$)', spec['name'])
        if not key:
            raise ValueError('同名节点缺少 Transform ID：' + spec['name'])
        raw = SOURCE / 'Assets' / str(data['block']) / data['cab'] / 'Transform'
        file_id, go, *trs = struct.unpack_from('<iq4f3f3f', (raw / (key[1].replace('N', '-') + '.dat')).read_bytes())
        node, = [n for n in candidates if n['go'] == str(go)]
        values = [node[k][axis] for k, axes in [('rotation', 'xyzw'), ('position', 'xyz'), ('scale', 'xyz')] for axis in axes]
        if file_id != 0 or trs != values:
            raise ValueError('Transform 与导出节点不一致：' + spec['name'])
    if 'source_simulation_space' in spec:
        ps = node['emitter']
        if spec['source_simulation_space'] != {0: 'local', 1: 'world'}[ps['moveWithTransform']] or spec['source_scaling_mode'] != ps['scalingMode']:
            raise ValueError('原粒子的模拟空间或缩放模式不匹配：' + spec['name'])
    return node


@lru_cache(None)
def clip_library():
    return read_source('materials_and_resources.json')


def geometry_inputs(prefab, spec, stage):
    values = {}
    for key, _, expr in spec.get(stage, []):
        if key in GEOMETRY or key.startswith(('Particles.UAffine', 'Particles.UChain')):
            values.setdefault(key, []).append(expr)
    if stage in ('spawn', 'update'):
        _, nodes = prefab_data(prefab)
        anim = nodes[''][0].get('animation')
        if anim and anim['m_Enabled'] and anim['m_PlayAutomatically']:
            for key, expr in particle_inputs(spec, stage, clip_library()[anim['defaultClip']]).items():
                if len(values[key]) != 1:
                    raise ValueError('自动播放曲线的写入位置不唯一：' + key)
                values[key] = [expr]
    return values


def restore_modules(loc, expected, modules, stack):
    # 保持同一属性的多次有序写入，例如先算原尺寸曲线，再叠加噪声。
    found = {}
    changed = False
    for module, saved in zip(modules, stack, strict=True):
        if module['moduleName'] != saved['moduleName']:
            raise ValueError('Niagara 堆栈顺序与输入不符：' + str(loc))
        if not module.get('bIsSetParametersModule'):
            continue
        names = {v['name'] for v in module['inputs']}
        ref = dict(loc, moduleName=module['moduleName'])
        extras = names & FITTED_INPUTS
        if names and extras == names:
            tool(NS + 'RemoveModule', moduleRef=ref)
            changed = True
            continue
        for name in extras:
            tool(NS + 'RemoveSetParameterEntry', moduleRef=ref, parameterName=name)
            changed = True
        for pin in saved.get('inputs', []):
            key = pin['name']
            if key not in expected:
                continue
            index = found.get(key, 0)
            if index >= len(expected[key]):
                raise ValueError(f'{loc} 的 {key} 比原制作计划多一次写入')
            found[key] = index + 1
            expr = expected[key][index]
            if pin['value'].get('value', {}).get('hlslExpression') != expr:
                tool(NS + 'SetStackInputData', stackInputRef=dict(ref, inputNameStack=[key]),
                     inputData=NiagaraBuilder.hlsl(expr))
                changed = True
    missing = [k for k, exprs in expected.items() if found.get(k, 0) != len(exprs)]
    if missing:
        raise ValueError(f'{loc} 缺少原几何赋值：{missing}')
    return changed


def remove_system_fit(loc):
    modules = tool(NS + 'GetScriptStackTopology', scriptRef=loc)['modules']
    return restore_modules(loc, {}, modules, modules)


def restore_emitter(ref, emitter, prefab, spec):
    loc = dict(system=ref, emitterName=emitter)
    topology = tool(NS + 'GetEmitterTopology', emitterRef=loc)
    # 整个发射器只创建两次 UE 编辑视图，按引擎输出顺序划分四个脚本。
    stack = tool(NS + 'GetEmitterInputValues', emitterRef=loc)
    offset = 0
    changed = False
    for stage, name in STAGES:
        modules = topology[name[0].lower() + name[1:]]['modules']
        end = offset + len(modules)
        changed |= restore_modules(dict(loc, scriptName=name), geometry_inputs(prefab, spec, stage),
                                   modules, stack[offset:end])
        offset = end
    if offset != len(stack):
        raise ValueError('发射器存在未识别的额外脚本：' + emitter)
    return changed


def renderer_delta(original, current):
    # 原转换槽负责单位、轴向、静态网格枢轴；颜色和材质曲线仍由原招式驱动。
    fields = ('PositionBinding', 'VelocityBinding', 'ScaleBinding', 'MeshOrientationBinding', 'SpriteSizeBinding', 'Meshes')
    delta = drawing_changes({k: original[k] for k in fields if k in original},
                            {k: current[k] for k in fields if k in current}, True)
    delta.pop('bIsEnabled', None)
    params = current.get('MaterialParameters', {})
    scalars = params.get('scalarParameters', [])
    kept = [v for v in scalars if v['materialParameterName'] != 'PyriosUppercutTailTrim']
    if kept != scalars:
        delta['MaterialParameters'] = dict(params, scalarParameters=kept)
    return delta


def clear_fitted_frame(master):
    prefix = master.get_path_name()
    changed = False
    for node in ue.ObjectIterator(ue.MaterialExpressionCustom):
        if not node.get_path_name().startswith((prefix + ':', prefix + '.')):
            continue
        code = node.get_editor_property('code')
        if '// PyriosBladeFrame' in code:
            node.modify()
            node.set_editor_property('code', '\n'.join(line for line in code.splitlines() if '// PyriosBladeFrame' not in line))
            changed = True
    if changed:
        save_authored_material(master, True)


def restore_system(system, converted, plan):
    ref = {'refPath': system.get_path_name()}
    masters = set()
    selected = {name: item for name, item in plan.items() if item[0].removeprefix(PREFIX) in PREFABS}
    live = emitters(system)
    changed = False
    slot_count = 0
    for key, (prefab, spec, _) in selected.items():
        source_node(prefab, spec)
        emitter = key if key in live else key + '_UEFX'
        playing = renderers(system, emitter)
        if not any(props['bIsEnabled'] for _, _, props in playing):
            continue
        baseline = {i: (kind, props) for kind, i, props in renderers(converted, emitter)}
        for kind, i, props in playing:
            if not props['bIsEnabled']:
                continue
            source_kind, source = baseline[i]
            if kind != source_kind:
                raise RuntimeError('原绘制槽类型不一致：' + emitter)
            delta = renderer_delta(source, props)
            if delta:
                result = LIB.authoring_set_renderer_data(system, emitter, i, json.dumps(delta))
                if not result.succeeded or renderer_delta(source, json.loads(result.property_values)):
                    raise RuntimeError('绘制槽未恢复：' + emitter + ' ' + result.error)
                changed = True
            if prefab.removeprefix(PREFIX) in ('03_03_MeleeTrail', '03_05_MeleeTrail', '03_09_MeleeTrail') and spec['renderer'].get('mesh_affine'):
                masters.update(source_slots(props) | source_slots(source))
            slot_count += 1
        changed |= restore_emitter(ref, emitter, prefab, spec)
        # Toolset 的编辑视图会保留临时图，逐个发射器回收，避免大组合把整图留到下一帧。
        ue.collect_garbage()
    if any(item[0].endswith(('03_12_Trail', '03_17_Flash')) for item in selected.values()):
        for script in ('SystemSpawnScript', 'SystemUpdateScript'):
            changed |= remove_system_fit(dict(system=ref, emitterName='', scriptName=script))
    return changed, slot_count, masters


def apply(system_name=None):
    plans, _ = read_plans()
    paths = [path for path in systems() if '_Normal02_' in path or '_Normal03_' in path]
    if system_name:
        paths = [p for p in paths if p.rsplit('/', 1)[-1] == system_name]
        if len(paths) != 1:
            raise ValueError('正式普攻未引用该系统：' + system_name)
    directory = (SOURCE_PROJECT/'Content'/SKILL).as_posix() + '/'
    ue.SystemLibrary.execute_console_command(None, 'PackageName.RegisterMountPoint ' + MOUNT + ' ' + directory)
    try:
        for path in paths:
            name = path.rsplit('/', 1)[-1]
            table = plans[name]
            if not any(prefab.removeprefix(PREFIX) in PREFABS for prefab, _, _ in table.values()):
                continue
            system = ue.load_asset(path)
            converted = ue.load_asset(MOUNT + name)
            if not isinstance(system, ue.NiagaraSystem) or not isinstance(converted, ue.NiagaraSystem):
                raise RuntimeError('缺少原转换系统：' + name)
            # 独立制作实例若配置了单任务上限，就在整组同步编辑后再启动原生编译。
            paused = LIB.get_authoring_compile_task_limit() == 1 and LIB.try_set_authoring_compile_task_limit(1, 0)
            try:
                changed, slots, materials = restore_system(system, converted, table)
            finally:
                if paused and not LIB.try_set_authoring_compile_task_limit(0, 1):
                    raise RuntimeError('Niagara 编译队列未恢复')
            for master in {ue.load_asset(p).parent for p in materials}:
                clear_fitted_frame(master)
            if changed:
                state = LIB.compile_authoring_batch(system)
                if not state.native_ready or not state.system_valid:
                    raise RuntimeError(LIB.read_system_compile_diagnostics(system).export_text())
                if not ue.EditorAssetLibrary.save_loaded_asset(system, False):
                    raise RuntimeError('Niagara 系统保存失败：' + name)
            ue.log(f'[PyriosPrefab] {name}：{slots} 个启用绘制槽与原转换一致，修改={changed}')
    finally:
        ue.SystemLibrary.execute_console_command(None, 'PackageName.UnregisterMountPoint ' + MOUNT + ' ' + directory)


if __name__ == '__main__':
    apply()
