"""@file eden_lighting.py
@brief 星庭的月光、雾层及局部照明。仅在编辑器中创建和配置本关灯具。
"""

import unreal as ue
from eden_blueprints import need

# 位置和光源半径使用厘米。点光保留局部衰减，避免整片草场正面补光。
HEARTWOOD_INTENSITY = 545.0
POOLS = [
    ('心木', (11730, -310, 820), 2580, HEARTWOOD_INTENSITY, (1, 0.46, 0.176), 96),
    ('花穗', (10010, 840, 2140), 3570, 792, (1, 0.73, 0.38), 180),
    ('根际冷光', (12400, 1480, 490), 2140, 280, (0.18, 0.65, 1), 115),
    ('池光', (4000, -5600, 600), 2450, 340, (0.10, 0.72, 1), 104),
    ('水岸微光', (7040, 4880, 302), 1280, 23, (0.28, 0.88, 1), 52),
    ('莲池余晖', (5100, 5440, 380), 1610, 69, (1, 0.60, 0.32), 75),
    ('晨露', (570, -560, 435), 1420, 63, (0.31, 0.73, 1), 82),
    ('花丛琥珀光', (1170, 510, 350), 1490, 54, (1, 0.54, 0.20), 52),
    ('星阶下沿', (-19950, -360, 9300), 1300, 106, (1, 0.57, 0.38), 96),
    ('星阶折光', (-17425, 408, 10420), 1700, 284, (0.38, 0.71, 1), 135),
    ('星门余光', (-14040, -205, 11625), 1520, 520, (1, 0.81, 0.52), 110),
]


KEY_LIGHT_TAG = 'GGYGO.KeyLight'
# 保留战区和树前的体积光，林带远侧交给指数雾。不加人物跟随灯。
VOLUME_DISTANCE_CM = 7350.0
SHADOW_GRADE = {
    'color_correction_shadows_max': 0.084,
    'color_gamma_shadows': ue.Vector4(1.198, 1.195, 1.161, 1.0),
    'color_gain_shadows': ue.Vector4(0.859, 0.923, 1.047, 1.0),
}


def grade_matches(settings, field, target):
    if not settings.get_editor_property('override_' + field):
        return False
    value = settings.get_editor_property(field)
    if isinstance(target, ue.Vector4):
        return all(abs(getattr(value, axis) - getattr(target, axis)) < 1.e-5 for axis in 'xyzw')
    return abs(value - target) < 1.e-5


def configure_shadows(mist, pp):
    """仅调整夜景低亮度区间和体积雾范围，保留月光、曝光及水面反射。"""
    need(pp.get_editor_property('unbound') and pp.get_editor_property('enabled'), '缺少生效的全局夜景体积')
    need(mist.get_editor_property('enable_volumetric_fog'), '山谷体积雾已关闭')
    settings = pp.get_editor_property('settings')
    changed = False
    for field, target in SHADOW_GRADE.items():
        if grade_matches(settings, field, target):
            continue
        if not changed:
            pp.modify()
        settings.set_editor_property('override_' + field, True)
        settings.set_editor_property(field, target)
        changed = True
    if changed:
        pp.set_editor_property('settings', settings)
    if mist.get_editor_property('volumetric_fog_distance') != VOLUME_DISTANCE_CM:
        mist.modify()
        mist.set_volumetric_fog_distance(VOLUME_DISTANCE_CM)
        changed = True
    return changed


def lighting_methods():
    """限制在本关无边界后处理体积内。保留现有环境贴图与屏幕空间水面反射。"""
    return {
        'dynamic_global_illumination_method': ue.DynamicGlobalIlluminationMethod.NONE,
        'reflection_method': ue.ReflectionMethod.SCREEN_SPACE,
    }


