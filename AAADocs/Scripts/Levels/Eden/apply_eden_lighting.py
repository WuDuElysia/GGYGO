"""@file apply_eden_lighting.py
@brief 在独立编辑器内更新星庭月光、后处理与草花停风距离。仅保存变化的地图和 PCG 图。
"""

import sys
import traceback
from pathlib import Path

import unreal as ue

sys.path.insert(0, str(Path(__file__).resolve().parent))
from eden_blueprints import AS, ROOT, need
from eden_lighting import configure_lighting
from eden_pcg import GRAPH, WIND_MESHES, WIND_STOP_CM

LEVEL = ROOT + "/L_Eden"


def wind_entries(graph):
    targets = {}
    for node in graph.nodes:
        settings = node.get_settings()
        if not isinstance(settings, ue.PCGStaticMeshSpawnerSettings):
            continue
        selector = settings.get_editor_property("mesh_selector_parameters")
        entries = selector.get_editor_property("mesh_entries")
        for entry in entries:
            descriptor = entry.get_editor_property("descriptor")
            mesh = need(descriptor.get_editor_property("static_mesh"), "实例层缺少网格")
            name = mesh.get_name().removeprefix("SM_Eden_")
            if name not in WIND_MESHES:
                continue
            need(name not in targets and len(entries) == 1, "星庭风动层不再是单一原型 " + name)
            targets[name] = selector, entry, descriptor
    need(targets.keys() == WIND_MESHES, "风动原型不全 " + str(targets.keys()))
    return targets


def apply():
    editor = ue.get_editor_subsystem(ue.UnrealEditorSubsystem)
    need(not editor.get_game_world(), "请先退出 PIE")
    world = need(editor.get_editor_world(), "没有编辑器世界")
    if world.get_path_name().startswith("/Temp/Untitled_"):
        need(ue.get_editor_subsystem(ue.LevelEditorSubsystem).load_level(LEVEL), "读取星庭失败")
        world = editor.get_editor_world()
    need(world.get_outermost().get_name() == LEVEL, "当前关卡不是星庭 " + world.get_path_name())
    graph = need(AS.load_asset(GRAPH), GRAPH)
    saving = ue.EditorLoadingAndSavingUtils
    for package in [*saving.get_dirty_map_packages(), *saving.get_dirty_content_packages()]:
        need(package.get_name() not in (LEVEL, GRAPH), "检测到已有修改 " + package.get_name())

    def by_label(cls, label):
        matches = [
            a for a in ue.GameplayStatics.get_all_actors_of_class(world, cls) if a.get_actor_label() == label
        ]
        need(len(matches) == 1, f"需要唯一的 {label}，实际 {len(matches)}")
        return matches[0]

    moon = by_label(ue.DirectionalLight, "月光")
    pp = by_label(ue.PostProcessVolume, "夜景曝光与柔光")
    wind = wind_entries(graph)
    field = "world_position_offset_disable_distance"
    map_changed = configure_lighting(moon, pp)
    updated = []
    for name, (selector, entry, descriptor) in wind.items():
        if descriptor.get_editor_property(field) == WIND_STOP_CM:
            continue
        if not updated:
            graph.modify()
        selector.modify()
        descriptor.set_editor_property(field, WIND_STOP_CM)
        entry.set_editor_property("descriptor", descriptor)
        selector.set_editor_property("mesh_entries", [entry])
        updated.append(name)

    need(not configure_lighting(moon, pp), "主灯和后处理设置读回不一致")
    for name, (_, _, descriptor) in wind_entries(graph).items():
        need(descriptor.get_editor_property(field) == WIND_STOP_CM, "停风距离不符 " + name)
    if updated:
        need(AS.save_loaded_asset(graph, False), "PCG 保存失败")
    if map_changed:
        need(saving.save_map(world, LEVEL), "关卡保存失败")
    ue.log(f"EDEN_LIGHTING_OK map={map_changed} wind={updated}")


if __name__ == "__main__":
    try:
        apply()
    except Exception:
        ue.log_error(traceback.format_exc())
    finally:
        ue.SystemLibrary.quit_editor()
