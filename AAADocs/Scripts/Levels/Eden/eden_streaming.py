"""@file eden_streaming.py
@brief 在编辑器中将只参与庭园显示的景物移入原生流送子关卡。保留地面和所有碰撞。"""

import sys
import traceback
from collections import Counter
from pathlib import Path

import unreal as ue

sys.path.insert(0, str(Path(__file__).resolve().parent))
from eden_blueprints import ROOT, need
from eden_level_mode import GARDEN, LEVEL

GS = ue.GameplayStatics
PROPS = {
    "Springs", "Ripples", "WildGrass", "Moonfield", "Starlilies", "Rosettes", "Banks", "Fireflies",
    "Heartwood", "Apples", "Sunshaft", "BlushingCrown", "HangingStars", "Wisteria", "CrownBranches", "CrownBower",
}
# 以相机所在位置分两次进入。隔开异步读包与组件登记，末级、传送落点和庭园都在内区。
LOW = ue.Vector(-19500, -18000, -4000)
SHOW = ue.Vector(-17500, -18000, -4000)
PRELOAD = ue.StreamingVolumeUsage.SVB_LOADING_NOT_VISIBLE
DISPLAY = ue.StreamingVolumeUsage.SVB_LOADING_AND_VISIBILITY
HIGH = ue.Vector(26000, 18000, 17000)


def targets(world):
    result = []
    counts = Counter()
    for actor in GS.get_all_actors_of_class(world, ue.StaticMeshActor):
        comp = actor.get_component_by_class(ue.StaticMeshComponent)
        mesh = comp.get_editor_property("static_mesh")
        if not mesh:
            continue
        name = mesh.get_name().removeprefix("SM_")
        if name not in PROPS or mesh.get_outermost().get_name() != f"{ROOT}/Meshes/SM_{name}":
            continue
        need(comp.get_collision_enabled() == ue.CollisionEnabled.NO_COLLISION, "必须保留碰撞 " + name)
        counts[name] += 1
        result.append(actor)
    for actor in GS.get_all_actors_of_class(world, ue.NiagaraActor):
        fx = actor.niagara_component.get_asset()
        if fx and fx.get_outermost().get_name() == ROOT + "/FX/NS_EdenLeafFall":
            counts["LeafFall"] += 1
            result.append(actor)
    ue.log(f"EDEN_LAYER_ACTORS {counts}")
    expected = Counter({key: 1 for key in PROPS})
    expected.update(CrownBower=110, LeafFall=1)
    need(counts == expected, f"庭园景物名单有变化，缺少 {expected-counts}，多出 {counts-expected}")
    return result


def check_volume(volume, low, usage):
    origin, extent = volume.get_actor_bounds(False)
    ue.log(f"EDEN_LAYER_BOUNDS {origin} {extent}")
    need((origin-extent-low).length() < 2 and (origin+extent-HIGH).length() < 2, "预载区范围错误")
    need(not volume.get_editor_property("disabled") and not volume.get_editor_property("editor_pre_vis_only"),
         "预载区未生效")
    need(volume.get_editor_property("streaming_usage") == usage, "庭园加载方式错误")


def create_volume(low, usage, label):
    center = (low+HIGH) * .5
    subsystem = ue.get_editor_subsystem(ue.EditorActorSubsystem)
    volume = need(subsystem.spawn_actor_from_class(ue.LevelStreamingVolume, center), "无法创建庭园预载区")
    volume.set_actor_label(label)
    volume.set_editor_property("streaming_usage", usage)
    volume.set_folder_path("Eden/Streaming")
    _, ext = volume.get_actor_bounds(False)
    need(min(ext.x, ext.y, ext.z) > 0, f"预载区没有有效笔刷 {ext}")
    half = (HIGH-low) * .5
    volume.set_actor_scale3d(ue.Vector(half.x/ext.x, half.y/ext.y, half.z/ext.z))
    check_volume(volume, low, usage)
    return volume


def inspect(world, stream):
    need(not stream.get_editor_property("initially_loaded") and not stream.get_editor_property("initially_visible"),
         "庭园不应在开局强制载入")
    volumes = list(stream.get_editor_property("editor_streaming_volumes"))
    need(len(volumes) == 2, "庭园分区需要预载和显示两个区域")
    for usage, low in ((PRELOAD, LOW), (DISPLAY, SHOW)):
        matches = [v for v in volumes if v.get_editor_property("streaming_usage") == usage]
        need(len(matches) == 1, "预载或显示区域缺失")
        check_volume(matches[0], low, usage)
        need(matches[0].get_outermost().get_name() == LEVEL, "流送区域必须在主关卡")
    need(all(a.get_outermost().get_name() == GARDEN for a in targets(world)), "庭园景物仍在主关卡")
    for cls in (ue.PlayerStart, ue.PCGVolume, ue.TriggerBox):
        for actor in GS.get_all_actors_of_class(world, cls):
            need(actor.get_outermost().get_name() == LEVEL, "出生、生态或光门移出了主关卡")


def migrate(world):
    levels = ue.get_editor_subsystem(ue.LevelEditorSubsystem)
    stream = GS.get_streaming_level(world, GARDEN)
    if stream:
        inspect(world, stream)
        return False
    need(not ue.EditorAssetLibrary.does_asset_exist(GARDEN), "子关卡已存在但未接入主关卡，拒绝覆盖")
    batch = targets(world)
    need(all(a.get_outermost().get_name() == LEVEL for a in batch), "存在其它关卡的同名景物")
    volumes = [create_volume(LOW, PRELOAD, "登阶预载 · 庭园景物"), create_volume(SHOW, DISPLAY, "越过云阶 · 庭园显示")]
    tools = ue.EditorLevelUtils
    stream = need(tools.create_new_streaming_level(ue.LevelStreamingDynamic, GARDEN, False), "创建子关卡失败")
    stream.set_editor_properties(dict(initially_loaded=False, initially_visible=False, editor_streaming_volumes=volumes))
    moved = tools.move_actors_to_level(batch, stream, True, True)
    need(moved == len(batch), f"仅移入 {moved}/{len(batch)}")
    inspect(world, stream)
    tools.make_level_current(stream)
    need(levels.get_current_level().get_outermost().get_name() == GARDEN, "当前并非庭园子关卡")
    need(levels.save_current_level(), "保存庭园子关卡失败")
    need(levels.set_current_level_by_name("L_Eden"), "无法切回星庭主关卡")
    need(levels.get_current_level().get_outermost().get_name() == LEVEL, "当前并非星庭主关卡")
    need(levels.save_current_level(), "保存星庭主关卡失败")
    return True


def apply():
    editor = ue.get_editor_subsystem(ue.UnrealEditorSubsystem)
    need(not editor.get_game_world(), "PIE 中不能迁移")
    world = editor.get_editor_world()
    if world.get_path_name().startswith("/Temp/Untitled_"):
        need(ue.get_editor_subsystem(ue.LevelEditorSubsystem).load_level(LEVEL), "加载星庭失败")
        world = editor.get_editor_world()
    need(world.get_outermost().get_name() == LEVEL, "仅在星庭运行")
    need(not ue.EditorLoadingAndSavingUtils.get_dirty_map_packages(), "地图有未保存内容")
    changed = migrate(world)
    ue.log(f"EDEN_LAYER_OK changed={changed}")


if __name__ == "__main__":
    try:
        apply()
    except Exception:
        ue.log_error(traceback.format_exc())
    finally:
        ue.SystemLibrary.quit_editor()
