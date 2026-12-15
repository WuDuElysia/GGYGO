"""在独立 L_Movement_Test 编辑器中调用 run(输出目录, 用例列表, players=1)。
用正式键跑步接动作，逐帧记录新音源、槽和移动状态。三人模式还观察权威与模拟端。
"""
import json
from pathlib import Path
import sys
import time
import traceback
import uuid
import wave

import unreal as ue

sys.path.insert(0, str(Path(__file__).resolve().parent))
from Network.minimal_multiplayer_checks import player_id
from Network.minimal_multiplayer_input import pin_ready_assembly, submit_digital_key
from wire_pyrios_combat_resources import attribute

EDITOR = ue.get_editor_subsystem(ue.UnrealEditorSubsystem)
LEVEL = ue.get_editor_subsystem(ue.LevelEditorSubsystem)
GAME = ue.GameplayStatics
MOUSE = 'LeftMouseButton'
PREFIX = 'AM_Pyrios_Attack_'
FRONT = 'AM_Pyrios_Sprint'


def worlds():
    return list(ue.EditorLevelLibrary.get_pie_worlds(True))


def sample(pawn, seen):
    anim = pawn.mesh.get_anim_instance()
    m = anim.get_current_active_montage()
    cmc = pawn.character_movement
    sounds = []
    for c in pawn.get_components_by_class(ue.AudioComponent):
        if c.sound and c.is_playing() and c.get_path_name() not in seen:
            sounds.append([c.get_name(), c.sound.get_name(), str(c.get_attach_socket_name())])
            seen.add(c.get_path_name())
    return dict(m=m.get_name().removeprefix(PREFIX) if m else '', pos=anim.montage_get_position(m) if m else -1.,
                slot=anim.blueprint_get_slot_montage_local_weight('FullBody'), active=anim.is_slot_active('FullBody'),
                motion=cmc.get_locomotion_motion_type().name, speed=pawn.get_velocity().length(),
                turn=cmc.get_turn_back_phase().name, gait=cmc.get_resolved_gait().name,
                blend=cmc.get_walk_run_blend_alpha(), anim_blend=anim.animation_state.walk_run_blend_alpha,
                anim_walk_run=anim.is_locomotion_motion(ue.GGYGOLocomotionMotionType.WALK_RUN),
                sounds=sounds, action=cmc.has_active_action_motion())


