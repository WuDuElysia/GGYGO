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
import eden_canopy_instances

GS = ue.GameplayStatics
PROPS = {
    "Springs", "WildGrass", "Moonfield", "Starlilies", "Rosettes", "Banks", "Fireflies",
    "Heartwood", "Apples", "Sunshaft", "BlushingCrown", "HangingStars", "Wisteria", "CrownBranches", "CrownBower",
}
# 以相机所在位置分两次进入。隔开异步读包与组件登记，末级、传送落点和庭园都在内区。
LOW = ue.Vector(-19500, -18000, -4000)
SHOW = ue.Vector(-17500, -18000, -4000)
PRELOAD = ue.StreamingVolumeUsage.SVB_LOADING_NOT_VISIBLE
DISPLAY = ue.StreamingVolumeUsage.SVB_LOADING_AND_VISIBILITY
HIGH = ue.Vector(26000, 18000, 17000)
# 下阶转身再上阶约需数秒。只合并连续折返的卸载，首次离开和显示边界沿用引擎规则。
UNLOAD_INTERVAL = 8.0


def targets(world):
    result = []
    counts = Counter()
    for actor in GS.get_all_actors_of_class(world, ue.StaticMeshActor):
        comp = actor.static_mesh_component
        mesh = comp.get_editor_property("static_mesh")
        if not mesh:
            continue
        name = mesh.get_name().removeprefix("SM_")
        if name not in PROPS or mesh.get_outermost().get_name() != f"{ROOT}/Meshes/SM_{name}":
            continue
        need(comp.get_collision_enabled() == ue.CollisionEnabled.NO_COLLISION, "必须保留碰撞 " + name)
        if name == "CrownBranches":
            eden_canopy_instances.inspect(actor)
        counts[name] += 1
        result.append(actor)
    for actor in GS.get_all_actors_of_class(world, ue.NiagaraActor):
        fx = actor.niagara_component.get_asset()
        if fx and fx.get_outermost().get_name() == ROOT + "/FX/NS_EdenLeafFall":
            counts["LeafFall"] += 1
            result.append(actor)
    ue.log(f"EDEN_LAYER_ACTORS {counts}")
    # 叶簇不是单独的 Actor，发现任何旧叶簇都应拒绝重复显示。
    expected = Counter({key: 1 for key in PROPS if key != "CrownBower"})
    expected["LeafFall"] = 1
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
    for cls in (ue.PlayerStart, ue.TriggerBox):
        for actor in GS.get_all_actors_of_class(world, cls):
            need(actor.get_outermost().get_name() == LEVEL, "出生或光门移出了主关卡")


def floor_parts(world):
    """主关卡保留原有阻挡，子关卡只画地表。两者共用同一份网格和同一套坐标。"""
    mesh = need(ue.load_asset(ROOT + "/Meshes/SM_Meadow"), "星庭地形缺失")
    surface = need(ue.load_asset(ROOT + "/Materials/M_Eden_Turf"), "星庭地表材质缺失")
    parts = [a.static_mesh_component for a in GS.get_all_actors_of_class(world, ue.StaticMeshActor)
             if a.static_mesh_component.get_editor_property("static_mesh") == mesh]
    bodies = [c for c in parts if c.get_outermost().get_name() == LEVEL]
    views = [c for c in parts if c.get_outermost().get_name() == GARDEN]
    need(len(bodies) == 1 and len(views) <= 1 and len(parts) == 1 + len(views), "地形分区与预期不符")
    body = bodies[0]
    need(str(body.get_collision_profile_name()) == "BlockAll" and
         body.get_collision_enabled() != ue.CollisionEnabled.NO_COLLISION, "地形碰撞已改动")
    need(not body.get_editor_property("override_materials"), "地形存在材质覆盖，不迁移")
    if views:
        view = views[0]
        need(view.get_collision_enabled() == ue.CollisionEnabled.NO_COLLISION and view.is_visible(),
             "庭园地表必须可见且不阻挡")
        need(list(view.get_editor_property("override_materials")) == [surface], "庭园地表未绑定正式材质")
        for left, right in ((body.get_owner().get_actor_location(), view.get_owner().get_actor_location()),
                            (body.get_owner().get_actor_scale3d(), view.get_owner().get_actor_scale3d()),
                            (body.get_forward_vector(), view.get_forward_vector()),
                            (body.get_up_vector(), view.get_up_vector())):
            need((left - right).length() < .001, "地表与碰撞坐标不符")
    return mesh, surface, body, views


