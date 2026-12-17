"""继承现有可玩角色的输入、动作及碰撞，指定 Remielle 外观与独立试玩编队。"""

import unreal as u
from rem_assets import A, HOME, MODEL, duplicate, get, load, put, save
from rem_render import BASE, dormant, HIDDEN

BP = u.BlueprintEditorLibrary
TAG = "RemielleSurface"
GAME = "/Game/BP/GamePlay/BP_GameMode"
HERO = "/Game/BP/Character/Player/BP_PC_Pyrios"
PAWN = "/Game/Characters/Player/Pyrios/DA/DA_Pawn_Pyrios"
EXP = "/Game/System/Experiences/DA_Experience_Default"


def child(name, parent):
    path = HOME + "/" + name
    cls = load(parent).generated_class()
    bp = load(path) if A.does_asset_exist(path) else BP.create_blueprint_asset_with_parent(path, cls)
    if not u.MathLibrary.class_is_child_of(bp.generated_class(), cls):
        raise RuntimeError("原有蓝图父类不一致 " + name)
    return bp


def compile_save(bp):
    BP.compile_blueprint(bp)
    if get(bp, "status") != u.BlueprintStatus.BS_UP_TO_DATE:
        raise RuntimeError("编译失败 " + bp.get_name())
    save(bp)


def component(bp):
    sub = u.get_engine_subsystem(u.SubobjectDataSubsystem)
    lib = u.SubobjectDataBlueprintFunctionLibrary
    handles = {
        str(lib.get_variable_name(lib.get_data(h))): h for h in sub.k2_gather_subobject_data_for_blueprint(bp)
    }
    if TAG not in handles:
        params = u.AddNewSubobjectParams(
            parent_handle=handles["Mesh"],
            new_class=u.SkeletalMeshComponent.static_class(),
            blueprint_context=bp,
        )
        h, why = sub.add_new_subobject(params)
        if str(why) or not sub.rename_subobject(h, u.Text(TAG)):
            raise RuntimeError("添加角色外观 " + str(why))
    else:
        h = handles[TAG]
    obj = lib.get_object(lib.get_data(h))
    if not obj.get_path_name().startswith(HOME + "/"):
        raise RuntimeError("不能更改继承模板")
    return obj


def hero():
    mesh = load(HOME + "/Mesh/" + MODEL)
    bp = child("BP_PC_Remielle", HERO)
    v = component(bp)
    v.set_skeletal_mesh_asset(mesh)
    v.set_anim_instance_class(load(HOME + "/Animation/ABP_Remielle").generated_class())
    put(v, "component_tags", [u.Name(TAG)])
    v.set_collision_enabled(u.CollisionEnabled.NO_COLLISION)
    put(v, "generate_overlap_events", False)
    # 父网格相对胶囊已经下移 24 cm，运动表面原点在足底。
    put(v, "relative_location", u.Vector(0, 0, -66.0))
    put(v, "relative_rotation", u.Rotator())
    BP.compile_blueprint(bp)
    cdo = u.get_default_object(bp.generated_class())
    body = cdo.mesh
    r = cdo.get_component_by_class(u.GGYGOCharacterRenderComponent)
    if not all(i.get_path_name().startswith(HOME + "/") for i in [body, r]):
        raise RuntimeError("继承模板不可改")
    blank = dormant()
    for i in (0, 1, 2):
        body.set_material(i, blank)
    body.set_material(3, load(BASE + "MI_YiXuan_Grip"))
    put(
        body,
        "visibility_based_anim_tick_option",
        u.VisibilityBasedAnimTickOption.ALWAYS_TICK_POSE_AND_REFRESH_BONES,
    )
    slots = []
    for m in mesh.materials:
        if str(m.material_slot_name) in HIDDEN:
            continue
        slot = u.GGYGOCharacterRenderSlot()
        put(slot, "slot_name", m.material_slot_name)
        put(slot, "material", m.material_interface)
        slots.append(slot)
    put(r, "preview_scene_lighting", False)
    put(r, "render_mesh_tag", TAG)
    put(r, "material_slots", slots)
    put(r, "outline_material", load(BASE + "M_YiXuan_Outline"))
    put(r, "outline_width", 0.19)
    put(r, "key_light_output_scale", 0.95)
    compile_save(bp)
    return bp


def build():
    bp = hero()
    data = duplicate(PAWN, HOME + "/DA_Pawn_Remielle")
    put(data, "pawn_class", bp.generated_class())
    # 只消除当前角色眼高上方的额外偏置，沿用项目镜头距离、视场和玩家输入。
    camera = child("BP_CameraMode_Remielle", load(PAWN).default_camera_mode.get_path_name().split(".")[0])
    view = u.get_default_object(camera.generated_class())
    old = view.target_offset
    put(view, "target_offset", u.Vector(old.x, old.y, 0))
    compile_save(camera)
    put(data, "default_camera_mode", camera.generated_class())
    save(data)
    exp = duplicate(EXP, HOME + "/DA_Experience_Remielle")
    put(exp, "squad_members", [data, load(PAWN)])
    save(exp)
    mode = child("BP_RemielleGameMode", GAME)
    put(u.get_default_object(mode.generated_class()), "experience", exp)
    compile_save(mode)
    return mode
