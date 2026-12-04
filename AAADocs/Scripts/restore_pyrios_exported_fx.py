"""从 ZZZ 导出的制作计划恢复正式 Niagara 的原绘制槽。仅写 Pyrios 当前工程，转换基线只读。"""
import gzip
import json
import math
import os
import re
from pathlib import Path

import unreal as ue

from zzz_fx_niagara_ue import NiagaraBuilder


SOURCE_PROJECT = Path(os.environ.get('GGYGO_FX_SOURCE_PROJECT', 'F:/ue_project/GGYGO'))
SKILL = 'Characters/Player/Pyrios/FX/Skill'
MOUNT = '/PyriosSourceBaseline/'
LIB = ue.GGYGONiagaraCompileLibrary
OVERLAYS = {'Pyrios_OpeningCrescent', 'Pyrios_UppercutArc', 'Pyrios_FinalSweep', 'Pyrios_AftercutMarks'}
GROUND_DECAL = 'M15_root_decal__1__UEFX'


# 这些层在 UE 中形成独立烟团，原片对应姿态只见刀焰和落斩亮纹。按 Prefab 路径排除，避免误伤同材质的刀焰。
UNUSED_COMBO_SMOKE = {
    'Eff_Pyrois_Attack_Normal_01_01_Trail': {'Smoke_Cone01 (2)'},
    'Eff_Pyrois_Attack_Normal_02_01_Trail': {'Smoke_Cone01 (2)'},
    'Eff_Pyrois_Attack_Normal_02_04_Decal': {'root/smoke (2)'},
    'Eff_Pyrois_Attack_Normal_03_10_Dust': {'root/smoke (2)', 'root/ConeSmoke_UVmove (8)'},
    'Eff_Pyrois_Attack_Normal_03_15_Decal': {'root/smoke (2)'},
    'Eff_Pyrois_Attack_Normal_03_16_Boom': {'root (1)/Smoke_1'},
    'Eff_Pyrois_Attack_Normal_03_18_Flash': {'Smoke_1'},
}


# 原 Prefab 的代理没有静态网格。转换器给拖尾本体和代理分别生成了同一套推定圆弧。
# 第三段的额外实体剑、黑色气带已在打靶中分组隔离，组内的残影、刀刃和辉光各自保留。
UNMATCHED_COMBO_LAYERS = {
    'Eff_Pyrois_Attack_Normal_02_03_Burst': {'X-WeaponTrailCustom', 'X-WeaponTrailCustom/XWeaponTrailProxy'},
    'Eff_Pyrois_Attack_Normal_02_04_Decal': {'root/An_Smoke_Ground (7)', 'root/Trail_Fire_02 (5)'},
    'Eff_Pyrois_Attack_Normal_03_01_weapon': {'root/Eff_Others_XL_172'},
    'Eff_Pyrois_Attack_Normal_03_04_Aura': {
        'root/Particle System (1)', 'root/Particle System (2)', 'root/Smoke_side', 'root/smokering'},
}


# UE 普攻第三段的实际蒙皮剑尖在 0.833 秒离地约 63 厘米，0.850 秒降到约 5.6 厘米。
# 调整宿主触发相位；各原粒子的相对延时、运动轨与寿命独立保留。
SLAM_PHASES = {
    'Eff_Pyrois_Attack_Normal_03_14_Trail': 47 / 60,
    'Eff_Pyrois_Attack_Normal_03_15_Decal': 50 / 60,
    'Eff_Pyrois_Attack_Normal_03_16_Boom': 50 / 60,
    'Eff_Pyrois_Attack_Normal_03_18_Flash': 50 / 60,
}