def inspect_moon(world, body):
    """确认角色蓝图已绑定本关主灯，并检查当前覆盖全场的后处理方法。"""
    moon, = ue.GameplayStatics.get_all_actors_with_tag(world, KEY_LIGHT_TAG)
    assert isinstance(moon, ue.DirectionalLight), moon
    render, = body.get_components_by_class(ue.GGYGOCharacterRenderComponent)
    assert render.get_editor_property('key_light') == moon and render.is_active(), render
    volume, = [v for v in ue.GameplayStatics.get_all_actors_of_class(world, ue.PostProcessVolume)
               if v.get_editor_property('unbound') and v.get_editor_property('enabled')]
    assert volume.get_editor_property('blend_weight') == 1, volume
    settings = volume.get_editor_property('settings')
    for key, value in lighting_methods().items():
        assert settings.get_editor_property('override_' + key), key
        assert settings.get_editor_property(key) == value, key
    ue.log(f'EDEN_MOON {render.get_path_name()} bound={moon.get_path_name()} methods={lighting_methods()}')


def configure_lighting(moon, pp):
    """正式建图和已有场景调整走同一条路径，保留灯具的其他标签和曝光。"""
    world = moon.get_world()
    lights = ue.GameplayStatics.get_all_actors_with_tag(world, KEY_LIGHT_TAG)
    need(all(actor == moon for actor in lights), '其他对象已使用 ' + KEY_LIGHT_TAG)
    need(pp.get_editor_property('unbound'), '星庭夜景体积没有覆盖全场')
    settings = pp.get_editor_property('settings')
    changed = False
    for field, value in lighting_methods().items():
        if settings.get_editor_property('override_' + field) and settings.get_editor_property(field) == value:
            continue
        settings.set_editor_property('override_' + field, True)
        settings.set_editor_property(field, value)
        changed = True
    if changed:
        pp.modify()
        pp.set_editor_property('settings', settings)
    if not lights:
        moon.modify()
        moon.set_editor_property('tags', [*moon.get_editor_property('tags'), ue.Name(KEY_LIGHT_TAG)])
        changed = True
    return changed


