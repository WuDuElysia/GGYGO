"""按源导出校准佩洛伊斯三段普攻的刀面、斩线和起跳星芒。"""
import json
import math
import sys
from pathlib import Path

import unreal as ue

sys.path.insert(0, str(Path(__file__).resolve().parent))

from align_pyrios_combo_light_and_impact import AIR_DARK, restore_dark_surface
from bind_pyrios_combo_motion import bind_clock, inputs_in
from pyrios_blade_reach import update_slash_inputs
from refine_pyrios_blade import assign, tool
from refine_pyrios_combat import systems
from restore_pyrios_exported_fx import LIB, emitters, read_plans, renderers, source_slots
from pyrios_source_slashes import save_authored_material
from zzz_fx_material_ue import configure_native_custom
from zzz_fx_niagara_ue import COMPILE, NiagaraBuilder

PREFIX = 'Eff_Pyrois_Attack_Normal_'
LINES = 'root/root_MeleeTrail (1)/Part_02 (1)/LinePoint/'
FLASH = 'System.PyriosJumpBladeOrigin'
WEAPON = 'Ctr_Weapon_A_01'
MONTAGE = '/Game/Characters/Player/Pyrios/Animation/Attack/AM_Pyrios_Attack_Normal_03'
CURVES = '/Game/Characters/Player/Pyrios/FX/SourceMotion'
EDITOR = ue.EditorAssetLibrary


def weapon_curve():
    """采样正式 Montage 的第一段动画，在角色 Mesh 空间记录剑柄。"""
    montage = ue.load_asset(MONTAGE)
    track, = montage.get_editor_property('slot_anim_tracks')
    segment = track.get_editor_property('anim_track').get_editor_property('anim_segments')[0]
    seq = segment.get_editor_property('anim_reference')
    if not seq or segment.get_editor_property('start_pos') != 0 or segment.get_editor_property('looping_count') != 1:
        raise ValueError('起跳段的 Montage 配置已经变化')
    rate = segment.get_editor_property('anim_play_rate') * seq.get_editor_property('rate_scale')
    options = ue.AnimPoseEvaluationOptions()
    pose_lib = ue.AnimPoseExtensions
    channels = [[], [], []]
    for frame in range(25, 62):
        time = frame / 60
        source_time = segment.get_editor_property('anim_start_time') + time * rate
        if source_time > segment.get_editor_property('anim_end_time'):
            raise ValueError('剑柄采样超出起跳动作')
        pose = pose_lib.get_anim_pose_at_time(seq, source_time, options)
        if not pose_lib.is_valid(pose) or WEAPON not in map(str, pose_lib.get_bone_names(pose)):
            raise ValueError('动作缺少剑柄骨骼 ' + WEAPON)
        point = pose_lib.get_bone_pose(pose, WEAPON, ue.AnimPoseSpaces.WORLD).translation
        # 正式角色实打逐帧测得，序列采样坐标到 Mesh 组件坐标有固定的根平移（厘米）。
        point += ue.Vector(0, -2.02, -63.0)
        for channel, value in zip(channels, (point.x, point.y, point.z)):
            key = ue.RichCurveKey()
            key.time, key.value = time, value
            key.interp_mode = ue.RichCurveInterpMode.RCIM_LINEAR
            channel.append(key)
    name = 'CV_Pyrios_Normal03_JumpBladeOrigin'
    path = CURVES + '/' + name
    if EDITOR.does_asset_exist(path):
        asset = ue.load_asset(path)
        if not isinstance(asset, ue.CurveVector) or EDITOR.get_metadata_tag(asset, 'SourceMontage') != MONTAGE:
            raise RuntimeError('剑柄曲线路径已被占用 ' + path)
    else:
        factory = ue.CurveFactory()
        factory.set_editor_property('curve_class', ue.CurveVector)
        asset = ue.AssetToolsHelpers.get_asset_tools().create_asset(name, CURVES, ue.CurveVector, factory)
    if not asset:
        raise RuntimeError('无法制作剑柄曲线')
    curves = []
    for values in channels:
        curve = ue.RichCurve()
        curve.set_keys(values)
        curves.append(curve)
    if [c.export_text() for c in asset.get_editor_property('float_curves')] != [c.export_text() for c in curves]:
        asset.modify()
        asset.set_editor_property('float_curves', curves)
        EDITOR.set_metadata_tag(asset, 'SourceMontage', MONTAGE)
        if not EDITOR.save_loaded_asset(asset, False):
            raise RuntimeError('剑柄曲线保存失败')
    return asset