def align_slam_phase(spec):
    target = SLAM_PHASES.get(spec.get('source_prefab'))
    if target is None:
        return
    phase = spec['project_phase']
    if phase['configuration_mode'] != 'ProjectConfigured':
        raise ValueError('宿主相位已有新来源，需要核对 ' + spec['source_prefab'])
    start = phase['start_seconds']
    phase['start_seconds'] = target
    spec['delay'] += target - start
    # 原矩阵和材质参数中内联的片段时钟也要跟随此次触发，绝对场景时钟不变。
    def shift(match):
        value = float(match[1])
        return f'System.Age - {target:.17g}' if math.isclose(value, start, abs_tol=1e-8) else match[0]
    for stage in ('spawn', 'update', 'emitter_spawn', 'emitter_update'):
        for pin in spec.get(stage, []):
            pin[2] = re.sub(r'System\.Age - ([0-9.]+(?:[eE][-+]?[0-9]+)?)', shift, pin[2])


def read_plans():
    sources = SOURCE_PROJECT / 'Saved/Codex'
    actions = sources / 'FXProduction_20261026_R1/Preparation_20261028_R14/preparation.json.gz'
    with gzip.open(actions, 'rt', encoding='utf8') as stream:
        members = json.load(stream)['actions']
    hidden = {}
    plans = {}
    for action, data in members.items():
        for index, (prefab, member) in enumerate(data['members'].items()):
            activation = member.get('source_activation') or {}
            for node in activation.get('nodes', []):
                hidden.setdefault(prefab, set()).add(node['node'])
            if action in ('Normal01', 'Normal02', 'Rush'):
                system = data['plan_identity']['system'].rsplit('/', 1)[-1]
                plan = member['plan']
                for spec in plan['specs']:
                    plans.setdefault(system, {})[f'M{index:02d}_'+spec['name']] = (prefab, spec, plan['materials'])
    phase_dir = sources / 'PyriosActionFX_20261111/AttackPhasePreparation_20261112'
    for file in phase_dir.glob('NS_*.json'):
        plan = json.loads(file.read_bytes())
        for spec in plan['specs']:
            align_slam_phase(spec)
        plans[file.stem] = {
            spec['name']: (spec.get('source_prefab', plan['name']), spec, plan['materials'])
            for spec in plan['specs']}
    golden = sources/'PyriosActionFX_20261111/ReverseSource/ExSpecialGoldenTyped/Preparation/preflight.json'
    plan = json.loads(golden.read_bytes())
    plans[plan['system'].rsplit('/', 1)[-1]] = {
        spec['name']: (plan['name'], spec, plan['materials']) for spec in plan['specs']}
    return plans, hidden


def ref(value):
    return value.get('refPath') if isinstance(value, dict) else None


def renderers(system, emitter):
    ids = LIB.authoring_get_renderer_identities(system, emitter)
    if not ids.succeeded:
        raise RuntimeError(ids.error)
    rows = []
    for entry in ids.renderers:
        data = LIB.authoring_get_renderer_data(system, emitter, entry.renderer_index)
        if not data.succeeded:
            raise RuntimeError(data.error)
        rows.append((entry.renderer_class, entry.renderer_index, json.loads(data.property_values)))
    return rows


def emitters(system):
    summary = LIB.authoring_get_system_summary(system)
    if not summary.succeeded:
        raise RuntimeError(summary.error)
    return {row.emitter_name for row in summary.emitters}


def source_slots(props):
    slots = [ref(slot.get('explicitMat')) for slot in props.get('OverrideMaterials', [])]
    if ref(props.get('Material')):
        slots.append(ref(props['Material']))
    return {path.split('.')[0] for path in slots if path}


def check_material(material, plan):
    instance = ue.load_asset(material)
    if not isinstance(instance, ue.MaterialInstanceConstant):
        raise RuntimeError('找不到导出材质实例 '+material)
    parent = instance.get_editor_property('parent')
    if not parent or parent.get_name() != plan['master']:
        raise RuntimeError(f'{material} 的母材质与转换计划不符，应为 {plan["master"]}')
    library = ue.MaterialEditingLibrary
    for name, parameter in plan['params'].items():
        if parameter['dim'] == 1:
            values = [library.get_material_instance_scalar_parameter_value(instance, name)]
            expected = [parameter['value']]
        else:
            color = library.get_material_instance_vector_parameter_value(instance, name)
            values = [color.r, color.g, color.b, color.a]
            expected = list(parameter['value']) + [0.] * (4 - parameter['dim'])
        if any(not math.isclose(a, b, rel_tol=1e-5, abs_tol=1e-5) for a, b in zip(values, expected)):
            raise RuntimeError(f'{material} 的 {name} 与源值不符：{values}，应为 {expected}')
    for parameter, path in plan['textures'].items():
        texture = ue.MaterialEditingLibrary.get_material_instance_texture_parameter_value(instance, parameter)
        if not texture or texture.get_path_name().split('.')[0] != path:
            raise RuntimeError(f'{material} 的原纹理槽 {parameter} 与导出计划不符，应为 {path}')


