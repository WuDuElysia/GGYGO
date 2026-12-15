"""@file game_eden.py
@brief 独立 -game 的星庭镜位复测。仅临时实战会让正式玩家离开出生点。
"""

import os
import sys
import time
import traceback
from pathlib import Path

import unreal as ue

sys.path.insert(0, str(Path(__file__).resolve().parent))
from eden_capture import (DETAIL_MODES, DETAIL_SHOTS, FRAMES, GAME_MODES, GAME_SHOTS,
                          GRASS_MODES, GRASS_SHOTS, LEAF_MODES, LEAF_SHOTS)
from eden_route import FIRST_X
from eden_level_mode import GARDEN

OUT = Path(os.environ["GGYGO_EDEN_OUTPUT"])
GS = ue.GameplayStatics


def spawn_view(world, shot):
    """-game 没有编辑器子系统。只在游戏世界创建相机，不写关卡。"""
    position, (pitch, yaw), fov = shot
    transform = ue.Transform(location=list(position), rotation=ue.Rotator(pitch=pitch, yaw=yaw, roll=0))
    lib = ue.get_default_object(GS)
    actor = lib.call_method(
        "BeginDeferredActorSpawnFromClass",
        args=(world, ue.CameraActor.static_class(), transform, ue.SpawnActorCollisionHandlingMethod.ALWAYS_SPAWN, None),
    )
    lib.call_method("FinishSpawningActor", args=(actor, transform))
    camera = actor.get_component_by_class(ue.CameraComponent)
    camera.set_constraint_aspect_ratio(False)
    camera.set_field_of_view(fov)
    return actor


def follow_collection(world, pc, cameras, stream, command):
    """同一路线连续取帧，跨两轮自然回收。停留期间不截图，不清理资源，不重启 CSV。"""
    get_float = ue.SystemLibrary.get_console_variable_float_value
    enabled = ue.SystemLibrary.get_console_variable_int_value("gc.AllowIncrementalReachability")
    budget = get_float("gc.IncrementalReachabilityTimeLimit")
    interval = get_float("gc.TimeBetweenPurgingPendingKillObjects")
    trial = "-EdenCollection=Incremental" in ue.SystemLibrary.get_command_line().split()
    assert enabled == int(trial) and (not trial or abs(budget-.002) < .00001), (enabled, budget)
    assert interval > 0
    pc.set_view_target_with_blend(cameras["Arena"], 0.)
    for _ in range(150):
        yield
    assert stream.is_level_visible(), "连续录制前庭园尚未显示"
    manager = GS.get_player_camera_manager(world, 0)
    ue.log(f"EDEN_COLLECTION_START incremental={enabled} budget_s={budget:.4f} interval_s={interval:.2f}")
    command(f"CsvProfile startfile={OUT.name}_Continuous.csv")
    command("CsvProfile START")
    for mode, names in GAME_MODES.items():
        for name in names:
            pc.set_view_target_with_blend(cameras[name], 0.)
            start = GS.get_time_seconds(world)
            while GS.get_time_seconds(world) - start < 10.:
                yield
            pos, _, fov = GAME_SHOTS[name]
            assert stream.is_level_visible() and (manager.get_camera_location() - ue.Vector(*pos)).length() < 1
            assert abs(manager.get_fov_angle() - fov) < .01
            ue.log(f"EDEN_COLLECTION_VIEW {mode}_{name} elapsed={GS.get_time_seconds(world) - start:.3f}")
    command("CsvProfile STOP")
    ue.log("EDEN_COLLECTION_END")
    for _ in range(45):
        yield


