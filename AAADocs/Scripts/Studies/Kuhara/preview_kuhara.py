"""建立三个可逐层选择的 NiagaraActor，使用本机 RHI 在同一机位输出连续的 60 Hz 采样。"""
import math
from pathlib import Path
import unreal as ue

ROOT = "/Game/Characters/Player/055_kuhara/FX/Study"
MAP = ROOT + "/L_055_FXStudy"
CASES = ("Muzzle_Flash_01", "Buff_01", "show_01a", "Body_Trail_01")
levels = ue.get_editor_subsystem(ue.LevelEditorSubsystem)
actors = ue.get_editor_subsystem(ue.EditorActorSubsystem)
editor = ue.get_editor_subsystem(ue.UnrealEditorSubsystem)
vec = ue.Vector
rot = ue.Rotator
world = editor.get_editor_world()
if levels.is_in_play_in_editor() or ue.EditorLoadingAndSavingUtils.get_dirty_map_packages():
    raise RuntimeError("请在已保存地图的独立编辑器运行预览")
if world.get_path_name().split(".")[0] != MAP:
    if ue.EditorAssetLibrary.does_asset_exist(MAP):
        if not levels.load_level(MAP):
            raise RuntimeError("无法打开 055 学习关卡")
    elif world.get_path_name().split(".")[0] == "/Engine/Maps/Entry":
        if not levels.new_level(MAP):
            raise RuntimeError("无法创建学习关卡")
    else:
        raise RuntimeError("请在独立实例的空白地图运行")
world = editor.get_editor_world()
existing = {a.get_actor_label():a for a in actors.get_all_level_actors()}
components = []
for i, name in enumerate(CASES):
    label = "055_" + name
    actor = existing.get(label) or actors.spawn_actor_from_class(ue.NiagaraActor, vec(0, 240*i, 0))
    actor.set_actor_label(label)
    component = actor.niagara_component
    system = ue.load_asset(ROOT + "/Systems/NS_" + label)
    if not system:
        raise RuntimeError("找不到 " + label)
    component.set_asset(system)
    actor.set_folder_path("055")
    components.append(component)
view = existing.get("055_总览相机") or actors.spawn_actor_from_class(ue.CameraActor, vec(-820,360,40), rot(0,-3,0))
view.set_actor_label("055_总览相机")
view.set_editor_property("auto_activate_for_player", ue.AutoReceiveInput.PLAYER0)
world.get_world_settings().set_editor_property("default_game_mode", ue.GameModeBase.static_class())
ue.EditorLevelLibrary.set_level_viewport_camera_info(vec(-820,360,40), rot(0,-3,0))
if not levels.save_current_level():
    raise RuntimeError("无法保存学习关卡")
capture = actors.spawn_actor_from_class(ue.SceneCapture2D, vec(-175,0,0), rot(0,0,0), transient=True)
camera = capture.capture_component2d
camera.set_editor_property("capture_every_frame", False)
camera.set_editor_property("capture_on_movement", False)
camera.set_editor_property("fov_angle", 50)
camera.set_editor_property("capture_source", ue.SceneCaptureSource.SCS_FINAL_COLOR_LDR)
post = camera.get_editor_property("post_process_settings")
for prop,val in (("override_auto_exposure_method", True), ("auto_exposure_method", ue.AutoExposureMethod.AEM_MANUAL),
                 ("override_auto_exposure_apply_physical_camera_exposure", True), ("auto_exposure_apply_physical_camera_exposure", False)):
    post.set_editor_property(prop, val)
camera.set_editor_property("post_process_settings", post)
rt = ue.RenderingLibrary.create_render_target2d(world, 384, 384, ue.TextureRenderTargetFormat.RTF_RGBA8)
camera.set_editor_property("texture_target", rt)
out = Path(ue.Paths.convert_relative_path_to_full(ue.Paths.project_dir())) / "Saved/Codex/KuharaStudy/Frames"
out.mkdir(exist_ok=True, parents=True)
try:
    for index, (name, effect) in enumerate(zip(CASES,components)):
        capture.set_actor_location(vec(-175,index*240,0),False,False)
        origin = effect.get_owner().get_actor_location()
        effect.set_paused(False)
        effect.activate(True)
        effect.advance_simulation(1, 1/60)
        for frame in range(48):
            if name == "Body_Trail_01":
                # 移动预览用挂点，世界空间 Ribbon 会留下轨迹。原作技能路径另行对照。
                t = frame / 47
                effect.get_owner().set_actor_location(origin + vec(0, 105*(t-.5), 22*math.sin(t*math.pi*2)), False, False)
            camera.capture_scene()
            ue.RenderingLibrary.export_render_target(world, rt, str(out), f"{name}_{frame:02}.png")
            effect.advance_simulation(1, 1/60)
        effect.get_owner().set_actor_location(origin, False, False)
        ue.log("KUHARA_CAPTURE " + name)
finally:
    actors.destroy_actor(capture)
    ue.RenderingLibrary.release_render_target2d(rt)