def drawing_changes(source, current, enabled):
    delta = {}
    if current.get('bIsEnabled', True) != enabled:
        delta['bIsEnabled'] = enabled
    for key in ('Material', 'OverrideMaterials'):
        if current.get(key) == source.get(key):
            continue
        if key == 'Material':
            delta[key] = ref(source[key])
        else:
            delta['bOverrideMaterials'] = source['bOverrideMaterials']
            slots = []
            for slot in source[key]:
                item = dict(ExplicitMat=ref(slot['explicitMat']))
                name = slot.get('userParamBinding', {}).get('parameter', {}).get('name')
                if name and name != 'None':
                    item['UserParamBinding'] = {'Parameter': {'Name': name}}
                slots.append(item)
            delta[key] = slots
    for key, binding in source.items():
        if key.endswith('Binding') and isinstance(binding, dict) and 'paramMapVariable' in binding:
            attribute = binding['paramMapVariable']['name']
            if current[key]['paramMapVariable']['name'] != attribute:
                if not attribute.startswith('Particles.'):
                    raise RuntimeError('未知的绘制属性 '+attribute)
                delta[key] = NiagaraBuilder.attribute_binding(attribute)
    # 保留 5.9 的网格绑定类型，只还原静态展开、枢轴与旋转。
    old_meshes, meshes = source.get('Meshes', []), current.get('Meshes', [])
    if len(old_meshes) != len(meshes):
        raise RuntimeError('刀面网格槽数量变化')
    if any(ref(src['mesh']) != ref(cur['mesh']) for src, cur in zip(old_meshes, meshes)):
        raise RuntimeError('同槽网格与原导出不符')
    fields = ('scale', 'rotation', 'pivotOffset', 'pivotOffsetSpace')
    if any(any(src[k] != cur[k] for k in fields) for src, cur in zip(old_meshes, meshes)):
        delta['Meshes'] = []
        for src in old_meshes:
            delta['Meshes'].append(dict(Mesh=ref(src['mesh']), Scale=src['scale'], Rotation=src['rotation'],
                                        PivotOffset=src['pivotOffset'], PivotOffsetSpace=src['pivotOffsetSpace']))
    return delta


# 仅放大原发射器的 RGB，保留 Alpha、纹理、溶解以及按寿命衰减的曲线。
NORMAL_FX = 'Eff_Pyrois_Attack_Normal_'
BLOOM_GAINS = {
    (NORMAL_FX+'01_01_Trail', 'root/Trail/rot/bloom'): 3.0,
    (NORMAL_FX+'02_01_Trail', 'root/Trail/rot/bloom'): 3.0,
    (NORMAL_FX+'03_03_MeleeTrail', 'root/andi_main/bloom'): 5.0,
    (NORMAL_FX+'03_05_MeleeTrail', 'root/Trail/rot/bloom'): 5.0,
    (NORMAL_FX+'03_09_MeleeTrail', 'root/andi_main/bloom'): 5.0,
    (NORMAL_FX+'03_12_Trail', 'root/Trail/rot/bloom'): 3.0,
    (NORMAL_FX+'03_14_Trail', 'root/Trail/rot/bloom'): 3.0,
    (NORMAL_FX+'03_16_Boom', 'root (1)/Root (3)/floor_Lightning'): 5.0,
}


