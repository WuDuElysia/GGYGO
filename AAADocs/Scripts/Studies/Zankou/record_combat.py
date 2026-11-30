"""从练习关真实输入录制九段普攻、形态切换及两套终结技。"""
from pathlib import Path
import time
import traceback
import unreal as u

ROOT="/Game/Characters/Player/036_zankou"
LEVEL=ROOT+"/Training/L_ZankouTraining"
FIRST_CUT="-ZankouFirstCut" in u.SystemLibrary.get_command_line()
OUT=Path(u.Paths.convert_relative_path_to_full(u.Paths.project_saved_dir()))/"Codex/Zankou"/(("FirstCut_" if FIRST_CUT else "Target_")+time.strftime("%H%M%S"))
OUT.mkdir(parents=True)
levels=u.get_editor_subsystem(u.LevelEditorSubsystem)
editor=u.get_editor_subsystem(u.UnrealEditorSubsystem)
if levels.is_in_play_in_editor() or editor.get_editor_world().get_path_name().split(".")[0]!=LEVEL:
    raise RuntimeError("请从独立残虹练习关启动")
u.EditorPythonScripting.set_keep_python_script_alive(True)
normal=[f"Zankou_Melee_{i:03d}" for i in range(1,6)]
magic=[f"Zankou_MagicMelee_{i:03d}" for i in range(1,5)]
# 数值为本次试玩者再次按键时前一招的播放位置。跨能力输入等待原动作结束。
route=[("LeftMouseButton",normal[0],None),*[( "LeftMouseButton",name,at) for name,at in zip(normal[1:],[.62,.75,.99,1.22])],
       ("Q","Zankou_UltraSkill",None),("E","Zankou_Skill1",None),("LeftMouseButton",magic[0],None),
       *[("LeftMouseButton",name,at) for name,at in zip(magic[1:],[.46,.94,1.22])],("Q","Zankou_UltraSkill_Magic",None)]

if FIRST_CUT:
    route=route[:1]

