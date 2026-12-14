"""@file apply_eden_meadow.py
@brief 定向重建星庭的地表、水面、神树或山景材质，保留贴图和布景。"""

import sys
import traceback
from pathlib import Path

import unreal as ue

sys.path.insert(0, str(Path(__file__).resolve().parent))
from build_eden import ROOT, AS, make_material, need
from eden_soil import LAYERS, CHANNELS
from walk_eden import OUT, inspect_surfaces


def apply():
    editor = ue.get_editor_subsystem(ue.UnrealEditorSubsystem)
    need(not editor.get_game_world(), "不能在 PIE 中制作")
    dirty = {p.get_name() for p in ue.EditorLoadingAndSavingUtils.get_dirty_content_packages()}
    need(not any(p.startswith(ROOT + "/") for p in dirty), "星庭已有未保存内容")
    # 此入口不导入或替换图片。检查所有采样输入后才开始制作。
    sky = stars = None
    if OUT.name.startswith("Water_"):
        targets = ("Water",)
        paths = ["Textures/T_EdenSky", "Textures/T_EdenStars", "Textures/T_EdenShore"]
        result = "EDEN_WATER_OK"
    elif OUT.name.startswith("Landmarks_"):
        targets = ("Bark", "Mist")
        paths = [
            "Textures/T_EdenHeartwood_Age",
            "Textures/T_EdenHeartwood_N",
            "Textures/T_EdenWillow_BC",
            "Textures/T_EdenWillow_ARM",
            "Textures/T_EdenWillow_N",
            "Textures/T_EdenGneiss_BC",
            "Textures/T_EdenGneiss_N",
        ]
        result = "EDEN_LANDMARKS_OK"
    elif OUT.name.startswith("Ground_"):
        targets = ("Turf", "Silkgrass")
        paths = [f"Textures/T_Eden{layer}_{channel}" for layer, *_ in LAYERS for channel in CHANNELS]
        paths += [
            "Textures/T_EdenSoilRegions",
            "Textures/T_EdenVenation",
            "Textures/T_EdenVenation_N",
            "Materials/MPC_EdenBreeze",
        ]
        result = "EDEN_GROUND_OK"
    else:
        raise ValueError("请使用 Water、Ground 或 Landmarks 制作入口")
    paths += [f"Materials/M_Eden_{name}" for name in targets]
    for path in paths:
        need(AS.does_asset_exist(ROOT + "/" + path), "缺少现有星庭资产 " + path)
    if targets == ("Water",):
        sky, stars = [need(AS.load_asset(ROOT + "/" + p), p) for p in paths[:2]]
    for name in targets:
        make_material(name, sky, stars, None, rebuild=True)
    # 独立制作进程没有加载关卡。把全场检查需要的材质先载入，避免读到异步纹理的占位尺寸。
    surfaces = ("Turf", "Silkgrass", "Bark", "Blossom", "HighCanopy", "Rock", "Rosette")
    for key in surfaces:
        need(AS.load_asset(f"{ROOT}/Materials/M_Eden_{key}"), "缺少场景材质 " + key)
    ue.SystemLibrary.execute_console_command(editor.get_editor_world(), "Editor.AsyncAssetCompilationFinishAll")
    inspect_surfaces()
    ue.log(result)


if __name__ == "__main__":
    try:
        apply()
    except Exception:
        ue.log_error(traceback.format_exc())
    finally:
        ue.SystemLibrary.quit_editor()
