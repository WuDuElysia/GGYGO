"""@file measure_eden.py
@brief 独立 PIE 走到战斗区后做固定镜头对照。只调整本进程渲染参数与临时对象，不保存关卡。
"""

import json
import struct
import sys
from pathlib import Path

import unreal as ue

sys.path.insert(0, str(Path(__file__).resolve().parent))
from eden_capture import FRAMES, MODES, SHOTS
from eden_pcg import WIND_MESHES
from walk_eden import GS, OUT, Walk


def command(world, text):
    ue.SystemLibrary.execute_console_command(world, text)


def setting(world, name, value):
    command(world, f"{name} {value}")
    actual = ue.SystemLibrary.get_console_variable_int_value(name)
    assert actual == value, (name, actual, value)


class Measure(Walk):
    def begin_play(self, world):
        # EditorRequestBeginPlay 固定使用活动面板，会忽略浮窗尺寸。显式请求独立的游戏视口。
        settings = ue.get_default_object(ue.load_class(None, "/Script/UnrealEd.LevelEditorPlaySettings"))
        # 本机 5.9 离屏浮窗的实际读回比指定客户区多两行，仍以 PNG 的 1080 行为准。
        expected = dict(
            PlayNetMode="PIE_Standalone", PlayNumberOfClients=1, NewWindowWidth=1920, NewWindowHeight=1078
        )
        ue.ToolsetLibrary.set_object_properties(settings, json.dumps(expected))
        actual = json.loads(ue.ToolsetLibrary.get_object_properties(settings, list(expected)))
        assert actual == expected, actual
        self.levels.editor_set_viewport_realtime(False)
        for name, value in (
            ("t.MaxFPS", 0),
            ("r.VSync", 0),
            ("r.DynamicRes.OperationMode", 0),
            ("r.ScreenPercentage", 100),
        ):
            setting(world, name, value)
        actors = ue.get_editor_subsystem(ue.EditorActorSubsystem)
        for label, (position, angles, fov) in SHOTS.items():
            actor = actors.spawn_actor_from_class(
                ue.CameraActor, ue.Vector(*position), ue.Rotator(pitch=angles[0], yaw=angles[1], roll=0)
            )
            actor.set_editor_property("tags", ["EdenView_" + label])
            camera = actor.get_component_by_class(ue.CameraComponent)
            camera.set_constraint_aspect_ratio(False)
            camera.set_field_of_view(fov)
        options = dict(playMode="PlayMode_InEditorFloating", warmupSeconds=0.0)
        self.request = ue.ToolsetRegistry.execute_tool(
            "EditorToolset.EditorAppToolset", "StartPIE", json.dumps(dict(options=options))
        )
        assert self.request
        ue.log("EDEN_MEASURE_START " + str(actual))

    def review_arena(self, ctx):
        self.stage = "Measure"
        self.step = self.survey(ctx)

    def update(self):
        super().update()
        if self.stage == "Measure":
            next(self.step)

    def survey(self, ctx):
        world, _, pc, body = ctx[:4]
        while self.shots:
            yield
        with (OUT / "Canopy.png").open("rb") as frame:
            frame.seek(16)
            size = struct.unpack(">II", frame.read(8))
        ue.log(f"EDEN_VIEWPORT {size}")
        assert size == (1920, 1080), size
        grass = []
        for volume in GS.get_all_actors_of_class(world, ue.PCGVolume):
            for component in volume.get_components_by_class(ue.InstancedStaticMeshComponent):
                mesh = component.get_editor_property("static_mesh")
                if mesh and mesh.get_name().removeprefix("SM_Eden_") in WIND_MESHES:
                    grass.append(component)
        assert grass
        for component in grass:
            ue.log(
                "EDEN_WIND "
                + str(
                    (
                        component.get_editor_property("static_mesh").get_name(),
                        component.get_editor_property("world_position_offset_disable_distance"),
                        component.get_instance_count(),
                    )
                )
            )
        for mode, names in MODES.items():
            if mode == "NoLumen":
                setting(world, "r.DynamicGlobalIlluminationMethod", 0)
                setting(world, "r.ReflectionMethod", 2)
            if mode == "Distance":
                for component in grass:
                    component.set_world_position_offset_disable_distance(2500)
                    assert component.get_editor_property("world_position_offset_disable_distance") == 2500
            if mode == "Still":
                for component in grass:
                    component.set_evaluate_world_position_offset(False)
            for name in (
                "r.DynamicGlobalIlluminationMethod",
                "r.ReflectionMethod",
                "r.ScreenPercentage",
                "r.DynamicRes.OperationMode",
                "r.VSync",
                "t.MaxFPS",
                "r.AntiAliasingMethod",
            ):
                command(world, name)
            for name in names:
                position = SHOTS[name][0]
                tag = mode + "_" + name
                (actor,) = GS.get_all_actors_of_class_with_tag(world, ue.CameraActor, "EdenView_" + name)
                pc.set_view_target_with_blend(actor, 0.0)
                start = GS.get_time_seconds(world)
                while GS.get_time_seconds(world) - start < 2.0:
                    yield
                view = GS.get_player_camera_manager(world, 0)
                assert (view.get_camera_location() - ue.Vector(*position)).length() < 1, tag
                ue.log(
                    f"EDEN_SHOT {tag} {view.get_camera_location()} {view.get_camera_rotation()} fov={view.get_fov_angle()}"
                )
                self.shots[tag] = ue.GGYGOViewportReadbackLibrary.begin_game_viewport_readback_to_file(
                    world, str(OUT / (tag + ".png")), 0
                )
                while self.shots:
                    yield
                if name == "Meadow":
                    command(world, "InvestigateTexture T_EdenSod_BC")
                    command(world, "InvestigateTexture T_EdenVenation")
                if name == "Arena":
                    command(world, "rhi.DumpMemory")
                for _ in range(30):
                    yield
                # 读回和内存查询在测量区间外。每个镜头单独写 UE 内置 CSV，避免将 Slate Tick 算作 GPU 耗时。
                command(world, f"CsvProfile startfile={OUT.name}_{tag}.csv")
                command(world, f"CsvProfile frames={FRAMES}")
                for _ in range(FRAMES + 35):
                    yield
                assert (view.get_camera_location() - ue.Vector(*position)).length() < 1, tag
        ue.log("EDEN_MEASURE_OK")
        pc.set_view_target_with_blend(body, 0.0)
        self.mark(ctx, "ToShore")
        yield


if __name__ == "__main__":
    eden_measure = Measure()
