"""把可追溯的 055 特效通知与原角色、武器动画编成同一段可播放的学习序列。"""
from pathlib import Path
import json
import re
import sys
import unreal as u

sys.path.insert(0, str(Path(__file__).resolve().parent))
from kuhara_source import ROOT, read
from kuhara_hunt import build_hunt

CHAR = "/Game/Characters/Player/055_kuhara"
STUDY = CHAR + "/FX/Study"
DEST = STUDY + "/Actions"
MAP = DEST + "/L_055_Skills"
SEQ = DEST + "/LS_055_Skills"
FPS = 60
# 原导出缺少枪口 socket 及原粒子寿命。枪口在模型局部 -Y 端；窗口与尺寸仅供学习回放。
CASES = (
    ("Kuhara_AimFire", "aim_fire", "Muzzle_Flash_01e", 9, .29),
    ("Kuhara_AirAttackEnd", "airattack_end", "Muzzle_Flash_01d", 13, .38),
    ("Kuhara_Skill", "skill", "Body_Trail_01c", 38, .78),
    ("char_Kuhara_skill_packup_Montage", "packup", "Muzzle_Smoke_02a", 42, .31),
)
V = u.Vector
R = u.Rotator
MUZZLE_LOCAL = V(0, -28.5, 4)


def source_event(montage, effect):
    path = ROOT / "Characters/Player/055_kuhara/animation/skill" / (montage + ".json")
    objects = read(path)
    props = next(o["Properties"] for o in objects if o["Type"] == "AnimMontage")
    times = []
    for marker in props["Notifies"]:
        ref = marker.get("Notify")
        if not ref:
            continue
        obj = objects[int(ref["ObjectPath"].rsplit(".", 1)[1])]
        # 此版本导出的 SocketName 保存的是资源路径；它无法用作 UE 挂点名。
        name = obj.get("Properties", {}).get("SocketName", "").rsplit("/", 1)[-1]
        if obj["Type"] == "AnimNotify_PlayParticleEffectEx" and re.fullmatch("NS_Player_Kuhara_" + effect + r"(?:_\d+)?", name):
            times.append(marker["LinkValue"])
    if len(times) != 1:
        raise ValueError(f"{montage} 的 {effect} 需要唯一通知，找到 {times}")
    segment = props["SlotAnimTracks"][0]["AnimTrack"]["AnimSegments"][0]
    if segment["AnimStartTime"] or segment["AnimPlayRate"] != 1:
        raise ValueError("需要显式换算动画播放时间")
    return times[0], segment["AnimEndTime"]


def asset(path):
    obj = u.load_asset(path)
    if not obj:
        raise RuntimeError("缺少资产 " + path)
    return obj


def attach(actor, component, socket):
    if socket and not component.does_socket_exist(socket):
        raise RuntimeError("缺少挂点 " + socket)
    rule = u.AttachmentRule.SNAP_TO_TARGET
    actor.attach_to_component(component, socket or "None", rule, rule, rule, False)


def smoke_variant():
    # 枪口残烟当前能恢复的 Sprite 使用多通道刀纹图。学习版用红通道作遮罩，颜色交还原粒子曲线。
    edit = u.EditorAssetLibrary
    def clone(source, dest):
        obj = asset(dest) if edit.does_asset_exist(dest) else edit.duplicate_asset(source, dest)
        if not obj:
            raise RuntimeError("无法建立技能学习副本 " + dest)
        return obj
    mat = clone(STUDY + "/Materials/Instances/MI_055_M_Common_099_Inst_LY0626_TS", DEST + "/MI_055_PackupMask")
    u.MaterialEditingLibrary.set_material_instance_scalar_parameter_value(mat, "UseTextureColor", 0)
    u.MaterialEditingLibrary.update_material_instance(mat)
    system = clone(STUDY + "/Systems/NS_055_Muzzle_Smoke_02a", DEST + "/NS_055_Packup")
    lib = u.GGYGONiagaraCompileLibrary
    update = lib.authoring_set_renderer_data(system, "Dg_XU", 0, json.dumps({"Material": mat.get_path_name()}))
    if not update.succeeded:
        raise RuntimeError(update.export_text())
    ready = lib.force_compile(system)
    if not ready.native_ready or not ready.system_valid:
        raise RuntimeError(lib.read_system_compile_diagnostics(system).export_text())
    if not all(edit.save_loaded_asset(obj, False) for obj in (mat, system)):
        raise RuntimeError("无法保存收枪学习材质或特效")
    return system


