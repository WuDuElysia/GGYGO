"""@file duel_eden.py
@brief 在星庭独立 PIE 战斗区临时装配正式 Encounter，记录同机位环境与实战开销。绝不保存。
"""

import sys
import time
from pathlib import Path

import unreal as ue

sys.path.insert(0, str(Path(__file__).resolve().parent))
from eden_capture import DUEL_SHOT, FRAMES
from eden_leaf_fall import SYSTEM
from eden_lighting import lighting_methods
from eden_pcg import WIND_MESHES, WIND_STOP_CM
from measure_eden import Measure, command
from walk_eden import GS, OUT

BOSS = "/Game/Characters/Boss/Kevin/DemonBattle/Data/DA_Boss_Kevin_DemonBattle"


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


class Duel(Measure):
    def camera_views(self):
        return {"Cross": DUEL_SHOT}

    def update(self):
        if self.stage != "ReviewEditor":
            super().update()
            return
        if self.editor.get_game_world():
            return
        world = self.editor.get_editor_world()
        assert world and world.get_name() == "L_Eden"
        assert not GS.get_all_actors_of_class(world, ue.GGYGOBossEncounter)
        ue.log(f"EDEN_DUEL_OK editor={world.get_path_name()} samples={FRAMES}")
        self.finish()

    def photo(self, world, tag):
        self.shots[tag] = ue.GGYGOViewportReadbackLibrary.begin_game_viewport_readback_to_file(
            world, str(OUT / (tag + ".png")), 0
        )

    def prepare_flame(self, world):
        """只在独立对照场提前走剑焰组件使用的正式准备接口，不启动特效，也不向地图添加依赖。"""
        path = "/Game/Characters/Boss/Kevin/DemonBattle/FX/BladeFire/BP_Kevin_FlamePreparation"
        record(world, "Prepare_Cross")
        for _ in range(6):
            yield
        start = time.perf_counter()
        flame = ue.load_asset(path)
        systems = list(ue.get_default_object(flame.generated_class()).get_editor_property("FlameSystems"))
        assert systems and all(systems), path
        ue.log(f"EDEN_FLAME_SUBMIT {[s.get_path_name() for s in systems]}")
        request = ue.GGYGONiagaraMaterialPreparation.create_for_system_assets(world, world, systems)
        assert request, "无法创建剑焰材质准备请求"
        state = ue.GGYGONiagaraMaterialPreparationState
        try:
            request.start()
            ue.log(f"EDEN_FLAME_START elapsed_ms={(time.perf_counter()-start)*1000:.2f}")
            ready = False
            for _ in range(FRAMES + 35):
                yield
                if not ready and request.get_state() != state.PENDING:
                    assert request.get_state() == state.READY, request.get_error()
                    ready = True
                    ue.log(f"EDEN_FLAME_READY elapsed_ms={(time.perf_counter()-start)*1000:.2f}")
            assert ready, "实战准备采样结束时剑焰材质尚未就绪"
        finally:
            if request.get_state() == state.PENDING:
                request.cancel()
        self.photo(world, "Prepare_Cross")
        while self.shots:
            yield

    def survey(self, ctx):
        world, _, pc, player = ctx[:4]
        assert world == self.editor.get_game_world() and world.get_path_name().startswith(
            "/Game/Map/Eden/UEDPIE_"
        )
        while self.shots:
            yield
        self.keys["E"] = ue.Key()
        assert self.keys["E"].import_text("E")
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
        definition = ue.load_asset(BOSS)
        assert definition
        (camera,) = GS.get_all_actors_of_class_with_tag(world, ue.CameraActor, "EdenView_Cross")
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
        while GS.get_time_seconds(world) - start < 3:
            yield
        assert leaves.is_paused() == still and leaves.is_visible() != still
        assert all(c.get_editor_property("evaluate_world_position_offset") != still for c in grass)
        assert (view.get_camera_location() - location).length() < 1
        assert abs(view.get_fov_angle() - DUEL_SHOT[2]) < 0.01
        ue.log(f"EDEN_ENV grass={not still} leaves={not still} view={view.get_camera_location()}")
        flags = ue.SystemLibrary.get_command_line().split()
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
            self.photo(world, "Idle_Cross")
            while self.shots:
                yield
        self.photo(world, "Ready_Cross")
        while self.shots:
            yield
        for _ in range(30):
            yield
        record(world, "Ready_Cross")
        for _ in range(FRAMES + 35):
            yield

        # 首次交战和既有的命中后采样分开。先让 CSV 开始计时，读回图片延到采样结束。
        opening = "-EdenDuelOpening" in ue.SystemLibrary.get_command_line().split()
        trace = "-EdenTraceOpening" in ue.SystemLibrary.get_command_line().split()
        if trace:
            # 诊断场单独运行。具名事件会影响耗时，不拿这一轮与无跟踪基线比较。
            path = (OUT / "Opening.utrace").as_posix()
            command(world, f'Trace.File "{path}" cpu,frame,bookmark,loadtime')
            for _ in range(12):
                yield
        if opening:
            record(world, "Opening_Cross")
            for _ in range(6):
                yield
            ue.log("EDEN_DUEL_SPAWN")
        encounter = spawn_encounter(world, player.get_actor_location(), definition)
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
        yield
        self.hold(ctx, None)
        # 两种采样都要有实际扣血。常规轮次先拍命中，再采集持续战斗。
        while other.get_health() >= initial[1]:
            assert GS.get_time_seconds(world) - start < 4, "特殊技未造成实际扣血"
            yield
        elapsed = GS.get_time_seconds(world) - start
        ue.log(
            f"EDEN_IMPACT t={elapsed:.3f} player={montage(player_anim)} boss={montage(boss_anim)} hp={other.get_health()}"
        )
        if not opening:
            self.photo(world, "Fight_Cross")
            while self.shots:
                yield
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
            ue.log(f"EDEN_DUEL_POST_CAPTURE t={GS.get_time_seconds(world) - start:.3f}")
            self.photo(world, "Opening_Cross")
            while self.shots:
                yield
        assert (view.get_camera_location() - location).length() < 1
        self.stage = "ReviewEditor"
        self.levels.editor_request_end_play()
        yield


if __name__ == "__main__":
    eden_duel = Duel()