class Record:
    def __init__(self):
        self.phase="start"
        self.handle=u.register_slate_post_tick_callback(self.tick)
        self.index=0
        self.pressed=None
        self.frame_id=-1
        self.times=[]
        self.samples=[]
        self.hit_actions=set()
        self.limit=time.monotonic()+240
        self.last=None
        self.readbacks=[]
        self.render_frames={}

    def tick(self,dt):
        try:
            self.step()
        except Exception:
            u.log_error(traceback.format_exc())
            self.close()

    def close(self):
        for _,ticket in self.readbacks:ticket.release()
        self.readbacks.clear()
        if FIRST_CUT:
            (OUT/"render.tsv").write_text("sample\tdraw\n"+"\n".join(f"{i}\t{frame}" for i,frame in sorted(self.render_frames.items())),encoding="utf-8")
        (OUT/"times.txt").write_text("\n".join(str(v) for v in self.times))
        (OUT/"combat.tsv").write_text("time\taction\thealth\n"+"\n".join(self.samples),encoding="utf-8")
        self.phase="quit"
        if levels.is_in_play_in_editor(): levels.editor_request_end_play()

    def step(self):
        for entry in list(self.readbacks):
            idx,ticket=entry
            result=ticket.read_result()
            if result.status in (u.GGYGOViewportReadbackStatus.FAILED,u.GGYGOViewportReadbackStatus.CANCELLED):
                self.readbacks.remove(entry);ticket.release()
                raise RuntimeError(str(result.error))
            if result.status==u.GGYGOViewportReadbackStatus.COMPLETE:
                self.render_frames[idx]=int(result.render_callback_frame)
                self.readbacks.remove(entry);ticket.release()
        if self.phase=="drain":
            if not self.readbacks:self.close()
            return
        if self.phase=="quit":
            if not levels.is_in_play_in_editor():
                u.unregister_slate_post_tick_callback(self.handle)
                u.EditorPythonScripting.set_keep_python_script_alive(False)
                u.SystemLibrary.quit_editor()
            return
        if time.monotonic()>self.limit: raise RuntimeError("打靶录制超时 "+self.phase)
        if self.phase=="start":
            levels.editor_request_begin_play()
            self.phase="setup"
            return
        world=editor.get_game_world()
        if not world: return
        now=u.GameplayStatics.get_time_seconds(world)
        if self.phase=="setup":
            pawn=u.GameplayStatics.get_player_pawn(world,0)
            en=u.GameplayStatics.get_actor_of_class(world,u.GGYGOBossEncounter)
            target=en.get_boss_avatar() if en else None
            if not pawn or not target: return
            self.pc=u.GameplayStatics.get_player_controller(world,0)
            lib=u.get_default_object(u.load_class(None,"/Script/Engine.SubsystemBlueprintLibrary"))
            lp=lib.call_method("GetLocalPlayerSubSystemFromPlayerController",args=(self.pc,u.EnhancedInputLocalPlayerSubsystem.static_class())).get_outer()
            self.bridge=u.GGYGOPlayerInputBridgeLibrary
            status,pc,pawn,source,comp,user,device,error=self.bridge.read_local_player_input_assembly(world,lp)
            if status!=u.GGYGOPlayerInputAssemblyStatus.READY: return
            self.args=(world,lp,pc,pawn,source,comp,device)
            self.pawn=pawn
            self.target=target
            spawner=u.get_default_object(u.GameplayStatics.static_class())
            self.camera=spawner.call_method("BeginDeferredActorSpawnFromClass",args=(world,u.CameraActor.static_class(),u.Transform()))
            spawner.call_method("FinishSpawningActor",args=(self.camera,u.Transform()))
            self.camera.camera_component.set_field_of_view(67 if FIRST_CUT else 62)
            if FIRST_CUT:
                origin=pawn.get_actor_location()
                target.set_actor_location(u.Vector(origin.x+132,origin.y,target.get_actor_location().z),False,False)
            self.pc.set_view_target_with_blend(self.camera,0)
            self.anim=pawn.mesh.get_anim_instance()
            self.health=u.GGYGOHealthComponent.find_health_component(target)
            self.hp0=self.health.get_health()
            self.previous_health=self.hp0
            self.subject_bones=[self.pawn.mesh.get_bone_name(i) for i in range(self.pawn.mesh.get_num_bones()) if str(self.pawn.mesh.get_bone_name(i)).lower().endswith(("head","pelvis","foot","hand"))]
            if not self.subject_bones: raise RuntimeError("录制相机无法找到角色姿态骨骼")
            self.montages={name:u.load_asset(ROOT+"/Animation/Montages/"+name) for _,name,_ in route}
            self.pc.set_control_rotation(u.Rotator(pitch=-12,yaw=0,roll=0))
            if not FIRST_CUT:u.SystemLibrary.execute_console_command(world,"r.MotionBlurQuality 0",self.pc)
            self.phase="ready"
            self.next_at=now+.75
        frame=u.SystemLibrary.get_frame_count()
        if self.frame_id==frame: return
        self.frame_id=frame
        left=self.pawn.get_actor_location()
        right=self.target.get_actor_location()
        points=[self.pawn.mesh.get_socket_location(bone) for bone in self.subject_bones]
        points.extend([right+u.Vector(0,0,-86), right+u.Vector(0,0,86)])
        low=u.Vector(*(min(getattr(p,axis) for p in points) for axis in "xyz"))
        high=u.Vector(*(max(getattr(p,axis) for p in points) for axis in "xyz"))
        focus=(low+high)*.5
        # 胶囊之外的跳跃与终结技也须入镜；按本帧真实骨骼取景并留出刀光空间。
        extent=(high-low)*.5
        required=max(680, (extent.z+90)*3.3, (extent.x+extent.y+100)*1.95)
        distance=max(required,getattr(self,"last_distance",required)-12)
        self.last_distance=distance
        eye=focus+u.Vector(-.45,-.86,.29)*distance
        if FIRST_CUT:
            # 原版练习场的背后偏右机位。水平视角与取景按起刀前的角色高度对齐。
            focus=u.Vector(left.x+46,left.y+7,left.z+12)
            eye=focus+u.Vector(-595,190,115)
        self.camera.set_actor_location_and_rotation(eye,u.MathLibrary.find_look_at_rotation(eye,focus),False,False)
        if not self.times or now-self.times[-1]>.028:
            path=OUT/f"frame_{len(self.times):05d}.png"
            if FIRST_CUT:
                self.readbacks.append((len(self.times),u.GGYGOViewportReadbackLibrary.begin_game_viewport_readback_to_file(world,str(path),0)))
            else:u.SystemLibrary.execute_console_command(world,"Shot -nosuffix filename="+path.as_posix(),self.pc)
            self.times.append(now)
            montage=self.anim.get_current_active_montage()
            hp=self.health.get_health()
            action=montage.get_name() if montage else ""
            if hp < self.previous_health: self.hit_actions.add(action)
            self.previous_health=hp
            self.samples.append(f"{now:.6f}\t{action}\t{hp:.3f}")
        if self.pressed and frame>self.press_frame+1:
            self.bridge.submit_digital_key_event(*self.args,self.pressed,False)
            self.pressed=None
        if self.phase=="tail":
            if now>=self.next_at:
                if self.health.get_health()<=0: raise RuntimeError("练习靶在全套演示结束前死亡")
                missing={name for _,name,_ in route}-self.hit_actions
                if missing: raise RuntimeError("缺少实际扣血的招式 "+str(sorted(missing)))
                u.log(f"ZANKOU_RECORD_COMPLETE stages={len(route)} hp={self.hp0}->{self.health.get_health()} directory={OUT.as_posix()} frames={len(self.times)}")
                if FIRST_CUT:self.phase="drain"
                else:self.close()
            return
        if self.phase=="waiting":
            if self.anim.montage_is_playing(self.expected):
                self.last=self.expected
                u.log(f"ZANKOU_PLAYED {self.expected.get_name()} hp={self.health.get_health()} t={now:.3f}")
                self.index+=1
                self.phase="ready"
                self.next_at=now+.1
            elif now>self.deadline:
                raise RuntimeError("按键后未播 "+self.expected.get_name())
            return
        if self.index==len(route):
            if not self.anim.montage_is_playing(self.last):
                self.phase="tail"
                self.next_at=now+(1.35 if FIRST_CUT else .4)
            return
        key,name,pos=route[self.index]
        if now<self.next_at or self.pressed: return
        if self.last:
            if pos is None:
                if self.anim.montage_is_playing(self.last): return
            elif self.anim.montage_get_position(self.last)<pos:
                if not self.anim.montage_is_playing(self.last): raise RuntimeError("提前退出 "+self.last.get_name())
                return
        self.expected=self.montages[name]
        self.pressed=u.Key()
        self.pressed.set_editor_property("key_name",key)
        self.press_frame=frame
        if self.bridge.submit_digital_key_event(*self.args,self.pressed,True) is None: raise RuntimeError("输入被拒 "+key)
        self.phase="waiting"
        self.deadline=now+1.3

u._zankou_combat_record=Record()