def build():
    levels = u.get_editor_subsystem(u.LevelEditorSubsystem)
    actors = u.get_editor_subsystem(u.EditorActorSubsystem)
    editor = u.get_editor_subsystem(u.UnrealEditorSubsystem)
    current = editor.get_editor_world().get_path_name().split(".")[0]
    if levels.is_in_play_in_editor() or current not in (MAP, "/Engine/Maps/Entry"):
        raise RuntimeError("只在独立实例的 Entry 或本演示关卡制作")
    if current != MAP:
        if u.EditorLoadingAndSavingUtils.get_dirty_map_packages():
            raise RuntimeError("当前地图有未保存改动")
        op = levels.load_level if u.EditorAssetLibrary.does_asset_exist(MAP) else levels.new_level
        if not op(MAP):
            raise RuntimeError("无法打开技能演示地图")
    world = editor.get_editor_world()
    known = {a.get_actor_label(): a for a in actors.get_all_level_actors()}

    def actor(cls, name, pos=V(), rotation=R()):
        a = known.get(name)
        if not a:
            a = actors.spawn_actor_from_class(cls, pos, rotation)
            a.set_actor_label(name)
        return a

    body = actor(u.SkeletalMeshActor, "055_Kuhara")
    character = body.skeletal_mesh_component
    character.set_skeletal_mesh_asset(asset(CHAR + "/player_055_kuhara_skin"))
    weapons = {}
    for side in ("R", "L"):
        gun = actor(u.SkeletalMeshActor, "055_Gun_" + side)
        gun.skeletal_mesh_component.set_mobility(u.ComponentMobility.MOVABLE)
        gun.skeletal_mesh_component.set_skeletal_mesh_asset(asset(CHAR + "/Weapon/player_055_weapon_skin"))
        attach(gun, character, side + "hand_Weapon")
        weapons[side] = gun
    floor = actor(u.StaticMeshActor, "055_StudioFloor", V(0, 0, -5))
    floor.static_mesh_component.set_static_mesh(asset("/Engine/BasicShapes/Cube"))
    floor.set_actor_scale3d(V(28, 28, .1))
    tools = u.AssetToolsHelpers.get_asset_tools()
    floor_path = DEST + "/MI_055_StudioFloor"
    floor_mat = (asset(floor_path) if u.EditorAssetLibrary.does_asset_exist(floor_path) else
                 tools.create_asset("MI_055_StudioFloor", DEST, u.MaterialInstanceConstant, u.MaterialInstanceConstantFactoryNew()))
    u.MaterialEditingLibrary.set_material_instance_parent(floor_mat, asset("/Engine/BasicShapes/BasicShapeMaterial"))
    u.MaterialEditingLibrary.set_material_instance_vector_parameter_value(floor_mat, "Color", u.LinearColor(.075, .095, .13, 1))
    u.MaterialEditingLibrary.update_material_instance(floor_mat)
    if not u.EditorAssetLibrary.save_loaded_asset(floor_mat, False):
        raise RuntimeError("无法保存演示地面材质")
    floor.static_mesh_component.set_material(0, floor_mat)
    wall = actor(u.StaticMeshActor, "055_StudioWall", V(-540, 0, 620))
    wall.static_mesh_component.set_static_mesh(asset("/Engine/BasicShapes/Cube"))
    wall.set_actor_scale3d(V(.18, 45, 12.5))
    wall.static_mesh_component.set_material(0, floor_mat)
    actor(u.PlayerStart, "055_StudioStart", V(900, 900, 90))
    light = actor(u.DirectionalLight, "055_Key", V(0, 0, 360), R(0, -48, 65))
    light.light_component.set_mobility(u.ComponentMobility.MOVABLE)
    light.set_actor_rotation(R(0, -43, -133), False)
    light.light_component.set_intensity(4.2)
    bounce = actor(u.DirectionalLight, "055_StudioBounce", V(0, 0, 300), R(0, -27, 60))
    bounce.light_component.set_mobility(u.ComponentMobility.MOVABLE)
    bounce.light_component.set_cast_shadows(False)
    bounce.light_component.set_intensity(1.4)
    sky = actor(u.SkyLight, "055_StudioSky", V(0, 0, 350))
    sky.light_component.set_mobility(u.ComponentMobility.MOVABLE)
    sky.light_component.set_editor_property("source_type", u.SkyLightSourceType.SLS_SPECIFIED_CUBEMAP)
    sky.light_component.set_cubemap(asset("/Engine/MapTemplates/Sky/DaylightAmbientCubemap"))
    sky.light_component.set_intensity(1.65)
    fill = actor(u.PointLight, "055_Fill", V(130, -190, 200))
    fill.light_component.set_intensity(24)
    rim = actor(u.PointLight, "055_Rim", V(-90, 140, 210))
    rim.light_component.set_intensity(30)
    cam_pos = V(360, 285, 165)
    cam_rot = u.MathLibrary.find_look_at_rotation(cam_pos, V(0, 0, 112))
    camera = actor(u.CameraActor, "055_ActionCamera", cam_pos, cam_rot)
    camera.set_actor_location_and_rotation(cam_pos, cam_rot, False, False)
    camera.camera_component.set_field_of_view(46)
    camera.set_editor_property("auto_activate_for_player", u.AutoReceiveInput.PLAYER0)
    post = camera.camera_component.post_process_settings
    for k, v in (("override_auto_exposure_method", True), ("auto_exposure_method", u.AutoExposureMethod.AEM_MANUAL),
                 ("override_auto_exposure_apply_physical_camera_exposure", True), ("auto_exposure_apply_physical_camera_exposure", False),
                 ("override_auto_exposure_bias", True), ("auto_exposure_bias", -.75)):
        post.set_editor_property(k, v)
    camera.camera_component.post_process_settings = post
    u.EditorLevelLibrary.set_level_viewport_camera_info(cam_pos, cam_rot)
    mode_path = DEST + "/BP_055_StudyGameMode"
    if u.EditorAssetLibrary.does_asset_exist(mode_path):
        mode = asset(mode_path)
    else:
        factory = u.BlueprintFactory()
        factory.set_editor_property("parent_class", u.GameModeBase.static_class())
        mode = tools.create_asset("BP_055_StudyGameMode", DEST, u.Blueprint, factory)
    u.BlueprintEditorLibrary.compile_blueprint(mode)
    defaults = u.get_default_object(mode.generated_class())
    defaults.set_editor_property("default_pawn_class", u.SpectatorPawn.static_class())
    if not u.EditorAssetLibrary.save_loaded_asset(mode, False):
        raise RuntimeError("无法保存演示 GameMode")
    world.get_world_settings().set_editor_property("default_game_mode", mode.generated_class())
    seq = u.EditorAssetLibrary.load_asset(SEQ) if u.EditorAssetLibrary.does_asset_exist(SEQ) else u.AssetToolsHelpers.get_asset_tools().create_asset("LS_055_Skills", DEST, u.LevelSequence, u.LevelSequenceFactoryNew())
    # 只更新生成器自己的具名绑定。
    def bind(obj, label):
        binding = seq.find_binding_by_name(label)
        if not binding.is_valid():
            binding = seq.add_possessable(obj)
            binding.set_display_name(label)
        return binding

    def track(binding, cls):
        existing = binding.find_tracks_by_exact_type(cls)
        result = existing[0] if existing else binding.add_track(cls)
        for section in result.get_sections():
            result.remove_section(section)
        return result

    seq.set_display_rate(u.FrameRate(FPS, 1))
    body_track = track(bind(body, "055_Kuhara"), u.MovieSceneSkeletalAnimationTrack)
    gun_track = track(bind(weapons["R"], "055_Gun_R"), u.MovieSceneSkeletalAnimationTrack)
    def motion(t, animation, start, end):
        section = t.add_section()
        params = section.params
        params.animation = animation
        section.params = params
        section.set_range(start, end)

    cam_binding = bind(camera, "055_ActionCamera")
    cam_section = track(cam_binding, u.MovieScene3DTransformTrack).add_section()
    cam_channels = cam_section.get_channels_by_type(u.MovieSceneScriptingDoubleChannel)
    for channel, value in zip(cam_channels[3:], (cam_rot.roll, cam_rot.pitch, cam_rot.yaw, 1, 1, 1)):
        channel.set_default(value)
    start = 0
    for montage, action, effect, lifetime, scale in CASES:
        timing, length = source_event(montage, effect)
        end = start + round(length * FPS)
        anim = asset(CHAR + "/animation/skill/char_kuhara_skill_" + action)
        if abs(anim.get_play_length() - length) > .04:
            raise ValueError("身体动画时长不匹配 " + action)
        motion(body_track, anim, start, end)
        # 情报猎手要同时容纳后跃的角色和靶身；其余镜头沿用原跟拍。
        for local in sorted(set(range(0, end - start, 4)) | {end - start - 1}):
            pose = u.AnimPoseExtensions.get_anim_pose_at_time(anim, local / FPS, u.AnimPoseEvaluationOptions())
            hip = u.AnimPoseExtensions.get_bone_pose(pose, "Bip001", u.AnimPoseSpaces.WORLD).translation
            at = cam_pos + V(hip.x, hip.y, hip.z - 100)
            rotation = cam_rot
            if action == "skill":
                center = V(10, (hip.y - 95)*.5, 104)
                at = center + V(475+.80*abs(hip.y), 328+.52*hip.y, 142+.18*hip.y)
                rotation = u.MathLibrary.find_look_at_rotation(at, center)
            for channel, value in zip(cam_channels[:6], (at.x, at.y, at.z, rotation.roll, rotation.pitch, rotation.yaw)):
                channel.add_key(u.FrameNumber(start + local), value, interpolation=u.MovieSceneKeyInterpolation.LINEAR)
        if action != "packup":
            motion(gun_track, asset(CHAR + "/Weapon/animation/weapon_kuhara_skill_" + action + "_R"), start, end)
        fx = actor(u.NiagaraActor, "055_Skill_" + effect)
        component = fx.niagara_component
        component.set_asset(smoke_variant() if action == "packup" else asset(STUDY + "/Systems/NS_055_" + effect))
        component.set_editor_property("auto_activate", False)
        component.deactivate()
        if action == "skill":
            attach(fx, character, "Bip001")
        elif action != "packup":
            attach(fx, weapons["R"].skeletal_mesh_component, "Weapon_root")
            component.set_relative_location(MUZZLE_LOCAL, False, False)
        else:
            # 收枪残烟留在通知所在帧的位置，角色后续收腕不会拖走已发出的粒子。
            options = u.AnimPoseEvaluationOptions()
            pose = u.AnimPoseExtensions.get_anim_pose_at_time(anim, timing, options)
            hand = u.AnimPoseExtensions.get_bone_pose(pose, character.get_socket_bone_name("Rhand_Weapon"), u.AnimPoseSpaces.WORLD)
            socket = character.get_socket_transform("Rhand_Weapon", u.RelativeTransformSpace.RTS_PARENT_BONE_SPACE)
            hand = u.MathLibrary.compose_transforms(socket, hand)
            muzzle = hand
            keep = u.DetachmentRule.KEEP_WORLD
            fx.detach_from_actor(keep, keep, keep)
            fx.set_actor_location_and_rotation(u.MathLibrary.transform_location(muzzle, MUZZLE_LOCAL), muzzle.rotation.rotator(), False, False)
        component.set_relative_scale3d(V(scale, scale, scale))
        parent = bind(fx, "055_Skill_" + effect)
        for obsolete in parent.find_tracks_by_exact_type(u.MovieSceneNiagaraSystemTrack):
            parent.remove_track(obsolete)
        child = bind(component, "055_Component_" + effect)
        child.set_parent(parent)
        section = track(child, u.MovieSceneNiagaraSystemTrack).add_section()
        onset = start + round(timing * FPS)
        section.set_range(onset, onset + lifetime)
        vis = track(parent, u.MovieSceneVisibilityTrack).add_section()
        vis_channel = vis.get_channels_by_type(u.MovieSceneScriptingBoolChannel)[0]
        vis_channel.set_default(False)
        for when, value in ((onset, True), (onset + lifetime, False)):
            vis_channel.add_key(u.FrameNumber(when), value)
        section.set_age_update_mode(u.NiagaraAgeUpdateMode.DESIRED_AGE)
        section.set_section_end_behavior(u.NiagaraSystemSpawnSectionEndBehavior.SET_SYSTEM_INACTIVE)
        u.log(f"K055_ACTION {action} frames={start}..{end} trigger={timing:.6f} section={onset}..{onset+lifetime}")
        if action == "skill":
            build_hunt(anim, start, end, actor, bind, track, motion, asset, weapons, attach, MUZZLE_LOCAL)
        start = end
    seq.set_playback_start(0)
    seq.set_playback_end(start)
    cam_section.set_range(0, start)
    cuts = seq.find_tracks_by_exact_type(u.MovieSceneCameraCutTrack)
    cut = cuts[0] if cuts else seq.add_track(u.MovieSceneCameraCutTrack)
    section = (cut.get_sections() or [None])[0] or cut.add_section()
    section.set_camera_binding_id(seq.get_binding_id(cam_binding))
    section.set_range(0, start)
    playback = actor(u.LevelSequenceActor, "055_PlaySkills")
    playback.set_sequence(seq)
    settings = playback.get_editor_property("playback_settings")
    settings.auto_play = True
    playback.set_editor_property("playback_settings", settings)
    if not u.EditorAssetLibrary.save_loaded_asset(seq, False) or not levels.save_current_level():
        raise RuntimeError("技能演示资产保存失败")
    u.log("K055_SAVED " + MAP + " " + SEQ)


if __name__ == "__main__":
    build()