def original_tint_delta(current, material_plan, node, resources, *, gain=None):
    material_id, = node['ParticleSystemRenderer']['materials']
    source = resources[material_id]
    if source['name'] != material_plan['material']:
        raise ValueError('原粒子与 UE 材质不匹配 ' + node['path'])
    name = '_MultiplyParticleColor'
    color = source['colors'][name]
    if gain is None:
        prefab, path = node['path'].lstrip('/').split('/', 1)
        gain = BLOOM_GAINS.get((prefab, path), 1.0)
    color = {axis: value if axis == 'a' else value * gain for axis, value in color.items()}
    params = current['MaterialParameters']
    vectors = params['vectorParameters']
    existing = next((v for v in vectors if v['materialParameterName'] == name), None)
    if existing and all(math.isclose(existing['value'][k], v, rel_tol=1e-6) for k, v in color.items()):
        return {}
    other_vectors = [v for v in vectors if v['materialParameterName'] != name]
    override = dict(materialParameterName=name, value=color)
    return {'MaterialParameters': dict(params, vectorParameters=other_vectors + [override])}


def bloom_parameters(current, material_plan, prefab_name, node_path):
    root = Path(ue.Paths.convert_relative_path_to_full(ue.Paths.project_dir())) / 'Saved/Codex/PyriosFXDetails'
    prefab = json.loads((root / 'Prefabs' / (prefab_name + '.json')).read_bytes())
    node, = [n for n in prefab['nodes'] if n['path'] == '/' + prefab_name + '/' + node_path]
    return original_tint_delta(current, material_plan, node, json.loads((root / 'materials_and_resources.json').read_bytes()))


def restore_landing_glow(plans, *, preview=False):
    # 按原 Prefab 分开校准裂缝亮芯和外圈辉光，保留投影材质原有的遮罩和覆盖率。
    gains = {
        (NORMAL_FX+'03_15_Decal', 'root/decal (1)'): 3.0,
        (NORMAL_FX+'03_15_Decal', 'root/Hit_Glow02_di/PBR_tuohen (4)'): 3.0,
        (NORMAL_FX+'03_16_Boom', 'root (1)/PBR_tuohen (3)'): 3.0,
        (NORMAL_FX+'03_16_Boom', 'root (1)/Root (3)/Glow_Decal_Big'): 1.5,
    }
    slots = {(prefab, spec['path']): spec['renderer']['material']
             for members in plans.values() for prefab, spec, _ in members.values()
             if (prefab, spec['path']) in gains and spec['renderer']['kind'] == 'projected_decal'}
    if slots.keys() != gains.keys() or len(set(slots.values())) != len(gains):
        raise RuntimeError('落斩的三个地纹槽和外围辉光须各自绑定导出的投影材质')
    for key, path in slots.items():
        material = ue.load_asset(path)
        if not isinstance(material, ue.MaterialInstanceConstant):
            raise RuntimeError('无法载入落斩投影材质 '+path)
        restore_landing_coverage(material.parent, pbr=key[1] != 'root (1)/Root (3)/Glow_Decal_Big', preview=preview)
        set_landing_emission(material, gains[key], preview)


def restore_landing_coverage(master, *, pbr, preview):
    from build_projected_fx_materials import native_decal_coverage

    library = ue.MaterialEditingLibrary
    opacity = library.get_material_property_input_node(master, ue.MaterialProperty.MP_OPACITY)
    if not isinstance(opacity, ue.MaterialExpressionCustom):
        raise RuntimeError('地纹透明度未连接原投影程序 ' + master.get_path_name())
    source = opacity.get_editor_property('code')
    updated = native_decal_coverage(source, pbr=pbr)
    if updated == source:
        return
    master.modify()
    opacity.modify()
    opacity.set_editor_property('code', updated)
    errors = library.recompile_material(master)
    if errors is None or errors:
        raise RuntimeError('地纹投影材质编译失败 ' + str(errors))
    if not preview and not ue.EditorAssetLibrary.save_loaded_asset(master, False):
        raise RuntimeError('地纹投影材质保存失败 ' + master.get_path_name())


