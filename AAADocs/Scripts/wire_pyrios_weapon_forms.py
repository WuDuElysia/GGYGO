"""按 Pyrois_WeaponControl 和强化普攻材质调用制作角色动画曲线及剑身材质。"""
from pathlib import Path
import sys
import unreal as ue

PROJECT = Path(ue.Paths.convert_relative_path_to_full(ue.Paths.project_dir()))
sys.path.insert(0, str(PROJECT / "AAADocs/Scripts"))
from build_pyrios_materials import node, connect, scalar_param, add_custom

BASE = "/Game/Characters/Player/Pyrios/"
MAT = BASE + "Materials/Generated/"
SEQ = BASE + "Animation/Avatar_Male_Size03_Pyrois_Ani_Attack_Normal_"
E = ue.EditorAssetLibrary
M = ue.MaterialEditingLibrary
MP = ue.MaterialProperty
FLOAT = ue.CustomMaterialOutputType.CMOT_FLOAT1
ACTIVE, FORM, GLOW = "PyriosWeaponWindow", "PyriosWeaponForm", "PyriosWeaponEmission"
# 帧为源动作内的 60 Hz 帧。1 直剑，-1 长弧刃，0 两把均收起。
FORMS = {
    "01": [(0, 0), (2, 1), (61, 0)], "01_End": [(0, 0)],
    "02": [(0, 1)], "02_End": [(0, 1), (30, 0)],
    "03": [(0, 1), (10, -1)], "03_End": [(0, -1), (150, 0)],
}
for i, end in enumerate((98, 83, 130, 71), 1):
    FORMS[f"Enhance_{i:02d}"] = [(0, -1)]
    FORMS[f"Enhance_{i:02d}_End"] = [(0, -1), (end, 0)]
EMISSION = {"Enhance_03": [(0, 0), (45, 1)], "Enhance_03_End": [(0, 1), (30, 0)],
            "Enhance_04": [(0, 1), (30, 0)]}


def save(asset):
    if not E.save_loaded_asset(asset, only_if_is_dirty=False):
        raise RuntimeError("保存失败 " + asset.get_path_name())


def put_curve(seq, name, keys):
    cid = ue.AnimationCurveIdentifier()
    cid.set_curve_identifier(name, ue.RawCurveTrackTypes.RCT_FLOAT)
    ctrl = seq.get_editor_property("Controller")
    if not ue.AnimationLibrary.does_curve_exist(seq, name, ue.RawCurveTrackTypes.RCT_FLOAT):
        if not ctrl.add_curve(cid, should_transact=False):
            raise RuntimeError("无法新建曲线 " + name)
    values = []
    for frame, value in keys:
        k = ue.RichCurveKey()
        # ACL 按 60 Hz 重采样。边界向前 10 微秒，避免浮点采样把阶跃推迟一帧。
        k.time = max(0.0, frame / 60.0 - 0.00001)
        k.value = value
        k.interp_mode = ue.RichCurveInterpMode.RCIM_CONSTANT
        values.append(k)
    if not ctrl.set_curve_keys(cid, values, should_transact=False):
        raise RuntimeError("无法写入曲线 " + name)


def wire_sequences():
    assets = {n: ue.load_asset(SEQ+n) for n in FORMS}
    skel = assets["01"].get_editor_property("skeleton")
    for n, seq in assets.items():
        if not seq or seq.get_editor_property("skeleton") != skel:
            raise RuntimeError("源动画或骨架不符 " + n)
        rate = seq.get_editor_property("DataModelInterface").get_frame_rate()
        if rate.numerator != 60 * rate.denominator:
            raise RuntimeError("采样率不符 " + n)
    for key in (ACTIVE, FORM, GLOW):
        if key not in map(str, skel.get_curve_meta_data_names()):
            skel.add_curve_meta_data(key, False)
        skel.set_curve_meta_data_material(key, True)
    save(skel)
    for n, seq in assets.items():
        put_curve(seq, ACTIVE, [(0, 1)])
        put_curve(seq, FORM, FORMS[n])
        if n in EMISSION:
            put_curve(seq, GLOW, EMISSION[n])
        save(seq)


def mask_texture():
    name = "Pyrois_Weapon_StraightUV"
    folder = BASE + "Materials/Texture"
    tex = ue.load_asset(folder + "/" + name) if E.does_asset_exist(folder + "/" + name) else None
    if not tex:
        task = ue.AssetImportTask()
        task.filename = str(PROJECT / ("AAADocs/Assets/Pyrios/Rendering/" + name + ".png"))
        task.destination_path, task.automated, task.save = folder, True, False
        ue.AssetToolsHelpers.get_asset_tools().import_asset_tasks([task])
        tex = ue.load_asset(folder + "/" + name)
    if not tex:
        raise RuntimeError("缺少武器 UV 分区")
    tex.set_editor_property("srgb", False)
    tex.set_editor_property("compression_settings", ue.TextureCompressionSettings.TC_MASKS)
    tex.set_editor_property("mip_gen_settings", ue.TextureMipGenSettings.TMGS_NO_MIPMAPS)
    tex.set_editor_property("filter", ue.TextureFilter.TF_NEAREST)
    save(tex)
    return tex


