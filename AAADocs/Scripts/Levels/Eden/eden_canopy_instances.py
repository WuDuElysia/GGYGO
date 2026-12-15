"""@file eden_canopy_instances.py
@brief 共用外枝上的静态叶簇。建图、旧图转换和独立游戏复查都沿用 Blender 的布局。"""

from math import degrees

import unreal as ue
from eden_crown import bowers


def layout():
    for x, y, z, yaw, sx, sy, sz in bowers():
        yield ue.Transform(location=[100*(126+x), 100*(2+y), 100*z],
                           rotation=ue.Rotator(yaw=degrees(yaw)), scale=[sx, sy, sz])


def check_pose(index, actual, expected):
    a, b = actual.rotation, expected.rotation
    # 同一旋转可用相反符号的四元数表示。实例矩阵写入浮点后再取回。
    sign = 1 if a.w*b.w + a.x*b.x + a.y*b.y + a.z*b.z >= 0 else -1
    error = max(abs(getattr(a, k)-sign*getattr(b, k)) for k in "xyzw")
    if ((actual.translation - expected.translation).length() > .1
            or (actual.scale3d - expected.scale3d).length() > .001 or error > .000008):
        raise RuntimeError(f"第 {index+1} 簇的世界变换与烘焙布局不符 {actual}")


def check_component(part):
    if (part.get_collision_enabled() != ue.CollisionEnabled.NO_COLLISION
            or part.get_editor_property("mobility") != ue.ComponentMobility.STATIC
            or not part.is_visible() or not part.get_editor_property("cast_shadow")
            or part.get_material(0).get_name() != "M_Eden_HighCanopy"):
        raise RuntimeError("外冠的材质、碰撞或投影不符 " + part.get_path_name())


def inspect(host):
    """不按路径加载任何资产，检查当前关卡已经显示的外冠。"""
    check_component(host.static_mesh_component)
    parts = host.get_components_by_class(ue.InstancedStaticMeshComponent)
    if len(parts) != 1:
        raise RuntimeError(f"外枝上的叶簇组件数量不符 {len(parts)}")
    part, = parts
    check_component(part)
    mesh = part.get_editor_property("static_mesh")
    if not mesh or mesh.get_path_name() != "/Game/Map/Eden/Meshes/SM_CrownBower.SM_CrownBower":
        raise RuntimeError("外冠实例未绑定正式叶簇")
    poses = list(layout())
    if part.get_instance_count() != len(poses):
        raise RuntimeError(f"叶簇数量不符 {part.get_instance_count()}/{len(poses)}")
    for i, expected in enumerate(poses):
        check_pose(i, part.get_instance_transform(i, world_space=True), expected)
    ue.log(f"EDEN_CROWN_LAYOUT count={len(poses)} components=1 parent={host.get_path_name()}")
    return len(poses)


def create(host, mesh):
    """在原外枝上添加一个原生实例组件，不引入蓝图 Tick 或运行时生成。"""
    from eden_blueprints import need

    check_component(host.static_mesh_component)
    need(not host.get_components_by_class(ue.InstancedStaticMeshComponent), "外枝已有实例组件")
    data = ue.get_engine_subsystem(ue.SubobjectDataSubsystem)
    handles = data.k2_gather_subobject_data_for_instance(host)
    host.modify()
    _, error = data.add_new_subobject(ue.AddNewSubobjectParams(
        parent_handle=handles[0], new_class=ue.InstancedStaticMeshComponent))
    parts = host.get_components_by_class(ue.InstancedStaticMeshComponent)
    need(len(parts) == 1, "无法添加外冠静态实例 " + str(error))
    part, = parts
    part.set_mobility(ue.ComponentMobility.STATIC)
    part.set_collision_profile_name("NoCollision")
    part.set_static_mesh(mesh)
    part.set_cast_shadow(True)
    part.add_instances(list(layout()), should_return_indices=False, world_space=True)
    inspect(host)


def migrate(world, stream):
    """旧式叶簇须全部符合制作布局才可合并。另有手调时保留原图。"""
    from eden_blueprints import need
    from eden_level_mode import GARDEN

    targets = {}
    anchors = []
    for actor in ue.GameplayStatics.get_all_actors_of_class(world, ue.StaticMeshActor):
        mesh = actor.static_mesh_component.get_editor_property("static_mesh")
        if not mesh:
            continue
        if mesh.get_name() == "SM_CrownBranches":
            anchors.append(actor)
        elif mesh.get_name() == "SM_CrownBower":
            label = actor.get_actor_label()
            need(label not in targets, "叶簇名称冲突 " + label)
            targets[label] = actor
    need(len(anchors) == 1 and anchors[0].get_outermost().get_name() == GARDEN, "未找到唯一庭园外枝")
    host, = anchors
    if not targets:
        inspect(host)
        return False

    poses = list(layout())
    need(len(targets) == len(poses), "旧叶簇数量已变，保留原图")
    mesh = need(ue.load_asset("/Game/Map/Eden/Meshes/SM_CrownBower"), "缺少原叶簇网格")
    for i, expected in enumerate(poses):
        name = f"层冠_{i+1:03}"
        actor = need(targets.get(name), "缺少原叶簇 " + name)
        part = actor.static_mesh_component
        check_component(part)
        check_pose(i, actor.get_actor_transform(), expected)
        need(actor.get_class() == ue.StaticMeshActor.static_class() and actor.get_outermost().get_name() == GARDEN
             and part.get_editor_property("static_mesh") == mesh and not part.get_editor_property("override_materials")
             and not actor.get_attached_actors() and not actor.get_attach_parent_actor()
             and not actor.get_editor_property("tags") and len(actor.get_components_by_class(ue.ActorComponent)) == 1,
             name+" 有单独配置，保留原图")

    levels = ue.get_editor_subsystem(ue.LevelEditorSubsystem)
    ue.EditorLevelUtils.make_level_current(stream)
    need(levels.get_current_level().get_outermost().get_name() == GARDEN, "当前并非庭园子关卡")
    create(host, mesh)
    authors = ue.get_editor_subsystem(ue.EditorActorSubsystem)
    need(authors.destroy_actors(list(targets.values())), "原外冠仍有独立叶簇")
    ue.log(f"EDEN_CROWN_GROUPED actors={len(targets)} instances={len(poses)}")
    return True
