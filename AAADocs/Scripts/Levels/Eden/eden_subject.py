"""@file eden_subject.py
@brief 在独立游戏里走过阶梯，记录战区玩家三面受光。只创建临时相机，不保存场景。
"""

import unreal as ue
from eden_encounter import GameDuel
from eden_lighting import KEY_LIGHT_TAG, SHADOW_GRADE, VOLUME_DISTANCE_CM, grade_matches

GS = ue.GameplayStatics
VIEWS = {
    "Front": ((375, -65, 26), (-3, 170), 62),
    "Cross": ((0, -375, 26), (-3, 90), 62),
    "Back": ((-375, 0, 26), (-3, 0), 62),
}


def read_subject(pawn, key):
    render, = pawn.get_components_by_class(ue.GGYGOCharacterRenderComponent)
    assert render.is_active() and render.get_editor_property("key_light") == key
    mesh = pawn.get_editor_property("mesh")
    ue.log(f"EDEN_SUBJECT pawn={pawn.get_actor_location()} yaw={pawn.get_actor_rotation().yaw} "
           f"depth={mesh.get_editor_property('render_custom_depth')} "
           f"stencil={mesh.get_editor_property('custom_depth_stencil_value')}")
    material = mesh.get_material(0)
    assert isinstance(material, ue.MaterialInstanceDynamic)
    ue.log(f"EDEN_BODY {material.get_path_name()} base={material.get_base_material().get_name()}")
    assert material.get_scalar_parameter_value("SceneLightStrength") > 0.
    for name in ("KeyLightDirectionWS", "KeyLightColor"):
        ue.log(f"EDEN_KEY {name}={material.get_vector_parameter_value(name)}")
    for name in ("KeyLightVisibility", "SceneLightStrength", "AdditionalLightCount", "ExposureCompensationWeight"):
        ue.log(f"EDEN_KEY {name}={material.get_scalar_parameter_value(name)}")


def capture(world, pc, pawn, cameras, driver):
    view = GS.get_player_camera_manager(world, 0)
    for name, camera in cameras.items():
        pc.set_view_target_with_blend(camera, 0.)
        for _ in range(55):
            yield
        pos = view.get_camera_location()
        delta = pos - pawn.get_actor_location()
        offset, angles, fov = VIEWS[name]
        assert (delta - ue.Vector(*offset)).length() < 1, delta
        rotation = view.get_camera_rotation()
        assert abs(rotation.pitch - angles[0]) < 0.01 and abs(rotation.yaw - angles[1]) < 0.01, rotation
        assert abs(view.get_fov_angle() - fov) < 0.01
        ue.log(f"EDEN_SUBJECT_VIEW Arena_{name} offset={delta} view={rotation} fov={fov}")
        yield from driver.photo(world, "Arena_" + name)


def inspect_subject(world, pc, pawn, spawn_view):
    driver = GameDuel()
    ctx, stream = yield from driver.ascend(world, pc, pawn)
    for _ in range(140):
        yield
    yield from driver.walk_to(ctx, 6100, 24)
    for _ in range(160):
        yield
    assert stream.is_level_visible()
    origin = pawn.get_actor_location()
    assert 6100 <= origin.x <= 6800 and abs(origin.y) < 100 and abs(origin.z - 90) < 20, origin
    key, = GS.get_all_actors_with_tag(world, KEY_LIGHT_TAG)
    read_subject(pawn, key)
    cameras = {}
    for name, (xyz, rot, fov) in VIEWS.items():
        pos = origin + ue.Vector(*xyz)
        cameras[name] = spawn_view(world, ((pos.x, pos.y, pos.z), rot, fov))
    pp, = [p for p in GS.get_all_actors_of_class(world, ue.PostProcessVolume) if p.get_editor_property("unbound")]
    assert pp.get_editor_property("enabled")
    settings = pp.get_editor_property("settings")
    fog, = GS.get_all_actors_of_class(world, ue.ExponentialHeightFog)
    mist = fog.get_component_by_class(ue.ExponentialHeightFogComponent)
    ue.log(f"EDEN_FOG cm={mist.get_editor_property('volumetric_fog_distance')}")
    assert mist.get_editor_property("enable_volumetric_fog")
    assert mist.get_editor_property("volumetric_fog_distance") == VOLUME_DISTANCE_CM
    for field, target in SHADOW_GRADE.items():
        ue.log(f"EDEN_GRADE {field} enabled={settings.get_editor_property('override_' + field)} "
               f"value={settings.get_editor_property(field)}")
        assert grade_matches(settings, field, target), field
    yield from capture(world, pc, pawn, cameras, driver)
    pc.set_view_target_with_blend(pawn, 0.)
    ue.log("EDEN_SUBJECT_OK")
