"""佩洛伊斯普攻原包刀面。每个材质实例对应各自的网格顶点流、纹理与原程序变体。"""
import json
from operator import eq

import unreal as ue


# 来自 Normal01 的组合制作记录和 Normal03 的分段制作记录。相同图纹在不同发射器上可能使用不同实例。
SOURCE_SURFACES = {
    'NS_Pyrios_Normal01_MainComposition_2a7c90937cab': {
        'M00_root_Trail_rot_Smoke_trail': 'MI_Eff_Objects_LKJ_GUID51a5af1cfffef0d489da7ac1b74b428c_b7a74746a1e8',
        'M00_root_Trail_rot_Smoke_Head': 'MI_Eff_Objects_Gl_GUID4bd39bb17c59bab4e9f27c417bc4501f_208dfeb79592',
        'M00_root_Trail_rot_HighLight': 'MI_Eff_Objects_LKJ_GUID6cfcb6781f63a704fb97670a8c8a781a_8aeb989a7f97',
        'M00_root_Trail_rot_light_edge': 'MI_Eff_Objects_LKJ_GUID93bbcefa9a0c9544d80a4a5a1b9c3fd6_586ffa00867e',
        'M00_root_Trail_rot_bloom': 'MI_Eff_Objects_LKJ_GUID3213633a82fc1934fa9f6f457be2eae4_304124c40135',
        'M00_root_Trail_rot_Shining': 'MI_Eff_Objects_LKJ_GUID5b0312e87ded4644ca3051a1169e3fef_3fcc6f2064ed',
    },
    'NS_Pyrios_Normal03_Phased_Pyrios_Normal03_MainComposition_07644e9c2bf4_Unit00_84b02fe541b2': {
        'M00_root_andi_main_UEFX': 'MI_Eff_Objects_XL_GUID84886ddf1656e7b4a8c4a627b062d419_47ed8ebd0716',
        'M00_root_andi_main_HighLight_main_UEFX': 'MI_Eff_Objects_XL_GUID026b93635b2abf040adcb14604738e95_8bd817fc605e',
        'M00_root_andi_main_light_edge_UEFX': 'MI_Eff_Objects_XL_GUID4dc381e6df997c94ea265bc63ae1790f_556addd379e1',
        'M00_root_andi_main_line_UEFX': 'MI_Eff_Objects_XL_GUIDa880635ae7874d24cbd32fdad4278593_4ab06fc679ed',
        'M00_root_andi_main_bloom_UEFX': 'MI_Eff_Objects_XL_GUID250fc1a9ac56ec24a934f415085358c9_ecb302b3d28a',
    },
    'NS_Pyrios_Normal03_Phased_Pyrios_Normal03_MainComposition_07644e9c2bf4_Unit01_e3c8c9a42aa0': {
        'M04_root_Trail_rot_HighLight_UEFX': 'MI_Eff_Objects_XL_GUID00285030f66023545b850373a220528c_80112536f42e',
        'M04_root_Trail_rot_light_edge_UEFX': 'MI_Eff_Objects_XL_GUIDbe5cb3732d739b543a626a825a023641_cac881dfa797',
        'M04_root_Trail_rot_bloom_UEFX': 'MI_Eff_Objects_XL_GUID48748ac0b3b323e4f90d945391c805eb_55cbcf7ef222',
        'M04_root_Trail_rot_andi_UEFX': 'MI_Eff_Objects_XL_GUID2d323b2e5c70593418b5063a9ba73083_603e2332bfdc',
        'M04_root_Trail_rot_Line_Side_UEFX': 'MI_Eff_Objects_XL_GUIDf2f9fd33fd8050742a4d3a227cc994e5_ae92847177fe',
        'M04_root_Trail_rot_Shining_UEFX': 'MI_Eff_Objects_XL_GUID6713655e752a41248be3600f8043b99b_9ce766964cb8',
        'M04_root_Trail_rot_Line_Side__1__UEFX': 'MI_Eff_Objects_XL_GUID3bb950557a7035943a2fed76b880e0cc_f461c647b46c',
    },
    'NS_Pyrios_Normal03_Phased_Pyrios_Normal03_MainComposition_07644e9c2bf4_Unit02_2394eebd80d7': {
        'M08_root_Particle_System_UEFX': 'MI_Eff_Objects_XL_GUID87945e2760e662744ba655930eabbc3a_b78f841766cc',
    },
    'NS_Pyrios_Normal03_Phased_Pyrios_Normal03_MainComposition_07644e9c2bf4_Unit03_0365aeadd570': {
        'M11_root_Trail_rot_bloom__1__UEFX': 'MI_Eff_Objects_UndefinedName_GUID90c46d939d3c4434ba0c8d322e734a2c_20a9e85070c7',
        'M11_root_Trail_rot_andi__6__UEFX': 'MI_Eff_Objects_UndefinedName_GUID71e6170c5ebb4d9468388e16bfc2a407_e6a0c8ab5274',
        'M11_root_Trail_rot_HighLight__3__UEFX': 'MI_Eff_Objects_UndefinedName_GUID5af9bc1e1bd42ac4ea2ade719947412f_feabd6aba987',
        'M11_root_Trail_rot_An_HighLight__4__UEFX': 'MI_Eff_Objects_UndefinedName_GUIDc4df72a78a3101e418284d5bb109c107_4439f7e1a7d4',
        'M11_root_Trail_rot_light_edge__3__UEFX': 'MI_Eff_Objects_UndefinedName_GUID3912249a10b128841b128c5a6ca8defd_c8a810b8733b',
        'M11_root_Trail_rot_bloom__3__UEFX': 'MI_Eff_Objects_UndefinedName_GUID7d418d14c985a7f4194dad15012b3829_300ac69d850a',
        'M11_root_Trail_rot_Shining__5__UEFX': 'MI_Eff_Objects_UndefinedName_GUID7c982a2c37c2b974ab645f1157c56e90_460999c61cda',
        'M11_root_Trail_rot_Smoke_Head__3__UEFX': 'MI_Eff_Objects_UndefinedName_GUID4013aef9cd100d247a5e070cd257965b_5eb784bd05c2',
        'M12_root_Trail_rot_HighLight_UEFX': 'MI_Eff_Objects_LKJ_GUID6cfcb6781f63a704fb97670a8c8a781a_8aeb989a7f97',
        'M12_root_Trail_rot_light_edge_UEFX': 'MI_Eff_Objects_LKJ_GUIDbd4b9c9095695f3458b9d6f8811d7613_43b46a12069d',
        'M12_root_Trail_rot_Smoke_trail_UEFX': 'MI_Eff_Objects_LKJ_GUID9e5143ba33a0998419daffdc21fc1339_17c6b46c9f88',
        'M12_root_Trail_rot_Smoke_Head_UEFX': 'MI_Eff_Objects_LKJ_GUID4fa86ebb41e59ea4ca07004f9cba7bcc_8b48724d50f8',
        'M12_root_Trail_rot_bloom_UEFX': 'MI_Eff_Objects_LKJ_GUID5a767948216a05b4bafacc3ab7701c34_bad8fa16266d',
        'M12_root_Trail_rot_Shining_UEFX': 'MI_Eff_Objects_LKJ_GUID0fc076df02e44b3489db13c3449b6f06_242e08331d10',
        'M09_root_andi_main_UEFX': 'MI_Eff_Objects_XL_GUID84886ddf1656e7b4a8c4a627b062d419_47ed8ebd0716',
        'M09_root_andi_main_HighLight_main_UEFX': 'MI_Eff_Objects_XL_GUID026b93635b2abf040adcb14604738e95_d7fde01298a8',
        'M09_root_andi_main_light_edge_UEFX': 'MI_Eff_Objects_XL_GUID4dc381e6df997c94ea265bc63ae1790f_0ea38604c054',
        'M09_root_andi_main_line_UEFX': 'MI_Eff_Objects_XL_GUIDa880635ae7874d24cbd32fdad4278593_841e7f4fee78',
        'M09_root_andi_main_bloom_UEFX': 'MI_Eff_Objects_XL_GUID250fc1a9ac56ec24a934f415085358c9_26f84020d82c',
    },
    'NS_Pyrios_Normal02_MainComposition_d7bd1888f9a7': {
        'M00_root_Trail_rot_HighLight': 'MI_Eff_Objects_LKJ_GUID6cfcb6781f63a704fb97670a8c8a781a_c0b36f669f7d',
        'M00_root_Trail_rot_light_edge': 'MI_Eff_Objects_LKJ_GUID93bbcefa9a0c9544d80a4a5a1b9c3fd6_9577471f949d',
        'M00_root_Trail_rot_Smoke_trail': 'MI_Eff_Objects_LKJ_GUID51a5af1cfffef0d489da7ac1b74b428c_7c4e9c023e49',
        'M00_root_Trail_rot_Smoke_Head': 'MI_Eff_Objects_Gl_GUID4bd39bb17c59bab4e9f27c417bc4501f_9d50e08c9d8e',
        'M00_root_Trail_rot_bloom': 'MI_Eff_Objects_LKJ_GUID3213633a82fc1934fa9f6f457be2eae4_7a47e3b6b719',
        'M00_root_Trail_rot_Shining': 'MI_Eff_Objects_LKJ_GUID5b0312e87ded4644ca3051a1169e3fef_16d89723bc62',
    },
    'NS_Pyrios_Normal03_Phased_Pyrios_Normal03_MainComposition_07644e9c2bf4_Unit04_a811afd462b6': {
        'M14_root_Trail_rot_HighLight_UEFX': 'MI_Eff_Objects_LKJ_GUID6cfcb6781f63a704fb97670a8c8a781a_8aeb989a7f97',
        'M14_root_Trail_rot_light_edge_UEFX': 'MI_Eff_Objects_LKJ_GUIDbd4b9c9095695f3458b9d6f8811d7613_31828544eb3b',
        'M14_root_Trail_rot_Smoke_trail_UEFX': 'MI_Eff_Objects_LKJ_GUID9e5143ba33a0998419daffdc21fc1339_17c6b46c9f88',
        'M14_root_Trail_rot_Smoke_Head_UEFX': 'MI_Eff_Objects_LKJ_GUID4fa86ebb41e59ea4ca07004f9cba7bcc_8b48724d50f8',
        'M14_root_Trail_rot_bloom_UEFX': 'MI_Eff_Objects_LKJ_GUID5a767948216a05b4bafacc3ab7701c34_bad8fa16266d',
        'M14_root_Trail_rot_Shining_UEFX': 'MI_Eff_Objects_LKJ_GUID0fc076df02e44b3489db13c3449b6f06_242e08331d10',
    },
}

