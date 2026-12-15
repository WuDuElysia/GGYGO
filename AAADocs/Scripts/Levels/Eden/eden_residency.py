"""@file eden_residency.py
@brief 用独立游戏的相机往返核对庭园实物、卸载与重入。只查已经在内存里的对象。"""

import ctypes
import math
import time
from datetime import datetime, timezone

import unreal as ue
from eden_capture import GAME_SHOTS
from eden_route import FIRST_X
from eden_level_mode import GARDEN, LEVEL
from eden_planting import LAYERS

PLANTS = {name for layer in LAYERS.values() for name in layer[-1]}

GS = ue.GameplayStatics
PROBES = ("Heartwood", "BlushingCrown", "CrownBower", "Moonfield", "WildGrass", "Rosettes", "Springs", "Banks")


def memory():
    """Windows PROCESS_MEMORY_COUNTERS_EX。返回当前与峰值工作集、私有提交量，单位 MiB。"""
    data = (ctypes.c_size_t * 10)()
    if not ctypes.windll.psapi.GetProcessMemoryInfo(ctypes.c_void_p(-1), data, ctypes.sizeof(data)):
        raise ctypes.WinError()
    return tuple(round(data[i] / 2**20, 1) for i in (2, 1, 9))


def record(world, tag, elapsed, visible):
    import eden_canopy_instances

    meshes = []
    for key in (*PROBES, "Meadow", "PrismStep"):
        if ue.find_object(None, f"/Game/Map/Eden/Meshes/SM_{key}.SM_{key}"):
            meshes.append(key)
    actors = {}
    instances = 0
    for actor in GS.get_all_actors_of_class(world, ue.StaticMeshActor):
        mesh = actor.static_mesh_component.get_editor_property("static_mesh")
        if mesh:
            name = mesh.get_name().removeprefix("SM_")
            actors[name] = actors.get(name, 0) + 1
            if name == "CrownBranches":
                instances = eden_canopy_instances.inspect(actor)
    current, peak, private = memory()
    ue.log(f"EDEN_RESIDENT {tag} utc={datetime.now(timezone.utc).isoformat()} elapsed={elapsed:.3f} "
           f"workingMiB={current} peakMiB={peak} privateMiB={private} loaded={','.join(meshes)} "
           f"actors={[(k, actors.get(k, 0)) for k in PROBES]} crown_instances={instances}")
    assert "Meadow" in meshes and "PrismStep" in meshes
    assert not actors.get("CrownBower"), "旧叶簇仍在单独绘制"
    assert actors.get("CrownBranches", 0) == int(visible) and instances == (111 if visible else 0), tag
    for name in PROBES:
        if name != "CrownBower":
            assert actors.get(name, 0) == int(visible), (tag, name, actors.get(name, 0))
    return len(set(PROBES).intersection(meshes))


def check_floor(world, tag, show, loaded):
    """只查实存的图元和资源，不能为验证而加载纹理。旧版和新方案用同一路线。"""
    ground = ue.find_object(None, "/Game/Map/Eden/Meshes/SM_Meadow.SM_Meadow")
    assert ground, tag
    soil = ue.find_object(None, "/Game/Map/Eden/Materials/M_Eden_Turf.M_Eden_Turf")
    from eden_soil_layers import TEXTURES

    count = sum(bool(ue.find_object(None, f"/Game/Map/Eden/Textures/{key}.{key}")) for key in TEXTURES)
    parts = [a.static_mesh_component for a in GS.get_all_actors_of_class(world, ue.StaticMeshActor)
             if a.static_mesh_component.get_editor_property("static_mesh") == ground]
    collision = [c for c in parts if c.get_collision_enabled() != ue.CollisionEnabled.NO_COLLISION]
    visible = [c for c in parts if c.is_visible()]
    separate = ground.get_material(0) is None
    ue.log(f"EDEN_FLOOR {tag} separate={separate} blocking={len(collision)} drawn={len(visible)} "
           f"surface={bool(soil)} textures={count}")
    assert len(collision) == 1 and str(collision[0].get_collision_profile_name()) == "BlockAll", tag
    assert len(visible) == (int(show) if separate else 1), tag
    if visible:
        assert soil and visible[0].get_material(0) == soil, tag
    if loaded or not separate:
        assert soil and count == len(TEXTURES), tag
    elif tag in ("Start", "Collected"):
        assert not soil and count == 0, tag


