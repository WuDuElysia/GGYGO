"""@file apply_eden_meadow.py
@brief 定向重建星庭的地表、水面、神树或山景材质，保留贴图和布景。"""

import sys
import traceback
from pathlib import Path

import unreal as ue

sys.path.insert(0, str(Path(__file__).resolve().parent))
from build_eden import ROOT, AS, make_material, need, save
from eden_pcg import WIND_MESHES, FLORA_LODS, bind_field_material, field_slots, check_flora_lods
from eden_soil_layers import TEXTURES
from walk_eden import OUT, inspect_surfaces


def apply_field():
    near = need(AS.load_asset(ROOT + "/Materials/M_Eden_Silkgrass"), "缺少近景草材质")
    path = ROOT + "/Materials/M_Eden_Silkgrass_Field"
    field = AS.load_asset(path) if AS.does_asset_exist(path) else None
    meshes = {}
    for key in sorted(WIND_MESHES):
        mesh = need(AS.load_asset(f"{ROOT}/Meshes/Flora/SM_Eden_{key}"), key)
        current = check_flora_lods(key, mesh, allow_previous=True)
        field_slots(mesh, near, field)
        meshes[key] = mesh, current
    parameters = ue.MaterialEditingLibrary.get_vector_parameter_names(field) if field else []
    refresh = bool(field and "FieldTint" not in map(str, parameters))
    field = make_material("Silkgrass_Field", None, None, None, rebuild=refresh)
    changed = []
    sm = ue.get_editor_subsystem(ue.StaticMeshEditorSubsystem)
    for key, (mesh, current) in meshes.items():
        bound = bind_field_material(mesh, near, field)
        if not current:
            mesh.modify()
            sizes = [1.] + [size for size, _ in FLORA_LODS[key]]
            need(sm.set_lod_screen_sizes(mesh, sizes), key + " 写入屏占比失败")
        if bound or not current:
            check_flora_lods(key, mesh)
            save(mesh)
            changed.append(key)
    ue.log(f"EDEN_FIELD_OK changed={changed}")


def refresh_bower(world):
    """在正式图之外更新一个共用叶簇和三个池心共用的倒影图，不重建关卡或水面。"""
    from build_eden import SOURCE, import_one

    name = "SM_CrownBower"
    old = need(AS.load_asset(ROOT+"/Meshes/"+name), "缺少外冠叶簇")
    mat = need(AS.load_asset(ROOT+"/Materials/M_Eden_HighCanopy"), "缺少外冠材质")
    need(len(old.get_editor_property("static_materials")) == 1 and old.get_material(0) == mat, "叶簇材质槽有变化")
    before = old.get_bounds()
    need(AS.does_asset_exist(ROOT+"/Textures/T_EdenShore"), "缺少原静态倒影")
    with (SOURCE/"T_EdenShore.png").open("rb") as image:
        need(image.read(26)[16:] == bytes.fromhex("00000400 00000400 08 06"), "需要 1024 方形 RGBA 倒影图")
    mesh = import_one(name, True, update_mesh=True)
    after = mesh.get_bounds()
    need((before.origin-after.origin).length() < 20. and (before.box_extent-after.box_extent).length() < 20.,
         "叶簇局部包围盒变化超过 20 厘米，请检查 FBX 的原点和单位")
    need(len(mesh.get_editor_property("static_materials")) == 1, "外冠只应有一个材质槽")
    mesh.set_material(0, mat)
    shore = import_one("T_EdenShore", False, update_texture=True, defer_save=True)
    ue.SystemLibrary.execute_console_command(world, "Editor.AsyncAssetCompilationFinishAll")
    size = shore.blueprint_get_built_texture_size()
    need(size.x == size.y == 1024 and shore.get_editor_property("srgb"), "倒影尺寸或色彩空间错误")
    need(mesh.get_num_sections(0) == 1 and mesh.get_material(0) == mat, "外冠缺少正式材质")
    save(mesh)
    save(shore)
    ue.log(f"EDEN_BOWER_RELOAD {name} mesh={mesh.get_bounds()} shore={size}")


