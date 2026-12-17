"""在独立 Editor 冷启动后核对导入源。独立游戏不载入导入元数据。"""

import unreal as u
from pathlib import Path


def check():
    record = {}

    root = Path(u.Paths.convert_relative_path_to_full(u.Paths.project_dir())).resolve()
    work = root / "SourceArt/Characters/Remielle/Remielle_V4_Motion/work"
    record["sources"] = {}
    for suffix in (
        "Mesh/SK_Remielle_V4",
        "Animation/AS_Remielle_Idle",
        "Animation/AS_Remielle_Walk",
        "Animation/AS_Remielle_Run",
        "Materials/T_Remielle_Face",
        "Materials/T_Remielle_Hair",
    ):
        asset = u.load_asset("/Game/Characters/Player/Remielle/" + suffix)
        source = Path(asset.get_editor_property("asset_import_data").get_first_filename()).resolve()
        record["sources"][asset.get_name()] = (
            source.parent == work and source.stem == asset.get_name() and source.is_file()
        )
    assert len(record["sources"]) == 6 and all(record["sources"].values()), record["sources"]
    mesh = u.load_asset("/Game/Characters/Player/Remielle/Mesh/SK_Remielle_V4")
    ref = mesh.skeleton.get_reference_pose()
    assert all(abs(v - 1) < 0.00001 for v in ref.get_ref_bone_pose("Bip001").scale3d.to_tuple())
    assert abs(ref.get_ref_bone_pose("Bip001-Pelvis").translation.z - 91.82) < 0.05
    return record
