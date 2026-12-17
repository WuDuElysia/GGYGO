"""独立编辑器内实测正式按键、可见姿态和视口。测试镜头和 GameMode 仅在本次会话生效。"""

import unreal as u
import time, traceback, json
from rem_assets import HOME, load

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
    ):
        if (
            ed.get_game_world()
            or ed.get_editor_world().get_outermost().get_name() != "/Game/Map/L_Movement_Test"
        ):
            raise RuntimeError("需要独立移动测试地图")
        self.out = out
        out.mkdir(exist_ok=False)
        self.view, self.record, self.slow = view, record, slow
        self.rows, self.pending, self.done, self.events = [], {}, {}, []
        self.stop = stop
        self.actions = (
            actions
            if actions is not None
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
        self.ws.set_editor_property("default_game_mode", load(HOME + "/BP_RemielleGameMode").generated_class())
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
        if ipawn != pawn or pc != ipc or self.info["pawn"] != "BP_PC_Remielle_C":
            raise RuntimeError(str(self.info))
        self.ctx = (w, lp, pc, pawn, pinput, comp, device)
        self.pawn = pawn
        self.v = v = get(pawn, "RemielleSurface")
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
        if name(current.get_class()) != "BP_PC_Remielle_C":
            self.rows.append(
                dict(i=i, pawn=name(current.get_class()), m=name(m), loc=vec(current.get_actor_location()))
            )
            return
        if current != self.pawn:
            self.pawn = current
            self.v = get(current, "RemielleSurface")
            self.body = current.mesh
        p, v = self.pawn, self.v
        loc = p.get_actor_location()
        if self.camera:
            target = loc + u.Vector(0, 0, -3)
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
                for k in ["Head", "Pelvis", "L-Foot", "R-Foot", "R-Hand", "L-Hand", "L-Toe0", "R-Toe0"]
            },
            flex={
                k: vec(v.get_socket_transform(k, u.RelativeTransformSpace.RTS_PARENT_BONE_SPACE).translation)
                for k in ["Flex_Thigh_L", "Flex_Calf_R", "Flex_Hip_L", "Flex_Upper_L", "Flex_Hair_L"]
            },
            hand=vec(self.body.get_socket_location("Bip001-R-Hand") - loc),
        )
        row["loop"] = get(v.get_anim_instance(), "UseGroundLoop")
        row["run"] = get(v.get_anim_instance(), "UseRun")
        row["pawn"] = name(current.get_class())
        row["render"] = current.get_component_by_class(u.GGYGOCharacterRenderComponent).is_active()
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


def run_case(folder, name):
    """在已打开的独立移动测试图运行单场按键序列。输出目录不得与已有证据重名。"""
    cases = {
        "Units": dict(
            view=(320, -172, 18),
            actions={
                45: ("LeftMouseButton", 1),
                48: ("LeftMouseButton", 0),
                158: ("W", 1),
                190: ("LeftShift", 1),
                196: ("LeftShift", 0),
                258: ("W", 0),
                287: ("E", 1),
                290: ("E", 0),
            },
            stop=405,
            shots=[12, 53, 58, 62, 68, 78, 150, 177, 199, 235, 299, 310, 368],
        ),
        "Walk": dict(
            view=(395, 180, 24), actions={26: ("W", 1), 175: ("W", 0)}, stop=245, shots=[12, 65, 122, 193, 231]
        ),
        "Combo": dict(
            view=None,
            actions={
                32: ("LeftMouseButton", 1),
                35: ("LeftMouseButton", 0),
                57: ("LeftMouseButton", 1),
                60: ("LeftMouseButton", 0),
                85: ("LeftMouseButton", 1),
                88: ("LeftMouseButton", 0),
                118: ("LeftMouseButton", 1),
                121: ("LeftMouseButton", 0),
                302: ("W", 1),
                327: ("LeftShift", 1),
                330: ("LeftShift", 0),
                391: ("LeftMouseButton", 1),
                394: ("LeftMouseButton", 0),
                405: ("W", 0),
                521: ("E", 1),
                524: ("E", 0),
            },
            stop=701,
            shots=[22, 52, 76, 107, 147, 179, 244, 321, 338, 370, 400, 452, 549, 582, 670],
        ),
        "Squad": dict(
            view=None,
            actions={
                32: ("C", 1),
                35: ("C", 0),
                95: ("LeftMouseButton", 1),
                98: ("LeftMouseButton", 0),
                255: ("Z", 1),
                258: ("Z", 0),
                360: ("LeftMouseButton", 1),
                363: ("LeftMouseButton", 0),
            },
            stop=470,
            shots=[12, 314, 384],
        ),
        "Cold": dict(
            view=(407, -162, 19),
            actions={40: ("W", 1), 144: ("W", 0)},
            stop=350,
            shots=[15, 68, 129, 158, 220, 275, 335],
        ),
    }
    return Probe(folder / name, **cases[name])