def check_pond(world, tag, show, loaded):
    """只查当前世界的水面和按分区流送的纹理对象，离场到回收之间允许短暂驻留。"""
    keys = ("T_EdenShore", "T_EdenPondShade", "T_EdenTreeline", "T_EdenCaustics")
    found = [key for key in keys if ue.find_object(None, f"/Game/Map/Eden/Textures/{key}.{key}")]
    water = ue.find_object(None, "/Game/Map/Eden/Materials/M_Eden_Water.M_Eden_Water")
    mesh = ue.find_object(None, "/Game/Map/Eden/Meshes/SM_Springs.SM_Springs")
    views = [actor.static_mesh_component for actor in GS.get_all_actors_of_class(world, ue.StaticMeshActor)
             if mesh and actor.static_mesh_component.get_editor_property("static_mesh") == mesh
             and actor.static_mesh_component.is_visible()]
    ue.log(f"EDEN_POND_RESIDENT {tag} drawn={len(views)} material={bool(water)} textures={found}")
    assert len(views) == int(show), tag
    if show:
        assert water and views[0].get_material(0) == water, tag
    if loaded:
        assert mesh and water and len(found) == len(keys), (tag, found)
    elif tag in ("Start", "Collected"):
        assert not (mesh or water or found), (tag, found)


def population_ready(world):
    """显示边界只计生成完成时间，逐株比较留在计时结束后。"""
    for volume in GS.get_all_actors_of_class(world, ue.PCGVolume):
        found = set()
        for group in volume.get_components_by_class(ue.InstancedStaticMeshComponent):
            mesh = group.get_editor_property("static_mesh")
            if mesh and group.get_instance_count() > 0:
                found.add(mesh.get_name().removeprefix("SM_Eden_"))
        return found == PLANTS
    return False


def ecology(world):
    """只枚举当前世界已注册的群落。保留与水面烘焙相关的变换值，不跨关卡存 UObject。"""
    volumes = GS.get_all_actors_of_class(world, ue.PCGVolume)
    if not volumes:
        return "", {}, []
    volume, = volumes
    counts = {}
    points = []
    for group in volume.get_components_by_class(ue.InstancedStaticMeshComponent):
        mesh = group.get_editor_property("static_mesh")
        if not mesh:
            continue
        key = mesh.get_name().removeprefix("SM_Eden_")
        count = group.get_instance_count()
        assert group.get_collision_enabled() == ue.CollisionEnabled.NO_COLLISION, key
        counts[key] = counts.get(key, 0) + count
        if key in ("WaterLily", "LilyPad", "SilverFir", "BlueSpruce"):
            for index in range(count):
                item = group.get_instance_transform(index, world_space=True)
                p, q, s = item.translation, item.rotation, item.scale3d
                points.append(f"{key},{p.x:.3f},{p.y:.3f},{p.z:.3f},{q.z:.6f},{q.w:.6f},{s.x:.6f}")
    return volume.get_outermost().get_name(), counts, sorted(points)


def check_ecology(world, tag, show, inside, main, reference, out):
    """两种关卡布局沿同一路线测试。重入须恢复全部物种，林带和浮叶的世界变换必须相同。"""
    layer, counts, points = ecology(world)
    if tag == "Start":
        main = bool(layer)
    graph = ue.find_object(None, "/Game/Map/Eden/PCG/PCG_Eden_Garden.PCG_Eden_Garden")
    meshes = [key for key in sorted(PLANTS)
              if ue.find_object(None, f"/Game/Map/Eden/Meshes/Flora/SM_Eden_{key}.SM_Eden_{key}")]
    ue.log(f"EDEN_ECOLOGY {tag} layer={layer} graph={bool(graph)} resident={len(meshes)} "
           f"instances={sum(counts.values())} counts={counts}")
    if main or show:
        assert layer == (LEVEL if main else GARDEN), (tag, layer)
        assert graph and set(meshes) == PLANTS and set(counts) == PLANTS and min(counts.values()) > 0, tag
        if reference is None:
            (out / "pond_instances.csv").write_text(
                "Plant,X,Y,Z,Qz,Qw,Scale\n" + "\n".join(points) + "\n", encoding="utf8")
            reference = counts, points
        assert (counts, points) == reference, f"{tag} 植被数量或水岸变换发生变化"
    else:
        assert not layer and not counts, tag
        if inside:
            assert graph, tag
        elif tag in ("Start", "Collected"):
            assert not graph and not meshes, (tag, meshes)
    return main, reference


def sample_plants(world, out, name="placements.csv"):
    """计时结束后导出实际世界变换。批次和组件顺序不参与布局比较。"""
    volume, = GS.get_all_actors_of_class(world, ue.PCGVolume)
    rows = []
    for group in volume.get_components_by_class(ue.InstancedStaticMeshComponent):
        mesh = group.get_editor_property("static_mesh").get_name()
        for i in range(group.get_instance_count()):
            item = group.get_instance_transform(i, world_space=True)
            p, q, s = item.translation, item.rotation, item.scale3d
            rows.append(f"{mesh},{p.x:.3f},{p.y:.3f},{p.z:.3f},{q.x:.6f},{q.y:.6f},{q.z:.6f},{q.w:.6f},"
                        f"{s.x:.6f},{s.y:.6f},{s.z:.6f}")
    (out / name).write_text("Mesh,X,Y,Z,Qx,Qy,Qz,Qw,Sx,Sy,Sz\n" + "\n".join(sorted(rows)) + "\n",
                            encoding="utf8")


