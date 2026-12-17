"""在 UE 独占角色目录中创建 Blender V4 运动表面、动画和渲染资源。"""

from pathlib import Path
import unreal as u

HOME = "/Game/Characters/Player/Remielle"
DIR = HOME + "/Animation"
MODEL = "SK_Remielle_V4"
IDLE = "AS_Remielle_Idle"
A = u.EditorAssetLibrary
T = u.AssetToolsHelpers.get_asset_tools()
BP = u.BlueprintEditorLibrary


def get(o, k):
    return o.get_editor_property(k)


def put(o, k, v):
    o.set_editor_property(k, v)


def load(path):
    o = u.load_asset(path)
    if not o:
        raise RuntimeError(path)
    return o


def save(o):
    if not o.get_path_name().startswith(HOME + "/"):
        raise RuntimeError("非角色资产")
    if not A.save_loaded_asset(o, False):
        raise RuntimeError(o.get_path_name())


def duplicate(src, path):
    if A.does_asset_exist(path):
        return load(path)
    o = A.duplicate_asset(src, path)
    if not o:
        raise RuntimeError(path)
    return o


def create(name, cls, factory):
    path = DIR + "/" + name
    if A.does_asset_exist(path):
        return load(path)
    obj = T.create_asset(name, DIR, cls, factory)
    if not obj:
        raise RuntimeError(path)
    return obj


def import_one(path, folder, opt=None):
    if not path.is_file():
        raise FileNotFoundError(path)
    dest = HOME + "/" + folder
    name = dest + "/" + path.stem
    if A.does_asset_exist(name):
        return load(name)
    t = u.AssetImportTask()
    t.filename = path.as_posix()
    t.destination_path = dest
    t.automated = True
    t.save = False
    if opt:
        t.factory = u.FbxFactory()
        t.options = opt
    T.import_asset_tasks([t])
    o = next((item for item in t.get_objects() if item.get_name() == path.stem), None)
    if not o:
        raise ValueError((path.name, str(t.imported_object_paths)))
    return o


def model(src=None):
    from YiXuan.source_assets import fbx

    if src is None:
        src = (
            Path(u.Paths.convert_relative_path_to_full(u.Paths.project_dir()))
            / "SourceArt/Characters/Remielle/Remielle_V4_Motion/work"
        )
    world = u.get_editor_subsystem(u.UnrealEditorSubsystem).get_editor_world()
    key = "Interchange.FeatureFlags.Import.FBX"
    old = u.SystemLibrary.get_console_variable_int_value(key)
    u.SystemLibrary.execute_console_command(world, key + " 0")
    try:
        mesh = import_one(src / (MODEL + ".fbx"), "Mesh", fbx())
        ref = mesh.skeleton.get_reference_pose()
        if any(abs(x - 1) > 0.00001 for x in ref.get_ref_bone_pose("Bip001").scale3d.to_tuple()):
            raise RuntimeError("根骨缩放错误。请使用 export_cm.py 生成厘米制 FBX。")
        save(mesh.skeleton)
        save(mesh)
        for n in ("Idle", "Walk", "Run"):
            anim = import_one(src / ("AS_Remielle_" + n + ".fbx"), "Animation", fbx(mesh.skeleton))
            if not isinstance(anim, u.AnimSequence) or anim.get_play_length() < 0.4:
                raise RuntimeError(n)
            save(anim)
        for k in ("Hair", "Face"):
            t = import_one(src / ("T_Remielle_" + k + ".png"), "Materials")
            put(t, "srgb", True)
            save(t)
        return mesh
    finally:
        u.SystemLibrary.execute_console_command(world, key + " " + str(old))