LIB = ue.GGYGONiagaraCompileLibrary
MAT_DIR = '/Game/Characters/Shared/FX/ZZZ/MaterialInstances/'
SWEEP_MESH = '/Game/Characters/Shared/FX/ZZZ/Meshes/Cylinder005_efa096b130c7.Cylinder005_efa096b130c7'
BLADE_MESH = '/Game/Characters/Shared/FX/ZZZ/Meshes/FXMD_DAO_001_ced427b6fbbf.FXMD_DAO_001_ced427b6fbbf'


# 正式 FX 挂在骨架 root。测试场实测首刀 root 离地 66 cm，项目把刀弧绘制原点下移到脚底高度。
# 同一招的色层和折射场共同平移，原材质与粒子轨迹继续使用原局部坐标。
SOURCE_FIELDS = {
    'NS_Pyrios_Normal02_MainComposition_d7bd1888f9a7': ('M00_root_Trail_rot_Main_Distor',),
    'NS_Pyrios_Normal03_Phased_Pyrios_Normal03_MainComposition_07644e9c2bf4_Unit04_a811afd462b6': ('M14_root_Trail_rot_Main_Distor_UEFX',),
    'NS_Pyrios_Normal01_MainComposition_2a7c90937cab': ('M00_root_Trail_rot_Main_Distor',),
    'NS_Pyrios_Normal03_Phased_Pyrios_Normal03_MainComposition_07644e9c2bf4_Unit00_84b02fe541b2':
        ('M00_root_andi_main_Distor_UEFX', 'M04_root_Trail_rot_Main_Distor_UEFX'),
    'NS_Pyrios_Normal03_Phased_Pyrios_Normal03_MainComposition_07644e9c2bf4_Unit03_0365aeadd570':
        ('M09_root_andi_main_Distor_UEFX', 'M11_root_Trail_rot_Main_Distor__2__UEFX', 'M12_root_Trail_rot_Main_Distor_UEFX'),
}


# 第三段前三次挥动，按实际刃身在起笔与出笔之间的方向校准原刀面。
# 前缀与 SOURCE_SURFACES / SOURCE_FIELDS 共同限定具体渲染器。
SPACE_SWINGS = {
    'M00': (.034, (99, -76, -88), (.5356594, -.0313491, -.6469168, .5418347)),
    'M04': (.083, (-61, 65, -119), (.2516345, -.6902938, .6218227, .2711291)),
    'M09': (.126, (-146, -67, -18), (.0249107, .0118532, -.4316058, .9016404)),
}


