"""@file import_zankou.py
@brief 从角色的 UEFormat 导出导入骨架、武器及由战斗 Montage 实际引用的动画。
"""
import json
import os
from pathlib import Path
import unreal as ue

ROOT = Path(os.environ.get("NTE_EXPORT_CONTENT", "F:/FModel/Output/Exports/HT/Content"))
SRC = ROOT / "Characters/Player/036_zankou"
DEST = "/Game/Characters/Player/036_zankou"
EDIT = ue.EditorAssetLibrary


def import_one(file, directory, options=None, expected_seconds=None):
    if not file.is_file():
        raise FileNotFoundError(file)
    path = directory + "/" + file.stem
    existing = EDIT.load_asset(path) if EDIT.does_asset_exist(path) else None
    if existing and (expected_seconds is None or abs(existing.get_play_length()-expected_seconds) <= 1.01/60):
        return existing
    task = ue.AssetImportTask()
    task.filename = str(file)
    task.destination_path = directory
    task.replace_existing = bool(existing)
    task.automated = True
    task.save = True
    if options:
        task.options = options
    ue.AssetToolsHelpers.get_asset_tools().import_asset_tasks([task])
    if not task.imported_object_paths or not EDIT.does_asset_exist(path):
        raise RuntimeError("导入失败 " + str(file))
    return EDIT.load_asset(path)


def main():
    body = import_one(SRC / "player_036_zankou_skin.uemodel", DEST + "/Mesh")
    weapon = import_one(SRC / "Weapon_Player_zankou/Weapon_player_zankou_skin.uemodel", DEST + "/Mesh")
    for mesh in (body, weapon):
        if not isinstance(mesh, ue.SkeletalMesh) or not mesh.skeleton:
            raise ValueError("缺少原骨架 " + mesh.get_path_name())
        if not EDIT.save_loaded_asset(mesh.skeleton, False):
            raise RuntimeError("无法保存骨架 " + mesh.skeleton.get_path_name())
    options = ue.new_object(ue.load_class(None, "/Script/UEFormat.EFAnimImportOptions"))
    options.set_editor_property("skeleton", body.skeleton)
    animations = set()
    for file in (SRC / "animation/skill").glob("Zankou_*.json"):
        records = json.loads(file.read_bytes())
        for record in records:
            if record["Type"] != "AnimMontage":
                continue
            for slot in record["Properties"]["SlotAnimTracks"]:
                for seg in slot["AnimTrack"]["AnimSegments"]:
                    ref = seg["AnimReference"]["ObjectPath"].rsplit(".", 1)[0]
                    animations.add((ROOT / ref.removeprefix("/Game/")).with_suffix(".ueanim"))
    for name in ("standbase_f", "stand_pe", "walk", "run"):
        animations.add(SRC / "animation/movement" / ("char_zankou_base_" + name + ".ueanim"))
    missing = []
    for source in sorted(animations):
        if not source.is_file():
            missing.append(source.stem)
            continue
        props=next(obj["Properties"] for obj in json.loads(source.with_suffix(".json").read_bytes()) if obj["Type"]=="AnimSequence")
        seconds=props["SequenceLength"]
        clip = import_one(source, DEST + "/Animation", options, seconds)
        if abs(clip.get_play_length()-seconds)>1.01/60:
            raise ValueError(f"{source.stem} 长度 {clip.get_play_length()} 与源 {seconds} 不符")
        changed=False
        for prop,src_key in (("enable_root_motion","bEnableRootMotion"),("force_root_lock","bForceRootLock")):
            enabled=props.get(src_key,False)
            if clip.get_editor_property(prop)!=enabled:
                clip.set_editor_property(prop,enabled)
                changed=True
        if changed and not EDIT.save_loaded_asset(clip,False):
            raise RuntimeError("无法保存根运动 "+source.stem)
        if clip.get_editor_property("skeleton") != body.skeleton or clip.get_play_length() <= 0:
            raise ValueError("动画骨架或时长无效 " + source.stem)
    ue.log("ZANKOU_IMPORT " + json.dumps(dict(mesh=body.get_path_name(), weapon=weapon.get_path_name(),
              clips=len(animations)-len(missing), missing=missing), ensure_ascii=False))


if __name__ == "__main__":
    main()
