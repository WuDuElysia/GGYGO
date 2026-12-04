"""从佩洛伊斯 Normal03 的落剑与触地 Prefab 恢复正式材质、原 HDR 色和拖痕曲线。"""
import json
from pathlib import Path
import sys

import unreal as ue

sys.path.insert(0, str(Path(__file__).resolve().parent))
from align_pyrios_combo_light_and_impact import GROUND_CRACKS, align_ground, restore_source_surface
from apply_pyrios_combo_source_curves import read_source, script_parameters
from bind_pyrios_combo_motion import IMPACT, apply as bind_motion, attr_name, bind_clock, particle_inputs, source_tracks
from pyrios_blade_reach import update_slash_inputs
from refine_pyrios_blade import tool
from zzz_fx_niagara_ue import NS, NiagaraBuilder
from refine_pyrios_combat import systems
from restore_pyrios_exported_fx import LIB, SLAM_PHASES, emitters, original_tint_delta, read_plans, renderers, restore_landing_glow, source_slots

TRAIL = 'Eff_Pyrois_Attack_Normal_03_14_Trail'
TARGETS = {TRAIL: {'root/Trail/rot/' + leaf for leaf in ('HighLight', 'light_edge', 'bloom', 'Shining')},
           IMPACT: {'root (1)/Root (3)/floor_Lightning'}}


def align_emission(ref, emitter, spec):
    loc = dict(system=ref, emitterName=emitter, scriptName='EmitterUpdateScript', moduleName='EmitterState')
    values = {p['name']: p['value']['value'] for p in tool(NS+'GetModuleInputValues', moduleRef=loc)['inputs']
              if p['name'] in ('UseLoopDelay', 'Loop Delay')}
    if not values['UseLoopDelay']['value']:
        raise RuntimeError('原发射器未使用循环延时 ' + emitter)
    if abs(values['Loop Delay']['value'] - spec['delay']) < 1e-6:
        return False
    tool(NS+'SetStackInputData', stackInputRef=dict(loc, inputNameStack=['Loop Delay']),
         inputData=NiagaraBuilder.num('Float', spec['delay']))
    return True


def align_trail(ref, emitter, spec, materials, node, clip, scripts):
    changed = False
    for stage, name in (('spawn', 'ParticleSpawnScript'), ('update', 'ParticleUpdateScript')):
        # 仿射网格在顶点材质读取局部片段时间，其余网格直接采样共享四元数曲线。
        pins = {pin: expr for pin, _, expr in spec[stage] if 'System.Age - ' in expr}
        pins.update(particle_inputs(spec, stage, clip))
        if pins:
            changed |= update_slash_inputs(tool, dict(system=ref, emitterName=emitter, scriptName=name), pins)
    item = scripts.get(node['path'])
    if item:
        life = node['modules']['InitialModule']['startLifetime']
        if life['minMaxState'] != 0:
            raise ValueError('落剑材质曲线需要原固定寿命')
        _, attr, _, expr = script_parameters(item, spec, materials[spec['renderer']['material']], life['scalar'])
        for stage in ('EmitterSpawnScript', 'EmitterUpdateScript'):
            changed |= update_slash_inputs(tool, dict(system=ref, emitterName=emitter, scriptName=stage), {attr: expr})
    return changed


def apply():
    plans, _ = read_plans()
    resources = read_source('materials_and_resources.json')
    nodes = {}
    for prefab, paths in TARGETS.items():
        for node in read_source('Prefabs/' + prefab + '.json')['nodes']:
            path = node['path'].removeprefix('/' + prefab + '/')
            if path in paths and node['activeHierarchy'] and node['ParticleSystemRenderer']['m_Enabled']:
                nodes[prefab, path] = node
    expected = {(prefab, path) for prefab, paths in TARGETS.items() for path in paths}
    if nodes.keys() != expected:
        raise RuntimeError('缺少启用的原绘制节点 ' + str(expected - nodes.keys()))
    clip, curves = source_tracks(False)[TRAIL]
    trail_nodes = {n['path']: n for n in read_source('Prefabs/' + TRAIL + '.json')['nodes']}
    scripts = {s['node']: s for s in read_source('material_animation_payloads.json')
               if s['storedParameter'] in ('_MainTex', '_AlphaFade')}
    found = set()
    ground_systems = set()
    for system_path in systems():
        name = system_path.rsplit('/', 1)[-1]
        members = plans.get(name, {})
        targets = {key: row for key, row in members.items() if row[0] in SLAM_PHASES}
        if not targets:
            continue
        system = ue.load_asset(system_path)
        ref = {'refPath': system.get_path_name()}
        changed = False
        trail_start = None
        handled = set()
        for emitter in emitters(system):
            row = targets.get(emitter.removesuffix('_UEFX'))
            if not row:
                continue
            prefab, spec, materials = row
            handled.add(emitter.removesuffix('_UEFX'))
            changed |= align_emission(ref, emitter, spec)
            if prefab == TRAIL:
                node = trail_nodes['/' + prefab + '/' + spec['path']]
                changed |= align_trail(ref, emitter, spec, materials, node, clip, scripts)
                trail_start = spec['project_phase']['start_seconds']
            key = prefab, spec['path']
            if key in GROUND_CRACKS:
                changed |= align_ground(ref, emitter, spec)
            if key not in nodes:
                continue
            original = spec['renderer']['material']
            (index, props), = [(i, v) for _, i, v in renderers(system, emitter) if v['bIsEnabled']]
            if prefab == TRAIL:
                changed |= restore_source_surface(system, emitter, index, props, original)
                props = dict((i, v) for _, i, v in renderers(system, emitter))[index]
            else:
                ground_systems.add(name)
            if source_slots(props) != {original}:
                raise RuntimeError('材质与制作计划不符 ' + emitter)
            delta = original_tint_delta(props, materials[original], nodes[key], resources)
            if delta:
                result = LIB.authoring_set_renderer_data(system, emitter, index, json.dumps(delta))
                if not result.succeeded:
                    raise RuntimeError(result.error)
                changed = True
            found.add(key)
        if handled != targets.keys():
            raise RuntimeError('发射器未接回招式触发 ' + str(targets.keys()-handled))
        if trail_start is not None:
            changed |= bind_clock(ref, {attr_name(clip, prop): (asset, trail_start) for (_, prop), asset in curves.items()})
        if changed:
            state = LIB.compile_authoring_batch(system)
            if not state.system_valid or not state.native_ready:
                raise RuntimeError(LIB.read_system_compile_diagnostics(system).export_text())
            if not ue.EditorAssetLibrary.save_loaded_asset(system, False):
                raise RuntimeError('保存失败 ' + name)
        ue.log('[SlamSource] ' + name + ' 原发射器时序与绘制槽已核对')
        del system
        ue.collect_garbage()
    if found != expected or not ground_systems:
        raise RuntimeError('生产系统缺少落剑或触地节点 ' + str(expected - found))
    restore_landing_glow(plans)
    for name in sorted(ground_systems):
        bind_motion(ground_only={IMPACT}, system_name=name)


if __name__ == '__main__':
    apply()