def refresh_spires(world):
    """定向换入三层远山与对应的池心静态倒影，不接触庭园布局和水面材质。"""
    from build_eden import SOURCE, import_one, massifs_texture

    mesh = need(AS.load_asset(ROOT + "/Meshes/SM_Spires"), "缺少远山")
    old = need(AS.load_asset(ROOT + "/Materials/M_Eden_Mist"), "缺少远山材质")
    need(len(mesh.get_editor_property("static_materials")) == 1 and mesh.get_material(0) == old, "远山材质槽不符")
    need(AS.does_asset_exist(ROOT + "/Textures/T_EdenShore"), "缺少池心静态倒影")
    for name, expected in [("T_EdenMassifs", (8192, 1024)), ("T_EdenShore", (1024, 1024))]:
        with (SOURCE / (name + ".png")).open("rb") as image:
            header = image.read(26)
        need((int.from_bytes(header[16:20], "big"), int.from_bytes(header[20:24], "big")) == expected,
             name + " 尺寸异常")
    mesh = import_one("SM_Spires", True, update_mesh=True)
    system = ue.get_editor_subsystem(ue.StaticMeshEditorSubsystem)
    need(system.get_num_uv_channels(mesh, 0) == 1, "需要单层环形 UV 的远山")
    need(mesh.get_editor_property("nanite_settings").get_editor_property("enabled"), "远山未启用 Nanite")
    extent = mesh.get_bounds().box_extent
    need(17000 < extent.x < 25000 and 17000 < extent.y < 25000 and 2800 < extent.z < 4300, "远山范围异常")
    need(len(mesh.get_editor_property("static_materials")) == 1 and mesh.get_num_sections(0) == 1, "山体分段异常")
    shore = import_one("T_EdenShore", False, update_texture=True, defer_save=True)
    size = shore.blueprint_get_built_texture_size()
    need(size.x == size.y == 1024 and shore.get_editor_property("srgb"), "池心倒影格式不符")
    atlas = massifs_texture(update=True)
    material = make_material("Mist", None, None, None, rebuild=True)
    mesh.set_material(0, material)
    ue.SystemLibrary.execute_console_command(world, "Editor.AsyncAssetCompilationFinishAll")
    need(mesh.get_material(0) == material and list(ue.MaterialEditingLibrary.get_material_used_textures(material)) == [atlas],
         "山体没有使用独立图集")
    save(mesh)
    save(shore)
    ue.log(f"EDEN_SPIRES_OK extent={extent} atlas={atlas.get_path_name()} shore={size}")