def draw_inputs(ref, emitter, stage, values, work):
    loc = dict(system=ref, emitterName=emitter, scriptName=stage)
    existing = inputs_in(loc)
    old = {'Particles.' + k: v for k, (_, v) in values.items() if 'Particles.' + k in existing}
    missing = {k: v for k, v in values.items() if 'Particles.' + k not in existing}
    if missing:
        work.append(assign(stage, emitter=emitter, **missing))
    return (update_slash_inputs(tool, loc, old) if old else False) or bool(missing)


def bind_draw(system, emitter, index, props, bindings):
    delta = {}
    for field, (original, name) in bindings.items():
        current = props[field]['paramMapVariable']['name']
        if current == 'Particles.' + name:
            continue
        if current != 'Particles.' + original:
            raise RuntimeError('发现未识别的绘制绑定 ' + emitter + ' ' + field + ' ' + current)
        delta[field] = NiagaraBuilder.attribute_binding('Particles.' + name)
    if delta:
        result = LIB.authoring_set_renderer_data(system, emitter, index, json.dumps(delta))
        if not result.succeeded:
            raise RuntimeError(result.error)
    return bool(delta)


def world_vector(local):
    q = 'Engine.Owner.Rotation'
    return f'({local} + 2.0 * cross({q}.xyz, cross({q}.xyz, {local}) + {q}.w * {local}))'


def swivel(vector):
    # 残影首道的拉伸线沿速度绘制。只转动渲染坐标，粒子积分使用原速度。
    axis = world_vector('float3(-1,0,0)')
    angle = math.radians(61)
    cosine, sine = math.cos(angle), math.sin(angle)
    return (f'({vector} * {cosine:.5f} + cross({axis}, {vector}) * {sine:.5f} '
            f'+ {axis} * dot({axis}, {vector}) * {1 - cosine:.5f})')


