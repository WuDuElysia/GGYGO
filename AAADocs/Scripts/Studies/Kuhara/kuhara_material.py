"""用导出主纹理与原材质色值建立可拆看的学习材质。项目近似采用红通道遮罩。"""
from pathlib import PurePosixPath
import unreal as ue
from kuhara_source import disk, material, sprite_texture

ROOT = "/Game/Characters/Player/055_kuhara/FX/Study"
EDIT = ue.EditorAssetLibrary
MEL = ue.MaterialEditingLibrary
TOOLS = ue.AssetToolsHelpers.get_asset_tools()


def save(asset):
    if not EDIT.save_loaded_asset(asset, False):
        raise RuntimeError("资产保存失败 " + asset.get_path_name())
    return asset


def texture(source):
    folder = ROOT + "/Textures/" + str(PurePosixPath(source).parent.relative_to("/Game/FX/Tex")) if source.startswith("/Game/FX/Tex/") else ROOT + "/Textures/Common"
    name = source.rsplit("/", 1)[-1]
    if EDIT.does_asset_exist(folder + "/" + name):
        return ue.load_asset(folder + "/" + name)
    task = ue.AssetImportTask()
    task.filename = str(disk(source, ".png"))
    task.destination_path = folder
    task.destination_name = name
    task.automated = True
    task.save = True
    TOOLS.import_asset_tasks([task])
    obj = ue.load_asset(folder + "/" + name)
    if not obj:
        raise RuntimeError("纹理导入失败 " + source)
    return obj


def master(additive, default, decal):
    folder = ROOT + "/Materials"
    name = "M_055_Layer_" + ("Decal" if decal else "Add" if additive else "Translucent")
    mat = ue.load_asset(folder + "/" + name) if EDIT.does_asset_exist(folder + "/" + name) else None
    if mat and EDIT.get_metadata_tag(mat, "NTE.LayerMaster") == "4":
        return mat
    if mat:
        if EDIT.get_metadata_tag(mat, "NTE.LayerMaster") not in ("building","1","2","3"):
            raise RuntimeError("同名材质已有其它作者 " + mat.get_path_name())
        MEL.delete_all_material_expressions(mat)
    else:
        mat = TOOLS.create_asset(name, folder, ue.Material, ue.MaterialFactoryNew())
    EDIT.set_metadata_tag(mat, "NTE.LayerMaster", "building")
    mat.set_editor_property("blend_mode", ue.BlendMode.BLEND_ADDITIVE if additive else ue.BlendMode.BLEND_TRANSLUCENT)
    mat.set_editor_property("shading_model", ue.MaterialShadingModel.MSM_UNLIT)
    if decal:
        mat.set_editor_property("material_domain", ue.MaterialDomain.MD_DEFERRED_DECAL)
    mat.set_editor_property("two_sided", True)
    mat.set_editor_property("used_with_niagara_ribbons", True)
    mat.set_editor_property("used_with_niagara_sprites", True)
    def node(cls, x, y):
        return MEL.create_material_expression(mat, cls, x, y)
    def link(a, output, b, port):
        if not MEL.connect_material_expressions(a, output, b, port):
            raise RuntimeError("材质接线失败 " + port)
    mask = node(ue.MaterialExpressionTextureSampleParameter2D if decal else ue.MaterialExpressionTextureSampleParameterSubUV, -900, -120)
    mask.set_editor_property("parameter_name", "Shape")
    mask.set_editor_property("texture", default)
    dark = node(ue.MaterialExpressionVectorParameter, -900, 120)
    dark.set_editor_property("parameter_name", "Edge")
    light = node(ue.MaterialExpressionVectorParameter, -900, 300)
    light.set_editor_property("parameter_name", "Core")
    for param in (dark, light):
        param.set_editor_property("default_value", ue.LinearColor(1,1,1,1))
    ramp = node(ue.MaterialExpressionLinearInterpolate, -590, 80)
    link(dark, "", ramp, "A")
    link(light, "", ramp, "B")
    link(mask, "R", ramp, "Alpha")
    particle = node(ue.MaterialExpressionDecalColor if decal else ue.MaterialExpressionParticleColor, -610, 340)
    color = node(ue.MaterialExpressionMultiply, -300, 90)
    tinted = node(ue.MaterialExpressionMultiply, -430, 80)
    link(ramp, "", tinted, "A")
    link(mask, "RGB", tinted, "B")
    color_mix = node(ue.MaterialExpressionLinearInterpolate, -200, 160)
    use_color = node(ue.MaterialExpressionScalarParameter, -430, 440)
    use_color.set_editor_property("parameter_name","UseTextureColor")
    link(ramp, "", color_mix, "A")
    link(tinted, "", color_mix, "B")
    link(use_color, "", color_mix, "Alpha")
    link(color_mix, "", color, "A")
    link(particle, "RGB", color, "B")
    opacity = node(ue.MaterialExpressionMultiply, -300, -120)
    # 白色占位图依靠原材质的程序形状。学习图用可调径向衰减显示软边。
    uv = node(ue.MaterialExpressionTextureCoordinate, -1460, -600)
    center = node(ue.MaterialExpressionConstant2Vector, -1460, -430)
    center.set_editor_property("r", .5)
    center.set_editor_property("g", .5)
    dist = node(ue.MaterialExpressionDistance, -1240, -540)
    link(uv, "", dist, "A")
    link(center, "", dist, "B")
    radius = node(ue.MaterialExpressionMultiply, -1020, -530)
    radius.set_editor_property("const_b", 2.)
    link(dist, "", radius, "A")
    invert = node(ue.MaterialExpressionOneMinus, -820, -520)
    link(radius, "", invert, "")
    clip = node(ue.MaterialExpressionSaturate, -620, -510)
    link(invert, "", clip, "")
    soft = node(ue.MaterialExpressionScalarParameter, -620, -700)
    soft.set_editor_property("parameter_name", "SoftShape")
    soft.set_editor_property("default_value", 0.)
    blend = node(ue.MaterialExpressionLinearInterpolate, -420, -500)
    blend.set_editor_property("const_a", 1.)
    link(clip, "", blend, "B")
    link(soft, "", blend, "Alpha")
    alpha = node(ue.MaterialExpressionMultiply, -220, -400)
    coverage = node(ue.MaterialExpressionMultiply, -600, -220)
    link(mask, "R", coverage, "A")
    link(mask, "A", coverage, "B")
    link(coverage, "", alpha, "A")
    link(blend, "", alpha, "B")
    link(alpha, "", opacity, "A")
    link(particle, "A", opacity, "B")
    if not MEL.connect_material_property(color, "", ue.MaterialProperty.MP_EMISSIVE_COLOR) or not MEL.connect_material_property(opacity, "", ue.MaterialProperty.MP_OPACITY):
        raise RuntimeError("材质输出接线失败")
    MEL.recompile_material(mat)
    EDIT.set_metadata_tag(mat, "NTE.LayerMaster", "4")
    return save(mat)