def diagnose_bank(world, command):
    """逐层关闭同一帧的花点、反射与折射。只改本次独立游戏的实例，结束时还原。"""
    meshes = {}
    for actor in GS.get_all_actors_of_class(world, ue.StaticMeshActor):
        comp = actor.static_mesh_component
        mesh = comp.get_editor_property("static_mesh")
        if mesh and mesh.get_path_name() in ("/Game/Map/Eden/Meshes/SM_"+n+".SM_"+n for n in ("Starlilies", "Springs")):
            assert mesh.get_name() not in meshes
            meshes[mesh.get_name()] = comp
    wild, pond = meshes["SM_Starlilies"], meshes["SM_Springs"]
    parent = pond.get_material(0)
    override = pond.create_dynamic_material_instance(0, parent)
    reflection = "r.Water.SingleLayer.Reflection"
    initial = ue.SystemLibrary.get_console_variable_int_value(reflection)
    try:
        override.set_scalar_parameter_value("CanopyFilter", 0.)
        yield "HardShadow"
        firs = []
        for actor in GS.get_all_actors_of_class(world, ue.Actor):
            for comp in actor.get_components_by_class(ue.InstancedStaticMeshComponent):
                mesh = comp.get_editor_property("static_mesh")
                if (mesh and mesh.get_path_name() == "/Game/Map/Eden/Meshes/Flora/SM_Eden_SilverFir.SM_Eden_SilverFir"
                        and comp.get_editor_property("cast_shadow")):
                    firs.append(comp)
        assert firs, "未找到庭园冷杉的投影组件"
        try:
            for comp in firs:
                comp.set_cast_shadow(False)
            yield "WithoutSilverFir"
        finally:
            for comp in firs:
                comp.set_cast_shadow(True)
        override.set_scalar_parameter_value("CanopyFilter", 1.)
        wild.set_visibility(False)
        yield "NoBuds"
        wild.set_visibility(True)
        override.set_scalar_parameter_value("NearGlareControl", 0.)
        yield "OriginalGloss"
        for value in (.34, .52, .76):
            override.set_scalar_parameter_value("Roughness", value)
            yield f"Rough{int(value*100)}"
        override.set_scalar_parameter_value("Roughness", .178)
        override.set_scalar_parameter_value("NearGlareControl", 1.)
        command(f"{reflection} 2")
        yield "CaptureOnly"
        command(f"{reflection} 0")
        assert ue.SystemLibrary.get_console_variable_int_value(reflection) == 0
        yield "NoReflection"
        for param, value in (("MirrorGain", 0.), ("RefractionOffset", 1.), ("WaveStrength", 0.)):
            override.set_scalar_parameter_value(param, value)
            yield "No"+param
        pond.set_visibility(False)
        yield "Bed"
    finally:
        wild.set_visibility(True)
        pond.set_visibility(True)
        pond.set_material(0, parent)
        command(f"{reflection} {initial}")
    yield "Restored"


def isolate_caustics(world):
    """在暂停帧只关闭池底焦散，恢复同一个水材质。相机、风、遮挡和反射都保留。"""
    (pond,) = [a.static_mesh_component for a in GS.get_all_actors_of_class(world, ue.StaticMeshActor)
               if a.static_mesh_component.get_editor_property("static_mesh")
               and a.static_mesh_component.get_editor_property("static_mesh").get_path_name()
               == "/Game/Map/Eden/Meshes/SM_Springs.SM_Springs"]
    parent = pond.get_material(0)
    assert parent.get_path_name() == "/Game/Map/Eden/Materials/M_Eden_Water.M_Eden_Water"
    override = pond.create_dynamic_material_instance(0, parent)
    try:
        override.set_scalar_parameter_value("FocusGain", 0.)
        yield "NoCaustics"
    finally:
        pond.set_material(0, parent)
    yield "Restored"


def inspect_pond(world, pc, stream, command):
    """用同一时刻的水面分辨旧碎光三角片。只切换测试游戏世界中的显示状态。"""
    from eden_capture import BANK_SHOTS, FORESHORE_SHOTS, POND_SHOTS

    view = GS.get_player_camera_manager(world, 0)
    # 南池最西侧香蒲、两片水面交界和东池睡莲。镜位不混入六镜性能样本。
    shots = {key: POND_SHOTS[key] for key in ("Shallows", "Lily", "Petals", "Mirror", "Lagoon")}
    shots.update(BANK_SHOTS)
    options = ue.SystemLibrary.get_command_line().split()
    inspect = "-EdenInspectBanks" in options
    focus = "-EdenInspectCaustics" in options
    if not (inspect or focus):
        # 朝岸坡回看。水底光纹的单层对照及六镜帧时间不包含这组近景。
        shots.update(FORESHORE_SHOTS)
    for name, shot in shots.items():
        if inspect and name != "Confluence":
            continue
        pc.set_view_target_with_blend(spawn_view(world, shot), 0.)
        start = GS.get_time_seconds(world)
        while GS.get_time_seconds(world) - start < 2.5:
            yield
        assert stream.is_level_visible(), name
        assert (view.get_camera_location() - ue.Vector(*shot[0])).length() < 1, name
        old = []
        for actor in GS.get_all_actors_of_class(world, ue.StaticMeshActor):
            mesh = actor.static_mesh_component.get_editor_property("static_mesh")
            if mesh and mesh.get_path_name() == "/Game/Map/Eden/Meshes/SM_Ripples.SM_Ripples":
                old.append(actor)
        assert len(old) <= 1, name
        assert GS.set_game_paused(world, True), "无法冻结本次取景"
        for _ in range(8):
            yield
        frozen = GS.get_time_seconds(world)
        samples = ("Legacy", "Surface", "Restore") if old else ("Surface",)
        if inspect or focus:
            from itertools import chain
            samples = chain(samples, diagnose_bank(world, command) if inspect else isolate_caustics(world))
        for suffix in samples:
            if old:
                old[0].set_actor_hidden_in_game(suffix == "Surface")
            for _ in range(20):
                yield
            assert abs(GS.get_time_seconds(world)-frozen) < .001, name
            file = OUT / f"{name}_{suffix}.png"
            command(f'Shot -nosuffix filename="{file.as_posix()}"')
            for _ in range(15):
                yield
            assert file.is_file(), str(file)
            ue.log(f"EDEN_POND_SAMPLE {name} {suffix} t={frozen:.5f}")
        GS.set_game_paused(world, False)
    ue.log("EDEN_POND_CHECK_OK")


