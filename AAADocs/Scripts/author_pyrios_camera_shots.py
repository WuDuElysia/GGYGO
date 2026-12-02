"""在独立 UE Editor 中用原包样本制作镜头及有同名来源的角色预演轨。"""
import json
import math
from pathlib import Path

import unreal as ue


ROOT = "/Game/Characters/Player/Pyrios"
DEST = ROOT + "/Cinematics"
SOURCE = Path(ue.Paths.convert_relative_path_to_full(ue.Paths.project_dir())) / "Saved/Codex/PyriosOriginalPresentation/shots.json"
VERSION = "Pyrios.Camera.Source60.v1"


def new_section(track, end):
    section = track.add_section()
    section.set_range(0, end)
    return section


def add_key(channel, frame, value):
    channel.add_key(ue.FrameNumber(frame), value, interpolation=ue.MovieSceneKeyInterpolation.LINEAR)


def camera_channels(seq, actor, end):
    binding = seq.add_spawnable_from_instance(actor)
    camera = actor.get_component_by_class(ue.CameraComponent)
    lens = seq.add_possessable(camera)
    lens.set_parent(binding)
    fov = lens.add_track(ue.MovieSceneFloatTrack)
    fov.set_property_name_and_path("FieldOfView", "FieldOfView")
    fov_channel, = new_section(fov, end).get_channels_by_type(ue.MovieSceneScriptingFloatChannel)
    section = new_section(binding.add_track(ue.MovieScene3DTransformTrack), end)
    channels = section.get_channels_by_type(ue.MovieSceneScriptingDoubleChannel)
    for scale in channels[6:9]:
        scale.set_default(1)
    cut = new_section(seq.add_track(ue.MovieSceneCameraCutTrack), end)
    cut.set_camera_binding_id(seq.get_binding_id(binding))
    return channels, fov_channel


def populate(seq, shot, camera, body, anim):
    rate = shot["fps"]
    samples = shot["frames"]
    end = len(samples)
    seq.set_display_rate(ue.FrameRate(rate, 1))
    seq.set_playback_start(0)
    seq.set_playback_end(end)
    channels, fov = camera_channels(seq, camera, end)
    aspect = camera.get_component_by_class(ue.CameraComponent).get_editor_property("aspect_ratio")
    previous = None
    for i, sample in enumerate(samples):
        rot = ue.Quat(*sample[3:7]).rotator()
        angles = [rot.roll, rot.pitch, rot.yaw]
        if previous:
            angles = [prev + (a-prev+180) % 360 - 180 for a, prev in zip(angles, previous)]
        previous = angles
        for channel, value in zip(channels[:6], sample[:3]+angles):
            add_key(channel, i, value)
        hfov = math.degrees(2*math.atan(aspect*math.tan(math.radians(sample[7])/2)))
        add_key(fov, i, hfov)
    if anim:
        binding = seq.add_spawnable_from_instance(body)
        track = binding.add_track(ue.MovieSceneSkeletalAnimationTrack)
        section = new_section(track, min(end, max(1, math.ceil(anim.get_play_length()*rate))))
        params = section.get_editor_property("params")
        params.set_editor_property("animation", anim)
        section.set_editor_property("params", params)


def main():
    shots = json.loads(SOURCE.read_text(encoding="utf-8"))
    actors = ue.get_editor_subsystem(ue.EditorActorSubsystem)
    library = ue.EditorAssetLibrary
    artist = ue.AssetToolsHelpers.get_asset_tools()
    character = ue.get_default_object(library.load_blueprint_class("/Game/BP/Character/Player/BP_PC_Pyrios"))
    mesh = library.load_asset(ROOT + "/Avatar_Male_Size03_Pyrois_Model")
    if not mesh:
        raise RuntimeError("未找到佩洛伊斯模型")
    camera = actors.spawn_actor_from_class(ue.CameraActor, ue.Vector(), transient=True)
    body = actors.spawn_actor_from_class(ue.SkeletalMeshActor, ue.Vector(),
                                        character.mesh.get_editor_property("relative_rotation"), transient=True)
    try:
        body.skeletal_mesh_component.set_skeletal_mesh_asset(mesh)
        camera_component = camera.get_component_by_class(ue.CameraComponent)
        camera_component.set_editor_property("aspect_ratio", 16/9)
        camera_component.set_editor_property("constrain_aspect_ratio", True)
        for shot in shots:
            label = shot["name"].split("_Cam_")[1]
            asset = "LS_Pyrios_" + label
            path = DEST + "/" + asset
            if library.does_asset_exist(path):
                existing = library.load_asset(path)
                if library.get_metadata_tag(existing, "PyriosSource") != VERSION:
                    raise RuntimeError("目标资产已有其它作者内容：" + path)
                continue
            anim_path = ROOT + "/Animation/" + shot["name"].replace("_Cam_", "_Ani_")
            anim = library.load_asset(anim_path) if library.does_asset_exist(anim_path) else None
            seq = artist.create_asset(asset, DEST, ue.LevelSequence, ue.LevelSequenceFactoryNew())
            if not seq:
                raise RuntimeError("无法创建镜头 " + path)
            populate(seq, shot, camera, body, anim)
            library.set_metadata_tag(seq, "PyriosSource", VERSION)
            if not library.save_loaded_asset(seq, only_if_is_dirty=False):
                raise RuntimeError("保存失败：" + path)
            ue.log(f"PYRIOS_SHOT {asset} frames={len(shot['frames'])} body={anim.get_name() if anim else 'camera_only'}")
    finally:
        actors.destroy_actor(body)
        actors.destroy_actor(camera)


if __name__ == "__main__":
    main()