def trim_uppercut_material(system, emitter, index, props):
    # 各层沿原网格 UV 收尾。开关只在上挑绘制槽上启用，共享材质的默认输出保持原值。
    slots = source_slots(props)
    if len(slots) != 1:
        raise RuntimeError('上挑材质槽不唯一 ' + emitter)
    material = ue.load_asset(next(iter(slots))).parent
    edit = ue.MaterialEditingLibrary
    parameter = 'PyriosUppercutTailTrim'
    label = '上挑弧尾覆盖'
    mask = edit.get_material_property_input_node(material, ue.MaterialProperty.MP_OPACITY)
    if not mask:
        raise RuntimeError('上挑刀面缺少原透明度 ' + emitter)
    authored = isinstance(mask, ue.MaterialExpressionCustom) and mask.get_editor_property('description') == label
    if not authored:
        weight = edit.create_material_expression(material, ue.MaterialExpressionScalarParameter, 780, 1180)
        weight.set_editor_property('parameter_name', parameter)
        weight.set_editor_property('default_value', 0.0)
        age = edit.create_material_expression(material, ue.MaterialExpressionParticleRelativeTime, 780, 1260)
        for prop, kind in [(ue.MaterialProperty.MP_OPACITY, 'CMOT_Float1'),
                           (ue.MaterialProperty.MP_EMISSIVE_COLOR, 'CMOT_Float3')]:
            original = edit.get_material_property_input_node(material, prop)
            pin = edit.get_material_property_input_node_output_name(material, prop)
            if not original:
                raise RuntimeError('上挑原颜色输出缺失 ' + emitter)
            expression = edit.create_material_expression(material, ue.MaterialExpressionCustom, 1060,
                                                         1040 if kind == 'CMOT_Float1' else 1220)
            code = ('float tail = smoothstep(.34, .71, Parameters.TexCoords[0].x);\n'
                    'float onset = 1.0 - smoothstep(.32, .70, Age);\n'
                    'return Source * (1.0 - tail * onset * Limit);')
            configure_native_custom(ue, expression, ['Source', 'Age', 'Limit'], code, kind, label,
                                    native_sync=lambda _, fn: fn())
            for source, output, target in [(original, pin, 'Source'), (age, '', 'Age'), (weight, '', 'Limit')]:
                if not edit.connect_material_expressions(source, output, expression, target):
                    raise RuntimeError('上挑遮罩接线失败 ' + emitter)
            if not edit.connect_material_property(expression, '', prop):
                raise RuntimeError('上挑输出接线失败 ' + emitter)
    color = edit.get_material_property_input_node(material, ue.MaterialProperty.MP_EMISSIVE_COLOR)
    if not isinstance(color, ue.MaterialExpressionCustom) or color.get_editor_property('description') != label:
        raise RuntimeError('上挑刃纹发光输出未接入 ' + emitter)
    save_authored_material(material, not authored)
    params = props['MaterialParameters']
    scalars = params['scalarParameters']
    if any(row['materialParameterName'] == parameter and row['value'] == 1 for row in scalars):
        return False
    values = [v for v in scalars if v['materialParameterName'] != parameter]
    values.append(dict(materialParameterName=parameter, value=1.0))
    delta = dict(MaterialParameters=dict(params, scalarParameters=values))
    result = LIB.authoring_set_renderer_data(system, emitter, index, json.dumps(delta))
    if not result.succeeded:
        raise RuntimeError(result.error)
    return True