def set_landing_emission(material, gain, preview):
    library = ue.MaterialEditingLibrary
    parent = material.get_editor_property('parent')
    color_name = '_MultiplyParticleColor'
    if not isinstance(parent, ue.Material) or color_name not in map(str, library.get_vector_parameter_names(parent)):
        raise RuntimeError('落斩地面辉光缺少导出的原色参数 '+material.get_path_name())
    # 转换母材质的默认值直接来自导出材质。
    color = library.get_material_default_vector_parameter_value(parent, color_name)
    gain_name = 'UE_EmissiveOutputScale'
    stored = library.get_material_instance_vector_parameter_value(material, color_name)
    same_color = all(math.isclose(getattr(stored, k), getattr(color, k), rel_tol=1e-6) for k in 'rgba')
    same_gain = math.isclose(library.get_material_instance_scalar_parameter_value(material, gain_name), gain)
    if same_gain and same_color:
        return
    if not same_color and not library.set_material_instance_vector_parameter_value(material, color_name, color):
        raise RuntimeError('落斩地面辉光写入原色失败 '+material.get_path_name())
    if not same_gain and not library.set_material_instance_scalar_parameter_value(material, gain_name, gain):
        raise RuntimeError('落斩地面辉光写入失败 '+material.get_path_name())
    if not preview and not ue.EditorAssetLibrary.save_loaded_asset(material, False):
        raise RuntimeError('落斩地面辉光保存失败 '+material.get_path_name())


def plan_system(system, original, plans, hidden, checked_materials):
    from restore_pyrios_slam_stones import NODES as stone_nodes, ALT_OBJECT as stone_alt
    result = []
    names, converted = emitters(system), emitters(original)
    if converted-names or names-converted-OVERLAYS:
        raise RuntimeError('无法匹配的发射器 '+str((names ^ converted)-OVERLAYS))
    members = plans.get(system.get_name(), {})
    if not members and system.get_name().startswith('NS_Pyrios_'):
        raise RuntimeError('缺少正式组合的导出计划 '+system.get_name())
    for name in sorted(names):
        playing = renderers(system, name)
        reference = renderers(original, name) if name in converted else []
        key = name if name in members else name.removesuffix('_UEFX')
        suppressed = False
        if name in converted and members:
            prefab, spec, materials = members[key]
            suppressed = any(spec['path'] == parent or spec['path'].startswith(parent+'/')
                             for parent in hidden.get(prefab, ()))
            if system.get_name().startswith('NS_Pyrios_Normal') and (
                    spec['path'] in UNUSED_COMBO_SMOKE.get(prefab, ())
                    or spec['path'] in UNMATCHED_COMBO_LAYERS.get(prefab, ())):
                suppressed = True
            rd = spec['renderer']
            if rd['kind'] == 'projected_decal':
                matches = [props for _, _, props in playing if ref(props.get('NativeDecal'))]
                if len(matches) != 1:
                    raise RuntimeError('缺少唯一的投影子对象 '+name)
                native = ue.load_object(None, ref(matches[0]['NativeDecal']))
                bound = native.get_editor_property('material') if native else None
                if not bound or bound.get_path_name().split('.')[0] != rd['material']:
                    raise RuntimeError('投影子对象未使用原转换贴花材质 '+name)
            if rd['kind'] == 'component_mesh':
                for draw in rd['draws']:
                    if not any(draw['material'] in source_slots(props)
                               and any(ref(m['mesh']).split('.')[0] == draw['mesh'] for m in props.get('Meshes', []))
                               and any(slot.get('userParamBinding', {}).get('parameter', {}).get('name') == draw['user_material']
                                       for slot in props.get('OverrideMaterials', [])) for _, _, props in reference):
                        raise RuntimeError('组件网格、材质与原绘制计划不符 '+name)
            if rd.get('material') and rd['kind'] != 'projected_decal':
                material = rd['material']
                if not any(material in source_slots(props) for _, _, props in reference):
                    raise RuntimeError(f'{prefab}/{spec["path"]} 的材质与导出制作计划不符')
                if material in materials and material not in checked_materials:
                    check_material(material, materials[material])
                    checked_materials.add(material)
        if len(playing) < len(reference):
            raise RuntimeError('缺原绘制槽 '+name)
        for kind, index, current in playing:
            if index >= len(reference):
                if name not in OVERLAYS and not (name == GROUND_DECAL and kind.endswith(
                        ('.NiagaraDecalRendererProperties', '.NiagaraMeshRendererProperties'))):
                    raise RuntimeError('未知额外绘制槽 '+name)
                delta = {'bIsEnabled': False} if current.get('bIsEnabled', True) else {}
            else:
                klass, slot, source = reference[index]
                if klass != kind or slot != index:
                    raise RuntimeError('渲染器类型与原槽不符 '+name)
                if key in members and (prefab, spec['path']) in stone_nodes:
                    # 转换基线只建了第一个飞石网格，第二个取自同一原 Prefab。
                    first, = source['Meshes']
                    second = dict(first, mesh={'refPath':stone_alt})
                    source = dict(source, Meshes=[first,second])
                delta = drawing_changes(source, current, source.get('bIsEnabled', True) and not suppressed)
                if (key in members and (prefab, spec['path']) in BLOOM_GAINS
                        and rd['material'] in source_slots(source)):
                    delta.update(bloom_parameters(current, materials[rd['material']], prefab, spec['path']))
            if delta:
                result.append((name, index, delta))
    return result