def align_mesh_origin(data, system_name, emitter):
    renderer = ue.find_object(None, data.renderer_path)
    slots = list(renderer.get_editor_property('meshes'))
    if len(slots) != 1:
        raise RuntimeError('原刀光应只有一份网格 ' + data.renderer_path)
    slot = slots[0]
    target = ue.Vector(0, 0, -66)
    space = ue.NiagaraMeshPivotOffsetSpace.WORLD
    # 原刀面的原点在弧端。按角色自己的平面校准整道横斩与上挑的落点。
    if system_name.startswith('NS_Pyrios_Normal01_'):
        # 加上粒子中心后，弧心位于剑尖横扫圆心 (6, 38, 49) 厘米附近。
        target = ue.Vector(31, -17, -77)
        space = ue.NiagaraMeshPivotOffsetSpace.LOCAL
    elif system_name.startswith('NS_Pyrios_Normal02_'):
        target = ue.Vector(-25, -45, 28)
        space = ue.NiagaraMeshPivotOffsetSpace.LOCAL
    elif system_name.startswith('NS_Pyrios_Normal03_') and emitter[:3] in SPACE_SWINGS:
        target = ue.Vector(*SPACE_SWINGS[emitter[:3]][1])
        space = ue.NiagaraMeshPivotOffsetSpace.LOCAL
    if slot.pivot_offset == target and slot.pivot_offset_space == space:
        return False
    slot.pivot_offset = target
    slot.pivot_offset_space = space
    renderer.modify()
    renderer.set_editor_property('meshes', slots)
    return True


# 这两份原高光实例使用同一套弧形网格与烟纹。项目实例只重配刃腹遮罩和色阶。
FACE_MATERIALS = {
    'MI_Eff_Objects_LKJ_GUID6cfcb6781f63a704fb97670a8c8a781a_8aeb989a7f97': 'MI_Pyrios_SlashFace',
    'MI_Eff_Objects_LKJ_GUID6cfcb6781f63a704fb97670a8c8a781a_c0b36f669f7d': 'MI_Pyrios_UppercutFace',
}


def save_authored_material(asset, changed):
    """只有制作改动或上次提交失败的材质需要写盘；等值的内存参数不能证明保存成功。"""
    editor = ue.EditorAssetLibrary
    retry_tag = 'Pyrios.MaterialWriteFailed'
    pending = editor.get_metadata_tag(asset, retry_tag) == '1'
    if not changed and not pending:
        return
    try:
        if isinstance(asset, ue.Material):
            errors = ue.MaterialEditingLibrary.recompile_material(asset)
            if errors:
                raise RuntimeError(f'{asset.get_path_name()} 编译失败\n' + '\n'.join(errors))
        if pending:
            editor.remove_metadata_tag(asset, retry_tag)
        if not editor.save_loaded_asset(asset, False):
            raise RuntimeError('刀光材质保存失败 ' + asset.get_path_name())
    except Exception:
        editor.set_metadata_tag(asset, retry_tag, '1')
        raise


def configure_slash_material(source, name, *, textures=None, vectors=None, scalars=None):
    directory = '/Game/Characters/Player/Pyrios/FX/Dawn'
    editor = ue.EditorAssetLibrary
    edit = ue.MaterialEditingLibrary
    path = directory + '/' + name
    instance = ue.load_asset(path) if editor.does_asset_exist(path) else None
    if instance and (not isinstance(instance, ue.MaterialInstanceConstant) or instance.parent != source):
        raise RuntimeError('刀光材质来源不符 ' + path)
    created = instance is None
    if created:
        instance = ue.AssetToolsHelpers.get_asset_tools().create_asset(
            name, directory, ue.MaterialInstanceConstant, ue.MaterialInstanceConstantFactoryNew())
        if not instance:
            raise RuntimeError('创建刀光材质失败 ' + path)
        edit.set_material_instance_parent(instance, source)

    def apply(getter, setter, parameters, equals):
        changed = False
        for key, value in (parameters or {}).items():
            if equals(getter(instance, key), value):
                continue
            setter(instance, key, value)
            if not equals(getter(instance, key), value):
                raise RuntimeError(f'{path} 材质参数回读不符 {key}')
            changed = True
        return changed

    dirty = apply(edit.get_material_instance_texture_parameter_value,
                  edit.set_material_instance_texture_parameter_value, textures, eq)
    dirty |= apply(edit.get_material_instance_vector_parameter_value,
                   edit.set_material_instance_vector_parameter_value, vectors, eq)
    dirty |= apply(edit.get_material_instance_scalar_parameter_value,
                   edit.set_material_instance_scalar_parameter_value, scalars, lambda a, b: abs(a - b) < .0001)
    save_authored_material(instance, created or dirty)
    return instance


