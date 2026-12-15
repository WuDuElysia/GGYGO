"""@file apply_eden_lighting.py
@brief 在独立编辑器内更新星庭月光、后处理与草花停风距离。仅保存变化的地图和 PCG 图。
"""

import sys
import traceback
from pathlib import Path

import unreal as ue

sys.path.insert(0, str(Path(__file__).resolve().parent))
from eden_blueprints import AS, ROOT, need
from eden_lighting import HEARTWOOD_INTENSITY, configure_lighting, configure_shadows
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


def apply_crown_shadows(world):
    """只给两处静态冠层启用投影复用，独立于主关卡灯光、地被与 PCG。"""
    from eden_leaf_fall import CROWN_SHADOW, crown_components
    from eden_level_mode import GARDEN

    levels = ue.get_editor_subsystem(ue.LevelEditorSubsystem)
    need(not ue.EditorLoadingAndSavingUtils.get_dirty_map_packages(), "存在未保存地图")
    stream = need(ue.GameplayStatics.get_streaming_level(world, GARDEN), "找不到庭园子关卡")
    field = "shadow_cache_invalidation_behavior"
    changes = []
    crown = crown_components(world)
    for key, component in crown.items():
        need(component.get_outermost().get_name() == GARDEN, "冠层不在庭园 " + key)
        current = component.get_editor_property(field)
        if current != CROWN_SHADOW:
            need(current == ue.ShadowCacheInvalidationBehavior.AUTO, f"{key} 已有其他投影设置 {current}")
            changes.append(component)
    if changes:
        ue.EditorLevelUtils.make_level_current(stream)
        need(levels.get_current_level().get_outermost().get_name() == GARDEN, "未进入庭园子关卡")
        for component in changes:
            component.modify()
            component.set_editor_property(field, CROWN_SHADOW)
        need(all(c.get_editor_property(field) == CROWN_SHADOW for c in crown.values()), "冠层投影读回不符")
        need(levels.save_current_level(), "保存庭园子关卡失败")
    ue.log(f"EDEN_CROWN_SHADOWS_OK changed={len(changes)} policy={CROWN_SHADOW}")


def apply():
    editor = ue.get_editor_subsystem(ue.UnrealEditorSubsystem)
    need(not editor.get_game_world(), "请先退出 PIE")
    world = need(editor.get_editor_world(), "没有编辑器世界")
    if world.get_path_name().startswith("/Temp/Untitled_"):
        need(ue.get_editor_subsystem(ue.LevelEditorSubsystem).load_level(LEVEL), "读取星庭失败")
        world = editor.get_editor_world()
    need(world.get_outermost().get_name() == LEVEL, "当前关卡不是星庭 " + world.get_path_name())
    if "-EdenCrownShadows" in ue.SystemLibrary.get_command_line().split():
        apply_crown_shadows(world)
        return
    grade_only = "-EdenGradeOnly" in ue.SystemLibrary.get_command_line().split()
    if not grade_only:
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

    pp = by_label(ue.PostProcessVolume, "夜景曝光与柔光")
    if grade_only:
        fog = by_label(ue.ExponentialHeightFog, "山谷薄雾")
        need(all(a.get_outermost().get_name() == LEVEL for a in (pp, fog)), "夜景体积或薄雾不在主关卡")
        mist = need(fog.get_component_by_class(ue.ExponentialHeightFogComponent), "没有山谷薄雾组件")
        heart = by_label(ue.PointLight, "心木")
        need(heart.get_outermost().get_name() == LEVEL, "心木补光已移出主关卡")
        lamp = heart.light_component
        power = lamp.get_editor_property("intensity")
        need(power in (877.0, HEARTWOOD_INTENSITY), f"心木补光已有独立调整 {power}")
        changed = configure_shadows(mist, pp)
        if power != HEARTWOOD_INTENSITY:
            heart.modify()
            lamp.modify()
            lamp.set_intensity(HEARTWOOD_INTENSITY)
            changed = True
        need(lamp.get_editor_property("intensity") == HEARTWOOD_INTENSITY, "心木补光未写入")
        ue.log(f"EDEN_HEART_LIGHT {power} -> {HEARTWOOD_INTENSITY}")
        need(not configure_shadows(mist, pp), "调整后夜景参数读回不符")
        if changed:
            need(saving.save_map(world, LEVEL), "主关卡保存失败")
        ue.log(f"EDEN_GRADE_OK map={changed}")
        return

    moon = by_label(ue.DirectionalLight, "月光")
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
