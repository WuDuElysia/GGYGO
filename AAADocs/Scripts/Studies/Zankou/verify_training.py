"""在独立 PIE 读取实际附身、武器父骨、双方 ASC 以及残虹的动画资源。"""
from pathlib import Path
import math
import time
import traceback
import unreal as u

ROOT="/Game/Characters/Player/036_zankou"
LEVEL=ROOT+"/Training/L_ZankouTraining"
levels=u.get_editor_subsystem(u.LevelEditorSubsystem)
editor=u.get_editor_subsystem(u.UnrealEditorSubsystem)
if levels.is_in_play_in_editor() or editor.get_editor_world().get_path_name().split(".")[0] != LEVEL:
    raise RuntimeError("只允许从残虹练习关独立实例开始")
u.EditorPythonScripting.set_keep_python_script_alive(True)


class Verify:
    def __init__(self):
        self.phase="start"
        self.t0=time.monotonic()
        self.handle=u.register_slate_post_tick_callback(self.tick)

    def tick(self,dt):
        try:
            self.step()
        except Exception:
            u.log_error(traceback.format_exc())
            if levels.is_in_play_in_editor():
                levels.editor_request_end_play()
            self.phase="quit"

    def step(self):
        world=editor.get_game_world()
        if self.phase=="quit":
            if not levels.is_in_play_in_editor():
                u.unregister_slate_post_tick_callback(self.handle)
                u.EditorPythonScripting.set_keep_python_script_alive(False)
                u.SystemLibrary.quit_editor()
            return
        if time.monotonic()-self.t0 > 90:
            raise RuntimeError("实机检查超时 "+self.phase)
        if self.phase=="start":
            levels.editor_request_begin_play()
            self.phase="possess"
            return
        if not world:
            return
        pawn=u.GameplayStatics.get_player_pawn(world,0)
        if self.phase=="possess":
            if not pawn:
                return
            if pawn.get_class().get_name()!="BP_Zankou_C":
                raise RuntimeError("实际附身 "+pawn.get_path_name())
            self.pawn=pawn
            mesh=pawn.mesh
            blade=pawn.get_editor_property("Blade")
            asc=u.AbilitySystemLibrary.get_ability_system_component(pawn)
            encounter=u.GameplayStatics.get_actor_of_class(world,u.GGYGOBossEncounter)
            target=encounter.get_boss_avatar() if encounter else None
            if not target or not u.AbilitySystemLibrary.get_ability_system_component(target):
                raise ValueError("练习目标缺少敌方 ASC")
            if not asc or not mesh.get_anim_instance() or blade.get_attach_parent()!=mesh or str(blade.get_attach_socket_name())!="wq_root_R":
                raise ValueError("角色、动画实例或武器父骨有误")
            u.log(f"ZANKOU_POSSESSED pawn={pawn.get_name()} mesh={mesh.skeletal_mesh_asset.get_name()} weapon={blade.skeletal_mesh_asset.get_name()} bone={blade.get_attach_socket_name()} target={target.get_name()} grants={len(asc.get_all_abilities())}")
            self.health=u.GGYGOHealthComponent.find_health_component(target)
            self.hp0=self.health.get_health()
            self.pc=u.GameplayStatics.get_player_controller(world,0)
            self.pc.set_control_rotation(u.Rotator(pitch=-12,yaw=0,roll=0))
            self.anim=mesh.get_anim_instance()
            lib=u.get_default_object(u.load_class(None,"/Script/Engine.SubsystemBlueprintLibrary"))
            sub=lib.call_method("GetLocalPlayerSubSystemFromPlayerController",args=(self.pc,u.EnhancedInputLocalPlayerSubsystem.static_class()))
            self.lp=sub.get_outer()
            self.bridge=u.GGYGOPlayerInputBridgeLibrary
            self.route=[("LeftMouseButton","Zankou_Melee_001"),("E","Zankou_Skill1"),
                        ("LeftMouseButton","Zankou_MagicMelee_001"),("E","Zankou_Skill2"),
                        ("LeftMouseButton","Zankou_Melee_001")]
            self.index=0
            self.phase="ready"
            self.ready_at=u.GameplayStatics.get_time_seconds(world)+1
            # 只在本次独立验收实例关闭相机动态模糊，方便从游戏视口观察武器与靶体。
            u.SystemLibrary.execute_console_command(world,"r.MotionBlurQuality 0",self.pc)
        elif self.phase=="ready":
            if u.GameplayStatics.get_time_seconds(world)<self.ready_at:
                return
            status,pc,pawn,source,comp,user,device,error=self.bridge.read_local_player_input_assembly(world,self.lp)
            if status!=u.GGYGOPlayerInputAssemblyStatus.READY:
                raise ValueError("输入装配失败 "+str(error))
            self.args=(world,self.lp,pc,pawn,source,comp,device)
            if self.index==0 and not hasattr(self,"walk_start"):
                dest=Path(u.Paths.convert_relative_path_to_full(u.Paths.project_saved_dir()))/"Codex/Zankou/Zankou_Training.png"
                u.SystemLibrary.execute_console_command(world,"Shot -nosuffix filename="+dest.as_posix(),self.pc)
                self.walk_start=pawn.get_actor_location()
                self.walk_key=u.Key()
                self.walk_key.set_editor_property("key_name","W")
                if self.bridge.submit_digital_key_event(*self.args,self.walk_key,True) is None:
                    raise ValueError("W 未被输入链接收")
                self.ready_at=u.GameplayStatics.get_time_seconds(world)+0.24
                self.phase="walk"
                return
            label,montage=self.route[self.index]
            self.key=u.Key()
            self.key.set_editor_property("key_name",label)
            self.expected=u.load_asset(ROOT+"/Animation/Montages/"+montage)
            self.shot=False
            self.seen=False
            self.released=False
            self.action_origin=pawn.get_actor_location()
            self.action_forward=pawn.get_actor_forward_vector()
            self.frame=u.SystemLibrary.get_frame_count()
            self.phase_start=u.GameplayStatics.get_time_seconds(world)
            if self.bridge.submit_digital_key_event(*self.args,self.key,True) is None:
                raise ValueError("按键被拒 "+label)
            self.phase="observe"
        elif self.phase=="walk":
            if u.GameplayStatics.get_time_seconds(world)<self.ready_at:
                return
            self.bridge.submit_digital_key_event(*self.args,self.walk_key,False)
            delta=self.pawn.get_actor_location()-self.walk_start
            distance=math.hypot(delta.x,delta.y)
            if distance<2:
                u.log_error(f"ZANKOU_MOVEMENT failed cm={distance}")
            else:
                u.log(f"ZANKOU_MOVEMENT displacement_cm={distance}")
            self.ready_at=u.GameplayStatics.get_time_seconds(world)+0.4
            self.phase="ready"
        elif self.phase=="observe":
            elapsed=u.GameplayStatics.get_time_seconds(world)-self.phase_start
            if not self.released and u.SystemLibrary.get_frame_count()>self.frame+2:
                self.bridge.submit_digital_key_event(*self.args,self.key,False)
                self.released=True
            if self.anim.montage_is_playing(self.expected) and not self.seen:
                self.seen=True
                u.log(f"ZANKOU_INPUT key={self.route[self.index][0]} montage={self.expected.get_name()}")
            if self.seen and not self.shot and self.index in (0,1,2) and self.anim.montage_get_position(self.expected)>=0.22:
                self.shot=True
                if self.index==0:
                    travel=self.pawn.get_actor_location()-self.action_origin
                    direction=self.action_forward
                    forward=travel.x*direction.x+travel.y*direction.y
                    side=travel.y*direction.x-travel.x*direction.y
                    u.log(f"ZANKOU_LUNGE forward_cm={forward} lateral_cm={side}")
                dest=Path(u.Paths.convert_relative_path_to_full(u.Paths.project_saved_dir()))/"Codex/Zankou"
                u.SystemLibrary.execute_console_command(world,"Shot -nosuffix filename="+(dest/(self.expected.get_name()+".png")).as_posix(),self.pc)
            if self.seen and self.released and not self.anim.montage_is_playing(self.expected):
                if self.index==0:
                    health=self.health.get_health()
                    if health>=self.hp0:
                        u.log_error(f"ZANKOU_DAMAGE failed hp={self.hp0}->{health}")
                    else:
                        u.log(f"ZANKOU_DAMAGE hp={self.hp0}->{health}")
                self.index+=1
                if self.index==len(self.route):
                    u.log("ZANKOU_INPUT_ROUTE all_five_keys_played")
                    levels.editor_request_end_play()
                    self.phase="quit"
                else:
                    self.ready_at=u.GameplayStatics.get_time_seconds(world)+0.33
                    self.phase="ready"
            elif elapsed>8:
                raise RuntimeError(f"按键未完成动作 {self.route[self.index]} played={self.seen}")


u._zankou_verify=Verify()
