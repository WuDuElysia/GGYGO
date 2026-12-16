"""从用户指定的本地着装 FBX 和贴图导入仪玄。只在角色独占目录中创建缺项。"""

from pathlib import Path
import unreal as u

A = u.EditorAssetLibrary
T = u.AssetToolsHelpers.get_asset_tools()
HOME = "/Game/Characters/Player/YiXuan"
SRC = Path("F:/AnimeStudio/Exports/ZZZ/Avatar_Female_Size03_YiXuan_Model")
MODEL = SRC.name
IDLE = "Avatar_Female_Size03_YiXuan_Ani_Idle_Loop"


def load(path):
    obj = u.load_asset(path)
    if not obj:
        raise RuntimeError("未能载入 " + path)
    return obj


def save(o):
    if not o.get_path_name().startswith(HOME + "/"):
        raise RuntimeError("非本角色资产 " + o.get_path_name())
    if not A.save_loaded_asset(o, False):
        raise RuntimeError("保存失败 " + o.get_path_name())


def import_one(file, folder, ui=None):
    if not file.is_file():
        raise FileNotFoundError(file)
    path = HOME + "/" + folder + "/" + file.stem
    if A.does_asset_exist(path):
        return load(path)
    job = u.AssetImportTask()
    job.filename = file.as_posix()
    job.destination_path = HOME + "/" + folder
    job.automated = True
    job.save = False
    if ui:
        job.factory = u.FbxFactory()
        job.options = ui
    T.import_asset_tasks([job])
    obj = next((x for x in job.get_objects() if x.get_name() == file.stem), None)
    if not obj:
        raise RuntimeError("导入失败 " + path + " " + str(job.imported_object_paths))
    return obj


def fbx(skeleton=None):
    ui = u.FbxImportUI()
    ui.set_editor_property("automated_import_should_detect_type", False)
    ui.mesh_type_to_import = (
        u.FBXImportType.FBXIT_ANIMATION if skeleton else u.FBXImportType.FBXIT_SKELETAL_MESH
    )
    ui.import_as_skeletal = True
    ui.import_mesh = skeleton is None
    ui.import_animations = skeleton is not None
    ui.import_materials = False
    ui.import_textures = False
    ui.create_physics_asset = False
    if skeleton:
        ui.skeleton = skeleton
        a = ui.anim_sequence_import_data
        a.set_editor_property("use_default_sample_rate", False)
        a.set_editor_property("custom_sample_rate", 60)
        a.set_editor_property("import_bone_tracks", True)
    else:
        m = ui.skeletal_mesh_import_data
        m.set_editor_property("import_morph_targets", True)
        m.set_editor_property("import_meshes_in_bone_hierarchy", True)
        m.set_editor_property("normal_import_method", u.FBXNormalImportMethod.FBXNIM_IMPORT_NORMALS)
        m.set_editor_property("vertex_color_import_option", u.VertexColorImportOption.REPLACE)
    return ui


def model():
    world = u.get_editor_subsystem(u.UnrealEditorSubsystem).get_editor_world()
    key = "Interchange.FeatureFlags.Import.FBX"
    old = u.SystemLibrary.get_console_variable_int_value(key)
    u.SystemLibrary.execute_console_command(world, key + " 0")
    try:
        mesh = import_one(SRC / (MODEL + ".fbx"), "Mesh", fbx())
        if not isinstance(mesh, u.SkeletalMesh):
            raise RuntimeError(str(mesh))
        save(mesh.skeleton)
        save(mesh)
        idle = import_one(SRC / "anim" / (IDLE + ".fbx"), "Animation", fbx(mesh.skeleton))
        if not isinstance(idle, u.AnimSequence) or abs(idle.get_play_length() - 4) > 0.04:
            raise RuntimeError(str(idle))
        save(idle)
        return mesh, idle
    finally:
        u.SystemLibrary.execute_console_command(world, key + " " + str(old))


def textures():
    out = []
    for file in sorted(SRC.glob("*.png")):
        t = import_one(file, "Materials/Textures")
        color = file.stem.endswith("_D") or file.stem.startswith("Eff_MatCap")
        t.set_editor_property("compression_settings", u.TextureCompressionSettings.TC_DEFAULT)
        t.set_editor_property("srgb", color)
        save(t)
        out.append(t.get_name())
    return out