def apply():
    plans, _ = read_plans()
    curve = weapon_curve()
    anchor = world_vector('(' + FLASH + ' * Engine.Owner.Scale)')
    pivot = '(Engine.Owner.Position + ' + world_vector('float3(-250,258,81)') + ')'
    destination = '(Engine.Owner.Position + ' + world_vector('float3(0,52,56)') + ')'
    covered = {'upper': 0, 'line': 0, 'flash': 0, 'dark': 0, 'space': 0}
    for path in systems():
        table = plans.get(path.rsplit('/', 1)[-1], {})
        selected = {}
        for name, (prefab, spec, _) in table.items():
            leaf = spec['path']
            if prefab == PREFIX + '02_01_Trail' and leaf.startswith('root/Trail/rot/'):
                selected[name] = 'upper'
            elif prefab == PREFIX + '03_02_Hit' and leaf.startswith(LINES) and leaf.rsplit('/', 1)[-1] in ('Line', 'Line (2)'):
                selected[name] = 'line'
            elif prefab == PREFIX + '03_05_MeleeTrail':
                selected[name] = 'space'
            elif prefab.removeprefix(PREFIX) in AIR_DARK and leaf.rsplit('/', 1)[-1] in ('andi', 'andi_main'):
                selected[name] = 'dark'
            elif prefab == PREFIX + '03_17_Flash':
                selected[name] = 'flash'
        if not selected:
            continue
        system = ue.load_asset(path)
        ref = {'refPath': system.get_path_name()}
        changed = bind_clock(ref, {FLASH: (curve, 0.0)}) if 'flash' in selected.values() else False
        work, slots = [], []
        for emitter in sorted(emitters(system)):
            mode = selected.get(emitter.removesuffix('_UEFX'))
            if not mode:
                continue
            draws = [(i, props) for _, i, props in renderers(system, emitter) if props['bIsEnabled']]
            if not draws:
                continue
            prefab, spec, materials = table[emitter.removesuffix('_UEFX')]
            if prefab.removeprefix(PREFIX) in AIR_DARK and spec['path'].rsplit('/', 1)[-1] in ('andi', 'andi_main'):
                original = spec['renderer']['material']
                for i, props in draws:
                    changed |= restore_dark_surface(system, emitter, i, props, original, materials[original])
                covered['dark'] += 1
                if mode == 'dark':
                    continue
            if mode == 'upper':
                if spec['path'].rsplit('/', 1)[-1] != 'Main_Distor':
                    for i, props in draws:
                        changed |= trim_uppercut_material(system, emitter, i, props)
                # 围绕擦地处等比收拢所有原刀面，扭曲和刃纹随同一个圆弧移动。
                values = {'UppercutDrawScale': ('Vector', 'Particles.Scale * 0.82'),
                          'UppercutDrawPosition': ('Position', '(Particles.Position - float3(0,0,-66.15)) * 0.82 + float3(0,0,-66.15)')}
                bindings = {'ScaleBinding': ('Scale', 'UppercutDrawScale'), 'PositionBinding': ('Position', 'UppercutDrawPosition')}
            elif mode == 'space':
                # 第二道空间刀面以已校准的 Prefab 中心收拢，材质和扭曲共用同一尺度。
                center = 'float3(23,-29,34)'
                values = {'SpaceBladeDrawScale': ('Vector', 'Particles.Scale * 0.70'),
                          'SpaceBladeDrawPosition': ('Position', f'{center} + (Particles.Position - {center}) * 0.70')}
                bindings = {'ScaleBinding': ('Scale', 'SpaceBladeDrawScale'), 'PositionBinding': ('Position', 'SpaceBladeDrawPosition')}
            elif mode == 'line':
                # 源拉伸粒子的速度只有 0.001～0.01 米/秒。停住后仍应沿出刀轴绘制。
                # 原转换同时用这个有符号尺寸计算原图四边形与 Niagara 包围盒。
                size = 'Particles.UEFX_DrawSize'
                original, = [expr for key, _, expr in spec['update'] if key == size]
                script = dict(system=ref, emitterName=emitter, scriptName='ParticleUpdateScript')
                changed |= update_slash_inputs(tool, script, {size: '(' + original + ') * float2(0.55, 1.50)'})
                values = {'AirLineDrawPosition': ('Position', destination + ' + ' + swivel('(Particles.Position - ' + pivot + ')')),
                          'AirLineDrawVelocity': ('Vector', world_vector('normalize(float3(0,-1,0.24))'))}
                bindings = {'PositionBinding': ('Position', 'AirLineDrawPosition'), 'VelocityBinding': ('Velocity', 'AirLineDrawVelocity')}
            else:
                # 原世界空间发射和每层相对偏移继续执行，在最终绘制处共用剑柄曲线。
                values = {'JumpFlashDrawPosition': ('Position', 'Particles.Position + ' + anchor)}
                bindings = {'PositionBinding': ('Position', 'JumpFlashDrawPosition')}
            for stage in ('ParticleSpawnScript', 'ParticleUpdateScript'):
                changed |= draw_inputs(ref, emitter, stage, values, work)
            slots.extend((emitter, i, props, bindings) for i, props in draws)
            covered[mode] += 1
        if work:
            applied = tool(COMPILE + 'ApplyAuthoringStackBatch', system=ref, workItems=work)
            if not applied.get('bApplied'):
                raise RuntimeError(str(applied))
        for emitter, i, props, bindings in slots:
            changed |= bind_draw(system, emitter, i, props, bindings)
        if changed:
            state = LIB.compile_authoring_batch(system)
            if not state.native_ready or not state.system_valid:
                raise RuntimeError(LIB.read_system_compile_diagnostics(system).export_text())
            if not EDITOR.save_loaded_asset(system, False):
                raise RuntimeError('系统保存失败 ' + path)
        ue.log('[PyriosComboAnchors] ' + path)
    if covered != {'upper': 7, 'line': 3, 'flash': 19, 'dark': 3, 'space': 13}:
        raise RuntimeError('实际绘制层与导出层不符 ' + str(covered))


if __name__ == '__main__':
    apply()
