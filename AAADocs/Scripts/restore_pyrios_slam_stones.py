"""@file restore_pyrios_slam_stones.py
@brief 按原 Prefab 补齐两组砸地飞石的网格和跨帧运动。
"""
import json
from pathlib import Path

import unreal as ue

from pyrios_blade_reach import NS, update_slash_inputs
from refine_pyrios_blade import assign, tool
from reimport_pyrios_fx_mesh import check
from zzz_fx_import_assets import MESH_DIR, MESH_IMPORT_SETTINGS, import_static_mesh
from zzz_mesh_fbx import build

NODES = {
    ('Eff_Pyrois_Attack_Normal_03_15_Decal', 'root/Rocl (1)'),
    ('Eff_Pyrois_Attack_Normal_03_16_Boom', 'root (1)/Root (3)/Particle System (1)/Particle_Rock0 (1)'),
}
ALT = MESH_DIR + '/Stone_04'
ALT_OBJECT = ALT + '.Stone_04'


def load_stone_variant():
    base = Path(ue.Paths.convert_relative_path_to_full(ue.Paths.project_dir())) / 'Saved/Codex/PyriosFXDetails'
    resources = json.loads((base / 'materials_and_resources.json').read_bytes())
    alternates = set()
    for prefab, path in NODES:
        nodes = json.loads((base / 'Prefabs'/(prefab+'.json')).read_bytes())['nodes']
        node, = [n for n in nodes if n['path'] == '/' + prefab + '/' + path and n['activeHierarchy']]
        renderer = node['ParticleSystemRenderer']
        slots = renderer['meshes']
        if not renderer['m_Enabled'] or set(slots) != {'m_Mesh', 'm_Mesh1'} or resources[slots['m_Mesh']]['name'] != 'Stone_03':
            raise ValueError('原飞石网格槽发生变化 ' + path)
        alternates.add(slots['m_Mesh1'])
    alternate, = alternates
    entry = resources[alternate]
    filename, = [f for f in entry['files'] if f.endswith('.json')]
    source = json.loads(Path(filename).read_bytes())
    if entry['name'] != 'Stone_04' or source['m_Name'] != entry['name']:
        raise ValueError('第二个飞石槽未解析到 Stone_04')
    exists = ue.EditorAssetLibrary.does_asset_exist(ALT)
    if not exists:
        fbx = base / 'Stone_04.fbx'
        fbx.write_text(build(source, include_tangents=True), encoding='utf8')
        import_static_mesh(ue, dict(directory=MESH_DIR, name=entry['name'], path=ALT, source=str(fbx),
            identity=dict(mesh_import_settings=MESH_IMPORT_SETTINGS, mesh_tangent_mode='PreserveSourceTangentAndBinormal')))
    mesh = ue.load_asset(ALT)
    if not isinstance(mesh, ue.StaticMesh) or check(mesh, source)['joint_mismatch']:
        raise RuntimeError('第二个飞石网格与源顶点或 UV 不符')
    if not exists and not ue.EditorAssetLibrary.save_loaded_asset(mesh, False):
        raise RuntimeError('保存飞石网格失败 ' + ALT)


def set_mesh_choice(system, emitter):
    loc = dict(system={'refPath': system.get_path_name()}, emitterName=emitter, scriptName='ParticleSpawnScript')
    stack = tool(NS + 'GetScriptStackTopology', scriptRef=loc)
    pin = 'Particles.MeshIndex'
    # 出生时等概率选一次，实体与发光两个 Pass 都读取 Niagara 内置的 MeshIndex。
    expr = '(Particles.UStable.w < 0.5 ? 0 : 1)'
    if any(i['name'] == pin for m in stack['modules'] for i in m.get('inputs', [])):
        return update_slash_inputs(tool, loc, {pin: expr})
    work = assign('ParticleSpawnScript', emitter=emitter, MeshIndex=('Int', expr))
    result = tool('GGYGOEditor.GGYGONiagaraCompileLibrary.ApplyAuthoringStackBatch', system=loc['system'], workItems=[work])
    if not result.get('bApplied'):
        raise RuntimeError('飞石网格选择接线失败 ' + str(result.get('error')))
    return True


def apply(plans, paths):
    from restore_pyrios_exported_fx import LIB, ref, renderers
    load_stone_variant()
    found = set()
    for path in paths:
        members = plans.get(path.rsplit('/', 1)[-1], {})
        for name, (prefab, spec, _) in members.items():
            key = prefab, spec['path']
            if key not in NODES:
                continue
            system = ue.load_asset(path)
            emitter = name + '_UEFX'
            # 两个更新节点先施加重力再回写限速后的速度。跨帧量要进入 Niagara 粒子数据集。
            state = LIB.authoring_get_emitter_data(system, emitter)
            if not state.succeeded:
                raise RuntimeError(state.error)
            preserve = json.loads(state.property_values)['AttributesToPreserve']
            flight = ['Particles.UEFX_BaseVelocity']
            if spec['local_space']:
                flight.append('Particles.UEFX_Displacement')
            missing = [attr for attr in flight if attr not in preserve]
            if missing:
                result = LIB.authoring_set_emitter_data(system, emitter, json.dumps({'AttributesToPreserve': preserve + missing}))
                if not result.succeeded:
                    raise RuntimeError(result.error)
            changed = set_mesh_choice(system, emitter) or bool(missing)
            for _, index, props in renderers(system, emitter):
                slots = props['Meshes']
                paths_now = [ref(s['mesh']).split('.')[0] for s in slots]
                primary = spec['renderer']['mesh']
                if paths_now == [primary, ALT]:
                    continue
                if paths_now != [primary]:
                    raise RuntimeError('飞石网格槽与原包不符 ' + emitter)
                first = slots[0]
                slot = dict(Mesh=ref(first['mesh']), Scale=first['scale'], Rotation=first['rotation'],
                            PivotOffset=first['pivotOffset'], PivotOffsetSpace=first['pivotOffsetSpace'])
                result = LIB.authoring_set_renderer_data(system, emitter, index, json.dumps({'Meshes': [slot, dict(slot, Mesh=ALT_OBJECT)]}))
                if not result.succeeded:
                    raise RuntimeError(result.error)
                changed = True
            if changed:
                state = LIB.compile_authoring_batch(system)
                if not state.native_ready or not state.system_valid:
                    raise RuntimeError(LIB.read_system_compile_diagnostics(system).export_text())
                if not ue.EditorAssetLibrary.save_loaded_asset(system, False):
                    raise RuntimeError('飞石系统保存失败 ' + path)
            found.add(key)
    if found != NODES:
        raise RuntimeError('当前三连没覆盖两组原飞石')


if __name__ == '__main__':
    from restore_pyrios_exported_fx import read_plans
    from refine_pyrios_combat import systems
    apply(read_plans()[0], systems())
