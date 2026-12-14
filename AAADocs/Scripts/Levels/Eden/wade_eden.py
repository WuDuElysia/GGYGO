"""@file wade_eden.py
@brief 从正式阶梯走到北池，分别采集固定机位涉水开销和跟拍。只向本次 PIE 提交移动输入。
"""

import sys
from pathlib import Path

import unreal as ue

sys.path.insert(0, str(Path(__file__).resolve().parent))
from eden_capture import FRAMES, WADE_SHOT
from eden_pond_contact import POOL, POINTS, WATER_Z
from measure_eden import GS, OUT, Measure, command, setting
from walk_eden import Walk


class Wade(Measure):
    def camera_views(self):
        from eden_blueprints import ROOT
        from eden_water import inspect_water

        surface = ue.load_asset(f"{ROOT}/Meshes/SM_Springs").get_material(0)
        assert surface == ue.load_asset(f"{ROOT}/Materials/M_Eden_Water")
        inspect_water(surface)
        return {"Ford": WADE_SHOT}

    def review_arena(self, ctx):
        Walk.review_arena(self, ctx)

    def update(self):
        if self.stage == "Waterline" and not self.shots:
            self.stage = "Wading"
            self.path = self.crossing(self.input_context(self.editor.get_game_world()))
        super().update()
        if self.stage == "Wading":
            next(self.path)

    def history(self, world):
        get = ue.MaterialLibrary.get_vector_parameter_value
        args = (world, self.pool) if "world_context_object" in get.__doc__ else (self.pool,)
        values = [get(*args, name) for name in POINTS]
        return [(v.r, v.g, v.b, v.a) for v in values]

    def crossing(self, ctx):
        world, _, pc, body = ctx[:4]
        (actor,) = GS.get_all_actors_of_class_with_tag(world, ue.CameraActor, "EdenView_Ford")
        (water,) = [a for a in GS.get_all_actors_of_class(world, ue.StaticMeshActor)
                    if a.static_mesh_component.static_mesh and a.static_mesh_component.static_mesh.get_path_name()
                    == "/Game/Map/Eden/Meshes/SM_Springs.SM_Springs"]
        self.height = water.get_actor_location().z + water.static_mesh_component.static_mesh.get_bounds().origin.z
        self.half = body.get_component_by_class(ue.CapsuleComponent).get_scaled_capsule_half_height()
        ue.log(f"EDEN_FORD z={self.height:.2f} half={self.half:.2f} bank={body.get_actor_location()}")
        self.pool = ue.load_asset(POOL)
        assert self.pool and abs(self.height - WATER_Z) < .01
        assert all(t < 0 and power == 0 for _, _, t, power in self.history(world)), "岸上不应有波源"
        pc.set_view_target_with_blend(actor, 0.)
        for _ in range(60):
            pc.set_control_rotation(ue.Rotator(yaw=90))
            yield
        view = GS.get_player_camera_manager(world, 0)
        assert abs(view.get_fov_angle() - WADE_SHOT[2]) < .01
        assert body.get_actor_location().z - self.half > self.height
        command(world, f"CsvProfile startfile={OUT.name}_Enter_Ford.csv")
        command(world, f"CsvProfile frames={FRAMES}")
        self.hold(ctx, "W")
        released = None
        for i in range(FRAMES + 36):
            pc.set_control_rotation(ue.Rotator(yaw=90))
            if released is None and body.get_actor_location().y >= 5580:
                self.hold(ctx, None)
                released = GS.get_time_seconds(world)
            if i % 15 == 0:
                ue.log(f"EDEN_FORD_SAMPLE i={i} p={body.get_actor_location()} v={body.get_velocity()}")
            yield
        # 固定帧数只用于性能取样。前进与折返沿用同一收步上限，从实际松键开始计时。
        assert released is not None and not self.held, "入水未穿过松键位置"
        ue.log(f"EDEN_FORD_CAPTURE_END elapsed={GS.get_time_seconds(world)-released:.3f} "
               f"speed={body.get_velocity().length():.3f}")
        while GS.get_time_seconds(world) - released < 4.:
            if GS.get_time_seconds(world) - released > 1. and body.get_velocity().length() < 1:
                break
            pc.set_control_rotation(ue.Rotator(yaw=90))
            yield
        p = body.get_actor_location()
        assert p.y > 5600 and p.z - self.half < self.height - 10 and body.get_velocity().length() < 1, (p, body.get_velocity())
        ue.log(f"EDEN_FORD_REST elapsed={GS.get_time_seconds(world)-released:.3f} speed={body.get_velocity().length():.3f}")
        settled = self.history(world)
        assert all(value[2] > 0 for value in settled), settled
        for _ in range(72):
            yield
        assert self.history(world) == settled and GS.get_time_seconds(world) - settled[0][2] > .89
        ue.log(f"EDEN_FORD_IN p={p} expired={GS.get_time_seconds(world)-settled[0][2]:.3f}")
        self.hold(ctx, "S")
        for _ in range(160):
            pc.set_control_rotation(ue.Rotator(yaw=90))
            if body.get_actor_location().y < 5150:
                self.hold(ctx, None)
                break
            yield
        released = GS.get_time_seconds(world)
        while GS.get_time_seconds(world) - released < 4.:
            pc.set_control_rotation(ue.Rotator(yaw=90))
            yield
            if GS.get_time_seconds(world) - released > 1. and body.get_velocity().length() < 1:
                break
        p = body.get_actor_location()
        assert not self.held and p.z - self.half > self.height and body.get_velocity().length() < 1, (p, body.get_velocity())
        ue.log(f"EDEN_FORD_OUT p={p}")
        setting(world, "t.MaxFPS", 24)
        film = "-EdenWadeMotion" in ue.SystemLibrary.get_command_line().split()
        history = self.history(world)
        inbound = outbound = 0
        for i in range(168):
            p = body.get_actor_location()
            pc.set_control_rotation(ue.Rotator(yaw=90))
            if i == 10:
                self.hold(ctx, "W")
            if self.held == "W" and p.y > 5940:
                self.hold(ctx, None)
            if i == 111:
                self.hold(ctx, "S")
            if self.held == "S" and p.y < 5200:
                self.hold(ctx, None)
            # 让水面始终处于近景。沿实际玩家轨迹横移，不改玩家胶囊位置。
            actor.set_actor_location(ue.Vector(p.x - 267, p.y - 39, 196), False, False)
            actor.set_actor_rotation(ue.Rotator(pitch=-29., yaw=0.), False)
            if i == 0:
                for _ in range(24):
                    pc.set_control_rotation(ue.Rotator(yaw=90))
                    yield
                begin = GS.get_time_seconds(world)
            yield
            pos = body.get_actor_location()
            dt = GS.get_time_seconds(world) - begin
            tag = f"Wade_{i:03d}"
            current = self.history(world)
            if current != history:
                x, y, t, amplitude = current[0]
                assert current[1:] == history[:-1], (current, history)
                assert .319 < amplitude <= 1 and t - history[0][2] >= .179, current[0]
                assert min(pos.z, p.z) - self.half <= self.height, (p, pos)
                assert min((x-q.x)**2+(y-q.y)**2 for q in (pos, p)) < 4., (x, y, pos, p)
                ue.log(f"EDEN_RIPPLE {i} xy={x:.2f},{y:.2f} time={t:.4f} power={amplitude:.3f}")
                history = current
                if i < 111:
                    inbound += 1
                else:
                    outbound += 1
            if film or i in (9, 25, 32, 38, 44, 51, 57, 73, 86, 100, 110, 124, 139, 156, 167):
                ticket = ue.GGYGOViewportReadbackLibrary.begin_game_viewport_readback_to_file(
                    world, str(OUT / (tag + ".png")), 6 * 1024 * 1024
                )
                assert ticket, tag
                self.shots[tag] = ticket
            ue.log(f"EDEN_WADE_FRAME {tag} {dt:.5f} x={pos.x:.2f} y={pos.y:.2f} z={pos.z:.2f}")
        while self.shots:
            yield
        assert not self.held and body.get_actor_location().z - self.half > self.height
        assert inbound >= 5 and outbound >= 5, (inbound, outbound)
        ue.log(f"EDEN_RIPPLE_OK in={inbound} out={outbound}")
        ue.log("EDEN_MEASURE_OK")
        ue.log(f"EDEN_WADE_OK film={film}")
        ue.log(f"EDEN_WALK_OK samples={self.samples}")
        self.finish()
        yield


if __name__ == "__main__":
    eden_wade = Wade()