def instance(pkg):
    info = sprite_texture(pkg)
    if not info:
        return None
    name = "MI_055_" + pkg.rsplit("/", 1)[-1]
    folder = ROOT + "/Materials/Instances"
    obj = ue.load_asset(folder + "/" + name) if EDIT.does_asset_exist(folder + "/" + name) else None
    if obj and EDIT.get_metadata_tag(obj, "NTE.SourceMaterial") != pkg:
        raise RuntimeError("同名实例已绑定其它材质 " + obj.get_path_name())
    if obj and EDIT.get_metadata_tag(obj, "NTE.MaterialRevision") == "4":
        return obj
    tex = texture(info[1])
    source = material(pkg)
    base = master("Additive" in source.get("blend", ""), tex, "/Decal/" in pkg)
    obj = obj or TOOLS.create_asset(name, folder, ue.MaterialInstanceConstant, ue.MaterialInstanceConstantFactoryNew())
    MEL.set_material_instance_parent(obj, base)
    MEL.set_material_instance_texture_parameter_value(obj, "Shape", tex)
    soft = info[1].rsplit("/", 1)[-1].lower() in ("t_white","white")
    MEL.set_material_instance_scalar_parameter_value(obj, "SoftShape", float(soft))
    # Use Lerp Color 表示按材质的两端颜色着色，避免把遮罩的多个通道显示成彩色。
    use_color = info[0] == "Main" and not source["switches"].get("Use Lerp Color", False)
    MEL.set_material_instance_scalar_parameter_value(obj, "UseTextureColor", float(use_color))
    colors = source["colors"]
    for param, options in (("Edge", ("Right Color","Main Color","Color")), ("Core", ("Left Color","Main Color","Color"))):
        val = next((colors[c] for c in options if c in colors), dict(R=1, G=1, B=1))
        MEL.set_material_instance_vector_parameter_value(obj, param, ue.LinearColor(*(val[k] for k in "RGB"), 1))
    MEL.update_material_instance(obj)
    EDIT.set_metadata_tag(obj, "NTE.SourceMaterial", pkg)
    EDIT.set_metadata_tag(obj, "NTE.MaterialRevision", "4")
    return save(obj)
