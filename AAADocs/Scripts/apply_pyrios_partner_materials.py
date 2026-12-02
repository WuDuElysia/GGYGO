"""把处决替身的两份 NapAvatarStandard 原材质接到项目已有角色着色器。"""
import json
from pathlib import Path
import re
import sys

import unreal as ue

sys.path.insert(0, str(Path(__file__).resolve().parent))
import pyrios_material_plan as plan

ROOT = Path(ue.Paths.convert_relative_path_to_full(ue.Paths.project_dir()))
RIGS = ROOT / "Saved/Codex/PyriosOriginalPresentation/PartnerRigs"
ASSETS = "/Game/Characters/Player/Pyrios/Cinematics/ExecutePartners"
MATS = ASSETS + "/Materials"
SHADER = Path("F:/AnimeStudio/Exports/Shader/ZZZ_20260925/PyriosFullText/miHoYo_Character_NapAvatarStandard.shader")
MEL = ue.MaterialEditingLibrary
LIB = ue.EditorAssetLibrary


def default_texture(world, kind, srgb):
    if kind not in ("linearGray", "gray", "white"):
        raise ValueError("未识别的着色器默认纹理：" + kind)
    name = "T_SourceDefault_" + kind + ("_sRGB" if srgb else "_Linear")
    path = MATS + "/" + name
    if LIB.does_asset_exist(path):
        return LIB.load_asset(path)
    level = 1.0 if kind == "white" else 0.5
    # 目标是带 sRGB 标志的原灰色值，写入时按场景线性值编码。
    if srgb and kind == "gray":
        level = plan.unity_gamma_to_linear(level)
    color = ue.LinearColor(level, level, level, 1)
    rt = ue.RenderingLibrary.create_render_target2d(world, 4, 4, ue.TextureRenderTargetFormat.RTF_RGBA16F, color)
    ue.RenderingLibrary.clear_render_target2d(world, rt, color)
    compression = ue.TextureCompressionSettings.TC_DEFAULT if srgb else ue.TextureCompressionSettings.TC_HDR
    tex = ue.RenderingLibrary.render_target_create_static_texture2d_editor_only(
        rt, path, compression, ue.TextureMipGenSettings.TMGS_NO_MIPMAPS)
    if not tex or tex.get_path_name().split('.')[0] != path:
        raise RuntimeError("默认纹理未创建在目标包：" + path)
    tex.set_editor_property("srgb", srgb)
    if not LIB.save_loaded_asset(tex, False):
        raise RuntimeError("默认纹理未保存：" + path)
    return tex


def make_material(source, shaderlab, world, model_plan, inputs, colors):
    data = json.loads(source.read_bytes())
    if data["m_Shader"]["m_PathID"] != 3888839570379262989:
        raise ValueError("替身着色器不符")
    data["m_Shader"]["Name"] = plan.SHADER_NAME
    envs = data["m_SavedProperties"]["m_TexEnvs"]
    textures = {}
    slots = {**plan.TEXTURE_SOURCES, **plan.OPTIONAL_TEXTURE_SOURCES}
    slots.update({f"MatCapTex{i}": "_MatCapTex" + (str(i) if i>1 else "") for i in range(1,6)})
    for slot, prop in slots.items():
        if not envs[prop]["m_Texture"]["IsNull"]:
            raise ValueError("源材质指定了纹理，需要导入该纹理：" + prop)
        match = re.search(re.escape(prop) + r'\s*\([^\n]+?=\s*"([^"]+)"', shaderlab)
        if not match:
            raise ValueError("缺少着色器声明：" + prop)
        tex = default_texture(world,match.group(1),model_plan["slot_srgb"][slot])
        textures[slot] = tex
        if slot in plan.TEXTURE_SOURCES:
            # 原材质未覆盖此槽，ShaderLab 已给出实际采样值。
            envs[prop]["m_Texture"] = {"IsNull":False,"Name":tex.get_name()}
    params, _ = plan.material_plan(data, inputs, colors)
    name = "MI_" + source.stem.removeprefix("MAT_")
    path = MATS + "/" + name
    parent = LIB.load_asset("/Game/Characters/Player/Pyrios/Materials/Generated/MI_Pyrois_Body_1")
    if not parent:
        raise ValueError("缺少已接入项目光照的 NapAvatarStandard 材质")
    if LIB.does_asset_exist(path):
        mi = LIB.load_asset(path)
        if LIB.get_metadata_tag(mi, "OriginalMaterial") != source.stem:
            raise ValueError("已有其它材质：" + path)
    else:
        mi = ue.AssetToolsHelpers.get_asset_tools().create_asset(name,MATS,ue.MaterialInstanceConstant,
                                                                 ue.MaterialInstanceConstantFactoryNew())
    MEL.set_material_instance_parent(mi,parent)
    for slot,tex in textures.items():
        MEL.set_material_instance_texture_parameter_value(mi,slot,tex)
        if MEL.get_material_instance_texture_parameter_value(mi,slot)!=tex:
            raise ValueError("纹理参数未生效：" + slot)
    for param,rgba in params.items():
        MEL.set_material_instance_vector_parameter_value(mi,param,ue.LinearColor(*rgba))
        actual=MEL.get_material_instance_vector_parameter_value(mi,param)
        if any(abs(v-w)>1e-4*max(1,abs(w)) for v,w in zip((actual.r,actual.g,actual.b,actual.a),rgba)):
            raise ValueError("材质参数未生效：" + param)
    LIB.set_metadata_tag(mi,"OriginalMaterial",source.stem)
    if not LIB.save_loaded_asset(mi,False): raise RuntimeError("无法保存 " + path)
    return mi


def main():
    datasets = ROOT/"AAADocs/Assets/Pyrios/Rendering"
    model_plan = plan.load_plan(datasets/"UnityMaterials",datasets/"Pyrios_Toon_Globals.json")
    inputs,colors = plan.load_inputs()
    with SHADER.open(encoding="utf8") as stream:
        properties=stream.read(240000)
    world=ue.get_editor_subsystem(ue.UnrealEditorSubsystem).get_editor_world()
    known={}
    for i in (1,2,3):
        mesh=LIB.load_asset(ASSETS+f"/Type0{i}/Monster_PyroisExecute_0{i}_Model")
        slots = list(mesh.materials)
        for slot in slots:
            name=str(slot.get_editor_property("material_slot_name"))
            src=RIGS/str(i)/"Animator/Materials"/(name+".json")
            raw=src.read_bytes()
            if name not in known:
                known[name]=(raw,make_material(src,properties,world,model_plan,inputs,colors))
            if raw!=known[name][0]:
                raise ValueError("同名替身材质的原包数值不同：" + name)
            slot.set_editor_property("material_interface",known[name][1])
        mesh.set_editor_property("materials",slots)
        if not LIB.save_loaded_asset(mesh,False):
            raise RuntimeError("无法保存替身材质槽")
        ue.log(f"PYRIOS_PARTNER_MATERIAL type={i} slots={len(mesh.materials)}")


if __name__ == "__main__":
    main()
