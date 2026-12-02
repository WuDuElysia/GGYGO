"""把三套原处决替身及十段动作导入独立资产目录，按源动作名称组装处决预演。"""
import json
from pathlib import Path
import sys

import unreal as ue

sys.path.insert(0, str(Path(__file__).resolve().parent))
from import_bh3_kevin_demonbattle import options as fbx_options

ROOT = "/Game/Characters/Player/Pyrios/Cinematics"
SOURCE = Path(ue.Paths.convert_relative_path_to_full(ue.Paths.project_dir())) / "Saved/Codex/PyriosOriginalPresentation/PartnerRigs"
TAG = "PyriosExecuteSource"


def import_fbx(file, dest, skeleton=None):
    lib = ue.EditorAssetLibrary
    path = dest + "/" + file.stem
    if lib.does_asset_exist(path):
        obj = lib.load_asset(path)
        if lib.get_metadata_tag(obj, TAG) != file.name:
            raise RuntimeError("目标已存在：" + path)
        return obj
    task = ue.AssetImportTask()
    task.filename = str(file)
    task.destination_path = dest
    task.destination_name = file.stem
    task.automated = True
    task.replace_existing = False
    task.save = False
    task.options = fbx_options(ue, bool(skeleton), skeleton)
    task.factory = ue.FbxFactory()
    ue.AssetToolsHelpers.get_asset_tools().import_asset_tasks([task])
    kind = ue.AnimSequence if skeleton else ue.SkeletalMesh
    matches = [o for o in task.get_objects() if isinstance(o, kind)]
    if len(matches) != 1 or matches[0].get_path_name().split('.')[0] != path:
        raise RuntimeError(f"{file.name} 导入对象不符 {task.imported_object_paths}")
    obj = matches[0]
    if skeleton and obj.get_editor_property("skeleton") != skeleton:
        raise RuntimeError("受击动画骨架不符：" + file.name)
    lib.set_metadata_tag(obj, TAG, file.name)
    owned = [o for o in task.get_objects() if isinstance(o, (kind, ue.Skeleton))]
    if not skeleton and obj.skeleton not in owned:
        owned.append(obj.skeleton)
    for item in owned:
        if not item or not lib.save_loaded_asset(item, only_if_is_dirty=False):
            raise RuntimeError("无法保存 " + path)
    return obj


def add_partner(actor, anim):
    tag = anim.get_name().split("_Ani_Attack_Execute_")[1]
    seq = ue.load_asset(ROOT + "/LS_Pyrios_Attack_Execute_" + tag)
    lib = ue.EditorAssetLibrary
    if not seq or lib.get_metadata_tag(seq, "PyriosSource") != "Pyrios.Camera.Source60.v1":
        raise RuntimeError("未找到该动作的原镜头：" + tag)
    if lib.get_metadata_tag(seq, TAG) == anim.get_name():
        return
    binding = seq.add_spawnable_from_instance(actor)
    binding.set_display_name("处决替身 " + tag)
    section = binding.add_track(ue.MovieSceneSkeletalAnimationTrack).add_section()
    section.set_range(0, min(seq.get_playback_end(), max(1, round(anim.get_play_length()*60))))
    data = section.get_editor_property("params")
    data.set_editor_property("animation", anim)
    section.set_editor_property("params", data)
    lib.set_metadata_tag(seq, TAG, anim.get_name())
    if not lib.save_loaded_asset(seq, only_if_is_dirty=False):
        raise RuntimeError("无法保存处决配对：" + tag)
    ue.log("PYRIOS_PARTNER " + tag + " " + anim.get_name())


def main():
    world = ue.get_editor_subsystem(ue.UnrealEditorSubsystem).get_editor_world()
    actors = ue.get_editor_subsystem(ue.EditorActorSubsystem)
    cvar = "Interchange.FeatureFlags.Import.FBX"
    saved = ue.SystemLibrary.get_console_variable_int_value(cvar)
    character = ue.get_default_object(ue.EditorAssetLibrary.load_blueprint_class("/Game/BP/Character/Player/BP_PC_Pyrios"))
    ue.SystemLibrary.execute_console_command(world, cvar + " 0")
    try:
        for slot in (1, 2, 3):
            directory = SOURCE / str(slot) / "Animator"
            model, = directory.glob("*_Model.fbx")
            dest = ROOT + f"/ExecutePartners/Type0{slot}"
            mesh = import_fbx(model, dest)
            actor = actors.spawn_actor_from_class(ue.SkeletalMeshActor, ue.Vector(),
                                                  character.mesh.get_editor_property("relative_rotation"), transient=True)
            try:
                actor.skeletal_mesh_component.set_skeletal_mesh_asset(mesh)
                for file in sorted((directory/"anim").glob("*.fbx")):
                    anim = import_fbx(file, dest, mesh.skeleton)
                    if "_Ani_Attack_Execute_" in file.stem:
                        add_partner(actor, anim)
            finally:
                actors.destroy_actor(actor)
    finally:
        ue.SystemLibrary.execute_console_command(world, f"{cvar} {saved}")


if __name__ == "__main__":
    main()
