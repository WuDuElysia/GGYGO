"""@file eden_level_mode.py
@brief 星庭沿用工程的 GameMode。编辑场景时不通过 WorldSettings 预载整支玩家资产树。
"""

import json
import sys
import traceback
from pathlib import Path

import unreal as ue

sys.path.insert(0, str(Path(__file__).resolve().parent))
from eden_blueprints import AS, ROOT, need

LEVEL = ROOT + "/L_Eden"
GARDEN = ROOT + "/L_Eden_Garden"
GAME_MODE = "/Game/BP/GamePlay/BP_GameMode.BP_GameMode_C"


def validate_project_mode():
    """仅在工程默认值与星庭约定完全相同时允许消除重复引用。"""
    settings = ue.get_default_object(ue.load_class(None, "/Script/EngineSettings.GameMapsSettings"))
    keys = ["GlobalDefaultGameMode", "GlobalDefaultServerGameMode", "GameModeMapPrefixes"]
    config = json.loads(ue.ToolsetLibrary.get_object_properties(settings, keys))
    need(config["GlobalDefaultGameMode"]["refPath"] == GAME_MODE, "工程默认 GameMode 不匹配")
    need(config["GlobalDefaultServerGameMode"]["refPath"] in ("", GAME_MODE), "服务器默认 GameMode 有差异")
    for rule in config["GameModeMapPrefixes"]:
        prefix = rule["Name"]
        need(not prefix or not LEVEL.split("/")[-1].lower().startswith(prefix.lower()), "星庭存在地图前缀规则")
    need(AS.does_asset_exist(GAME_MODE.split(".")[0]), "未找到工程默认 GameMode")


def inherit_project_mode(world):
    validate_project_mode()
    settings = world.get_world_settings()
    mode = settings.get_editor_property("default_game_mode")
    if not mode:
        return False
    need(mode.get_path_name() == GAME_MODE, "星庭已改用其他 GameMode，保留现状")
    settings.modify()
    settings.set_editor_property("default_game_mode", None)
    need(not settings.get_editor_property("default_game_mode"), "星庭仍有 GameMode 覆盖")
    return True


def migrate():
    editor = ue.get_editor_subsystem(ue.UnrealEditorSubsystem)
    need(not editor.get_game_world(), "PIE 中不保存地图")
    world = need(editor.get_editor_world(), "缺少编辑器世界")
    if world.get_path_name().startswith("/Temp/Untitled_"):
        need(ue.get_editor_subsystem(ue.LevelEditorSubsystem).load_level(LEVEL), "读取星庭失败")
        world = editor.get_editor_world()
    need(world.get_outermost().get_name() == LEVEL, "仅适用于伊甸星庭")
    saving = ue.EditorLoadingAndSavingUtils
    need(all(p.get_name() != LEVEL for p in saving.get_dirty_map_packages()), "星庭有未保存的修改")
    changed = inherit_project_mode(world)
    if changed:
        need(saving.save_map(world, LEVEL), "保存星庭失败")
    ue.log(f"EDEN_MODE_OK changed={changed} game={GAME_MODE}")


if __name__ == "__main__":
    try:
        migrate()
    except Exception:
        ue.log_error(traceback.format_exc())
    finally:
        ue.SystemLibrary.quit_editor()