def move_floor(world, stream):
    """已有地形只移动着色依赖，不换掉碰撞图元。先存好可见地表再解除网格对材质的引用。"""
    levels = ue.get_editor_subsystem(ue.LevelEditorSubsystem)
    mesh, surface, body, views = floor_parts(world)
    need(len(mesh.get_editor_property("static_materials")) == 1, "地形材质槽数已变更")
    if mesh.get_material(0) is None:
        need(views and not body.is_visible(), "地形尚未正确分层")
        return False
    need(mesh.get_material(0) == surface and not surface.get_editor_property("phys_material"),
         "当前地形材质或物理表面需要另行处理")
    need(not any(p.get_name() == mesh.get_outermost().get_name()
                 for p in ue.EditorLoadingAndSavingUtils.get_dirty_content_packages()), "存在未保存的地形网格编辑")
    if not views:
        need(body.is_visible(), "原地形不可见")
        ue.EditorLevelUtils.make_level_current(stream)
        need(levels.get_current_level().get_outermost().get_name() == GARDEN, "未进入庭园子关卡")
        actors = ue.get_editor_subsystem(ue.EditorActorSubsystem)
        owner = body.get_owner()
        visual = need(actors.spawn_actor_from_class(ue.StaticMeshActor, owner.get_actor_location(),
                                                   owner.get_actor_rotation()), "无法创建庭园地表")
        visual.set_actor_label("草地与浅池 · 地表")
        visual.set_folder_path("Eden/Meadow")
        visual.set_actor_scale3d(owner.get_actor_scale3d())
        plane = visual.static_mesh_component
        plane.set_mobility(ue.ComponentMobility.STATIC)
        plane.set_static_mesh(mesh)
        plane.set_collision_profile_name("NoCollision")
        plane.set_material(0, surface)
        floor_parts(world)
        need(levels.save_current_level(), "无法保存庭园地表")
    need(levels.set_current_level_by_name("L_Eden"), "无法返回星庭")
    need(levels.get_current_level().get_outermost().get_name() == LEVEL, "当前不是星庭主关卡")
    if body.is_visible():
        body.modify()
        body.set_visibility(False)
        body.get_owner().set_actor_label("草地与浅池 · 常驻碰撞")
        need(levels.save_current_level(), "无法保存常驻碰撞")
    # 网格本身仅承担几何与碰撞，可见图元显式持有材质。不要给主图补默认渲染材质。
    mesh.set_material(0, None)
    floor_parts(world)
    need(mesh.get_material(0) is None and not body.is_visible(), "主图仍持有地表着色")
    need(ue.EditorAssetLibrary.save_loaded_asset(mesh, False), "地形网格保存失败")
    return True


def plant_source(world):
    """场地碰撞与触发器留在主图。只认星庭这一只按需生成的布景体积。"""
    from eden_pcg import GRAPH
    volumes = list(GS.get_all_actors_of_class(world, ue.PCGVolume))
    need(len(volumes) == 1, "星庭应只含一个生态体积")
    actor = volumes[0]
    pcg = need(actor.get_component_by_class(ue.PCGComponent), "未找到星庭 PCG 组件")
    graph = need(pcg.get_graph(), "未绑定庭园图")
    need(graph.get_outermost().get_name() == GRAPH, "生态图已更换")
    need(pcg.get_editor_property("generation_trigger") == ue.PCGComponentGenerationTrigger.GENERATE_ON_LOAD,
         "生态图不再按加载生成")
    for group in actor.get_components_by_class(ue.InstancedStaticMeshComponent):
        need(group.get_collision_enabled() == ue.CollisionEnabled.NO_COLLISION, "生态图包含碰撞实例")
    return actor, (actor.get_actor_transform(), pcg.get_editor_property("seed"))


def move_plants(world, stream):
    actor, (placement, seed) = plant_source(world)
    package = actor.get_outermost().get_name()
    if package == GARDEN:
        return False
    need(package == LEVEL, "植被体积不属于星庭主关卡")
    levels = ue.get_editor_subsystem(ue.LevelEditorSubsystem)
    tools = ue.EditorLevelUtils
    need(tools.move_actors_to_level([actor], stream, True, True) == 1, "移入 PCG 体积失败")
    moved, (current, new_seed) = plant_source(world)
    need(moved.get_outermost().get_name() == GARDEN, "生态图仍在主关卡")
    need((placement.translation-current.translation).length() < .01 and
         (placement.scale3d-current.scale3d).length() < .0001 and
         placement.rotation == current.rotation and seed == new_seed, "生态体积变换或随机种子已改变")
    inspect(world, stream)
    floor_parts(world)
    tools.make_level_current(stream)
    need(levels.get_current_level().get_outermost().get_name() == GARDEN, "必须在庭园中保存植被")
    need(levels.save_current_level(), "保存庭园植被失败")
    need(levels.set_current_level_by_name("L_Eden"), "无法切回星庭主关卡")
    need(levels.get_current_level().get_outermost().get_name() == LEVEL, "主关卡不匹配")
    need(levels.save_current_level(), "保存主图失败")
    ue.log(f"EDEN_PLANT_LAYER {package} -> {GARDEN} seed={seed}")
    return True


