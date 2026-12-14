"""@file eden_conifers.py
@brief 星庭林带的四档原型、针叶遮罩和远景投影共用的材质。
"""

import unreal as ue

from eden_blueprints import AS, ROOT, need
from eden_pcg import FLORA_LODS, check_flora_lods
from eden_reeds import custom
from eden_soil import ED, MP, ST, TC, load_texture_set

ATLAS = "T_EdenConifer"
KEYS = {"SilverFir": (4304, 2434, 1232, 8), "BlueSpruce": (3520, 1986, 1008, 8)}
MATERIAL = ROOT + "/Materials/M_Eden_Conifer"

# UV1.x 为烘焙枝下遮光，UV1.y 低位区分两树种，高位用于实机检查当前层级。
# 远景图集已经写入遮光，因此投影板传入 1。
COLOR = """
float cool = fmod(round(Data.y),2.);
float sun = saturate(Marks.r*Data.x*1.35);
float3 dark = float3(.009,.036,.047);
float3 needle = lerp(float3(.09,.295,.152),float3(.097,.257,.265),cool*.68+Variation*.32);
float3 c = lerp(dark,needle,sun*sun);
c += float3(.113,.108,.019)*smoothstep(.33,.9,Marks.g)*sun;
float3 wood = lerp(float3(.026,.021,.026),float3(.205,.104,.07),sun);
return lerp(c,wood,Marks.b)*(.80+.47*Variation);
"""


def shade(mat, import_one, save, expr, link, apply):
    mat.set_editor_properties(
        dict(blend_mode=ue.BlendMode.BLEND_MASKED, opacity_mask_clip_value=0.31, dithered_lod_transition=True)
    )
    texture = load_texture_set(import_one, save, {ATLAS: TC.TC_MASKS})[ATLAS]
    # 图集顶部是透明枝梢，底行是实心树皮。跨边界重复采样会把枝梢连成一条细线。
    border = ue.TextureAddress.TA_CLAMP
    if any(texture.get_editor_property(axis) != border for axis in ("address_x", "address_y")):
        texture.modify()
        texture.set_editor_properties(dict(address_x=border, address_y=border))
        save(texture)
    sample = expr(
        ue.MaterialExpressionTextureSampleParameter2D,
        -1170,
        -390,
        texture=texture,
        parameter_name=ATLAS,
        sampler_type=ST.SAMPLERTYPE_MASKS,
        group="针束、树皮和远景",
    )
    data = expr(ue.MaterialExpressionTextureCoordinate, -1120, 30, coordinate_index=1)
    variation = expr(ue.MaterialExpressionPerInstanceRandom, -1120, 218)
    color = custom(
        expr, link, "针尖受光、枝下遮蔽与树种色差", 20, COLOR, dict(Marks=sample, Data=data, Variation=variation)
    )
    apply(sample, MP.MP_OPACITY_MASK, "A")
    apply(color, MP.MP_BASE_COLOR)
    fill = expr(ue.MaterialExpressionMultiply, -215, 170, const_b=0.26)
    link(color, fill, "A")
    apply(fill, MP.MP_EMISSIVE_COLOR)
    apply(expr(ue.MaterialExpressionConstant, -280, 310, r=0.81), MP.MP_ROUGHNESS)
    apply(expr(ue.MaterialExpressionConstant, -280, 435, r=0.12), MP.MP_SPECULAR)
    ED.layout_material_expressions(mat)
    errors = ED.recompile_material(mat)
    need(not errors, f"针叶材质错误 {errors}")


def inspect(key, mesh):
    sm = ue.get_editor_subsystem(ue.StaticMeshEditorSubsystem)
    need(mesh and not sm.get_nanite_settings(mesh).get_editor_property("enabled"), key + " 未使用手工层级")
    need(len(mesh.get_editor_property("static_materials")) == 1, key + " 应只包含一个材质槽")
    check_flora_lods(key, mesh)
    for i, budget in enumerate(KEYS[key]):
        faces = mesh.get_num_triangles(i)
        need(faces == budget, f"{key} 第 {i} 档面数异常 {faces}")
        need(mesh.get_num_sections(i) == 1 and sm.get_num_uv_channels(mesh, i) == 2, key + " 截面或 UV 缺失")
        mat = mesh.get_material(sm.get_lod_material_slot(mesh, i, 0))
        need(mat and mat.get_outermost().get_name() == MATERIAL, key + " 材质错误")
    need(
        mat.get_editor_property("blend_mode") == ue.BlendMode.BLEND_MASKED
        and mat.get_editor_property("dithered_lod_transition")
        and ED.get_material_property_input_node(mat, MP.MP_OPACITY_MASK)
        and not ED.get_material_property_input_node(mat, MP.MP_WORLD_POSITION_OFFSET),
        key + " 针叶层级不符",
    )
    textures = ED.get_used_textures(mat)
    need([t.get_name() for t in textures] == [ATLAS], key + " 图集错误")
    need(all(textures[0].get_editor_property(axis) == ue.TextureAddress.TA_CLAMP
             for axis in ("address_x", "address_y")), key + " 图集边缘可能串色")


def make_tree(key, folder, import_one, material, save, *, update=False):
    """按原路径更新两棵母树，不重新生成 PCG 落点。"""
    sm = ue.get_editor_subsystem(ue.StaticMeshEditorSubsystem)
    name = "SM_Eden_" + key
    path = ROOT + "/Meshes/Flora/" + name
    mesh = AS.load_asset(path) if AS.does_asset_exist(path) else None
    if mesh and not update:
        inspect(key, mesh)
        return mesh
    if mesh:
        need(
            isinstance(mesh, ue.StaticMesh)
            and len(mesh.get_editor_property("static_materials")) == 1
            and mesh.get_material(0) == material,
            key + " 存在其它材质",
        )
    files = [folder / (name + suffix + ".fbx") for suffix in ("", "_LOD1", "_LOD2", "_LOD3")]
    for f in files:
        need(f.is_file(), "缺少针叶林源文件 " + str(f))
    mesh = import_one("SM_" + key, True, update_mesh=bool(mesh))
    mesh.modify()
    settings = sm.get_nanite_settings(mesh)
    if settings.get_editor_property("enabled"):
        settings.set_editor_property("enabled", False)
        sm.set_nanite_settings(mesh, settings, True)
    if sm.get_lod_count(mesh) > 1:
        need(sm.remove_lods(mesh), "无法清除原有层级")
    for i in range(1, 4):
        need(sm.import_lod(mesh, i, str(files[i])) == i, f"{key} 第 {i} 档导入失败")
    sizes = [1.0] + [size for size, _ in FLORA_LODS[key]]
    need(sm.set_lod_screen_sizes(mesh, sizes), key + " 距离设置失败")
    mesh.set_material(0, material)
    for i in range(4):
        sm.set_lod_material_slot(mesh, 0, i, 0)
    # 旧树和 FBX 的材质槽名称不同。所有截面已指回同一槽，移除导入时新增的空槽。
    slots = mesh.get_editor_property("static_materials")
    if len(slots) > 1:
        mesh.set_editor_property("static_materials", [slots[0]])
    inspect(key, mesh)
    save(mesh)
    return mesh