def opening_edge_material(source):
    """在首刀原刃缘材质的发光输出上增加短促峰值。针线、明暗和溶解仍由原图提供。"""
    from zzz_fx_material_ue import configure_native_custom
    editor = ue.EditorAssetLibrary
    edit = ue.MaterialEditingLibrary
    directory = '/Game/Characters/Player/Pyrios/FX/Dawn/'
    master_path = directory + 'M_Pyrios_OpeningEdge'
    instance_path = directory + 'MI_Pyrios_OpeningEdge'
    mat = (ue.load_asset(master_path) if editor.does_asset_exist(master_path)
           else editor.duplicate_asset(source.parent.get_path_name(), master_path))
    if not isinstance(mat, ue.Material):
        raise RuntimeError('首刀原刃缘着色图复制失败')
    prop = ue.MaterialProperty.MP_EMISSIVE_COLOR
    node = edit.get_material_property_input_node(mat, prop)
    if not node:
        raise RuntimeError('首刀原刃缘缺少自发光输出')
    # 白芯沿用原刃纹。峰值多出的能量以蓝光为主，经过相机泛光与色调映射后，
    # 白、浅青、蓝晕依次展开，尾段随原粒子退去。
    code = """
float luma = dot(max(Edge, 0), float3(.2126, .7152, .0722));
float pulse = smoothstep(.025, .21, Age) * (1 - smoothstep(.37, .76, Age));
// 原刃纹使用 UV0。实机挥剑阶段剑尖对应 U 约 .06 至 .10，尾迹沿 U 增长。
float u = Parameters.TexCoords[0].x;
float behind = max(0, u - .085);
float along = exp2(-7.0 * behind);
// 先在原刃纹的线性 HDR 颜色上按通道取亮部。白芯与蓝色扩散各自衰减。
float3 excess = max(Edge - float3(.45,.45,.45), 0);
float3 shoulder = excess / (1 + excess);
float ridgeLight = saturate(luma/(1.0+luma));
float peak = pulse * along;
return Edge * (.17 + .83 * along)
     + peak * shoulder * (.58+.42*ridgeLight)*float3(78,107,188)
     + pulse * (1-along) * shoulder * float3(.8,2.8,14);
"""
    origin = editor.get_metadata_tag(mat, 'OpeningEdgeSource')
    dirty = False
    if origin != source.parent.get_path_name():
        if origin:
            raise RuntimeError('首刀刃缘着色图来源变更')
        pin = edit.get_material_property_input_node_output_name(mat, prop)
        age = edit.create_material_expression(mat, ue.MaterialExpressionParticleRelativeTime, 480, 280)
        pulse = edit.create_material_expression(mat, ue.MaterialExpressionCustom, 830, 120)
        configure_native_custom(ue, pulse, ['Edge', 'Age'], code, 'CMOT_Float3', '首刀峰值刃光',
                                native_sync=lambda _, fn: fn())
        if not (edit.connect_material_expressions(node, pin, pulse, 'Edge')
                and edit.connect_material_expressions(age, '', pulse, 'Age')
                and edit.connect_material_property(pulse, '', prop)):
            raise RuntimeError('首刀刃光表达式接线失败')
        editor.set_metadata_tag(mat, 'OpeningEdgeSource', source.parent.get_path_name())
        dirty = True
    elif not isinstance(node, ue.MaterialExpressionCustom) or node.get_editor_property('description') != '首刀峰值刃光':
        raise RuntimeError('首刀刃缘发光节点与制作配置不符')
    elif node.get_editor_property('code') != code:
        node.set_editor_property('code', code)
        dirty = True
    save_authored_material(mat, dirty)

    instance = (ue.load_asset(instance_path) if editor.does_asset_exist(instance_path)
                else editor.duplicate_asset(source.get_path_name(), instance_path))
    if not isinstance(instance, ue.MaterialInstanceConstant):
        raise RuntimeError('首刀原刃缘实例复制失败')
    parent_changed = instance.parent == source.parent
    if parent_changed:
        edit.set_material_instance_parent(instance, mat)
    if instance.parent != mat:
        raise RuntimeError('首刀刃缘实例来源不符')
    save_authored_material(instance, parent_changed)
    # 固定原贴图上沿，向刃腹多铺一层浅青过渡；保留原高亮色阶给远处蓝晕供光。
    return configure_slash_material(
        mat, instance.get_name(), vectors={'_MainTex_ST': ue.LinearColor(1.1, 1.28, -.15, -.28)},
        scalars={'_PowerRGB': edit.get_material_instance_scalar_parameter_value(source, '_PowerRGB'),
                 '_PowerAlpha': 3.46})


def set_wake_opacity(mat, trail=False):
    """保留原烟纹遮罩，在锋线经过时短暂透出连续光芯。"""
    from zzz_fx_material_ue import configure_native_custom
    edit = ue.MaterialEditingLibrary
    prop = ue.MaterialProperty.MP_OPACITY
    original = edit.get_material_property_input_node(mat, prop)
    label = '首刀透光截面'
    code = """
float u = UV.x;
float tail = smoothstep(.57, .97, u);
float wind = smoothstep(.002, .072, Age) * (1 - smoothstep(.43, .96, Age));
float gate = smoothstep(.004, .045, u) * (1 - tail);
return saturate((.55 + .45 * saturate(Mask)) * gate * wind);
"""
    if trail:
        # 以原透明度裁掉刀纹缺口，在亮色地面上给蓝色刀腹保留透光的暗面。
        code = """
float u = saturate(UV.x);
float age = saturate(Age);
float dt = UV.y - .092;
float ridge = exp2(-pow(dt / (.070 + fwidth(dt)),2));
float flank = exp2(-pow((dt-.14)/.24,2));
float tail = smoothstep(.004,.06,u) * (1-smoothstep(.62,.97,u));
float envelope = smoothstep(.002,.07,age) * (1-smoothstep(.36,.93,age));
return tail*envelope*saturate(.80*ridge + flank*(.21+.72*saturate(Mask)));
"""
    if isinstance(original, ue.MaterialExpressionCustom) and original.get_editor_property('description') == label:
        if original.get_editor_property('code') == code:
            return False
        original.set_editor_property('code', code)
        return True
    if not original:
        raise RuntimeError('首刀截面缺少原烟纹透明度')
    pin = edit.get_material_property_input_node_output_name(mat, prop)
    uv = edit.create_material_expression(mat, ue.MaterialExpressionTextureCoordinate, 330, 980)
    age = edit.create_material_expression(mat, ue.MaterialExpressionParticleRelativeTime, 330, 1100)
    node = edit.create_material_expression(mat, ue.MaterialExpressionCustom, 850, 930)
    configure_native_custom(ue, node, ['Mask','UV','Age'], code, 'CMOT_Float1', label,
                            native_sync=lambda _, fn: fn())
    for src, output, slot in ((original,pin,'Mask'),(uv,'','UV'),(age,'','Age')):
        if not edit.connect_material_expressions(src, output, node, slot):
            raise RuntimeError('首刀截面透明度接线失败 ' + slot)
    if not edit.connect_material_property(node, '', prop):
        raise RuntimeError('首刀截面透明度缺少输出')
    return True


def set_halo_spread(mat, edit):
    """仅让泛光层朝视口横向散开。原 UV 的亮锋位置偏移为零。"""
    from zzz_fx_material_ue import configure_native_custom
    prop = ue.MaterialProperty.MP_WORLD_POSITION_OFFSET
    node = edit.get_material_property_input_node(mat, prop)
    label = '首刀蓝紫光晕展开'
    code = """
// 取原弧 V≈0.09 的截线作为光心。UV.y 只承载相对光心的横向距离。
float3 position = Parameters.PreSkinnedPosition;
float2 radial = normalize(position.xy);
float3 origin = float3(radial * 141., 2.);
float3x3 localToWorld = (float3x3)GetInstanceToWorldDF(Parameters).M;
float3 tangent = normalize(mul(float3(-radial.y, radial.x, 0), localToWorld));
float3 across = cross(ResolvedView.ViewForward, tangent);
float3 centerOffset = mul(origin - position, localToWorld);
return OriginalOffset + centerOffset + (UV.y - .5) * 94. * across * rsqrt(max(.10, dot(across, across)));
"""
    if isinstance(node, ue.MaterialExpressionCustom) and node.get_editor_property('description') == label:
        if node.get_editor_property('code') == code:
            return False
        node.set_editor_property('code', code)
        return True
    if node:
        original = node
        pin = edit.get_material_property_input_node_output_name(mat, prop)
    else:
        original = edit.create_material_expression(mat, ue.MaterialExpressionConstant3Vector, 330, 1460)
        pin = ''
    uv = edit.create_material_expression(mat, ue.MaterialExpressionTextureCoordinate, 330, 1260)
    node = edit.create_material_expression(mat, ue.MaterialExpressionCustom, 850, 1260)
    configure_native_custom(ue, node, ['UV', 'OriginalOffset'], code, 'CMOT_Float3', label, native_sync=lambda _, fn: fn())
    if not (edit.connect_material_expressions(uv, '', node, 'UV')
            and edit.connect_material_expressions(original, pin, node, 'OriginalOffset')
            and edit.connect_material_property(node, '', prop)):
        raise RuntimeError('首刀光晕展开未接入材质')
    return True