def remove_fixed_glints(world, stream):
    """旧碎光与单层水重复。只移除原制作脚本放在庭园的无碰撞装饰，保留网格资源。"""
    matches = []
    for actor in GS.get_all_actors_of_class(world, ue.StaticMeshActor):
        comp = actor.static_mesh_component
        mesh = comp.get_editor_property("static_mesh")
        if mesh and mesh.get_path_name() == ROOT + "/Meshes/SM_Ripples.SM_Ripples":
            matches.append(actor)
    if not matches:
        return False
    need(len(matches) == 1, "碎光已另作布置，需保留")
    actor, = matches
    comp = actor.static_mesh_component
    need(actor.get_outermost().get_name() == GARDEN and actor.get_actor_label() == "碎光"
         and comp.get_collision_enabled() == ue.CollisionEnabled.NO_COLLISION
         and not comp.get_editor_property("override_materials")
         and not actor.get_attached_actors(), "旧水面装饰已修改，需保留")
    levels = ue.get_editor_subsystem(ue.LevelEditorSubsystem)
    ue.EditorLevelUtils.make_level_current(stream)
    need(levels.get_current_level().get_outermost().get_name() == GARDEN, "非庭园子关卡")
    need(ue.get_editor_subsystem(ue.EditorActorSubsystem).destroy_actor(actor), "无法移除原碎光")
    inspect(world, stream)
    need(levels.save_current_level(), "保存庭园水面失败")
    ue.log("EDEN_FIXED_GLINTS_REMOVED")
    return True


def migrate(world):
    levels = ue.get_editor_subsystem(ue.LevelEditorSubsystem)
    stream = GS.get_streaming_level(world, GARDEN)
    if stream:
        interval = stream.get_editor_property("MinTimeBetweenVolumeUnloadRequests")
        need(interval in (2.0, UNLOAD_INTERVAL), f"庭园已有其它卸载间隔 {interval}，保留现状")
        grouped = eden_canopy_instances.migrate(world, stream)
        inspect(world, stream)
        if grouped:
            need(levels.save_current_level(), "无法保存庭园外冠")
        changed = move_floor(world, stream)
        changed = move_plants(world, stream) or changed
        if interval != UNLOAD_INTERVAL:
            need(levels.get_current_level().get_outermost().get_name() == LEVEL, "卸载间隔仅写主图")
            stream.set_editor_property("MinTimeBetweenVolumeUnloadRequests", UNLOAD_INTERVAL)
            need(levels.save_current_level(), "无法保存庭园卸载间隔")
            changed = True
        return remove_fixed_glints(world, stream) or changed or grouped
    need(not ue.EditorAssetLibrary.does_asset_exist(GARDEN), "子关卡已存在但未接入主关卡，拒绝覆盖")
    batch = targets(world)
    need(all(a.get_outermost().get_name() == LEVEL for a in batch), "存在其它关卡的同名景物")
    volumes = [create_volume(LOW, PRELOAD, "登阶预载 · 庭园景物"), create_volume(SHOW, DISPLAY, "越过云阶 · 庭园显示")]
    tools = ue.EditorLevelUtils
    stream = need(tools.create_new_streaming_level(ue.LevelStreamingDynamic, GARDEN, False), "创建子关卡失败")
    stream.set_editor_properties(dict(initially_loaded=False, initially_visible=False, editor_streaming_volumes=volumes))
    stream.set_editor_property("MinTimeBetweenVolumeUnloadRequests", UNLOAD_INTERVAL)
    moved = tools.move_actors_to_level(batch, stream, True, True)
    need(moved == len(batch), f"仅移入 {moved}/{len(batch)}")
    inspect(world, stream)
    tools.make_level_current(stream)
    need(levels.get_current_level().get_outermost().get_name() == GARDEN, "当前并非庭园子关卡")
    need(levels.save_current_level(), "保存庭园子关卡失败")
    need(levels.set_current_level_by_name("L_Eden"), "无法切回星庭主关卡")
    need(levels.get_current_level().get_outermost().get_name() == LEVEL, "当前并非星庭主关卡")
    need(levels.save_current_level(), "保存星庭主关卡失败")
    move_floor(world, stream)
    move_plants(world, stream)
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
    interval = GS.get_streaming_level(world, GARDEN).get_editor_property("MinTimeBetweenVolumeUnloadRequests")
    need(interval == UNLOAD_INTERVAL, f"庭园卸载间隔不符 {interval}")
    ue.log(f"EDEN_LAYER_UNLOAD_INTERVAL {interval}")
    ue.log(f"EDEN_LAYER_OK changed={changed}")


if __name__ == "__main__":
    try:
        apply()
    except Exception:
        ue.log_error(traceback.format_exc())
    finally:
        ue.SystemLibrary.quit_editor()