def mask_graph(mat, tex, outline, weapon_index):
    marker = "Pyrios weapon form visibility"
    if any(isinstance(e, ue.MaterialExpressionCustom) and e.get_editor_property("description")==marker
           for e in M.get_material_expressions(mat)):
        return
    opacity = M.get_material_property_input_node(mat, MP.MP_OPACITY_MASK)
    pins = []
    if outline:
        if not opacity:
            raise RuntimeError("描边缺少原遮罩")
        pins.append(("Hull", opacity, M.get_material_property_input_node_output_name(mat, MP.MP_OPACITY_MASK)))
        idx = scalar_param(mat,"OutlineSlotIndex",-1350,1100,-1)
        pins.append(("Slot",idx,""))
    lookup = node(mat,ue.MaterialExpressionTextureSample,-1350,1400,texture=tex,
                  sampler_type=ue.MaterialSamplerType.SAMPLERTYPE_MASKS)
    pins += [("Straight", lookup, "R"),
             ("Window", scalar_param(mat,ACTIVE,-1350,1650,0), ""),
             ("Form", scalar_param(mat,FORM,-1350,1820,0), "")]
    # 原片段与基础姿态混合时，两个曲线同权重，保持帧边界的判别。
    code = "float show = Window <= 0.0001 ? 1 : ((Straight > 0.5 ? Form : -Form) > 0.5 * Window ? 1 : 0);"
    code += f" return Hull * (abs(Slot - {weapon_index}.0) < 0.5 ? show : 1);" if outline else " return show;"
    expr = add_custom(mat,-750,1300,code,pins,marker,FLOAT)
    if not M.connect_material_property(expr,"",MP.MP_OPACITY_MASK):
        raise RuntimeError("武器遮罩接线失败")


def wire_materials():
    mesh=ue.load_asset(BASE+"Avatar_Male_Size03_Pyrois_Model")
    slots=[str(s.material_slot_name) for s in mesh.materials]
    index=slots.index("MAT_Pyrois_Weapon01")
    weapon=ue.load_asset(MAT+"MI_Pyrois_Weapon01")
    master=weapon.parent
    outline=ue.load_asset(MAT+"M_Pyrois_Outline")
    tex=mask_texture()
    for mat,is_outline in ((outline,True),(master,False)):
        mask_graph(mat,tex,is_outline,index)
        if not is_outline:
            expressions=M.get_material_expressions(mat)
            marker="Pyrios weapon secondary emission window"
            if not any(isinstance(e,ue.MaterialExpressionCustom) and e.get_editor_property("description")==marker for e in expressions):
                custom=next(e for e in expressions if isinstance(e,ue.MaterialExpressionCustom)
                            and "_SecondaryEmission.x" in e.get_editor_property("code"))
                src=next(e for e in expressions if isinstance(e,ue.MaterialExpressionVectorParameter)
                         and str(e.get_editor_property("parameter_name"))=="_SecondaryEmission")
                gate=scalar_param(mat,GLOW,-3300,2300,0)
                slot=scalar_param(mat,"PyriosWeaponSurface",-3300,2450,0)
                result=add_custom(mat,-2940,2250,"return max(Base, (Weapon > 0.5 && Window > 0.001) ? 1.0 : 0.0);",
                      [("Base",src,"R"),("Weapon",slot,""),("Window",gate,"")],marker,FLOAT)
                connect(result,custom,"_SecondaryEmission")
        M.recompile_material(mat)
        save(mat)
    overrides=weapon.get_editor_property("base_property_overrides")
    overrides.set_editor_property("bOverride_BlendMode",True)
    overrides.set_editor_property("BlendMode",ue.BlendMode.BLEND_MASKED)
    weapon.set_editor_property("base_property_overrides",overrides)
    M.set_material_instance_scalar_parameter_value(weapon,"PyriosWeaponSurface",1)
    # 原 MAT 的这两个槽为空；原 ShaderLab 对这两个空槽都指定 white。
    white=ue.load_asset("/Engine/EngineResources/WhiteSquareTexture")
    for name in ("SecondaryEmissionTex","SecondaryEmissionMaskTex"):
        M.set_material_instance_texture_parameter_value(weapon,name,white)
    M.update_material_instance(weapon)
    save(weapon)


def wire_character():
    bp=ue.load_asset("/Game/BP/Character/Player/BP_PC_Pyrios")
    cdo=ue.get_default_object(bp.generated_class())
    mesh=cdo.mesh
    mesh.modify()
    mesh.set_editor_property("bPropagateCurvesToFollowers",True)
    bp.modify()
    save(bp)


if __name__=="__main__":
    wire_materials()
    wire_sequences()
    wire_character()
