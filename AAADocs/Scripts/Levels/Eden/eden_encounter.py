"""@file eden_encounter.py
@brief 在星庭的测试世界中临时装配正式 Encounter，记录同机位环境与实战开销。绝不保存。
"""

import os
import time
from pathlib import Path

import unreal as ue
from eden_capture import DUEL_SHOT, FRAMES
from eden_lighting import lighting_methods
from eden_pcg import WIND_MESHES, WIND_STOP_CM

GS = ue.GameplayStatics
OUT = Path(os.environ['GGYGO_EDEN_OUTPUT'])
SYSTEM = '/Game/Map/Eden/FX/NS_EdenLeafFall'

BOSS = "/Game/Characters/Boss/Kevin/DemonBattle/Data/DA_Boss_Kevin_DemonBattle"


def command(world, text):
    ue.SystemLibrary.execute_console_command(world, text, GS.get_player_controller(world, 0))


def spawn_encounter(world, location, definition):
    """只给本次游戏世界提供生成位置与正式定义，沿用 Encounter 的生成、选招和退场。"""
    assert not GS.get_all_actors_of_class(world, ue.GGYGOBossEncounter)
    transform = ue.Transform()
    transform.translation = location + ue.Vector(220, 0, 20)
    transform.rotation = ue.Rotator(pitch=0, yaw=180, roll=0).quaternion()
    scale = ue.SpawnActorScaleMethod.MULTIPLY_WITH_ROOT
    api = GS.get_default_object()
    actor = api.call_method(
        "BeginDeferredActorSpawnFromClass",
        args=(
            world,
            ue.GGYGOBossEncounter.static_class(),
            transform,
            ue.SpawnActorCollisionHandlingMethod.ALWAYS_SPAWN,
            None,
            scale,
        ),
    )
    actor.set_editor_property("boss_definition", definition)
    api.call_method("FinishSpawningActor", args=(actor, transform, scale))
    assert actor.get_boss_avatar() and actor.get_boss_state() and actor.get_boss_controller()
    return actor


def wind_components(world):
    result = {}
    for volume in GS.get_all_actors_of_class(world, ue.PCGVolume):
        for c in volume.get_components_by_class(ue.InstancedStaticMeshComponent):
            mesh = c.get_editor_property("static_mesh")
            if mesh:
                name = mesh.get_name().removeprefix("SM_Eden_")
                if name in WIND_MESHES:
                    assert name not in result and c.get_editor_property("evaluate_world_position_offset")
                    assert c.get_editor_property("world_position_offset_disable_distance") == WIND_STOP_CM
                    result[name] = c
    assert result.keys() == WIND_MESHES
    return result.values()


def montage(anim):
    active = anim.get_current_active_montage()
    return active.get_name() if active else "-"


def record(world, tag):
    command(world, f"CsvProfile startfile={OUT.name}_{tag}.csv")
    command(world, f"CsvProfile frames={FRAMES}")


