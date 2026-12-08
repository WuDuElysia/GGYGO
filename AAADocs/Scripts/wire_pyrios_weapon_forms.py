"""按 Pyrois_WeaponControl 和强化普攻材质调用制作角色动画曲线及剑身材质。"""
from pathlib import Path
import sys
import json
import unreal as ue

PROJECT = Path(ue.Paths.convert_relative_path_to_full(ue.Paths.project_dir()))
sys.path.insert(0, str(PROJECT / "AAADocs/Scripts"))
from build_pyrios_materials import node, connect, scalar_param, add_custom, compile_surface

BASE = "/Game/Characters/Player/Pyrios/"
MAT = BASE + "Materials/Generated/"
ANIMATION = BASE + "Animation/"
PREFIX = "Avatar_Male_Size03_Pyrois_Ani_"
SOURCE_WINDOWS = PROJECT / "AAADocs/Assets/Pyrios/Rendering/Pyrois_WeaponWindows.json"
E = ue.EditorAssetLibrary
M = ue.MaterialEditingLibrary
MP = ue.MaterialProperty
FLOAT = ue.CustomMaterialOutputType.CMOT_FLOAT1
ACTIVE, FORM, GLOW = "PyriosWeaponWindow", "PyriosWeaponForm", "PyriosWeaponEmission"
BOTH = "PyriosBothWeaponsVisible"
EMISSION = {
    "Attack_Normal_Enhance_03": [(0, 0), (45, 1)],
    "Attack_Normal_Enhance_03_End": [(0, 1), (30, 0)],
    "Attack_Normal_Enhance_04": [(0, 1), (30, 0)],
    # Pyrois_Attack_Normal_Enhance_03_MaterialEffect 的同一 MaterialModifier 覆盖两个切入状态。
    "SwitchIn_Attack_Ex_01_01": [(0, 0), (60, 1)],
    "SwitchIn_Attack_Ex_01_02": [(0, 1), (30, 0)],
}


def weapon_keys(entry):
    """两个 Renderer 各有自己的显示窗口，端点按源状态的 60 Hz 半开区间读取。"""
    straight = entry.get("straight", [])
    arc = entry.get("arc", [])
    frames = sorted({0} | {f for bounds in straight + arc for f in bounds if f is not None})
    form_keys, overlap_keys = [], []
    for f in frames:
        a = any(lo <= f and (hi is None or f < hi) for lo, hi in straight)
        b = any(lo <= f and (hi is None or f < hi) for lo, hi in arc)
        form = -1 if b else int(a)
        overlap = int(a and b)
        if not form_keys or form != form_keys[-1][1]:
            form_keys.append((f, form))
        if not overlap_keys or overlap != overlap_keys[-1][1]:
            overlap_keys.append((f, overlap))
    return form_keys, overlap_keys


def animation_path(clip):
    folder, _, name = clip.rpartition("/")
    return ANIMATION + (folder + "/" if folder else "") + PREFIX + name


def state_path(state, entry):
    if entry.get("variant"):
        return ANIMATION + "StateVariants/AS_Pyrios_" + state
    return animation_path(entry["clip"])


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
    states = json.loads(SOURCE_WINDOWS.read_text(encoding="utf8"))
    skeleton = ue.load_asset(BASE + "Avatar_Male_Size03_Pyrois_Model_Skeleton")
    jobs = {}
    for state, entry in states.items():
        source_path = animation_path(entry["clip"])
        path = state_path(state, entry)
        form, overlap = weapon_keys(entry)
        curves = {ACTIVE: [(0, 1)], FORM: form, BOTH: overlap, GLOW: EMISSION.get(state, [(0, 0)])}
        if path in jobs:
            if curves != jobs[path][1]:
                raise RuntimeError("同一动画的状态曲线冲突 " + state)
            continue
        seq = ue.load_asset(source_path)
        if not seq or seq.get_editor_property("skeleton") != skeleton:
            raise RuntimeError("源动画或骨架不符 " + source_path)
        rate = seq.get_editor_property("DataModelInterface").get_frame_rate()
        if rate.numerator != 60 * rate.denominator:
            raise RuntimeError("采样率不符 " + source_path)
        jobs[path] = (source_path, curves)
    for key in (ACTIVE, FORM, BOTH, GLOW):
        if key not in map(str, skeleton.get_curve_meta_data_names()):
            skeleton.add_curve_meta_data(key, False)
        skeleton.set_curve_meta_data_material(key, True)
    save(skeleton)
    for path, (source_path, curves) in jobs.items():
        if path != source_path and not E.does_asset_exist(path):
            if not E.duplicate_asset(source_path, path):
                raise RuntimeError("创建独立状态动作失败 " + path)
        seq = ue.load_asset(path)
        for name, keys in curves.items():
            if keys == [(0, 0)] and not ue.AnimationLibrary.does_curve_exist(seq, name, ue.RawCurveTrackTypes.RCT_FLOAT):
                continue
            put_curve(seq, name, [(f, v) for f, v in keys if f <= round(seq.sequence_length * 60)])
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
    code = (
        "float show = Window > 0.0001 && ((Straight > 0.5 && Both > 0.5 * Window) || "
        "(Straight > 0.5 ? Form : -Form) > 0.5 * Window) ? 1 : 0;"
    )
    code += f" return Hull * (abs(Slot - {weapon_index}.0) < 0.5 ? show : 1);" if outline else " return show;"
    for expr in M.get_material_expressions(mat):
        if isinstance(expr, ue.MaterialExpressionCustom) and expr.get_editor_property("description") == marker:
            pins = list(expr.get_editor_property("inputs"))
            if "Both" not in {str(p.get_editor_property("input_name")) for p in pins}:
                overlap_parameter = scalar_param(mat, BOTH, -1350, 1980, 0)
                pin = ue.CustomInput()
                pin.set_editor_property("input_name", "Both")
                expr.set_editor_property("inputs", pins + [pin])
                connect(overlap_parameter, expr, "Both")
            expr.set_editor_property("code", code)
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
             ("Form", scalar_param(mat,FORM,-1350,1820,0), ""),
             ("Both", scalar_param(mat,BOTH,-1350,1980,0), "")]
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
        compile_surface(mat)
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
    if mesh.get_editor_property("bPropagateCurvesToFollowers"):
        return
    mesh.modify()
    mesh.set_editor_property("bPropagateCurvesToFollowers",True)
    bp.modify()
    save(bp)


if __name__=="__main__":
    wire_materials()
    wire_sequences()
    wire_character()