def restore(only_skills=False):
    from refine_pyrios_combat import systems
    editor = ue.EditorAssetLibrary
    current_project = Path(ue.Paths.convert_relative_path_to_full(ue.Paths.project_dir())).resolve()
    if current_project == SOURCE_PROJECT.resolve():
        raise RuntimeError('需要在迁移副本内运行，导出基线须独立')
    plans, hidden = read_plans()
    directory = (SOURCE_PROJECT/'Content'/SKILL).as_posix()+'/'
    ue.SystemLibrary.execute_console_command(None, 'PackageName.RegisterMountPoint '+MOUNT+' '+directory)
    try:
        paths = systems()
        if not only_skills:
            from restore_pyrios_slam_stones import apply as restore_stones
            restore_stones(plans, paths)
        rush = '/Game/'+SKILL+'/NS_Pyrios_Rush_MainComposition_291964a4dd84'
        checked_materials = set()
        work = []
        for path in sorted(set(paths) | {rush}):
            if only_skills and 'Special' not in path:
                continue
            asset = ue.load_asset(path)
            original = ue.load_asset(MOUNT+path.rsplit('/', 1)[-1])
            if not isinstance(asset, ue.NiagaraSystem) or not isinstance(original, ue.NiagaraSystem):
                raise RuntimeError('缺少转换系统 '+path)
            items = plan_system(asset, original, plans, hidden, checked_materials)
            work.append((asset, original, items))
        for asset, original, items in work:
            if not items:
                continue
            for emitter, index, props in items:
                update = LIB.authoring_set_renderer_data(asset, emitter, index, json.dumps(props))
                if not update.succeeded:
                    raise RuntimeError(f'{asset.get_name()}/{emitter} '+update.error)
            state = LIB.compile_authoring_batch(asset)
            if not state.native_ready or not state.system_valid:
                raise RuntimeError(LIB.read_system_compile_diagnostics(asset).export_text())
            if plan_system(asset, original, plans, hidden, checked_materials):
                raise RuntimeError('编译后原绘制槽读回不一致 '+asset.get_name())
            if not editor.save_loaded_asset(asset, False):
                raise RuntimeError('保存失败 '+asset.get_name())
            ue.log(f'原包绘制已恢复 {asset.get_name()}，共 {len(items)} 槽')
        if not only_skills:
            restore_landing_glow(plans)
        ue.log(f'原包绘制核对 {len(work)} 个系统，{len(checked_materials)} 份材质的母材质、纹理和数值参数；修改 {sum(len(rows) for _,_,rows in work)} 个绘制槽')
    finally:
        ue.SystemLibrary.execute_console_command(None, 'PackageName.UnregisterMountPoint '+MOUNT+' '+directory)


if __name__ == '__main__':
    restore()