class Battle:
    def battle(self, ctx, camera, definition):
        world, _, pc = ctx[:3]
        approach = "-EdenDuelApproach" in ue.SystemLibrary.get_command_line().split()
        pp, = [volume for volume in GS.get_all_actors_of_class(world, ue.PostProcessVolume)
               if volume.get_editor_property("unbound") and volume.get_editor_property("enabled")]
        settings = pp.get_editor_property("settings")
        for method, expected in lighting_methods().items():
            assert settings.get_editor_property("override_"+method), method
            assert settings.get_editor_property(method) == expected, method
            ue.log(f"EDEN_DUEL_LIGHT {method}={expected}")
        grass = wind_components(world)
        leaf_system = ue.load_asset(SYSTEM)
        (leaves,) = [
            a.niagara_component
            for a in GS.get_all_actors_of_class(world, ue.NiagaraActor)
            if a.niagara_component.get_asset() == leaf_system
        ]
        assert leaves.is_active() and not leaves.is_paused() and leaves.is_visible()
        pc.set_view_target_with_blend(camera, 0.0)
        view = GS.get_player_camera_manager(world, 0)
        location = ue.Vector(*DUEL_SHOT[0])

        # 只在对照进程取消草花 WPO、暂停并隐藏落叶。两次均保持真实压草输入和战斗规则。
        still = OUT.name.startswith("DuelStill_")
        if still:
            for c in grass:
                c.set_evaluate_world_position_offset(False)
            leaves.set_paused(True)
            leaves.set_visibility(False)
        start = GS.get_time_seconds(world)
        while GS.get_time_seconds(world) - start < (0.85 if approach else 3):
            yield
        assert leaves.is_paused() == still and leaves.is_visible() != still
        assert all(c.get_editor_property("evaluate_world_position_offset") != still for c in grass)
        assert (view.get_camera_location() - location).length() < 1
        assert abs(view.get_fov_angle() - DUEL_SHOT[2]) < 0.01
        ue.log(f"EDEN_ENV grass={not still} leaves={not still} view={view.get_camera_location()}")
        flags = ue.SystemLibrary.get_command_line().split()
        if not approach:
            yield from self.measure_ready(world, flags)
        yield from self.fight(ctx, definition, approach)
        assert (view.get_camera_location() - location).length() < 1

    def measure_ready(self, world, flags):
        if "-EdenPrepareOpening" in flags:
            yield from self.prepare_flame(world)
        elif "-EdenWaitOpening" in flags:
            # 与提前准备场保持相同的采样帧数及截图次数，只去掉剑焰请求。
            record(world, "Idle_Cross")
            for _ in range(6):
                yield
            ue.log("EDEN_DUEL_IDLE")
            for _ in range(FRAMES + 35):
                yield
            yield from self.photo(world, "Idle_Cross")
        yield from self.photo(world, "Ready_Cross")
        for _ in range(30):
            yield
        record(world, "Ready_Cross")
        for _ in range(FRAMES + 35):
            yield

    def fight(self, ctx, definition, approach):
        world, _, _, player = ctx[:4]
        # 首次交战和既有的命中后采样分开。先让 CSV 开始计时，读回图片延到采样结束。
        opening = "-EdenDuelOpening" in ue.SystemLibrary.get_command_line().split()
        trace = not approach and "-EdenTraceOpening" in ue.SystemLibrary.get_command_line().split()
        if trace:
            # 诊断场单独运行。具名事件会影响耗时，不拿这一轮与无跟踪基线比较。
            path = (OUT / "Opening.utrace").as_posix()
            command(world, f'Trace.File "{path}" cpu,frame,bookmark,loadtime')
            for _ in range(12):
                yield
        if opening and not approach:
            record(world, "Opening_Cross")
            for _ in range(6):
                yield
        if opening:
            ue.log(f"EDEN_DUEL_SPAWN frame={ue.SystemLibrary.get_frame_count()}")
        spawn_start = time.perf_counter()
        encounter = spawn_encounter(world, player.get_actor_location(), definition)
        ue.log(f"EDEN_SPAWN_TIME ms={(time.perf_counter()-spawn_start)*1000:.2f}")
        boss = encounter.get_boss_avatar()
        hp = ue.GGYGOHealthComponent.find_health_component
        own, other = hp(player), hp(boss)
        assert own and other
        player_anim = player.get_editor_property("mesh").get_anim_instance()
        boss_anim = boss.get_editor_property("mesh").get_anim_instance()
        initial = own.get_health(), other.get_health()
        start = GS.get_time_seconds(world)
        ue.log(
            f"EDEN_DUEL_BEGIN player={player.get_actor_location()} boss={boss.get_actor_location()} hp={initial}"
        )
        while GS.get_time_seconds(world) - start < 0.14:
            yield
        ue.log(f"EDEN_DUEL_PRESS t={GS.get_time_seconds(world) - start:.3f}")
        self.hold(ctx, "E")
        try:
            yield
        finally:
            self.hold(ctx, None)
        # 两种采样都要有实际扣血。常规轮次先拍命中，再采集持续战斗。
        while other.get_health() >= initial[1]:
            assert GS.get_time_seconds(world) - start < 4, "特殊技未造成实际扣血"
            yield
        elapsed = GS.get_time_seconds(world) - start
        ue.log(
            f"EDEN_IMPACT t={elapsed:.3f} player={montage(player_anim)} boss={montage(boss_anim)} hp={other.get_health()} "
            f"frame={ue.SystemLibrary.get_frame_count()}"
        )
        if not opening:
            yield from self.photo(world, "Fight_Cross")
            ue.log(f"EDEN_AFTER_IMAGE t={GS.get_time_seconds(world) - start:.3f}")
            record(world, "Fight_Cross")
        last = None
        attacks = set()
        for index in range(FRAMES + 35):
            yield
            state = own.get_health(), other.get_health(), montage(player_anim), montage(boss_anim)
            if state != last:
                ue.log(f"EDEN_DUEL_ACTION f={index} t={GS.get_time_seconds(world) - start:.3f} {state}")
                last = state
            if index < FRAMES - 2:
                if state[2] != "-":
                    attacks.add("player")
                if state[3] != "-":
                    attacks.add("boss")
            if index % 30 == 0:
                ue.log(
                    f"EDEN_SPACING f={index} player={player.get_actor_location()} boss={boss.get_actor_location()}"
                )
        if trace:
            command(world, "Trace.Stop")
        assert attacks == {"player", "boss"}, attacks
        if opening:
            if approach:
                command(world, "CsvProfile STOP")
                ue.log(f"EDEN_APPROACH_END frame={ue.SystemLibrary.get_frame_count()}")
                for _ in range(24):
                    yield
            ue.log(f"EDEN_DUEL_POST_CAPTURE t={GS.get_time_seconds(world) - start:.3f}")
            yield from self.photo(world, "Opening_Cross")

    def prepare_flame(self, world):
        """只在独立对照场提前走剑焰组件使用的正式准备接口，不启动特效，也不向地图添加依赖。"""
        record(world, "Prepare_Cross")
        for _ in range(6):
            yield
        before = ue.SystemLibrary.get_frame_count()
        yield from self.request_flame(world)
        assert ue.SystemLibrary.get_frame_count() - before < FRAMES - 6, "准备超出采样窗口"
        while ue.SystemLibrary.get_frame_count() - before < FRAMES + 35:
            yield
        yield from self.photo(world, "Prepare_Cross")

    @staticmethod
    def cancel_preload(world, systems):
        """在启动帧取消未完成的预载。后继仍须独立经过材质与渲染线程检查。"""
        request = ue.GGYGONiagaraMaterialPreparation.create_for_system_assets(world, world, systems)
        state = ue.GGYGONiagaraMaterialPreparationState
        assert request
        request.start_preload()
        assert request.get_state() == state.PENDING, "未覆盖待完成的预载"
        request.cancel()
        request.start()
        assert request.get_state() == state.CANCELLED
        ue.log(f"EDEN_PRELOAD_CANCELLED request={request.get_path_name()}")
        return request

    def request_flame(self, world):
        path = "/Game/Characters/Boss/Kevin/DemonBattle/FX/BladeFire/BP_Kevin_FlamePreparation"
        frame = ue.SystemLibrary.get_frame_count()
        start = time.perf_counter()
        flame = ue.load_class(None, path + ".BP_Kevin_FlamePreparation_C")
        systems = list(ue.get_default_object(flame).get_editor_property("FlameSystems"))
        assert systems and all(systems), path
        resolved = time.perf_counter()
        ue.log(f"EDEN_FLAME_SUBMIT {[s.get_path_name() for s in systems]}")
        cancelled = None
        if "-EdenCancelPreload" in ue.SystemLibrary.get_command_line().split():
            cancelled = self.cancel_preload(world, systems)
            yield
            frame = ue.SystemLibrary.get_frame_count()
            start = resolved = time.perf_counter()
        request = ue.GGYGONiagaraMaterialPreparation.create_for_system_assets(world, world, systems)
        assert request, "无法创建剑焰材质准备请求"
        state = ue.GGYGONiagaraMaterialPreparationState
        try:
            created = time.perf_counter()
            request.start_preload()
            submitted = time.perf_counter()
            ue.log(f"EDEN_FLAME_START elapsed_ms={(submitted-start)*1000:.2f} frame={frame} "
                   f"resolve_ms={(resolved-start)*1000:.2f} create_ms={(created-resolved)*1000:.2f} "
                   f"start_ms={(submitted-created)*1000:.2f}")
            while request.get_state() == state.PENDING:
                assert time.perf_counter() - start < 10., "剑焰材质准备超时"
                yield
            assert request.get_state() == state.READY, request.get_error()
            finished = time.perf_counter()
            if cancelled:
                assert cancelled != request and cancelled.get_state() == state.CANCELLED
                ue.log(f"EDEN_PRELOAD_REPLACEMENT request={request.get_path_name()}")
            ue.log(f"EDEN_FLAME_READY elapsed_ms={(finished-start)*1000:.2f} "
                   f"frame={ue.SystemLibrary.get_frame_count()} wait_ms={(finished-submitted)*1000:.2f}")
        finally:
            if request.get_state() == state.PENDING:
                request.cancel()