def illuminate(garden, current=None):
    """新建和修订共用灯位。已有灯具只在明确提供的本关对象表里按标签匹配。"""

    def fixture(cls, label, where, angles=(0, 0, 0)):
        if current and label in current:
            actor = current[label]
            need(isinstance(actor, cls), '灯具类型不符 ' + label)
            actor.modify()
            actor.set_actor_location_and_rotation(
                ue.Vector(*where), ue.Rotator(pitch=angles[0], yaw=angles[1], roll=angles[2]), False, True
            )
        else:
            actor = garden.spawn(cls, label, where, 'Light', angles)
        return actor

    moon = fixture(ue.DirectionalLight, '月光', (0, 0, 9000), (-20, 153, 0))
    key = moon.get_component_by_class(ue.DirectionalLightComponent)
    key.set_mobility(ue.ComponentMobility.MOVABLE)
    key.set_intensity(4.38)
    key.set_light_color(ue.LinearColor(0.73, 0.886, 1))
    key.set_editor_property('light_source_angle', 1.67)
    key.set_cast_shadows(True)
    ambient = fixture(ue.SkyLight, '星夜环境光', (0, 0, 2300))
    fill = ambient.light_component
    fill.set_mobility(ue.ComponentMobility.MOVABLE)
    fill.set_editor_property('source_type', ue.SkyLightSourceType.SLS_SPECIFIED_CUBEMAP)
    fill.set_cubemap(need(ue.load_asset('/Engine/MapTemplates/Sky/DaylightAmbientCubemap'), '漫反射环境'))
    fill.set_editor_property('lower_hemisphere_is_black', False)
    fill.set_light_color(ue.LinearColor(0.49, 0.556, 1))
    fill.set_intensity(0.57)
    for label, xyz, radius, power, col, source_radius in POOLS:
        light = fixture(ue.PointLight, label, xyz).light_component
        light.set_mobility(ue.ComponentMobility.MOVABLE)
        light.set_light_color(ue.LinearColor(*col))
        light.set_intensity(power)
        light.set_attenuation_radius(radius)
        light.set_editor_property('source_radius', source_radius)
        light.set_cast_shadows(False)
    # 带阴影的斜侧光穿过枝杈，定向月光只承担大范围明暗关系。
    for label, xyz, angle, power, reach, color in [
        ('树冠轮廓', (13900, -1780, 3870), (-32, 142, 0), 4650, 5930, (0.45, 0.93, 1)),
        ('穿枝暖光', (10450, 1640, 3300), (-52, -141, 0), 2450, 5350, (1, 0.73, 0.4)),
    ]:
        cone = fixture(ue.SpotLight, label, xyz, angle).get_component_by_class(ue.SpotLightComponent)
        cone.set_mobility(ue.ComponentMobility.MOVABLE)
        cone.set_editor_properties(dict(outer_cone_angle=40.0, inner_cone_angle=13.0, source_radius=83.0))
        cone.set_intensity(power)
        cone.set_attenuation_radius(reach)
        cone.set_light_color(ue.LinearColor(*color))
        cone.set_cast_shadows(True)
        cone.set_volumetric_scattering_intensity(1.6)

    haze = fixture(ue.ExponentialHeightFog, '山谷薄雾', (6200, 0, 145))
    mist = haze.get_component_by_class(ue.ExponentialHeightFogComponent)
    mist.set_fog_density(0.022)
    mist.set_fog_height_falloff(0.34)
    mist.set_fog_inscattering_color(ue.LinearColor(0.182, 0.234, 0.428))
    mist.set_fog_max_opacity(0.54)
    mist.set_start_distance(720)
    mist.set_directional_inscattering_exponent(14.0)
    mist.set_directional_inscattering_color(ue.LinearColor(0.5, 0.478, 0.429))
    mist.set_volumetric_fog(True)
    mist.set_volumetric_fog_scattering_distribution(0.57)
    mist.set_volumetric_fog_extinction_scale(0.82)

    pp = fixture(ue.PostProcessVolume, '夜景曝光与柔光', (0, 0, 0))
    pp.set_editor_property('unbound', True)
    settings = pp.get_editor_property('settings')
    for field, value in [
        ('auto_exposure_min_brightness', 0.0),
        ('auto_exposure_max_brightness', 0.0),
        ('auto_exposure_bias', 0.04),
        ('color_gain_highlights', ue.Vector4(1.083, 1.03, 0.931, 1.0)),
        ('color_contrast', ue.Vector4(1.0, 1.0, 1.0, 1.047)),
        ('bloom_intensity', 0.857),
        ('vignette_intensity', 0.245),
        ('ambient_occlusion_intensity', 0.95),
        ('ambient_occlusion_radius', 86.0),
    ]:
        settings.set_editor_property('override_' + field, True)
        settings.set_editor_property(field, value)
    pp.set_editor_property('settings', settings)
    configure_shadows(mist, pp)
    configure_lighting(moon, pp)


def light_meadow(garden):
    """沿树冠向两翼留出冷暖两道透光带，不改星空曝光。"""
    for label, pos, rotation, tint, power, width in [
        ('古树下的金光', (10950, -1480, 3720), (-55, 148, 0), (1., .762, .406), 8200., 16.),
        ('花海的银光', (8020, 430, 3430), (-53, 139, 0), (.67, .92, 1.), 5700., 13.),
    ]:
        fixture = garden.spawn(ue.SpotLight, label, pos, 'Lighting', rotation)
        lamp = need(fixture.get_component_by_class(ue.SpotLightComponent), label)
        lamp.set_mobility(ue.ComponentMobility.MOVABLE)
        lamp.set_editor_properties(dict(outer_cone_angle=width, inner_cone_angle=width*.33, source_radius=110.))
        lamp.set_light_color(ue.LinearColor(*tint))
        lamp.set_intensity(power)
        lamp.set_attenuation_radius(6600.)
        lamp.set_cast_shadows(False)
        lamp.set_volumetric_scattering_intensity(3.2)