def boundary_turns(world, pc, stream, spawn_view, command, out):
    """只移动实机相机，连续穿越预载边界。覆盖收尾等待，期间不截图、不干预流送和回收。"""
    from eden_route import RISE, STRIDE

    edge, radius = -19500., 570.
    period, cycles = 3.6, 5
    start = ue.Vector(edge-radius, 0, 9390)
    camera = spawn_view(world, ((start.x, start.y, start.z), (7, 0), 77))
    manager = GS.get_player_camera_manager(world, 0)
    pc.set_view_target_with_blend(camera, 0.)
    for _ in range(24):
        yield
    assert not stream.is_level_loaded() and not stream.is_level_visible()
    interval = stream.get_editor_property("MinTimeBetweenVolumeUnloadRequests")
    ue.log(f"EDEN_BOUNDARY_BEGIN interval={interval:.2f} period={period} cycles={cycles}")
    assert record(world, "Start", 0., False) == 0
    command(f"CsvProfile startfile={out.name}_Boundary.csv")
    command("CsvProfile START")
    for _ in range(4):
        yield
    ticks = 0
    loaded = False
    changes = []
    entered = set()
    begin = GS.get_time_seconds(world)
    while True:
        elapsed = GS.get_time_seconds(world) - begin
        phase = min(elapsed / period, cycles)
        x = edge - radius * math.cos(phase * math.tau)
        target = ue.Vector(x, 0, start.z + (x-start.x) * RISE / STRIDE)
        camera.set_actor_location(target, False, False)
        yield
        ticks += 1
        actual = manager.get_camera_location()
        assert (actual-target).length() < 1, (actual, target)
        assert not stream.is_level_visible(), "只经过预读区时庭园提前显示"
        if loaded != stream.is_level_loaded():
            loaded = not loaded
            changes.append((GS.get_time_seconds(world)-begin, actual.x, loaded))
        if loaded and actual.x > edge + radius - 20:
            entered.add(int(phase))
        if elapsed >= period * cycles + 12.:
            break
    command("CsvProfile STOP")
    for _ in range(12):
        yield
    for moment, x, state in changes:
        ue.log(f"EDEN_BOUNDARY_CHANGE t={moment:.4f} x={x:.1f} loaded={state}")
    assert len(entered) == cycles, f"部分折返未及时预读 {entered}"
    assert not loaded and not stream.is_level_loaded(), "停在起点后仍然驻留"
    remaining = record(world, "Collected", elapsed, False)
    if remaining:
        # 结果不合格才追溯一个仍驻留的样本。计时已经结束，不加载对象或主动回收。
        for name in PROBES:
            path = f"/Game/Map/Eden/Meshes/SM_{name}.SM_{name}"
            if ue.find_object(None, path):
                command(f"obj refs name={path} shortest")
                break
        raise AssertionError(f"离开预载区后仍有 {remaining} 个庭园网格驻留")
    check_floor(world, "Collected", False, False)
    check_pond(world, "Collected", False, False)
    check_ecology(world, "Collected", False, False, False, None, out)
    ue.log(f"EDEN_BOUNDARY_OK ticks={ticks} visits={len(entered)} changes={len(changes)}")


