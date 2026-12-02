"""从 ZZZ 导出的制作计划恢复正式 Niagara 的原绘制槽。仅写 Pyrios 当前工程，转换基线只读。"""
import gzip
import json
import math
import os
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


def landing_crack_parameters(current, material_plan):
    # 在 UE 曝光下保留近白亮芯，限制红绿通道，避免裂纹消退时整片褪成白色。
    name = '_MultiplyParticleColor'
    red, green, blue, alpha = material_plan['params'][name]['value']
    color = dict(r=red * .55, g=green * 2.1, b=blue * 15.0, a=alpha)
    params = current['MaterialParameters']
    vectors = params['vectorParameters']
    existing = next((v for v in vectors if v['materialParameterName'] == name), None)
    if existing and all(math.isclose(existing['value'][k], v, rel_tol=1e-6) for k, v in color.items()):
        return {}
    other_vectors = [v for v in vectors if v['materialParameterName'] != name]
    override = dict(materialParameterName=name, value=color)
    return {'MaterialParameters': dict(params, vectorParameters=other_vectors + [override])}


def restore_landing_glow(plans):
    from pyrios_material_plan import unity_color_to_linear

    # 两版落斩 Unit05 共用这份投影材质。源 Shader 将颜色声明为 [HDR] Color，
    # 投影导入却直接使用了序列化值。在此沿用其它原包粒子材质的 HDR 换算。
    paths = {spec['renderer']['material'] for members in plans.values() for prefab, spec, _ in members.values()
             if prefab == 'Eff_Pyrois_Attack_Normal_03_16_Boom' and spec['path'] == 'root (1)/Root (3)/Glow_Decal_Big'
             and spec['renderer']['kind'] == 'projected_decal'}
    if len(paths) != 1:
        raise RuntimeError('落斩地面辉光需要唯一的原包投影材质，实际为 '+str(paths))
    material = ue.load_asset(paths.pop())
    if not isinstance(material, ue.MaterialInstanceConstant):
        raise RuntimeError('落斩地面辉光的转换材质未载入')
    library = ue.MaterialEditingLibrary
    parent = material.get_editor_property('parent')
    color_name = '_MultiplyParticleColor'
    if not isinstance(parent, ue.Material) or color_name not in map(str, library.get_vector_parameter_names(parent)):
        raise RuntimeError('落斩地面辉光缺少导出的原色参数 '+material.get_path_name())
    # 转换母材质的参数默认值直接来自原包；重复运行时始终从该值换算。
    source = library.get_material_default_vector_parameter_value(parent, color_name)
    color = ue.LinearColor(*unity_color_to_linear((source.r, source.g, source.b)), source.a)
    gain_name = 'UE_EmissiveOutputScale'
    gain = 5.0
    stored = library.get_material_instance_vector_parameter_value(material, color_name)
    same_color = all(math.isclose(getattr(stored, k), getattr(color, k), rel_tol=1e-6) for k in 'rgba')
    same_gain = math.isclose(library.get_material_instance_scalar_parameter_value(material, gain_name), gain)
    if same_gain and same_color:
        return
    if not same_color and not library.set_material_instance_vector_parameter_value(material, color_name, color):
        raise RuntimeError('落斩地面辉光写入原色失败 '+material.get_path_name())
    if not same_gain and not library.set_material_instance_scalar_parameter_value(material, gain_name, gain):
        raise RuntimeError('落斩地面辉光写入失败 '+material.get_path_name())
    if not ue.EditorAssetLibrary.save_loaded_asset(material, False):
        raise RuntimeError('落斩地面辉光保存失败 '+material.get_path_name())


def plan_system(system, original, plans, hidden, checked_materials):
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
                delta = drawing_changes(source, current, source.get('bIsEnabled', True) and not suppressed)
                if (key in members and prefab == 'Eff_Pyrois_Attack_Normal_03_16_Boom'
                        and spec['path'] == 'root (1)/Root (3)/floor_Lightning' and rd['material'] in source_slots(source)):
                    delta.update(landing_crack_parameters(current, materials[rd['material']]))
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
