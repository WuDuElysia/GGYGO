"""独立编辑器内实测正式按键、可见姿态和视口。测试镜头和 GameMode 仅在本次会话生效。"""

import unreal as u
import time, traceback, json
from source_assets import HOME, load

ed = u.get_editor_subsystem(u.UnrealEditorSubsystem)
le = u.get_editor_subsystem(u.LevelEditorSubsystem)
bridge = u.GGYGOPlayerInputBridgeLibrary
GS = u.GameplayStatics


def name(o):
    return o.get_name() if o else ""


def vec(v):
    return [round(x, 4) for x in v.to_tuple()]


def get(o, k):
    return o.get_editor_property(k)


class Probe:
    def __init__(
        self,
        out,
        view=(300, -130, 7),
        record=False,
        slow=1.0,
        actions=None,
        stop=315,
        shots=None,
        contact=False,
    ):
        if (
            ed.get_game_world()
            or ed.get_editor_world().get_outermost().get_name() != "/Game/Map/L_Movement_Test"
        ):
            raise RuntimeError("需要独立移动测试地图")
        self.out = out
        out.mkdir(exist_ok=False)
        self.view, self.record, self.slow = view, record, slow
        self.contact = contact
        self.rows, self.pending, self.done, self.events = [], {}, {}, []
        self.stop = stop
        self.actions = (
            actions
            if actions != None
            else {
                36: ("W", 1),
                90: ("LeftMouseButton", 1),
                92: ("LeftMouseButton", 0),
                95: ("W", 0),
                185: ("E", 1),
                188: ("E", 0),
            }
        )
        self.shots = shots or [12, 62, 99, 110, 124, 166, 203, 225, 254, 300]
        self.deadline = time.monotonic() + 128
        self.camera = None
        self.ending = self.busy = False
        self.warm = 0
        self.info = {}
        self.ws = ed.get_editor_world().get_world_settings()
        self.old = get(self.ws, "default_game_mode")
        self.ws.set_editor_property("default_game_mode", load(HOME + "/BP_YiXuanGameMode").generated_class())
        self.hook = u.register_slate_post_tick_callback(self.tick)
        u.SystemLibrary.execute_console_command(None, "Slate.bAllowThrottling 0")
        u.SystemLibrary.execute_console_command(None, "t.MaxFPS 60")
        le.editor_request_begin_play()

    def finish(self, err=""):
        self.ending = True
        for task in self.pending.values():
            task.release()
        (self.out / "result.json").write_text(
            json.dumps(
                dict(error=err, info=self.info, frames=self.rows, images=self.done, keys=self.events),
                ensure_ascii=False,
            ),
            encoding="utf8",
        )
        if ed.get_game_world():
            le.editor_request_end_play()

    def tick(self, dt):
        if self.busy:
            return
        self.busy = True
        try:
            w = ed.get_game_world()
            if self.ending:
                if not w:
                    u.unregister_slate_post_tick_callback(self.hook)
                    self.ws.set_editor_property("default_game_mode", self.old)
                    (self.out / "done").write_text("exit")
                return
            if time.monotonic() > self.deadline:
                raise RuntimeError("PIE 超时")
            if w:
                self.step(w)
        except Exception:
            err = traceback.format_exc()
            u.log_error(err)
            self.finish(err)
        finally:
            self.busy = False

    def bind(self, w):
        pawn = GS.get_player_pawn(w, 0)
        if not pawn:
            return False
        self.info["pawn"] = name(pawn.get_class())
        if not pawn.character_movement.is_moving_on_ground():
            return False
        self.warm += 1
        if self.warm < 75:
            return False
        pc = GS.get_player_controller(w, 0)
        lib = u.get_default_object(u.load_class(None, "/Script/Engine.SubsystemBlueprintLibrary"))
        sub = lib.call_method(
            "GetLocalPlayerSubSystemFromPlayerController",
            args=(pc, u.EnhancedInputLocalPlayerSubsystem.static_class()),
        )
        lp = sub.get_outer()
        status, ipc, ipawn, pinput, comp, user, device, why = bridge.read_local_player_input_assembly(w, lp)
        if status != u.GGYGOPlayerInputAssemblyStatus.READY:
            return False
        if ipawn != pawn or pc != ipc or self.info["pawn"] != "BP_PC_YiXuan_C":
            raise RuntimeError(str(self.info))
        self.ctx = (w, lp, pc, pawn, pinput, comp, device)
        self.pawn = pawn
        self.v = v = get(pawn, "YiXuanSurface")
        self.body = b = pawn.mesh
        self.info.update(
            parent=name(v.get_attach_parent()),
            driver=name(b),
            surface=name(v.skeletal_mesh_asset),
            anim=name(v.get_anim_instance()),
            materials=[name(i) for i in v.get_materials()],
            base=[name(i) for i in b.get_materials()],
            render=pawn.get_component_by_class(u.GGYGOCharacterRenderComponent).is_active(),
            offset=vec(get(v, "relative_location")),
            origin=vec(get(b, "relative_location")),
            scale=vec(v.get_world_transform().scale3d),
        )
        if self.view:
            game = GS.get_default_object()
            t = u.Transform()
            self.camera = game.call_method(
                "BeginDeferredActorSpawnFromClass",
                args=(
                    w,
                    u.CameraActor.static_class(),
                    t,
                    u.SpawnActorCollisionHandlingMethod.ALWAYS_SPAWN,
                    None,
                    u.SpawnActorScaleMethod.MULTIPLY_WITH_ROOT,
                ),
            )
            game.call_method(
                "FinishSpawningActor", args=(self.camera, t, u.SpawnActorScaleMethod.MULTIPLY_WITH_ROOT)
            )
            self.camera.get_component_by_class(u.CameraComponent).set_field_of_view(53.0)
            pc.set_view_target_with_blend(self.camera, 0.0)
        GS.set_global_time_dilation(w, self.slow)
        if self.record:
            u.SystemLibrary.execute_console_command(w, "r.MotionBlurQuality 0")
        if self.contact:
            game = GS.get_default_object()
            t = u.Transform(
                location=pawn.get_actor_location() + u.Vector(0, 150, 0), scale=u.Vector(0.088, 0.088, 0.088)
            )
            self.ball = game.call_method(
                "BeginDeferredActorSpawnFromClass",
                args=(
                    w,
                    u.StaticMeshActor.static_class(),
                    t,
                    u.SpawnActorCollisionHandlingMethod.ALWAYS_SPAWN,
                    None,
                    u.SpawnActorScaleMethod.MULTIPLY_WITH_ROOT,
                ),
            )
            sm = self.ball.get_component_by_class(u.StaticMeshComponent)
            sm.set_mobility(u.ComponentMobility.MOVABLE)
            sm.set_static_mesh(load("/Engine/BasicShapes/Sphere"))
            sm.set_collision_profile_name("BlockAllDynamic")
            sm.set_collision_response_to_channel(
                u.CollisionChannel.ECC_PAWN, u.CollisionResponseType.ECR_IGNORE
            )
            sm.set_collision_response_to_channel(
                u.CollisionChannel.ECC_CAMERA, u.CollisionResponseType.ECR_IGNORE
            )
            game.call_method(
                "FinishSpawningActor", args=(self.ball, t, u.SpawnActorScaleMethod.MULTIPLY_WITH_ROOT)
            )
            self.info["radius"] = round(u.SystemLibrary.get_component_bounds(sm)[1].x, 3)
        return True

    def step(self, w):
        if not self.rows and not self.bind(w):
            return
        i = len(self.rows)
        for tag, task in list(self.pending.items()):
            s = task.read_result()
            if s.status.name in ("COMPLETE", "FAILED", "CANCELLED"):
                self.done[tag] = s.file_write_complete and s.file_readback_verified
                task.release()
                del self.pending[tag]
        current = GS.get_player_pawn(w, 0)
        if i in self.actions:
            key, on = self.actions[i]
            k = u.Key()
            k.set_editor_property("key_name", key)
            w, lp, pc, *_ = self.ctx
            ready, ipc, ipawn, control, comp, user, device, why = bridge.read_local_player_input_assembly(w, lp)
            if ready != u.GGYGOPlayerInputAssemblyStatus.READY or current != ipawn:
                raise RuntimeError((i, key, why))
            status = bridge.submit_digital_key_event(w, lp, ipc, ipawn, control, comp, device, k, bool(on))
            self.events.append([i, key, on, str(status)])
            if not isinstance(status, tuple) or status[1] or (on and not status[0]):
                raise RuntimeError(str(status))
        if not current:
            self.rows.append(dict(i=i, pawn="", m=""))
            return
        a = current.mesh.get_anim_instance()
        m = a.get_current_active_montage()
        if name(current.get_class()) != "BP_PC_YiXuan_C":
            self.rows.append(
                dict(i=i, pawn=name(current.get_class()), m=name(m), loc=vec(current.get_actor_location()))
            )
            return
        if current != self.pawn:
            self.pawn = current
            self.v = get(current, "YiXuanSurface")
            self.body = current.mesh
        p, v = self.pawn, self.v
        loc = p.get_actor_location()
        if self.contact:
            calf = v.get_socket_transform("Bip001-R-Calf", u.RelativeTransformSpace.RTS_WORLD)
            point = u.MathLibrary.transform_location(calf, u.Vector(13, 0, 0))
            offset = 16.0 - min(1, max(0, (i - 24) / 32), max(0, (127 - i) / 32)) * 7.7
            self.ball.set_actor_location(point + u.Vector(0, offset, 0), False, True)
        if self.camera:
            target = loc + u.Vector(0, 0, -3)
            if self.contact:
                target = point
            eye = target + u.Vector(*self.view)
            self.camera.set_actor_location_and_rotation(
                eye, u.MathLibrary.find_look_at_rotation(eye, target), False, True
            )
        row = dict(
            i=i,
            t=GS.get_time_seconds(w),
            loc=vec(loc),
            fwd=vec(p.get_actor_forward_vector()),
            m=name(m),
            pos=a.montage_get_position(m) if m else -1,
            use=get(v.get_anim_instance(), "UseActionPose"),
            bones={
                k: vec(v.get_socket_location("Bip001-" + k) - loc)
                for k in ["Head", "Pelvis", "L-Foot", "R-Foot", "R-Hand", "L-Hand"]
            },
            flex={
                k: vec(v.get_socket_transform(k, u.RelativeTransformSpace.RTS_PARENT_BONE_SPACE).translation)
                for k in [
                    "Skn_L_Thigh_Shake",
                    "Skn_R_Calf_Shake",
                    "Skn_L_Chest",
                    "Ctr_B_HairA_03",
                    "Ctr_M_Jac_02",
                ]
            },
            hand=vec(self.body.get_socket_location("Bip001-R-Hand") - loc),
        )
        row["contact"] = [vec(get(v.get_anim_instance(), "CalfContact" + s)) for s in "LR"]
        row["pawn"] = name(current.get_class())
        row["render"] = current.get_component_by_class(u.GGYGOCharacterRenderComponent).is_active()
        if self.contact:
            row["distance"] = offset
        if i < self.stop and (self.record or i in self.shots):
            tag = "Shot%04d" % i
            task = u.GGYGOViewportReadbackLibrary.begin_game_viewport_readback_to_file(
                w, str(self.out / (tag + ".png")), 0
            )
            if not task:
                raise RuntimeError(tag)
            self.pending[tag] = task
        self.rows.append(row)
        if i >= self.stop and not self.pending:
            self.finish()