def opening_wake_material(source, layer):
    """保留原烟纹的显隐与网格 UV，用随剑散开的透光笔触绘制首刀尾迹。"""
    from zzz_fx_material_ue import configure_native_custom
    editor = ue.EditorAssetLibrary
    edit = ue.MaterialEditingLibrary
    folder = '/Game/Characters/Player/Pyrios/FX/Dawn/'
    path = folder + 'M_Pyrios_OpeningWake' + layer
    instance_path = folder + 'MI_Pyrios_OpeningWake' + layer
    tag = 'Pyrios.WakeSource'
    mat = ue.load_asset(path) if editor.does_asset_exist(path) else None
    if mat and editor.get_metadata_tag(mat, tag) != source.parent.get_path_name():
        raise RuntimeError('首刀尾迹材质来源不符 ' + path)
    pattern = edit.get_material_instance_texture_parameter_value(source, '_MainTex')
    expected = {'Trail': 'Eff_MeleeTrail_125_YZ_01_', 'Head': 'Eff_MeleeTrail_097_YZ_08_', 'Halo': 'Eff_MeleeTrail_100_'}
    if not isinstance(pattern, ue.Texture2D) or not pattern.get_name().startswith(expected[layer]):
        raise RuntimeError('首刀原层主图不符 '+source.get_path_name())
    # V 从外锋向内。锋后两束细气纹逐步分离，中间能透出场景。
    # 原程序继续决定图形覆盖范围，两处峰值之间只留下很淡的冷色。
    code = """
float u = UV.x;
float v = UV.y;
float age = saturate(Age);
float spread = smoothstep(.09, .86, age);
float drift = .045 * sin(6.283 * (u - age * .25));
float2 brushUV = saturate(float2(.14 + .70 * u - .10 * age, v + drift));
float brush = Texture2DSample(Brush, BrushSampler, brushUV).r;
// 首刀的头、身、晕分别读本层的 097、125 和 100。用笔锋邻行的明暗差显出纤维。
float2 flowUV = saturate(float2(.11+.80*u-.085*age, .048+.79*v+drift));
float fiber = Texture2DSample(Pattern,PatternSampler,flowUV).r;
float neighbor = Texture2DSample(Pattern,PatternSampler,saturate(flowUV+float2(.009,.061))).r;
float fray = saturate((fiber-neighbor)*3.8);
float y = v+drift+.057*(brush-.5)+.049*(fiber-.5);
float width = max(.012, fwidth(y));
float front = .16 + .06 * spread;
float rear = front + .08 + .19 * spread + .05 * sin(6.283 * u);
float crest = exp2(-pow((y - front) / (width + .012), 2));
float filament = exp2(-pow((y - rear) / (width + .017), 2));
float mist = exp2(-pow((y - .31) / .28, 2));
float sourceLight = saturate(dot(max(SourceRGB, 0), float3(.213, .715, .072)));
float bristle = smoothstep(.04 + .24 * spread, .81, brush);
float release = 1 - smoothstep(.28, .97, age);
float behind = max(0, u - .085);
float lead = exp2(-5.5 * behind);
float thread = exp2(-pow((behind - .27 + .085 * age) / .16, 2));
"""
    if layer in ('Trail', 'Halo'):
        # 116 的 RGB 记录明暗，Alpha 划出笔锋。237 的红通道负责拖尾分叉。
        code += """
float2 nibUV = saturate(float2(.94-.81*u, .10+.70*v));
float4 nib = Texture2DSample(Nib, NibSampler, nibUV);
float inkCoverage = nib.a * (.40 + .60*brush);
float3 thresholded = max(SourceRGB - .45, 0);
float sourcePeak = max(thresholded.r, max(thresholded.g, thresholded.b));
float bloomSeed = sourcePeak / (1 + sourcePeak);
"""
    if layer == 'Trail':
        # 原录里迎刃有一小段白芯；蓝紫色沿弧线和刃背向外散开，剑气扫过后能透出角色。
        code += """
float peakU = .115 + .17 * age;
float distU = u - peakU;
float focus = exp2(-pow(distU / (distU < 0 ? .11 : .24), 2));
float stroke = exp2(-2.8 * max(0, distU));
float ridgeV = .092 + .023 * (brush - .5) + .017 * sin(6.283 * (u + .35 * age));
float dv = v - ridgeV;
float aa = max(.004, .48 * fwidth(dv));
float coreWidth = .015 + .025 * focus;
float core = exp2(-pow(dv / (aa + coreWidth), 2)) * coreWidth / (aa + coreWidth);
float band = exp2(-pow(dv / (.082 + .016 * focus), 2));
float veil = exp2(-max(0, dv) * 9.5 - max(0, -dv) * 23);
float ink = lerp(.16,1.17,inkCoverage)*(.32+.68*fiber);
float backV = v-ridgeV-.095-.22*u-.064*(1-fiber);
float cutline = exp2(-pow(backV/(aa+.038+.026*brush),2));
float whisk = cutline*fray+exp2(-pow((backV-.078)/(aa+.044),2))*fiber*.41;
float peak = 1 - smoothstep(.27, .72, age);
float3 ember = float3(7.2, 9.2, 14.0) * core * (.10 + 3.4 * focus * peak) * (.28+.72*nib.a);
float3 blue = band * float3(.20, .42, 5.4) + veil * float3(.055, .085, 1.05);
return (ember+blue*(.29+.95*focus)*ink+whisk*(1.1+2.65*focus)*float3(.32,.78,3.85))*stroke*release
     + filament * thread * bristle * float3(.15, .09, 1.5) * release;
"""
    elif layer == 'Halo':
        # 只画锋线附近的散射。中心、近晕和远晕用不同衰减，边界在载体以内退净。
        code += """
float d = abs(v - .5) * 2;
float nearGlow = exp2(-48 * d * d);
float outerGlow = exp2(-10 * d * d) * (1 - smoothstep(.78, 1, d));
float peakU = .115 + .17 * age;
float focus = exp2(-pow((u - peakU) / .23, 2));
float hot = (1 - smoothstep(.28, .78, age)) * focus;
float stroke = exp2(-3.4 * max(0,u-peakU)) * smoothstep(.003,.082,u);
// 将纹理亮部投到近、远两层局部光晕，外层保留低频；场景 Bloom 继续处理最终 HDR。
float centerUV = .94-.81*u;
float lowInk = .5*Texture2DSample(Nib,NibSampler,float2(centerUV,.28)).a
             + .25*Texture2DSample(Nib,NibSampler,float2(saturate(centerUV-.08),.28)).a
             + .25*Texture2DSample(Nib,NibSampler,float2(saturate(centerUV+.08),.28)).a;
float nearEnergy = nearGlow * (.20+1.90*hot) * (.25+.75*inkCoverage+.35*bloomSeed);
float farEnergy = outerGlow*(.12+1.25*hot)*lowInk*(.65+.55*fiber);
return (float3(.12,.32,2.7)*nearEnergy + float3(.046,.12,.85)*farEnergy)*stroke*release;
"""
    else:
        code += """
return (crest * float3(.11, .20, 1.0) * (.12 + .88 * lead)
      + filament * float3(.050, .063, .74) * thread)
     * (.08+.57*bristle+.65*fiber+.54*fray)*release
     + mist * float3(.018, .022, .26) * (.08 + .73 * bristle + .19 * sourceLight)
     * lead * release * release;
"""
    def texture_input(asset, y):
        if not isinstance(asset, ue.Texture2D):
            raise RuntimeError('缺少首刀笔纹贴图 '+layer)
        texture = edit.create_material_expression(mat, ue.MaterialExpressionTextureObject, 370, y)
        texture.set_editor_properties(dict(texture=asset, sampler_type=ue.MaterialSamplerType.SAMPLERTYPE_COLOR))
        return texture

    extra = {}
    if layer in ('Trail','Halo'):
        extra['Nib'] = ue.load_asset('/Game/Characters/Shared/FX/ZZZ/Textures/Eff_MeleeTrail_116_YZ_03_8a06449ff0e4')
    extra['Pattern'] = pattern

    prop = ue.MaterialProperty.MP_EMISSIVE_COLOR
    if not mat:
        mat = editor.duplicate_asset(source.parent.get_path_name(), path)
        if not isinstance(mat, ue.Material):
            raise RuntimeError('无法派生首刀烟纹材质 ' + path)
        original = edit.get_material_property_input_node(mat, prop)
        if not original or not edit.get_material_property_input_node(mat, ue.MaterialProperty.MP_OPACITY):
            raise RuntimeError('原烟纹缺少发光或透明度输出 ' + path)
        pin = edit.get_material_property_input_node_output_name(mat, prop)
        tex = ue.load_asset('/Game/Characters/Shared/FX/ZZZ/Textures/Eff_MeleeTrail_237_148ae2cbe983')
        if not isinstance(tex, ue.Texture2D):
            raise RuntimeError('缺少首刀分叉尾纹 237')
        mat.set_editor_property('blend_mode', ue.BlendMode.BLEND_ADDITIVE)
        uv = edit.create_material_expression(mat, ue.MaterialExpressionTextureCoordinate, 370, 420)
        age = edit.create_material_expression(mat, ue.MaterialExpressionParticleRelativeTime, 370, 560)
        brush = edit.create_material_expression(mat, ue.MaterialExpressionTextureObject, 370, 710)
        brush.set_editor_properties(dict(texture=tex, sampler_type=ue.MaterialSamplerType.SAMPLERTYPE_COLOR))
        node = edit.create_material_expression(mat, ue.MaterialExpressionCustom, 850, 240)
        inputs = [(original, pin, 'SourceRGB'), (uv, '', 'UV'), (age, '', 'Age'), (brush, '', 'Brush')]
        for i,(slot,asset) in enumerate(extra.items()):
            inputs.append((texture_input(asset,850+140*i),'',slot))
        configure_native_custom(ue, node, [slot for _, _, slot in inputs], code, 'CMOT_Float3',
                                '随刃散开的气纹', native_sync=lambda _, fn: fn())
        for src, output, slot in inputs:
            if not edit.connect_material_expressions(src, output, node, slot):
                raise RuntimeError('首刀尾纹输入接线失败 ' + slot)
        if not edit.connect_material_property(node, '', prop):
            raise RuntimeError('首刀尾纹输出接线失败')
        editor.set_metadata_tag(mat, tag, source.parent.get_path_name())
        dirty = True
    else:
        node = edit.get_material_property_input_node(mat, prop)
        if not isinstance(node, ue.MaterialExpressionCustom) or node.get_editor_property('description') != '随刃散开的气纹':
            raise RuntimeError('首刀尾纹发光节点不符 ' + path)
        dirty = node.get_editor_property('code') != code
        if dirty:
            node.set_editor_property('code', code)
        pins = [str(pin.get_editor_property('input_name')) for pin in node.get_editor_property('inputs')]
        target_pins = ['SourceRGB','UV','Age','Brush',*extra]
        if pins != target_pins:
            sources = list(edit.get_inputs_for_material_expression(mat,node))
            if len(pins)<4 or pins!=target_pins[:len(pins)] or len(sources)!=len(pins) or not all(sources):
                raise RuntimeError('首刀原着色图输入不符 '+path)
            outputs = [edit.get_input_node_output_name_for_material_expression(node,src) for src in sources]
            for slot in target_pins[len(pins):]:
                sources.append(texture_input(extra[slot],850+140*list(extra).index(slot)))
                outputs.append('')
            migrated = edit.create_material_expression(mat,ue.MaterialExpressionCustom,850,240)
            configure_native_custom(ue,migrated,target_pins,code,'CMOT_Float3','随刃散开的气纹',native_sync=lambda _,fn:fn())
            for src,output,slot in zip(sources,outputs,target_pins):
                if not edit.connect_material_expressions(src,output,migrated,slot):
                    raise RuntimeError('首刀笔锋接线失败 '+slot)
            if not edit.connect_material_property(migrated,'',prop):
                raise RuntimeError('首刀原图未接入自发光')
            edit.delete_material_expression(mat,node)
            dirty = True
    if layer == 'Halo':
        dirty = set_halo_spread(mat, edit) or dirty
    if layer in ('Trail', 'Halo'):
        dirty = set_wake_opacity(mat, trail=layer == 'Trail') or dirty
        if layer == 'Trail' and mat.get_editor_property('blend_mode') != ue.BlendMode.BLEND_TRANSLUCENT:
            mat.set_editor_property('blend_mode', ue.BlendMode.BLEND_TRANSLUCENT)
            dirty = True
        if not mat.get_editor_property('two_sided'):
            mat.set_editor_property('two_sided', True)
            dirty = True
    save_authored_material(mat, dirty)
    instance = (ue.load_asset(instance_path) if editor.does_asset_exist(instance_path)
                else editor.duplicate_asset(source.get_path_name(), instance_path))
    if not isinstance(instance, ue.MaterialInstanceConstant) or instance.parent not in (source.parent, mat):
        raise RuntimeError('首刀尾纹实例来源不符 ' + instance_path)
    parent_changed = instance.parent != mat
    if parent_changed:
        edit.set_material_instance_parent(instance, mat)
    save_authored_material(instance, parent_changed)
    return instance