def apply():
    editor = ue.get_editor_subsystem(ue.UnrealEditorSubsystem)
    need(not editor.get_game_world(), "不能在 PIE 中制作")
    dirty = {p.get_name() for p in ue.EditorLoadingAndSavingUtils.get_dirty_content_packages()}
    need(not any(p.startswith(ROOT + "/") for p in dirty), "星庭已有未保存内容")
    if OUT.name.startswith("Spires_"):
        refresh_spires(editor.get_editor_world())
        return
    if OUT.name.startswith("WildGrass_"):
        from build_eden import grade_wild_grass
        from walk_eden import inspect_wild_grass

        grass = need(AS.load_asset(ROOT+"/Meshes/SM_WildGrass"), "缺少野草网格")
        reeds = need(AS.load_asset(ROOT+"/Materials/M_Eden_Reeds"), "缺少野草材质")
        need(grass.get_material(0) == reeds and len(grass.get_editor_property("static_materials")) == 1,
             "野草材质有变化，保留现场")
        changed = grade_wild_grass(grass)
        ue.SystemLibrary.execute_console_command(editor.get_editor_world(), "Editor.AsyncAssetCompilationFinishAll")
        inspect_wild_grass(grass)
        if changed:
            save(grass)
        ue.log(f"EDEN_WILD_GRADE_OK changed={changed}")
        return
    if OUT.name.startswith(("Firs_", "FirShade_")):
        from build_eden import SOURCE, import_one
        from eden_conifers import ATLAS, KEYS, make_tree

        if OUT.name.startswith("Firs_"):
            tex = import_one(ATLAS, False, update_texture=True, defer_save=True)
            tex.set_editor_properties(dict(compression_settings=ue.TextureCompressionSettings.TC_MASKS, srgb=False))
            save(tex)
        material = make_material("Conifer", None, None, None, rebuild=True)
        for key in KEYS:
            make_tree(key, SOURCE / "Conifers", import_one, material, save, update=OUT.name.startswith("Firs_"))
        # 导入时已经逐档读回渲染数据，下一次独立检查用正式关卡冷读。
        ue.log("EDEN_FIRS_OK")
        return
    if OUT.name.startswith("Foreshore_"):
        from build_eden import CHANNEL, import_one
        from eden_waterplants import import_foreshore

        bank = import_foreshore(import_one, "SM_Banks", CHANNEL["Banks"])
        grass = import_foreshore(import_one, "SM_WildGrass", CHANNEL["WildGrass"])
        make_material("Turf", None, None, None, rebuild=True)
        ue.SystemLibrary.execute_console_command(editor.get_editor_world(), "Editor.AsyncAssetCompilationFinishAll")
        save(bank)
        save(grass)
        ue.log("EDEN_FORESHORE_OK")
        return
    if OUT.name.startswith("Banks_"):
        from build_eden import SOURCE, import_one
        from eden_waterplants import import_banks

        import_banks(SOURCE, import_one, save)
        ue.SystemLibrary.execute_console_command(editor.get_editor_world(), "Editor.AsyncAssetCompilationFinishAll")
        ue.log("EDEN_BANKS_OK")
        return
    if OUT.name.startswith(("WaterPlants_", "LilyShade_")):
        from build_eden import SOURCE, import_one
        from eden_waterplants import make_waterplants

        make_waterplants(SOURCE, import_one, make_material, save, OUT.name.startswith("LilyShade_"))
        ue.SystemLibrary.execute_console_command(editor.get_editor_world(), "Editor.AsyncAssetCompilationFinishAll")
        ue.log("EDEN_WATERPLANTS_OK")
        return
    if OUT.name.startswith("Reeds_"):
        from build_eden import SOURCE, import_one
        from eden_reeds import make_reeds

        make_reeds(SOURCE / "Cattail", import_one, make_material, save, update=True)
        ue.SystemLibrary.execute_console_command(editor.get_editor_world(), "Editor.AsyncAssetCompilationFinishAll")
        ue.log("EDEN_REEDS_OK")
        return
    if OUT.name.startswith("PlantUV_"):
        import eden_conifers
        import eden_reeds
        import eden_waterplants
        from build_eden import SWARD_FACES, make_sward
        from eden_pcg import preserve_plant_uv

        # 冷读草甸，检查两套作者材质和实际三档数据。其余五种只修改发生冲突的导入设置。
        near = need(AS.load_asset(ROOT + "/Materials/M_Eden_Silkgrass"), "缺少近景草材质")
        field = need(AS.load_asset(ROOT + "/Materials/M_Eden_Silkgrass_Field"), "缺少中远景草材质")
        keys = sorted(eden_conifers.KEYS.keys() | eden_waterplants.POND_MESHES | {"Cattail"} | SWARD_FACES.keys())
        changed = []
        for key in keys:
            mesh = need(AS.load_asset(f"{ROOT}/Meshes/Flora/SM_Eden_{key}"), key)
            if key in SWARD_FACES:
                make_sward(key, near, field)
            elif key in eden_conifers.KEYS:
                eden_conifers.inspect(key, mesh)
            elif key in eden_waterplants.POND_MESHES:
                eden_waterplants.inspect(key, mesh)
            else:
                eden_reeds.inspect(mesh)
            repaired = [i for i in range(1, len(FLORA_LODS[key])+1) if preserve_plant_uv(mesh, i)]
            if repaired:
                check_flora_lods(key, mesh)
                changed.append(mesh)
        for mesh in changed:
            save(mesh)
        ue.log(f"EDEN_PLANT_UV_OK changed={[mesh.get_name() for mesh in changed]}")
        return
    if OUT.name.startswith("Sward_"):
        from build_eden import SWARD_FACES, make_sward

        near = need(AS.load_asset(ROOT + "/Materials/M_Eden_Silkgrass"), "缺少近景草材质")
        field = need(AS.load_asset(ROOT + "/Materials/M_Eden_Silkgrass_Field"), "缺少中远景草材质")
        meshes = [make_sward(key, near, field, update=True) for key in SWARD_FACES]
        ue.SystemLibrary.execute_console_command(editor.get_editor_world(), "Editor.AsyncAssetCompilationFinishAll")
        for mesh in meshes:
            save(mesh)
        ue.log("EDEN_SWARD_OK")
        return
    if OUT.name.startswith("Field_"):
        return apply_field()
    # 默认只用已入库的水面贴图。显式刷新才允许从离线源图导入。
    sky = stars = None
    if OUT.name.startswith("CrownShade_"):
        targets = ("HighCanopy", "Blossom")
        paths = ["Textures/T_EdenVenation", "Textures/T_EdenVenation_N", "Textures/T_EdenLamina"]
        result = "EDEN_CROWN_SHADE_OK"
    elif OUT.name.startswith("Water_"):
        targets = ("Water",)
        options = ue.SystemLibrary.get_command_line().split()
        paths = ["Textures/T_EdenSky", "Textures/T_EdenStars", "Textures/T_EdenShore",
                 "Textures/T_EdenPondShade", "Textures/T_EdenTreeline"]
        if "-EdenRefreshCaustics" not in options:
            paths.append("Textures/T_EdenCaustics")
        result = "EDEN_WATER_OK"
    elif OUT.name.startswith("Landmarks_"):
        targets = ("Bark", "Mist")
        paths = [
            "Textures/T_EdenHeartwood_Age",
            "Textures/T_EdenHeartwood_N",
            "Textures/T_EdenWillow_BC",
            "Textures/T_EdenWillow_ARM",
            "Textures/T_EdenWillow_N",
            "Textures/T_EdenMassifs",
        ]
        result = "EDEN_LANDMARKS_OK"
    elif OUT.name.startswith("Ground_"):
        targets = ("Turf", "Silkgrass")
        paths = [f"Textures/{name}" for name in TEXTURES]
        paths += [
            "Textures/T_EdenVenation",
            "Textures/T_EdenVenation_N",
            "Materials/MPC_EdenBreeze",
        ]
        result = "EDEN_GROUND_OK"
    else:
        raise ValueError("未识别星庭材质制作入口 " + OUT.name)
    paths += [f"Materials/M_Eden_{name}" for name in targets]
    for path in paths:
        need(AS.does_asset_exist(ROOT + "/" + path), "缺少现有星庭资产 " + path)
    if targets == ("Water",):
        from eden_breeze import FIELD
        from eden_pond_contact import wire_contacts

        if "-EdenRefreshTreeline" in options:
            from build_eden import SOURCE, import_one

            with (SOURCE / "T_EdenTreeline.png").open("rb") as source:
                header = source.read(26)
            need(header[16:26] == bytes.fromhex("00001000 00000200 08 06"), "林带需要 4096×512 RGBA8 透光图")
            trees = import_one("T_EdenTreeline", False, update_texture=True, defer_save=True)
            trees.set_editor_properties(dict(compression_settings=ue.TextureCompressionSettings.TC_MASKS,
                                             compression_no_alpha=False, srgb=False))
            ue.SystemLibrary.execute_console_command(editor.get_editor_world(), "Editor.AsyncAssetCompilationFinishAll")
            size = trees.blueprint_get_built_texture_size()
            need(size.x == 4096 and size.y == 512, "林带图集尺寸不符")
            save(trees)
            ue.log(f"EDEN_TREELINE {trees.get_path_name()} {size}")
        # 植被遮光和水下焦散都是独立的 2048² 线性单通道图。只更新指定的源图。
        for option, name, marker in (("-EdenRefreshPondMask", "T_EdenPondShade", "EDEN_POND_MASK"),
                                     ("-EdenRefreshCaustics", "T_EdenCaustics", "EDEN_CAUSTICS")):
            if option not in options:
                continue
            from build_eden import SOURCE, import_one

            with (SOURCE / (name + ".png")).open("rb") as source:
                header = source.read(26)
            need(header[16:26] == bytes.fromhex("00000800 00000800 08 00"), name + " 需要 2048×2048 灰度图")
            tex = import_one(name, False, update_texture=True, defer_save=True)
            tex.set_editor_properties(dict(compression_settings=ue.TextureCompressionSettings.TC_GRAYSCALE, srgb=False))
            ue.SystemLibrary.execute_console_command(editor.get_editor_world(), "Editor.AsyncAssetCompilationFinishAll")
            size = tex.blueprint_get_built_texture_size()
            need(size.x == 2048 and size.y == 2048, name + " 生成尺寸不符")
            save(tex)
            ue.log(f"{marker} {tex.get_path_name()} {size}")
        breeze = need(AS.load_asset(FIELD), FIELD)
        changed = wire_contacts(breeze)
        if changed:
            need(ue.BlueprintEditorLibrary.compile_blueprint(breeze), "步迹蓝图编译失败")
        ue.log(f"EDEN_CONTACT changed={changed}")
        sky, stars = [need(AS.load_asset(ROOT + "/" + p), p) for p in paths[:2]]
    for name in targets:
        make_material(name, sky, stars, None, rebuild=True)
    if OUT.name.startswith("CrownShade_") and "-EdenRefreshBower" in ue.SystemLibrary.get_command_line().split():
        refresh_bower(editor.get_editor_world())
    # 独立制作进程没有加载关卡。把全场检查需要的材质先载入，避免读到异步纹理的占位尺寸。
    surfaces = ("Turf", "Silkgrass", "Bark", "Blossom", "HighCanopy", "Rock", "Rosette")
    for key in surfaces:
        need(AS.load_asset(f"{ROOT}/Materials/M_Eden_{key}"), "缺少场景材质 " + key)
    ue.SystemLibrary.execute_console_command(editor.get_editor_world(), "Editor.AsyncAssetCompilationFinishAll")
    inspect_surfaces()
    if targets == ("Water",) and changed:
        save(breeze)
    ue.log(result)


if __name__ == "__main__":
    try:
        apply()
    except Exception:
        ue.log_error(traceback.format_exc())
    finally:
        ue.SystemLibrary.quit_editor()