class GameDuel(Battle):
    """独立游戏没有 PIE 输入桥和编辑器视口。走正式方向键与技能键，截图放在各段计时之外。"""

    @staticmethod
    def key_event(key, down):
        """只给本进程、本线程的独立游戏窗口投递消息。项目要求按键先经过原生视口。"""
        import ctypes as ct
        from ctypes import wintypes as win

        assert "-EdenPrivateDesktop" in ue.SystemLibrary.get_command_line().split()
        user = ct.windll.user32
        user.GetThreadDesktop.restype = win.HDESK
        desk = win.HDESK(user.GetThreadDesktop(ct.windll.kernel32.GetCurrentThreadId()))
        name = ct.create_unicode_buffer(128)
        assert user.GetUserObjectInformationW(desk, 2, name, ct.sizeof(name), None)
        assert name.value.startswith("GGYGO_Eden_"), name.value
        user.GetActiveWindow.restype = win.HWND
        window = win.HWND(user.GetActiveWindow())
        pid = win.DWORD()
        assert window and user.GetWindowThreadProcessId(window, ct.byref(pid)) and pid.value == os.getpid()
        rect = win.RECT()
        assert user.GetClientRect(window, ct.byref(rect)) and (rect.right, rect.bottom) == (1920, 1080)
        assert key in ("W", "E")
        scan = user.MapVirtualKeyW(ord(key), 0)
        assert scan
        flags = 1 | (scan << 16) | (0 if down else 0xC0000000)
        assert user.PostMessageW(window, 0x100 if down else 0x101, ord(key), win.LPARAM(flags))
        ue.log(f"EDEN_VIEWPORT_KEY {key} down={down} pid={pid.value}")

    def hold(self, ctx, name):
        if self.held:
            self.key_event(self.held, False)
        self.held = name
        if name:
            self.key_event(name, True)

    def photo(self, world, tag):
        path = OUT / (tag + ".png")
        command(world, f'Shot -nosuffix filename="{path.as_posix()}"')
        for _ in range(120):
            yield
            if path.is_file() and path.stat().st_size:
                return
        raise RuntimeError(f"游戏视口未写出 {tag}")

    def walk_to(self, ctx, threshold, timeout):
        world, _, pc, pawn = ctx
        start = GS.get_time_seconds(world)
        self.hold(ctx, "W")
        try:
            while pawn.get_actor_location().x < threshold:
                assert GS.get_time_seconds(world) - start < timeout, pawn.get_actor_location()
                assert pc.get_controlled_pawn() == pawn
                pc.set_control_rotation(ue.Rotator(pitch=2, yaw=0, roll=0))
                yield
        finally:
            self.hold(ctx, None)

    def request_definition(self, world, asset_id):
        """沿用蓝图的 Async Load Primary Asset。真实完成回调交付后才允许生成遭遇。"""
        node = ue.load_class(None, "/Script/Engine.AsyncActionLoadPrimaryAsset")
        action = ue.get_default_object(node).call_method("AsyncLoadPrimaryAsset", args=(world, asset_id, []))
        result = []
        action.get_editor_property("Completed").add_callable(result.append)
        submit = time.perf_counter()
        self.requested = asset_id
        action.call_method("Activate")
        ue.log(f"EDEN_BOSS_REQUEST ms={(time.perf_counter()-submit)*1000:.2f}")
        frame = 0
        while time.perf_counter() - submit < 10.:
            if result:
                definition, = result
                assert definition and definition == asset_id.get_object(), asset_id
                ue.log(f"EDEN_BOSS_CALLBACK frames={frame}")
                return definition
            frame += 1
            yield
        raise RuntimeError(f"未收到遭遇定义 {asset_id}")

    def load_definition(self, world, asset_id, asynchronous):
        assert not asset_id.get_object() and not ue.find_asset(BOSS), "定义提前驻留，无法测首次加载"
        ue.log(f"EDEN_BOSS_LOAD_BEGIN frame={ue.SystemLibrary.get_frame_count()}")
        begin = time.perf_counter()
        if asynchronous:
            definition = yield from self.request_definition(world, asset_id)
        else:
            definition = ue.load_asset(BOSS)
        assert definition and definition.get_outermost().get_name() == BOSS and asset_id.get_object() == definition
        ue.log(f"EDEN_BOSS_LOADED ms={(time.perf_counter()-begin)*1000:.2f}")
        return definition

    def run(self, world, pc, pawn, spawn_view):
        self.requested = None
        try:
            yield from self.play(world, pc, pawn, spawn_view)
        finally:
            if self.requested is not None:
                ue.SystemLibrary.unload_primary_asset(self.requested)
                ue.log("EDEN_BOSS_RELEASE requested")
        ue.log("EDEN_GAME_DUEL_OK")

    def ascend(self, world, pc, pawn):
        from eden_level_mode import GARDEN

        ctx = world, None, pc, pawn
        self.held = None
        stream = GS.get_streaming_level(world, GARDEN)
        assert stream and not GS.get_all_actors_of_class(world, ue.GGYGOBossEncounter)
        for _ in range(180):
            pc.set_control_rotation(ue.Rotator(pitch=2, yaw=0, roll=0))
            yield
        ue.log(f"EDEN_GAME_ASCENT {pawn.get_actor_location()}")
        yield from self.walk_to(ctx, -9000, 32)
        gate = pawn.get_actor_location()
        assert abs(gate.x) < 160 and abs(gate.y) < 100 and 0 < gate.z < 180 and stream.is_level_visible(), gate
        ue.log(f"EDEN_GAME_GATE {gate}")
        return ctx, stream

    def play(self, world, pc, pawn, spawn_view):
        ctx, stream = yield from self.ascend(world, pc, pawn)
        asset_id = ue.PrimaryAssetId()
        assert asset_id.import_text("GGYGOBossDefinition:"+BOSS.rsplit("/", 1)[1])
        flags = ue.SystemLibrary.get_command_line().split()
        asynchronous = "-EdenAsyncEncounter" in flags
        approach = "-EdenDuelApproach" in flags
        if approach:
            command(world, f"CsvProfile startfile={OUT.name}_Approach.csv")
            command(world, "CsvProfile START")
            ue.log(f"EDEN_APPROACH_BEGIN frame={ue.SystemLibrary.get_frame_count()}")
            for _ in range(4):
                yield
            definition = yield from self.approach(ctx, asset_id, asynchronous)
        else:
            start = GS.get_time_seconds(world)
            while GS.get_time_seconds(world) - start < 4:
                yield
            yield from self.walk_to(ctx, 6100, 24)
        camera = spawn_view(world, DUEL_SHOT)
        pc.set_view_target_with_blend(camera, 0.)
        start = GS.get_time_seconds(world)
        while GS.get_time_seconds(world) - start < (0.85 if approach else 3):
            yield
        arena = pawn.get_actor_location()
        assert 6100 <= arena.x <= 6800 and abs(arena.y) < 100 and abs(arena.z - 90) < 20, arena
        ue.log(f"EDEN_GAME_ARENA {arena}")
        if not approach:
            # 读取遭遇定义单独计时，保留请求所在帧和异步工作。
            record(world, "Load_Cross")
            for _ in range(6):
                yield
            definition = yield from self.load_definition(world, asset_id, asynchronous)
            for _ in range(FRAMES + 35):
                yield
            yield from self.photo(world, "Load_Cross")
        elif not asynchronous:
            definition = yield from self.load_definition(world, asset_id, False)
        yield from self.battle(ctx, camera, definition)
        # 采样只覆盖开战。等本次特殊技自然收势后再结束进程，避免解绑时仍有移动窗口。
        anim = pawn.get_editor_property("mesh").get_anim_instance()
        start = GS.get_time_seconds(world)
        while montage(anim) != "-":
            assert GS.get_time_seconds(world) - start < 10., montage(anim)
            yield
        for _ in range(30):
            yield
        assert montage(anim) == "-"
        ue.log(f"EDEN_GAME_RECOVERED player={montage(anim)}")
        assert stream.is_level_visible() and pc.get_controlled_pawn() == pawn

    def preload(self, world, asset_id):
        # 只给独立场次做时间片对照，离开本次加载就恢复。单次导出对象创建仍可能超时。
        setting = "s.AsyncLoadingTimeLimit"
        read = ue.SystemLibrary.get_console_variable_float_value
        original = read(setting)
        flags = ue.SystemLibrary.get_command_line().split()
        trial = "-EdenShortSlice" in flags
        trace = "-EdenTraceOpening" in flags
        if trace:
            # 单独观察读包和创建对象。与首击跟踪分开，避免输出整段移动的无关事件。
            path = (OUT / "Approach.utrace").as_posix()
            command(world, f'Trace.File "{path}" cpu,frame,bookmark,loadtime,file')
        try:
            if trial:
                command(world, setting+" 2")
                assert read(setting) == 2.
            ue.log(f"EDEN_LOAD_SLICE ms={read(setting):.2f}")
            definition = yield from self.load_definition(world, asset_id, True)
        finally:
            if trace:
                command(world, "Trace.Stop")
            if trial:
                command(world, f"{setting} {original}")
                assert read(setting) == original
                ue.log(f"EDEN_SLICE_RESTORED ms={original:.2f}")
        # 请求实测耗时数十毫秒，把它和定义加载的最后一帧分开。
        yield
        yield from self.request_flame(world)
        return definition

    def approach(self, ctx, asset_id, asynchronous):
        """越过光门即请求定义。按键时机不依赖资源状态，到达战区时仍未准备完则拒绝样本。"""
        world, _, _, pawn = ctx
        start = GS.get_time_seconds(world)
        route = self.walk_to(ctx, 6100, 24)
        pending = self.preload(world, asset_id) if asynchronous else None
        definition = None
        walking = False
        try:
            while True:
                if not walking and GS.get_time_seconds(world) - start >= 1.25:
                    walking = True
                if walking and next(route, False) is False:
                    break
                if pending is not None:
                    try:
                        next(pending)
                    except StopIteration as complete:
                        definition = complete.value
                        assert definition
                        ue.log(f"EDEN_APPROACH_READY x={pawn.get_actor_location().x:.1f} "
                               f"frame={ue.SystemLibrary.get_frame_count()}")
                        pending = None
                yield
            ue.log(f"EDEN_APPROACH_ARRIVED x={pawn.get_actor_location().x:.1f} "
                   f"frame={ue.SystemLibrary.get_frame_count()}")
            assert not asynchronous or (definition and pending is None), "到达战区时资源仍未就绪"
            return definition
        finally:
            route.close()
            if pending is not None:
                pending.close()