def slash_material(system_name, emitter, source):
    opening = system_name == 'NS_Pyrios_Normal01_MainComposition_2a7c90937cab'
    if opening and emitter in ('M00_root_Trail_rot_Smoke_Head', 'M00_root_Trail_rot_Smoke_trail'):
        return opening_wake_material(source, 'Head' if emitter.endswith('_Head') else 'Trail')
    if opening and emitter == 'M00_root_Trail_rot_light_edge':
        return opening_edge_material(source)
    if opening and emitter == 'M00_root_Trail_rot_Shining':
        # 内侧的细闪用原噪声和刀纹显影，降低它的白峰，避免在收笔处叠成硬白片。
        return configure_slash_material(
            source, 'MI_Pyrios_OpeningGlint', vectors={'_MultiplyParticleColor': ue.LinearColor(13, 21, 37, 1)},
            scalars={'_AlphaFade': .67, '_PowerRGB': .91})
    if opening and emitter == 'M00_root_Trail_rot_bloom':
        return opening_wake_material(source, 'Halo')

    if system_name.startswith('NS_Pyrios_Normal03_') and show_slash_surface(system_name, emitter):
        if 'light_edge' in emitter or 'HighLight' in emitter:
            from pyrios_skill_blade_ink import source_blade_ink
            return source_blade_ink(source, 'light_edge' in emitter)

    if '_bloom' in emitter:
        edit = ue.MaterialEditingLibrary
        tint = edit.get_material_instance_vector_parameter_value(source, '_MultiplyParticleColor')
        falloff = edit.get_material_instance_scalar_parameter_value(source, '_PowerAlpha')
        # 上挑、空间斩和下劈各自继承原图纹、透明度与粒子寿命，峰值沿各自的刀弧展开。
        uv = edit.get_material_instance_vector_parameter_value(source, '_MainTex_ST')
        return configure_slash_material(
            source, 'MI_Pyrios_ComboBloom_' + source.get_name().rsplit('_', 1)[-1],
            vectors={'_MultiplyParticleColor': ue.LinearColor(tint.r * 1.7, tint.g * 1.95, tint.b * 1.8, tint.a),
                     '_MainTex_ST': ue.LinearColor(uv.r, uv.g * .88, uv.b, uv.a + uv.g * .06)},
            scalars={'_PowerAlpha': falloff * .84})

    name = FACE_MATERIALS.get(source.get_name())
    if not name:
        return source
    edit = ue.MaterialEditingLibrary
    if name == 'MI_Pyrios_UppercutFace':
        # 上挑的旧高光层仍按原配置保留；实际弧面由独立材质绘制。
        brush = ue.load_asset('/Game/Characters/Shared/FX/ZZZ/Textures/Eff_MeleeTrail_239_4f346e732ad4')
        if not isinstance(brush,ue.Texture2D):
            raise RuntimeError('上挑旧高光缺少原遮罩')
        brush_uv = ue.LinearColor(.64,1.05,.13,.016)
        face_tint = ue.LinearColor(.20,.75,5.8,1)
    else:
        brush = edit.get_material_instance_texture_parameter_value(source,'_MaskTex')
        if not isinstance(brush,ue.Texture2D) or not brush.get_name().startswith('Eff_MeleeTrail_116_YZ_06_'):
            raise RuntimeError('原高光缺少 116 遮罩 '+source.get_name())
        brush_uv = edit.get_material_instance_vector_parameter_value(source,'_MaskTex_ST')
        face_tint = ue.LinearColor(.95,1.55,5.4,1) if opening else ue.LinearColor(.59,2.9,13,1)
    fade = edit.get_material_instance_scalar_parameter_value(source,'_AlphaFade')
    return configure_slash_material(
        source, 'MI_Pyrios_OpeningFace' if opening else name,
        textures={'_MaskTex': brush},
        vectors={'_MaskTex_ST': brush_uv,
                 '_MultiplyParticleColor': face_tint},
        scalars={'_PowerAlpha': 1.12 if opening else .95, '_AlphaFade': fade * (.36 if opening else .68)})