def wild_grass(world):
    """只取原网格所在的实例，保留独立的交互草和树冠。"""
    path = "/Game/Map/Eden/Meshes/SM_WildGrass.SM_WildGrass"
    parts = []
    for actor in GS.get_all_actors_of_class(world, ue.StaticMeshActor):
        part = actor.static_mesh_component
        mesh = part.get_editor_property("static_mesh")
        if mesh and mesh.get_path_name() == path:
            parts.append(part)
    part, = parts
    assert part.is_visible() and part.get_collision_enabled() == ue.CollisionEnabled.NO_COLLISION
    return part


def survey():
    if "-game" not in ue.SystemLibrary.get_command_line().lower().split():
        raise RuntimeError("本入口只用于独立游戏进程")
    world, = [w for w in ue.ObjectIterator(ue.World) if w.get_path_name() == "/Game/Map/Eden/L_Eden.L_Eden"]
    mode = GS.get_game_mode(world).get_class().get_path_name()
    assert mode == "/Game/BP/GamePlay/BP_GameMode.BP_GameMode_C", mode
    pc = GS.get_player_controller(world, 0)
    view = GS.get_player_camera_manager(world, 0)
    ue.log(f"EDEN_GAME_MODE {mode}")
    if "-CustomConfig=Eden" in ue.SystemLibrary.get_command_line().split():
        # 使用运行时实值。命令行选择了配置，也可能被平台或用户设置覆盖。
        read = ue.SystemLibrary.get_console_variable_int_value
        values = (read("s.ForceGCAfterLevelStreamedOut"), read("s.ContinuouslyIncrementalGCWhileLevelsPendingPurge"),
                  read("gc.AllowIncrementalReachability"))
        ue.log(f"EDEN_PROFILE force={values[0]} pending={values[1]} incremental={values[2]}")
        if values != (0, 1, 0):
            raise RuntimeError(f"星庭独立配置的流送回收设置不符 {values}")
        budget = ue.SystemLibrary.get_console_variable_float_value("GGYGO.Niagara.PreloadSubmitBudgetMs")
        ue.log(f"EDEN_MATERIAL_BUDGET ms={budget:.2f}")
        if budget != 2.0:
            raise RuntimeError(f"星庭预载提交预算不符 {budget}")

    def command(text):
        ue.SystemLibrary.execute_console_command(world, text, pc)

    # 只在无 Cook 的测试入口收齐异步资源。单列等待成本，不混入首轮镜位读数。
    start = time.monotonic()
    command("Editor.AsyncAssetCompilationFinishAll")
    ue.log(f"EDEN_GAME_READY wait={time.monotonic()-start:.3f}s world={GS.get_time_seconds(world):.3f}s")
    for name, value in (("t.MaxFPS", 0), ("r.VSync", 0), ("r.DynamicRes.OperationMode", 0), ("r.ScreenPercentage", 100)):
        command(f"{name} {value}")
        actual = ue.SystemLibrary.get_console_variable_int_value(name)
        assert actual == value, (name, actual)
    # 两次取景都在热身期抽查 D3D12 窗口提交事件。先关闭事件日志，再开始计时。
    offscreen = "-renderoffscreen" in ue.SystemLibrary.get_command_line().lower().split()
    ue.log(f"EDEN_PRESENT offscreen={offscreen}")
    for _ in range(88):
        yield
    command("D3D12.LogViewportEvents 1")
    for _ in range(12):
        yield
    command("D3D12.LogViewportEvents 0")
    pawn = pc.get_controlled_pawn()
    assert pawn.get_class().get_name() == "BP_PC_Pyrios_C", pawn
    assert abs(pawn.get_actor_location().x - FIRST_X) < 200, pawn.get_actor_location()
    from eden_lighting import inspect_moon
    inspect_moon(world, pawn)
    if OUT.name.startswith("LightCheck_"):
        from eden_subject import inspect_subject

        yield from inspect_subject(world, pc, pawn, spawn_view)
        return
    if "-EdenGameDuel" in ue.SystemLibrary.get_command_line().split():
        from eden_encounter import GameDuel

        yield from GameDuel().run(world, pc, pawn, spawn_view)
        return
    if OUT.name.startswith("WaterCheck_"):
        yield from inspect_pond(world, pc, GS.get_streaming_level(world, GARDEN), command)
        return
    if OUT.name.startswith("Residency_"):
        from eden_residency import visit

        yield from visit(world, pc, spawn_view, command, OUT)
        return
    stream = GS.get_streaming_level(world, GARDEN)
    assert stream, "星庭缺少庭园子关卡"
    isolate = "-EdenGrassCost" in ue.SystemLibrary.get_command_line().split()
    views, modes = (GRASS_SHOTS, GRASS_MODES) if isolate else (GAME_SHOTS, GAME_MODES)
    if "-EdenLeafViews" in ue.SystemLibrary.get_command_line().split():
        views, modes = LEAF_SHOTS, LEAF_MODES
    if "-EdenDetailViews" in ue.SystemLibrary.get_command_line().split():
        views, modes = DETAIL_SHOTS, DETAIL_MODES
    cameras = {name: spawn_view(world, shot) for name, shot in views.items()}
    if any(p.startswith("-EdenCollection=") for p in ue.SystemLibrary.get_command_line().split()):
        yield from follow_collection(world, pc, cameras, stream, command)
        assert pc.get_controlled_pawn() == pawn and abs(pawn.get_actor_location().x - FIRST_X) < 200
        pc.set_view_target_with_blend(pawn, 0.0)
        ue.log("EDEN_GAME_VIEWS_OK")
        return
    command(f'Shot -nosuffix filename="{(OUT / "Start.png").as_posix()}"')
    for _ in range(40):
        yield
    from eden_residency import check_ecology

    reference = None
    grass = None
    for mode, names in modes.items():
        if grass:
            grass.set_visibility(mode != "Hidden")
        for name in names:
            tag = f"{mode}_{name}"
            pc.set_view_target_with_blend(cameras[name], 0.0)
            start = GS.get_time_seconds(world)
            while GS.get_time_seconds(world) - start < 2:
                yield
            assert stream.is_level_visible(), f"{tag} 庭园尚未显示，不能作为性能样本"
            if name == "Shore" or reference is None:
                _, reference = check_ecology(world, tag, True, True, False, reference, OUT)
            if isolate:
                if not grass:
                    grass = wild_grass(world)
                assert grass.is_visible() == (mode != "Hidden"), tag
                mesh = grass.get_editor_property("static_mesh")
                # 网格构建设置由编辑器冷读。独立游戏只回读实际参与绘制的组件。
                ue.log(f"EDEN_WILD_GRASS {tag} visible={grass.is_visible()} mesh={mesh.get_path_name()}")
            position, _, fov = views[name]
            assert (view.get_camera_location() - ue.Vector(*position)).length() < 1, tag
            pitch, yaw = views[name][1]
            rot = view.get_camera_rotation()
            assert abs(rot.pitch - pitch) < .01 and abs(rot.yaw - yaw) < .01, (tag, rot)
            assert abs(view.get_fov_angle() - fov) < 0.01, tag
            ue.log(f"EDEN_GAME_VIEW {tag} fov={fov} pawn={pawn.get_actor_location()}")
            command(f'Shot -nosuffix filename="{(OUT / (tag + ".png")).as_posix()}"')
            for _ in range(30):
                yield
            command(f"CsvProfile startfile={OUT.name}_{tag}.csv")
            command(f"CsvProfile frames={FRAMES}")
            for _ in range(FRAMES + 35):
                yield
            assert pc.get_controlled_pawn() == pawn and abs(pawn.get_actor_location().x - FIRST_X) < 200, tag
    pc.set_view_target_with_blend(pawn, 0.0)
    ue.log("EDEN_GAME_VIEWS_OK")


def tick(_delta):
    try:
        if time.monotonic() - started > 200:
            raise RuntimeError("独立游戏取景超时")
        next(itinerary)
        return True
    except StopIteration:
        pass
    except Exception:
        ue.log_error(traceback.format_exc())
    ue.EditorPythonScripting.set_keep_python_script_alive(False)
    return False


if __name__ == "__main__":
    started = time.monotonic()
    itinerary = survey()
    handle = ue.register_ticker_callback(tick)
    ue.EditorPythonScripting.set_keep_python_script_alive(True)