def visit(world, pc, spawn_view, command, out):
    """相机沿着阶梯进入加载区，在白光前等待检查。镜头切回阶梯模拟离开，不更改游戏出口。"""
    pawn = pc.get_controlled_pawn()
    assert pawn.get_class().get_name() == "BP_PC_Pyrios_C"
    stream = GS.get_streaming_level(world, GARDEN)
    assert stream, "缺少庭园子关卡"
    options = ue.SystemLibrary.get_command_line().split()
    study = [opt.split("=")[1] for opt in options if opt.startswith("-EdenCollection=")]
    if study:
        mode, = study
        get_int = ue.SystemLibrary.get_console_variable_int_value
        inc = get_int("gc.AllowIncrementalReachability")
        budget = ue.SystemLibrary.get_console_variable_float_value("gc.IncrementalReachabilityTimeLimit")
        force = get_int("s.ForceGCAfterLevelStreamedOut")
        pending = get_int("s.ContinuouslyIncrementalGCWhileLevelsPendingPurge")
        ue.log(f"EDEN_STREAM_GC mode={mode} incremental={inc} budget_s={budget:.4f} force={force} pending={pending}")
        assert inc == int(mode in ("Incremental", "Streamed")) and (not inc or abs(budget-.002) < .00001)
        assert force == int(mode not in ("Streamed", "Soft")) and pending == 1
        if mode == "Soft":
            assert get_int("LevelStreaming.ShouldReuseUnloadedButStillAroundLevels") == 1
    if "-EdenBoundaryTurns" in options:
        yield from boundary_turns(world, pc, stream, spawn_view, command, out)
        assert pc.get_controlled_pawn() == pawn and abs(pawn.get_actor_location().x - FIRST_X) < 200
        pc.set_view_target_with_blend(pawn, 0.)
        return
    view = GS.get_player_camera_manager(world, 0)
    shots = dict(Start=((-20350, 0, 9240), (7, 0), 77), Approach=((-18400, 0, 9950), (7, 0), 77),
                 Reveal=((-16500, 0, 10750), (7, 0), 77), Arena=GAME_SHOTS["Arena"], Shore=GAME_SHOTS["Shore"])
    cameras = {name: spawn_view(world, shot) for name, shot in shots.items()}
    main, reference = None, None
    ue.log("EDEN_RESIDENCY_BEGIN")
    for tag, name in (("Start", "Start"), ("Climb", "Approach"), ("Reveal", "Reveal"), ("Garden", "Arena"),
                      ("Pond", "Shore"), ("Reverse", "Approach"), ("Leave", "Start"),
                      ("Return", "Approach"), ("Redisplay", "Reveal"), ("Revisit", "Arena")):
        inside = name != "Start"
        visible = name not in ("Start", "Approach")
        # 仅捕获穿越流送边界的各段。把截图、验证、主动回收与测量隔开。
        profile = tag in ("Climb", "Reveal", "Reverse", "Leave", "Return", "Redisplay")
        if profile:
            command(f"CsvProfile startfile={out.name}_{tag}.csv")
            command("CsvProfile START")
            for _ in range(4):
                yield
        pc.set_view_target_with_blend(cameras[name], 0.)
        start = last = time.perf_counter()
        ready = plants_ready = None
        frames = []
        while True:
            yield
            now = time.perf_counter()
            frames.append((now-last)*1000)
            last = now
            correct = stream.is_level_loaded() == inside and stream.is_level_visible() == visible
            if ready is None and correct:
                ready = now - start
            if visible and correct and plants_ready is None and population_ready(world):
                plants_ready = now - start
            if now-start > 20:
                raise RuntimeError("庭园加载或退出超时 " + tag)
            if correct and ready is not None and now-start >= max(3., ready+.7):
                break
        if profile:
            command("CsvProfile STOP")
            for _ in range(12):
                yield
        pos = view.get_camera_location()
        assert (pos - ue.Vector(*shots[name][0])).length() < 1, (tag, pos)
        ue.log(f"EDEN_VISIT {tag} ready={ready:.3f}s ticks={len(frames)} longest={max(frames):.2f}ms "
               f"over50={sum(v > 50 for v in frames)} position={pos}")
        if visible:
            assert plants_ready is not None, f"{tag} 庭园显示后实例未生成"
            ue.log(f"EDEN_PLANTS_VISIBLE {tag} ready={plants_ready:.3f}s lag={plants_ready-ready:.3f}s")
        if tag == "Revisit":
            sample_plants(world, out)
        loaded = record(world, tag, now-start, visible)
        # 远山是阶梯也能看到的常驻轮廓；在采样以外读取实际 mip，保留起点、池岸和退出对照。
        if tag in ("Start", "Pond", "Leave", "Revisit"):
            command("InvestigateTexture T_EdenMassifs")
        check_floor(world, tag, visible, inside)
        check_pond(world, tag, visible, inside)
        main, reference = check_ecology(world, tag, visible, inside, main, reference, out)
        if inside or tag == "Start":
            assert loaded == (len(PROBES) if inside else 0), (tag, loaded)
        if tag == "Leave":
            # 分帧销毁对照在重入前不主动回收，确保释放来自正常流送。原测量保留受控回收。
            if study == ["Soft"]:
                ue.log("EDEN_LEAVE_NATURAL")
                assert not loaded, "离场后仍有庭园网格驻留"
            else:
                command("obj gc")
            for _ in range(45):
                yield
            assert record(world, "Collected", time.perf_counter()-start, False) == 0
            check_floor(world, 'Collected', False, False)
            check_pond(world, 'Collected', False, False)
            check_ecology(world, "Collected", False, False, main, reference, out)
        command(f'Shot -nosuffix filename="{(out / (tag + ".png")).as_posix()}"')
        for _ in range(12):
            yield
    assert pc.get_controlled_pawn() == pawn and abs(pawn.get_actor_location().x - FIRST_X) < 200
    pc.set_view_target_with_blend(pawn, 0.)
    ue.log("EDEN_RESIDENCY_OK")