def show_slash_surface(system_name, emitter):
    # 空间斩起手只读三道世界空间切口。保留投影、折射和光源，避免再叠一圈旋转刀面。
    if system_name.startswith('NS_Pyrios_Normal03_') and emitter[:3] in SPACE_SWINGS:
        return False
    # 上挑的刃线与刃腹共用一张弧面，折射另走签名场。
    if system_name.startswith('NS_Pyrios_Normal02_'):
        return False
    if system_name.startswith('NS_Pyrios_Normal03_') and emitter.startswith('M14_'):
        return not emitter.endswith(('Smoke_trail_UEFX', 'Smoke_Head_UEFX'))
    return True


def restore_source_surfaces(system):
    """恢复原发射器的颜色绘制；扰动场、地面贴花各走自己的渲染器。"""
    surfaces = SOURCE_SURFACES.get(system.get_name(), {})
    changed = False
    for emitter, asset in surfaces.items():
        ids = LIB.authoring_get_renderer_identities(system, emitter)
        if not ids.succeeded or len(ids.renderers) != 1:
            raise RuntimeError(f'{emitter} 缺少唯一的原网格渲染器')
        renderer = ids.renderers[0]
        if not renderer.renderer_class.endswith('.NiagaraMeshRendererProperties'):
            raise RuntimeError(f'{emitter} 不是原刀面网格')
        index = renderer.renderer_index
        data = LIB.authoring_get_renderer_data(system, emitter, index)
        if not data.succeeded:
            raise RuntimeError(data.error)
        props = json.loads(data.property_values)
        meshes = [entry.get('mesh', {}).get('refPath') for entry in props.get('Meshes', [])]
        slots = props.get('OverrideMaterials', [])
        expected_mesh = SWEEP_MESH if emitter.startswith('M11_root_Trail_rot_') else BLADE_MESH
        opening_trail = (system.get_name() == 'NS_Pyrios_Normal01_MainComposition_2a7c90937cab'
                  and emitter == 'M00_root_Trail_rot_Smoke_trail')
        legacy = '/Game/Characters/Player/Pyrios/FX/Dawn/SM_Pyrios_OpeningSlashVolume.SM_Pyrios_OpeningSlashVolume'
        replace_shell = opening_trail and meshes == [legacy]
        if (meshes != [expected_mesh] and not replace_shell) or len(slots) != 1:
            raise RuntimeError(f'{emitter} 的刀面或材质槽与原配置不符')
        if slots[0].get('userParamBinding', {}).get('parameter', {}).get('name', 'None') != 'None':
            raise RuntimeError(f'{emitter} 的材质由运行时参数覆盖')
        material = ue.load_asset(MAT_DIR + asset)
        if not isinstance(material, ue.MaterialInstanceConstant) or not material.parent or not material.parent.get_name().startswith('M_ZZZFX_ProjectConfigured_'):
            raise RuntimeError(f'{emitter} 缺少原程序移植材质 {asset}')
        changed = align_mesh_origin(data, system.get_name(), emitter) or changed
        if replace_shell:
            mesh = ue.load_asset(expected_mesh)
            if not isinstance(mesh, ue.StaticMesh):
                raise RuntimeError('首刀缺少原弧面 ' + expected_mesh)
            renderer = ue.find_object(None, data.renderer_path)
            renderer.modify()
            mesh_slot = renderer.get_editor_property('meshes')[0]
            mesh_slot.mesh = mesh
            renderer.set_editor_property('meshes', [mesh_slot])
            changed = True
        path = slash_material(system.get_name(), emitter, material).get_path_name()
        enabled = show_slash_surface(system.get_name(), emitter)
        if props.get('bIsEnabled', True) == enabled and props.get('bOverrideMaterials') and slots[0].get('explicitMat', {}).get('refPath') == path:
            continue
        update = dict(bIsEnabled=enabled, bOverrideMaterials=True, OverrideMaterials=[dict(ExplicitMat=path)])
        result = LIB.authoring_set_renderer_data(system, emitter, index, json.dumps(update))
        if not result.succeeded:
            raise RuntimeError(result.error)
        changed = True
    for emitter in SOURCE_FIELDS.get(system.get_name(), ()):
        data = LIB.authoring_get_renderer_data(system, emitter, 0)
        if not data.succeeded or not data.renderer_class.endswith('.GGYGOSignedFieldMeshRendererProperties'):
            raise RuntimeError(f'{emitter} 缺少原折射网格')
        changed = align_mesh_origin(data, system.get_name(), emitter) or changed
    return changed