class Run:
    def __init__(self, out, cases, players):
        if players not in (1, 3) or worlds() or EDITOR.get_editor_world().get_outermost().get_name() != '/Game/Map/L_Movement_Test':
            raise RuntimeError('需要空闲的独立移动测试图，单人或三人')
        self.root = Path(out)
        self.root.mkdir(parents=True, exist_ok=False)
        self.cases = list(cases)
        self.players = players
        self.cfg = ue.get_default_object(ue.load_class(None, '/Script/UnrealEd.LevelEditorPlaySettings'))
        wanted = dict(PlayNetMode='PIE_Standalone' if players == 1 else 'PIE_ListenServer',
                      PlayNumberOfClients=players, RunUnderOneProcess=True, bLaunchSeparateServer=False,
                      NewWindowWidth=640, NewWindowHeight=360, ClientWindowWidth=640, ClientWindowHeight=360)
        self.back = ue.ToolsetLibrary.get_object_properties(self.cfg, list(wanted))
        self.stage = 'start'
        self.busy = False
        self.handle = ue.register_slate_post_tick_callback(self.tick)
        ue.ToolsetLibrary.set_object_properties(self.cfg, json.dumps(wanted))
        ue.SystemLibrary.execute_console_command(None, 'Slate.bAllowThrottling 0')
        ue.SystemLibrary.execute_console_command(None, 't.MaxFPS 60')

    def tick(self, _):
        if self.busy:
            return
        self.busy = True
        try:
            if self.stage == 'start':
                if worlds():
                    return
                if not self.cases:
                    ue.unregister_slate_post_tick_callback(self.handle)
                    ue.ToolsetLibrary.set_object_properties(self.cfg, self.back)
                    (self.root/'done').write_text('exit')
                    return
                self.case = self.cases.pop(0)
                self.folder = self.root/self.case
                self.folder.mkdir()
                self.rows, self.keys, self.held, self.seen, self.fired = [], [], {}, set(), set()
                self.start, self.attack, self.full, self.target = None, None, 0, None
                self.walk_time = 0.
                self.deadline = time.monotonic()+120
                self.stage = 'prepare'
                LEVEL.editor_request_begin_play()
                return
            if time.monotonic() > self.deadline:
                raise RuntimeError('超时 '+self.stage)
            if self.stage == 'prepare':
                self.prepare()
            elif self.stage == 'play':
                self.play()
            elif self.stage == 'audio':
                self.copy_audio()
        except Exception:
            self.finish(traceback.format_exc())
        finally:
            self.busy = False

    def prepare(self):
        group = worlds()
        if len(group) != self.players:
            return
        if self.players == 3:
            group = sorted(group, key=lambda w: (ue.SystemLibrary.is_server(w), w.get_path_name()))
            if not ue.SystemLibrary.is_server(group[-1]) or ue.SystemLibrary.is_standalone(group[0]):
                return
        world = group[0]
        pc = GAME.get_player_controller(world, 0)
        if not pc or not pc.get_controlled_pawn() or not pc.get_editor_property('player_state'):
            return
        owner = pc.get_controlled_pawn()
        if not owner.character_movement.is_moving_on_ground():
            return
        sub = ue.get_default_object(ue.load_class(None, '/Script/Engine.SubsystemBlueprintLibrary')).call_method(
            'GetLocalPlayerSubSystemFromPlayerController', args=(pc, ue.EnhancedInputLocalPlayerSubsystem.static_class()))
        if not sub or ue.GGYGOPlayerInputBridgeLibrary.read_local_player_input_assembly(world, sub.get_outer())[0] != ue.GGYGOPlayerInputAssemblyStatus.READY:
            return
        if GAME.get_time_seconds(world) < 3.:
            return
        self.input = pin_ready_assembly(ue, world, sub.get_outer())
        self.pawns = {'owner': owner}
        pid = player_id(pc.get_editor_property('player_state'))
        for name, w in zip(('observer','server'), group[1:]):
            found = [c for c in GAME.get_all_actors_of_class(w, ue.Character)
                     if c.get_editor_property('player_state') and player_id(c.get_editor_property('player_state')) == pid]
            if len(found) != 1 or found[0].is_locally_controlled() or not found[0].mesh.get_anim_instance():
                return
            self.pawns[name] = found[0]
        self.frame = ue.SystemLibrary.get_frame_count()
        self.start = GAME.get_time_seconds(world)
        self.stage = 'play'
        if self.players == 1:
            ue.SystemLibrary.execute_console_command(world, 'au.NeverMuteNonRealtimeAudioDevices 1', pc)
            self.token = 'Steps_'+uuid.uuid4().hex
            self.wave = Path(ue.Paths.convert_relative_path_to_full(ue.Paths.project_saved_dir()))/'BouncedWavFiles'/(self.token+'.wav')
            ue.AudioMixerLibrary.start_recording_output(world, 30., None)
        if self.case == 'enhanced':
            self.energy = ue.GameplayAttribute()
            if not self.energy.import_text(attribute('Energy')):
                raise RuntimeError('能量属性不可用')
            self.position_target()
            self.press(MOUSE)
        else:
            self.press('W')

    def position_target(self):
        pawn = self.input.pawn
        pos = pawn.get_actor_location()+pawn.get_actor_forward_vector()*150.
        if self.target:
            self.target.set_actor_location(pos, False, True)
            return
        tr = ue.Transform()
        tr.translation = pos
        gp = GAME.get_default_object()
        scale = ue.SpawnActorScaleMethod.MULTIPLY_WITH_ROOT
        enc = gp.call_method('BeginDeferredActorSpawnFromClass', args=(self.input.world,
            ue.GGYGOBossEncounter.static_class(),tr,ue.SpawnActorCollisionHandlingMethod.ALWAYS_SPAWN,None,scale))
        enc.set_editor_property('bSpawnOnBeginPlay',False)
        enc.set_editor_property('BossDefinition',ue.load_asset('/Game/AI/Boss/Test/DA_Boss_Diagnostic_TargetVitals'))
        gp.call_method('FinishSpawningActor',args=(enc,tr,scale))
        if not enc.spawn_boss():
            raise RuntimeError('诊断靶生成失败')
        self.target = enc.get_boss_avatar()

    def press(self, name, down=True):
        key = ue.Key()
        key.set_editor_property('key_name', name)
        reply = submit_digital_key(ue, self.input, key, down)
        if not reply['submitted'] or reply['diagnostic'] or (down and not reply['handled']):
            raise RuntimeError(str(reply))
        self.keys.append((self.frame, name, down))
        if down:
            self.held[name] = self.frame
        else:
            self.held.pop(name)

    def play(self):
        self.frame = ue.SystemLibrary.get_frame_count()
        t = GAME.get_time_seconds(self.input.world)-self.start
        for key, frame in list(self.held.items()):
            if key not in ('W', 'S') and self.frame > frame+1:
                self.press(key, False)
        r = dict(frame=self.frame, t=t, held=list(self.held))
        for name, pawn in self.pawns.items():
            r[name] = sample(pawn, self.seen)
        self.rows.append(r)
        a = r['owner']
        m, pos = a['m'], a['pos']
        if self.case == 'enhanced':
            asc = ue.AbilitySystemLibrary.get_ability_system_component(self.input.pawn)
            energy, ok = ue.AbilitySystemLibrary.get_float_attribute_base_from_ability_system_component(asc, self.energy)
            if not ok:
                raise RuntimeError('读取能量失败')
            r['energy'] = energy
            if 'run' not in self.fired:
                if m == 'Normal_01' and .895 < pos < 1.58 and self.frame-self.keys[-1][0] > 36:
                    if energy >= 40:
                        self.fired.add('run')
                        self.press('W')
                        self.walk_time = t
                    else:
                        self.position_target()
                        self.press(MOUSE)
                if t > 16:
                    raise RuntimeError('能量没有达到强化条件')
                return
        walk_time = t-self.walk_time
        if self.case == 'walk':
            if walk_time > 1.8 and 'W' in self.held:
                self.press('W',False)
            if walk_time > 9.:
                self.end_play()
            return
        if self.case == 'start_release':
            if self.attack is None and walk_time > .24:
                self.attack = t
                self.press(MOUSE)
            if m == 'Normal_01' and 'W' in self.held:
                self.press('W', False)
            if walk_time > 9.:
                self.end_play()
            return
        if 'shift' not in self.fired and walk_time>.21:
            self.press('LeftShift')
            self.fired.add('shift')
        if self.attack is None:
            self.full = self.full+1 if a['motion']=='WALK_RUN' and a['gait']=='RUN' and a['blend']>.98 and not m else 0
            if self.full >= 60:
                self.attack = t
                if self.case=='control':
                    self.press('W',False)
                elif self.case in ('turn','turn_interrupt'):
                    self.press('S')
                    self.press('W',False)
                elif self.case in ('evade','dodge_attack'):
                    self.press('LeftShift')
                else:
                    self.press('E' if self.case.startswith('special') or self.case=='enhanced' else MOUSE)
            elif walk_time > 7.:
                raise RuntimeError('前闪没有接到全速跑')
            return
        age = t-self.attack
        if self.case=='turn_interrupt' and 'interrupt' not in self.fired and a['turn']=='TURNING':
            self.press('LeftShift')
            self.fired.add('interrupt')
        if self.case=='turn_interrupt' and age>1.6 and a['gait']=='RUN' and 'S' in self.held:
            self.press('W')
            self.press('S',False)
        if self.case=='turn' and age>3 and 'S' in self.held:
            self.press('S',False)
        if 'W' in self.held and (
                (self.case.endswith('release') or self.case in ('enhanced','cancel')) and m in ('Rush_01','Special_01','ExSpecial_01')
                or self.case=='rush_mid' and m=='Normal_02' or age>3.4):
            self.press('W',False)
        # Rush 实装接续窗 35/60，走在开窗之后、移动取消之前，避免帧差造成提前按键。
        if self.case in ('rush_hold','rush_mid') and m not in self.fired and pos >= {'Rush_01':.60,'Normal_02':.36}.get(m,999):
            self.fired.add(m)
            self.press(MOUSE)
        if self.case=='cancel' and m=='Rush_01' and pos>=.26 and 'cancel' not in self.fired:
            self.press('LeftShift')
            self.fired.add('cancel')
        if self.case=='dodge_attack' and m==FRONT and pos>=.18 and 'hit' not in self.fired:
            self.press(MOUSE)
            self.fired.add('hit')
        if age > 10.5:
            self.end_play()

    def end_play(self):
        if self.players != 1:
            self.finish()
            return
        ue.AudioMixerLibrary.stop_recording_output(self.input.world,ue.AudioRecordingExportType.WAV_FILE,self.token,'',None)
        self.stage = 'audio'

    def copy_audio(self):
        try:
            with wave.open(str(self.wave),'rb') as f:
                f.setpos(f.getnframes()-1)
                if not f.readframes(1):
                    return
            (self.folder/'master.wav').write_bytes(self.wave.read_bytes())
        except (OSError, EOFError, wave.Error):
            return
        self.finish()

    def finish(self,error=''):
        try:
            for key in list(self.held):
                self.press(key,False)
        except Exception:
            error += traceback.format_exc()
        data = dict(case=self.case, players=self.players, keys=self.keys, frames=self.rows, error=error)
        (self.folder/'result.json').write_text(json.dumps(data,ensure_ascii=False),encoding='utf8')
        if worlds():
            LEVEL.editor_request_end_play()
        self.stage = 'start'


def run(out, cases, players=1):
    ue._movement_events_test = Run(out, cases, players)
