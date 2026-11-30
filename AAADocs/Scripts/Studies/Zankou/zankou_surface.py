"""@file zankou_surface.py
@brief 按原 SkeletalMaterial 槽绑定角色和武器的源色图。此处仅重建基础表面。
"""
from pathlib import Path
import json
import sys
import unreal as u
sys.path.insert(0, str(Path(__file__).parent))
from import_zankou import DEST, ROOT, SRC, EDIT, import_one

MEL = u.MaterialEditingLibrary
TOOLS = u.AssetToolsHelpers.get_asset_tools()


def save(obj):
    if not EDIT.save_loaded_asset(obj, False):
        raise RuntimeError("保存失败 " + obj.get_path_name())


def master(masked):
    name = "M_Zankou_BaseMasked" if masked else "M_Zankou_Base"
    folder = DEST + "/Materials"
    if EDIT.does_asset_exist(folder + "/" + name):
        mat=EDIT.load_asset(folder + "/" + name)
        if not MEL.has_material_usage(mat,u.MaterialUsage.MATUSAGE_SKELETAL_MESH):
            MEL.set_base_material_usage(mat,u.MaterialUsage.MATUSAGE_SKELETAL_MESH)
            MEL.recompile_material(mat)
            save(mat)
        return mat
    mat = TOOLS.create_asset(name, folder, u.Material, u.MaterialFactoryNew())
    texture = MEL.create_material_expression(mat, u.MaterialExpressionTextureSampleParameter2D, -400, 0)
    texture.set_editor_property("parameter_name", "BaseColor")
    texture.set_editor_property("texture", u.load_asset("/Engine/EngineResources/WhiteSquareTexture"))
    MEL.connect_material_property(texture, "RGB", u.MaterialProperty.MP_BASE_COLOR)
    if masked:
        mat.set_editor_property("blend_mode", u.BlendMode.BLEND_MASKED)
        MEL.connect_material_property(texture, "A", u.MaterialProperty.MP_OPACITY_MASK)
    MEL.set_base_material_usage(mat,u.MaterialUsage.MATUSAGE_SKELETAL_MESH)
    MEL.recompile_material(mat)
    save(mat)
    return mat


def bind(mesh_file):
    mesh = u.load_asset(DEST + "/Mesh/" + mesh_file.stem)
    source = next(x for x in json.loads(mesh_file.read_bytes()) if x["Type"] == "SkeletalMesh")
    slots = mesh.get_editor_property("materials")
    source_by_name = {m["MaterialSlotName"].strip().lower(): m for m in source["SkeletalMaterials"]}
    source_by_name.update({m["Material"]["ObjectPath"].split(".")[0].rsplit("/", 1)[-1].lower(): m for m in source["SkeletalMaterials"]})
    unresolved = []
    for idx, slot in enumerate(slots):
        key = str(slot.material_slot_name).strip().lower()
        row = source_by_name[key]
        original = row["Material"]["ObjectPath"].split(".")[0]
        disk = (ROOT / original.removeprefix("/Game/")).with_suffix(".json")
        spec = json.loads(disk.read_bytes())
        tex = spec["Textures"].get("BaseColor") if isinstance(spec, dict) else None
        if not tex:
            unresolved.append(key)
            continue
        tex_file = (ROOT / tex.split(".")[0].removeprefix("/Game/")).with_suffix(".png")
        image = import_one(tex_file, DEST + "/Textures")
        name = Path(original).name
        path = DEST + "/Materials/" + name
        inst = EDIT.load_asset(path) if EDIT.does_asset_exist(path) else TOOLS.create_asset(
            name, DEST + "/Materials", u.MaterialInstanceConstant, u.MaterialInstanceConstantFactoryNew())
        MEL.set_material_instance_parent(inst, master(spec["Parameters"].get("BlendMode") == 1))
        MEL.set_material_instance_texture_parameter_value(inst, "BaseColor", image)
        MEL.update_material_instance(inst)
        save(inst)
        slot.material_interface = inst
        slots[idx] = slot
    mesh.set_editor_property("materials", slots)
    save(mesh)
    u.log("ZANKOU_SURFACE " + str((mesh.get_name(), len(slots) - len(unresolved), unresolved)))


if __name__ == "__main__":
    bind(SRC / "player_036_zankou_skin.json")
    bind(SRC / "Weapon_Player_zankou/Weapon_player_zankou_skin.json")