def set_project_surface_enabled(system, emitter, material_name, enabled):
    """只切换指定材质的网格绘制，保留同发射器上的折射、光源和地面层。"""
    ids = LIB.authoring_get_renderer_identities(system, emitter)
    if not ids.succeeded:
        raise RuntimeError(ids.error)
    for renderer in ids.renderers:
        if not renderer.renderer_class.endswith('.NiagaraMeshRendererProperties'):
            continue
        index = renderer.renderer_index
        data = LIB.authoring_get_renderer_data(system, emitter, index)
        if not data.succeeded:
            raise RuntimeError(data.error)
        props = json.loads(data.property_values)
        if not any(slot.get('explicitMat', {}).get('refPath', '').endswith('.' + material_name)
                   for slot in props.get('OverrideMaterials', [])):
            continue
        if props.get('bIsEnabled', True) == enabled:
            return False
        result = LIB.authoring_set_renderer_data(system, emitter, index, json.dumps(dict(bIsEnabled=enabled)))
        if not result.succeeded:
            raise RuntimeError(result.error)
        return True
    raise RuntimeError(f'{emitter} 找不到待替换的 {material_name}')

def disable_replaced_surface(system, emitter, material_name):
    return set_project_surface_enabled(system, emitter, material_name, False)


def align_slash_directions(system, tool, assign):
    """按本机原片的斩向校正原网格朝向。局部 Y 是角色前向，局部 Z 是竖直。"""
    from math import cos, radians, sin
    from zzz_fx_niagara_ue import NiagaraBuilder
    key = system.get_name()
    layers = [*SOURCE_SURFACES.get(key, {}), *SOURCE_FIELDS.get(key, ())]
    stamp = 'Pyrios.SourceSlashDirection'
    # 旧版已制作首刀亮面与空间斩。新增的首刀烟纹需要与原亮面共用同一朝向。
    if ue.EditorAssetLibrary.get_metadata_tag(system, stamp) == 'native-film-2':
        return False
    if ue.EditorAssetLibrary.get_metadata_tag(system, stamp) == 'native-film-1':
        layers = [n for n in layers if key.startswith('NS_Pyrios_Normal01_') and n.endswith(('Smoke_trail', 'Smoke_Head'))]
    work = []
    emitters = []
    for emitter in layers:
        if key.startswith('NS_Pyrios_Normal01_'):
            axis, angle = 'z', 180
        elif key.startswith('NS_Pyrios_Normal03_') and emitter.startswith('M00_'):
            axis, angle = 'y', -28
        elif emitter.startswith('M04_'):
            axis, angle = 'y', -38
        elif emitter.startswith('M09_'):
            axis, angle = 'y', -12
        else:
            continue
        v = sin(radians(angle)/2)
        axis_vector = f'float3(0,{v:.9f},0)' if axis == 'y' else f'float3(0,0,{v:.9f})'
        w = cos(radians(angle)/2)
        q = 'Particles.MeshOrientation'
        rotation = (f'float4({w:.9f}*{q}.xyz+{q}.w*{axis_vector}+cross({axis_vector},{q}.xyz),'
                    f'{w:.9f}*{q}.w-dot({axis_vector},{q}.xyz))')
        for script in ('ParticleSpawnScript','ParticleUpdateScript'):
            work.append(assign(script, emitter=emitter, SourceSlashOrientation=('Quat', rotation)))
        emitters.append(emitter)
    if not work:
        return False
    result = tool('GGYGOEditor.GGYGONiagaraCompileLibrary.ApplyAuthoringStackBatch',
                  system={'refPath':system.get_path_name()}, workItems=work)
    if not result.get('bApplied'):
        raise RuntimeError(result.get('error','原刀面方向制作失败'))
    binding = NiagaraBuilder.attribute_binding('Particles.SourceSlashOrientation')
    for emitter in emitters:
        result = LIB.authoring_set_renderer_data(system, emitter, 0, json.dumps({'MeshOrientationBinding':binding}))
        if not result.succeeded:
            raise RuntimeError(result.error)
    ue.EditorAssetLibrary.set_metadata_tag(system, stamp, 'native-film-2')
    return True
