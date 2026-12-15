"""@file build_eden.py
@brief 将 Blender 分层模型制作成独立可编辑地图。仅创建缺失的本场景资产，不覆盖已有地图。
"""

import math
import sys
from pathlib import Path

import unreal as ue

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import eden_surfaces as surfaces
import eden_soil as soil
import eden_water as water
import eden_breeze as breeze
import eden_reeds as reeds
import eden_waterplants as pond_flora
import eden_conifers as conifers
import eden_leaf_fall as leaves
import eden_relief as relief
from eden_blueprints import AS, ROOT, gate_blueprint, need, step_blueprint
import eden_canopy_instances
from eden_pcg import (
    FLORA, FLORA_LODS, WIND_MESHES, bind_field_material, check_flora_lods, field_slots,
    check_plant_uv, import_plant_lod, make_flora_lods, make_graph, place_ecology,
)
from eden_route import (
    COUNT,
    FIRST_X,
    FIRST_Z,
    GOAL_X,
    GOAL_Z,
    PILLARS,
    RISE,
    STRIDE,
    VISIBLE,
    position,
    verify,
)

MAP = ROOT + '/L_Eden'
SOURCE = HERE.parents[3] / 'Saved/Codex/Eden/FBX'
TOOLS = ue.AssetToolsHelpers.get_asset_tools()
ED = ue.MaterialEditingLibrary
MP = ue.MaterialProperty
CHANNEL = {
    'Sky': ['Firmament'],
    'SolarGate': ['Radiance'],
    'PrismStep': ['Glass', 'Iridescence', 'Underglow'],
    'Pillar': ['Marble', 'Iridescence'],
    'CloudSea': ['Cloudbank'],
    'DawnDust': ['Trail'],
    'Sunshaft': ['Shaft'],
    'Apples': ['Orchard'],
    'Meadow': ['Turf'],
    'Moonfield': ['Moonflower', 'Rock'],
    'Springs': ['Water'],
    'Banks': ['Rock', 'Turf', 'Rosette'],
    'Heartwood': ['Bark'],
    'BlushingCrown': ['Blossom'],
    'CrownBower': ['HighCanopy'],
    'CrownBranches': ['HighCanopy'],
    'HangingStars': ['Fire'],
    'Wisteria': ['Blossom'],
    'Rosettes': ['Rosette'],
    'WildGrass': ['Reeds'],
    'Starlilies': ['PetalStars'],
    'Fireflies': ['Fire'],
    'Spires': ['Mist'],
}
CHANNEL.update({key: [tag] for key, tag in FLORA.items()})
# 神树使用 Nanite，冠层限定 WPO 距离。林带、草丛和水生植物按屏占比切换手工层级。
NANITE = {
    'Heartwood',
    'BlushingCrown',
    'CrownBower',
    'CrownBranches',
    'Rosettes',
    'Spires',
    'Banks',
    'WildGrass',
    'Apples',
    'Meadow',
    'Moonfield',
}
GAIN = {
    'Fire': 5.1,
    'PetalStars': 1.79,
    'Glass': 0.77,
    'Trail': 2.1,
    'Mist': 1.0,
    'Moonflower': 0.64,
    'Silkgrass': 0.256,
    'Orchard': 0.54,
    'Radiance': 4.9,
    'Shaft': 1.7,
    'Marble': 0.89,
    'Iridescence': 1.61,
    'Underglow': 1.52,
    'Cloudbank': 1.0,
    'Bark': 0.106,
    'Reeds': 0.145,
    'Rosette': 0.145,
    'Rock': 0.115,
    'Blossom': 0.247,
}


def save(obj):
    need(AS.save_loaded_asset(obj, True), '保存失败 ' + obj.get_path_name())


def grade_wild_grass(mesh):
    """草叶遍布整个庭园，按簇的屏幕覆盖率简化。普通渲染路径保留完整三角面。"""
    sm = ue.get_editor_subsystem(ue.StaticMeshEditorSubsystem)
    need(mesh.get_name() == "SM_WildGrass" and sm.get_lod_count(mesh) == 1, "野草源网格不符")
    settings = sm.get_nanite_settings(mesh)
    options = dict(enabled=True, shape_preservation=ue.NaniteShapePreservation.PRESERVE_AREA,
                   position_precision=4, fallback_target=ue.NaniteFallbackTarget.PERCENT_TRIANGLES,
                   fallback_percent_triangles=1.0)
    if all(settings.get_editor_property(k) == v for k, v in options.items()):
        return False
    settings.set_editor_properties(options)
    mesh.modify()
    sm.set_nanite_settings(mesh, settings, True)
    return True


def preserve_crown_area(mesh):
    """外冠的独立叶片在远处简化时保持覆盖。其它网格沿用各自的分级设置。"""
    sm = ue.get_editor_subsystem(ue.StaticMeshEditorSubsystem)
    settings = sm.get_nanite_settings(mesh)
    need(settings.get_editor_property("enabled"), "叶簇应使用 Nanite")
    target = ue.NaniteShapePreservation.PRESERVE_AREA
    if settings.get_editor_property("shape_preservation") != target:
        settings.set_editor_property("shape_preservation", target)
        mesh.modify()
        sm.set_nanite_settings(mesh, settings, True)


def import_one(name, mesh, *, update_mesh=False, update_texture=False, defer_save=False):
    key = name.removeprefix('SM_')
    if key in FLORA:
        name = 'SM_Eden_' + key
    dest = ROOT + ('/Meshes/Flora' if key in FLORA else '/Meshes' if mesh else '/Textures')
    path = dest + '/' + name
    kind = ue.StaticMesh if mesh else ue.Texture2D
    if AS.does_asset_exist(path):
        item = AS.load_asset(path)
        need(isinstance(item, kind), path + ' 已被其他类型占用')
        if not (update_mesh if mesh else update_texture):
            return item
    extension = '.fbx' if mesh else '.jpg' if name.endswith('_BC') else '.png'
    directory = SOURCE / 'Cattail' if key == 'Cattail' or name.startswith('T_EdenCattail_') else SOURCE
    if mesh and key in pond_flora.POND_MESHES | pond_flora.LAND.keys() | {'Springs', 'Banks', 'WildGrass'}:
        directory = SOURCE / 'WaterPlants'
    if mesh and key in SWARD_FACES:
        directory = SOURCE / 'Sward'
    if key in conifers.KEYS or name == conifers.ATLAS:
        directory = SOURCE / 'Conifers'
    f = directory / (name + extension)
    need(f.is_file(), str(f))
    task = ue.AssetImportTask()
    task.set_editor_properties(
        dict(
            automated=True,
            save=False,
            replace_existing=update_mesh if mesh else update_texture,
            replace_existing_settings=update_mesh,
            destination_path=dest,
            destination_name=name,
            filename=str(f),
        )
    )
    if mesh:
        opt = ue.FbxImportUI()
        opt.set_editor_properties(
            dict(
                automated_import_should_detect_type=False,
                import_as_skeletal=False,
                import_mesh=True,
                import_materials=False,
                import_textures=False,
                import_animations=False,
                mesh_type_to_import=ue.FBXImportType.FBXIT_STATIC_MESH,
            )
        )
        details = opt.get_editor_property('static_mesh_import_data')
        details.set_editor_properties(
            dict(
                combine_meshes=True,
                auto_generate_collision=False,
                build_nanite=key in NANITE,
                convert_scene=False,
                convert_scene_unit=True,
                generate_lightmap_u_vs=False,
                import_uniform_scale=1.0,
                normal_import_method=ue.FBXNormalImportMethod.FBXNIM_IMPORT_NORMALS,
            )
        )
        task.set_editor_property('options', opt)
        task.set_editor_property('factory', ue.FbxFactory())
    TOOLS.import_asset_tasks([task])
    objects = task.get_objects()
    item = next((o for o in objects if isinstance(o, kind) and o.get_name() == name), None)
    need(item, '未能导入 ' + name + ' ' + str([o.get_path_name() for o in objects]))
    if mesh:
        bounds = item.get_bounds()
        if name == 'SM_CrownBower':
            preserve_crown_area(item)
        ue.log('EDEN_MESH ' + name + ' ' + str(bounds.origin) + ' ' + str(bounds.box_extent))
        if name == 'SM_WildGrass':
            grade_wild_grass(item)
        if name == 'SM_PrismStep':
            size = bounds.box_extent
            need(abs(size.x - 29.5) < 1 and abs(size.y - 242) < 1, '台阶导入单位或朝向错误')
            # 光幕比踏板深 1.35 m，只给玻璃实心部分配置简单碰撞。
            body = need(item.get_editor_property('body_setup'), '踏面物理体')
            geometry = body.get_editor_property('agg_geom')
            solid = ue.KBoxElem()
            solid.set_editor_properties(dict(center=ue.Vector(0.0, 0.0, -5.0), x=59.0, y=480.0, z=10.0))
            geometry.set_editor_property('box_elems', [solid])
            body.set_editor_property('agg_geom', geometry)
            need(
                len(body.get_editor_property('agg_geom').get_editor_property('box_elems')) == 1, '踏面碰撞体数量'
            )
        if name == 'SM_SolarGate':
            need(abs(bounds.origin.x - 86.93) < 1, '白光应在踏板前方')
        if name == 'SM_Meadow':
            need(abs(bounds.origin.x - 6384) < 4, '地面单位或轴向错误')
            body = need(item.get_editor_property('body_setup'), '地面物理体')
            body.set_editor_property('collision_trace_flag', ue.CollisionTraceFlag.CTF_USE_COMPLEX_AS_SIMPLE)
    if not mesh and not defer_save:
        save(item)
    return item


def progress_collection():
    name = 'MPC_EdenAscent'
    path = ROOT + '/Materials/' + name
    if AS.does_asset_exist(path):
        obj = need(AS.load_asset(path), path)
        names = [
            str(it.get_editor_property('parameter_name')) for it in obj.get_editor_property('scalar_parameters')
        ]
        need(names == ['Progress'], path + ' 参数冲突')
        return obj
    obj = need(
        TOOLS.create_asset(
            name, ROOT + '/Materials', ue.MaterialParameterCollection, ue.MaterialParameterCollectionFactoryNew()
        ),
        path,
    )
    entry = ue.CollectionScalarParameter()
    entry.set_editor_properties(dict(parameter_name='Progress', default_value=0.0))
    obj.set_editor_property('scalar_parameters', [entry])
    save(obj)
    return obj


def massifs_texture(update=False):
    """读取远山的线性遮罩，保持完整 mip 链，沿 U 循环采样接缝。"""
    name = 'T_EdenMassifs'
    fresh = not AS.does_asset_exist(ROOT + '/Textures/' + name)
    atlas = import_one(name, False, update_texture=update, defer_save=True)
    tc = ue.TextureCompressionSettings.TC_BC7
    if fresh or update:
        atlas.set_editor_properties(dict(compression_settings=tc, srgb=False))
    check_massifs(atlas)
    if fresh or update:
        save(atlas)
    return atlas


def check_massifs(atlas):
    """只核对关卡实际绑定的纹理，不导入或保存。"""
    need(atlas.get_path_name() == ROOT + '/Textures/T_EdenMassifs.T_EdenMassifs', '远山图集绑定不符')
    size = atlas.blueprint_get_built_texture_size()
    need(size.x == 8192 and size.y == 1024, '远山图集尺寸不符 ' + str(size))
    need(not atlas.get_editor_property('srgb')
         and atlas.get_editor_property('compression_settings') == ue.TextureCompressionSettings.TC_BC7,
         '远山需要线性 BC7 遮罩')
    need(not atlas.get_editor_property('never_stream')
         and atlas.get_editor_property('mip_gen_settings') != ue.TextureMipGenSettings.TMGS_NO_MIPMAPS,
         '远山图集需要流送与 mip 分级')


def make_material(key, sky, stars, progress, *, rebuild=False):
    dest = ROOT + '/Materials'
    name = 'M_Eden_' + key
    path = dest + '/' + name
    exists = AS.does_asset_exist(path)
    if exists and not rebuild:
        return need(AS.load_asset(path), path)
    # 高处共用叶簇沿用相同的叶色、法线与叶脉。利用折面本身形成剪影，避免逐像素裁切。
    high_canopy = key == 'HighCanopy'
    if high_canopy:
        key = 'Blossom'
    field = key == 'Silkgrass_Field'
    if field:
        key = 'Silkgrass'
    if key == 'Water':
        cover = soil.load_texture_set(import_one, save, {
            'T_EdenPondShade': soil.TC.TC_GRAYSCALE, 'T_EdenTreeline': soil.TC.TC_MASKS,
            'T_EdenCaustics': soil.TC.TC_GRAYSCALE,
        })
    if key == 'Turf':
        ground = soil.load_textures(import_one, save)
    if key == 'Mist':
        atlas = massifs_texture()
    if not field and key in (*relief.SCANS, 'Silkgrass', 'Rosette', 'Blossom'):
        textures = relief.textures_for(key, import_one, save)
    if exists:
        mat = need(AS.load_asset(path), path)
        mat.modify()
        ED.delete_all_material_expressions(mat)
    else:
        mat = need(TOOLS.create_asset(name, dest, ue.Material, ue.MaterialFactoryNew()), name)
    # 改属性时编辑器会重编预览。先补上着色模型必需的体积输入，再改水材质的属性。
    if key == 'Water':
        volume = need(ED.create_material_expression(
            mat, ue.MaterialExpressionSingleLayerWaterMaterialOutput, -320, 1290
        ), '缺少单层水输出')
    if any(key in CHANNEL[k] for k in NANITE):
        ED.set_base_material_usage(mat, ue.MaterialUsage.MATUSAGE_NANITE, True)
    if high_canopy or key in FLORA.values() or key in reeds.MATERIALS or key in pond_flora.MATERIALS:
        ED.set_base_material_usage(mat, ue.MaterialUsage.MATUSAGE_INSTANCED_STATIC_MESHES, True)
    mat.set_editor_property('two_sided', key != 'Cloudbank')
    lit = key in reeds.MATERIALS or key in ('Rock', 'Reeds', 'Rosette', 'Turf', 'Moonflower', 'Silkgrass', 'Water', 'Blossom', 'Bark', 'Orchard', 'Conifer')
    if not lit and key not in pond_flora.MATERIALS:
        mat.set_editor_property('shading_model', ue.MaterialShadingModel.MSM_UNLIT)
    if key in ('Glass', 'Radiance', 'Underglow', 'Shaft'):
        mat.set_editor_property('blend_mode', ue.BlendMode.BLEND_TRANSLUCENT)
    if key in ('Marble', 'Iridescence'):
        mat.set_editor_property('blend_mode', ue.BlendMode.BLEND_OPAQUE)

    def expr(cls, x, y, **fields):
        node = need(ED.create_material_expression(mat, cls, x, y), name)
        if fields:
            node.set_editor_properties(fields)
        return node

    def link(src, dest, pin, output=''):
        need(ED.connect_material_expressions(src, output, dest, pin), name + ' ' + pin)

    def apply(src, prop, output=''):
        need(ED.connect_material_property(src, output, prop), name + ' ' + str(prop))

    def constant(v, y):
        return expr(ue.MaterialExpressionConstant, -190, y, r=float(v))

    if key == 'Conifer':
        conifers.shade(mat, import_one, save, expr, link, apply)
        save(mat)
        return mat
    if key in pond_flora.MATERIALS:
        pond_flora.shade(key, mat, import_one, expr, link, apply)
        save(mat)
        return mat
    if key in reeds.MATERIALS:
        reeds.shade(key, mat, import_one, save, expr, link, apply)
        save(mat)
        return mat
    if key == 'Water':
        water.connect_water(mat, volume, sky, stars, import_one('T_EdenShore', False),
                            cover['T_EdenPondShade'], cover['T_EdenTreeline'], cover['T_EdenCaustics'],
                            expr, link, apply)
        ue.SystemLibrary.execute_console_command(
            ue.get_editor_subsystem(ue.UnrealEditorSubsystem).get_editor_world(), 'Editor.AsyncAssetCompilationFinishAll'
        )
        water.inspect_water(mat)
        save(mat)
        return mat
    if key == 'Turf':
        soil.connect_soil(mat, ground, expr, link, apply)
        save(mat)
        return mat
    if key in relief.SCANS:
        relief.connect_scan(key, mat, textures, GAIN[key], expr, link, apply)
        save(mat)
        return mat

    if key == 'Mist':
        terms = {
            'Relief': (expr(ue.MaterialExpressionTextureSample, -920, 0, texture=atlas,
                            sampler_type=ue.MaterialSamplerType.SAMPLERTYPE_LINEAR_COLOR), 'RGB'),
            'Altitude': (expr(ue.MaterialExpressionWorldPosition, -920, 320), ''),
        }
        for index, (label, tint) in enumerate([
            ('ShadowTint', (.015, .025, .069)), ('SunTint', (.109, .142, .237)),
            ('SnowTint', (.405, .495, .615)),
        ]):
            terms[label] = (expr(ue.MaterialExpressionVectorParameter, -920, 510+index*180,
                                 parameter_name=label, group='山坡与积雪',
                                 default_value=ue.LinearColor(*tint, 1.)), '')
        code = surfaces.RIDGE
    elif key == 'Firmament':
        base = expr(ue.MaterialExpressionTextureSample, -870, -240, texture=sky)
        starsrc = expr(ue.MaterialExpressionTextureSample, -870, 150, texture=stars)
        uv = expr(ue.MaterialExpressionTextureCoordinate, -840, 550)
        tempo = expr(ue.MaterialExpressionTime, -840, 750)
        terms = {
            'EdenSky': (base, 'RGB'),
            'StarField': (starsrc, 'RGB'),
            'SphereUV': (uv, ''),
            'Seconds': (tempo, ''),
            'Eye': (expr(ue.MaterialExpressionCameraPositionWS, -855, 930), ''),
            'Look': (expr(ue.MaterialExpressionCameraVectorWS, -850, 1100), ''),
            'Route': (
                expr(
                    ue.MaterialExpressionCollectionParameter,
                    -860,
                    1390,
                    collection=progress,
                    parameter_name='Progress',
                ),
                '',
            ),
        }
        code = (
            surfaces.STELLAR
            + """float3 dawn=lerp(float3(1.,.4,.34),float3(.006,.061,.26),smoothstep(-.08,.76,-Look.z));
float3 deep=lerp(float3(.003,.009,.045),float3(.0005,.001,.003),smoothstep(0.,.8,-Look.z));
float s=saturate(Route/99.);
float space=saturate((s-.5)/.45);
float3 later=lerp(float3(1.,.52,.395),float3(.012,.013,.039),smoothstep(-.1,.77,-Look.z));
dawn=lerp(dawn,later,saturate((s-.2)/.25));
float3 ascent=lerp(dawn,deep,space)+stellar*pow(space,2.7);
float sunDisc=saturate(dot(-Look,normalize(float3(.974,.28,.266))));
ascent+=float3(1.,.66,.39)*(1.-space)*(.63*pow(sunDisc,14.)+1.2*pow(sunDisc,145.)+4.2*pow(sunDisc,2900.));
float angle=-Look.y*.7+Look.z*.44+.02*sin(Look.x*12.+Seconds*.12);
float beam=.48+.18*sin(49.*angle+Seconds*.51)+.1*sin(140.*angle-Seconds*.4);
ascent+=float3(1.6,1.14,1.)*beam*smoothstep(.76,1.,s)*smoothstep(-.25,.7,-Look.z-.23*Look.x);
"""
            + surfaces.MOONLIGHT
        )
    else:
        terms = {
            'C0': (expr(ue.MaterialExpressionTextureCoordinate, -840, 0, coordinate_index=1), ''),
            'C1': (expr(ue.MaterialExpressionTextureCoordinate, -840, 200, coordinate_index=2), ''),
        }
        code = 'float3 col=max(0,float3(C0.x,C0.y,C1.x));\n'
        if key in (
            'Moonflower',
            'Silkgrass',
            'Rosette',
            'Reeds',
            'Blossom',
            'Fire',
            'PetalStars',
            'Cloudbank',
            'Orchard',
            'Iridescence',
            'Marble',
            'Glass',
        ):
            terms['CoordWS'] = (expr(ue.MaterialExpressionWorldPosition, -870, 450), '')
            terms['Seconds'] = (expr(ue.MaterialExpressionTime, -870, 640), '')
            code += 'float3 p=CoordWS*.01;\n'
        if field:
            # 与近景叶面细节完全衰减后的结果相同。中远景不再携带叶脉纹理、法线贴图和梯度采样。
            mat.set_editor_property('tangent_space_normal', False)
            up = expr(ue.MaterialExpressionConstant3Vector, -320, -440, constant=ue.LinearColor(0., 0., 1., 1.))
            apply(up, MP.MP_NORMAL)
            apply(constant(.81, 310), MP.MP_ROUGHNESS)
            code += 'float3 Etch = 0.;\n'
        elif key in ('Silkgrass', 'Rosette', 'Blossom'):
            terms['Etch'] = (relief.connect_leaf(key, mat, textures, expr, link, apply), '')
        if key == 'Silkgrass':
            code += 'float3 pigment=col;\n' + breeze.COLOUR
        elif key == 'Moonflower':
            code += surfaces.MOONFLOWER
        elif key in ('Reeds', 'Blossom', 'Rosette'):
            terms['LeafNormal'] = (expr(ue.MaterialExpressionPixelNormalWS, -860, 880), '')
            terms['LeafView'] = (expr(ue.MaterialExpressionCameraVectorWS, -860, 1070), '')
            if key == 'Blossom':
                terms['BladeUV'] = (expr(ue.MaterialExpressionTextureCoordinate, -840, 1280, coordinate_index=0), '')
                terms['RibTint'] = (expr(ue.MaterialExpressionVectorParameter, -840, 1460, parameter_name='RibTint',
                                         default_value=ue.LinearColor(.215, .296, .078, 1.), group='叶面细节'), '')
            code += surfaces.CANOPY if key == 'Blossom' else surfaces.STEMS
            if key == 'Rosette':
                code += surfaces.ROSETTE
        elif key == 'Cloudbank':
            terms['CloudNormal'] = (expr(ue.MaterialExpressionPixelNormalWS, -860, 1090), '')
            terms['Route'] = (
                expr(
                    ue.MaterialExpressionCollectionParameter,
                    -860,
                    875,
                    collection=progress,
                    parameter_name='Progress',
                ),
                '',
            )
            code += surfaces.CLOUDS
        elif key == 'Orchard':
            code += 'col*=1.+.28*cos(Seconds*.8+p.x*.43+float3(0.,2.094,4.188));'
        elif key in ('Glass', 'Iridescence', 'Marble'):
            code += 'float3 prism=.82+.17*cos(p.x*.44+Seconds*.32+float3(.0,2.094,4.188));'
            code += 'col=prism*(.22+col*.91);' if key == 'Iridescence' else 'col*=prism;'
        elif key == 'Radiance':
            terms['Route'] = (
                expr(
                    ue.MaterialExpressionCollectionParameter,
                    -860,
                    875,
                    collection=progress,
                    parameter_name='Progress',
                ),
                '',
            )
            code += 'col=float3(1.,.89,.78)*(.015+.985*smoothstep(73.,97.,Route));'
        elif key == 'Shaft':
            code += 'col=float3(1.,.72,.38);'
        elif key == 'Underglow':
            code += 'col=float3(.65,.84,1.);'
        elif key in ('Fire', 'PetalStars'):
            code += 'col*=.92+.18*sin(Seconds*2.2+dot(p,float3(2,1,1)));'
        if key != 'Silkgrass':
            code += '\nreturn col;'
    shader = expr(ue.MaterialExpressionCustom, -520, 15)
    inp = []
    for keyname in terms:
        slot = ue.CustomInput()
        slot.set_editor_property('input_name', keyname)
        inp.append(slot)
    shader.set_editor_properties(
        dict(
            inputs=inp,
            code=code,
            description='星空与极光' if key == 'Firmament' else '星庭线性色彩和表面变化',
            output_type=ue.CustomMaterialOutputType.CMOT_FLOAT3,
        )
    )
    for k, (src, pin) in terms.items():
        link(src, shader, k, pin)
    if field:
        # 折叠细长叶尖后，剩余顶点颜色向叶根偏移。只补偿中远景的草甸，不抬场景曝光。
        tint = expr(ue.MaterialExpressionVectorParameter, -535, -255, parameter_name='FieldTint',
                    default_value=ue.LinearColor(1.46, 1.32, 1.37, 1.), group='草甸色彩')
        restored = expr(ue.MaterialExpressionMultiply, -190, 15)
        link(shader, restored, 'A')
        link(tint, restored, 'B')
        shader = restored
    if lit:
        apply(shader, MP.MP_BASE_COLOR)
        if key == 'Blossom' and not high_canopy:
            leaves.canopy(mat, textures[leaves.ATLAS], shader, expr, link, apply)
        if key not in ('Silkgrass', 'Rosette', 'Blossom'):
            roughness = {'Orchard': .32, 'Reeds': .66}.get(key, .81)
            apply(constant(roughness, 310), MP.MP_ROUGHNESS)
    if key == 'Silkgrass':
        breeze.bend_grass(expr, link, apply)
        mat.set_editor_property('max_world_position_offset_displacement', 60.)
        apply(constant(.08, 645), MP.MP_SPECULAR)
    # 升降只影响边缘显示网格。脚下六阶保持原位，碰撞不随材质变化。
    if key in ('Glass', 'Iridescence', 'Marble', 'Underglow'):
        center = expr(ue.MaterialExpressionActorPositionWS, -1110, -450)
        phase = expr(
            ue.MaterialExpressionCollectionParameter, -1110, -740, collection=progress, parameter_name='Progress'
        )

        def motion_node(y, kind, body):
            inputs = []
            for name_in in ('Anchor', 'PlayerStep'):
                prop = ue.CustomInput()
                prop.set_editor_property('input_name', name_in)
                inputs.append(prop)
            n = expr(
                ue.MaterialExpressionCustom,
                -650,
                y,
                inputs=inputs,
                code=body,
                output_type=kind,
                description='边缘阶梯',
            )
            link(center, n, 'Anchor')
            link(phase, n, 'PlayerStep')
            return n

        basis = f'''float t=clamp(PlayerStep,0.,{COUNT - 1}.);
float i=round((Anchor.x-({FIRST_X}.))/{STRIDE}.);
float d=max(i-max(9.,t),min(89.,t)-i);
'''
        motion = (
            basis
            + '''float factor=saturate((d-6.)/4.6);
float dir=abs(fmod(i+1.,30.)-15.)<1.5?-1.:1.;
return float3(0.,0.,dir*240.*factor*factor*factor);'''
        )
        apply(motion_node(-465, ue.CustomMaterialOutputType.CMOT_FLOAT3, motion), MP.MP_WORLD_POSITION_OFFSET)
        if key in ('Glass', 'Underglow'):
            attenuation = motion_node(
                -850,
                ue.CustomMaterialOutputType.CMOT_FLOAT1,
                basis + 'return (1.-smoothstep(9.5,10.5,d))*(1.-.64*smoothstep(6.,10.,d));',
            )
    if key in ('Radiance', 'Shaft', 'Underglow'):
        red = expr(ue.MaterialExpressionComponentMask, -300, 510, r=True, g=False, b=False, a=False)
        link(terms['C0'][0], red, '')
        if key == 'Underglow':
            glow = expr(ue.MaterialExpressionMultiply, 5, 490)
            link(red, glow, 'A')
            link(attenuation, glow, 'B')
            apply(glow, MP.MP_OPACITY)
        elif key == 'Radiance':
            channels = []
            for name in ('Level', 'Journey'):
                slot = ue.CustomInput()
                slot.set_editor_property('input_name', name)
                channels.append(slot)
            soft = expr(
                ue.MaterialExpressionCustom,
                -520,
                800,
                code='return Level*(.01+.99*smoothstep(73.,97.,Journey));',
                output_type=ue.CustomMaterialOutputType.CMOT_FLOAT1,
                inputs=channels,
            )
            link(red, soft, 'Level')
            link(terms['Route'][0], soft, 'Journey')
            apply(soft, MP.MP_OPACITY)
        else:
            apply(red, MP.MP_OPACITY)
    if key == 'Glass':
        edge = expr(ue.MaterialExpressionFresnel, -540, 530, exponent=2.4, base_reflect_fraction=0.3)
        blend = expr(ue.MaterialExpressionMultiply, -260, 600)
        link(edge, blend, 'A')
        link(attenuation, blend, 'B')
        apply(blend, MP.MP_OPACITY)
    if key == 'Firmament':
        apply(shader, MP.MP_EMISSIVE_COLOR)
    else:
        scale = expr(ue.MaterialExpressionMultiply, -175, 45, const_b=GAIN[key])
        link(shader, scale, 'A')
        apply(scale, MP.MP_EMISSIVE_COLOR)
    ED.layout_material_expressions(mat)
    errors = ED.recompile_material(mat)
    if errors:
        raise RuntimeError(name + ' ' + str(errors))
    save(mat)
    return mat


SWARD_FACES = {"Silkgrass": (1176, 252, 84), "StarLily": (1260, 203, 77)}


def make_sward(key, near, field, *, update=False):
    """三档各有自己的叶梢和花冠拓扑。材质仍分近景和中远景两槽。"""
    path = ROOT + "/Meshes/Flora/SM_Eden_" + key
    mesh = AS.load_asset(path) if AS.does_asset_exist(path) else None
    sm = ue.get_editor_subsystem(ue.StaticMeshEditorSubsystem)
    if mesh:
        need(isinstance(mesh, ue.StaticMesh), path)
        check_flora_lods(key, mesh)
        need(field_slots(mesh, near, field) == [0, 1, 1], key + " 草甸材质分档错误")
    if update or not mesh:
        files = [SOURCE / "Sward" / ("SM_Eden_" + key + suffix + ".fbx") for suffix in ("", "_Mid", "_Far")]
        for source in files:
            need(source.is_file(), str(source))
        mesh = import_one("SM_" + key, True, update_mesh=bool(mesh))
        mesh.modify()
        if sm.get_lod_count(mesh) > 1:
            need(sm.remove_lods(mesh), key + " 旧版自动减面未移除")
        for index in (1, 2):
            import_plant_lod(mesh, index, files[index])
        sizes = [1.] + [size for size, _ in FLORA_LODS[key]]
        need(sm.set_lod_screen_sizes(mesh, sizes), key + " 屏占比写入失败")
        mesh.set_material(0, near)
        bind_field_material(mesh, near, field)
        check_flora_lods(key, mesh)
    faces = tuple(mesh.get_num_triangles(i) for i in range(3))
    need(faces == SWARD_FACES[key], f"{key} 三档原型不符 {faces}，请使用 Sward 制作")
    check_plant_uv(mesh, 0)
    return mesh


def make_meshes(progress):
    sky = import_one('T_EdenSky', False)
    stars = import_one('T_EdenStars', False)
    palette = {
        k: make_material(k, sky, stars, progress) for k in sorted({v for vs in CHANNEL.values() for v in vs})
    }
    field = make_material('Silkgrass_Field', sky, stars, progress)
    meshes = {}
    for key, slots in CHANNEL.items():
        if key in conifers.KEYS:
            meshes[key] = conifers.make_tree(key, SOURCE / 'Conifers', import_one, palette['Conifer'], save)
            continue
        if key in pond_flora.POND_MESHES:
            meshes[key] = pond_flora.make_plant(key, SOURCE, import_one, make_material, save)
            continue
        if key in SWARD_FACES:
            meshes[key] = make_sward(key, palette["Silkgrass"], field)
            save(meshes[key])
            continue
        if key == 'Cattail':
            meshes[key] = reeds.make_reeds(SOURCE / 'Cattail', import_one, make_material, save)
            continue
        mesh = import_one('SM_' + key, True)
        array = mesh.get_editor_property('static_materials')
        need(len(array) >= len(slots), '缺少材质槽 ' + key)
        used = set()
        for i, slot in enumerate(array):
            if key in WIND_MESHES and i > 0:
                continue
            tag = str(slot.get_editor_property('material_slot_name'))
            if len(slots) == 1:
                tag = slots[0]
            need(tag in palette, '未识别材质槽 ' + key + ' ' + tag)
            used.add(tag)
            if mesh.get_material(i) != palette[tag]:
                mesh.set_material(i, palette[tag])
        need(set(slots).issubset(used), '槽名与模型不一致 ' + key)
        if key in FLORA_LODS:
            make_flora_lods(key, mesh)
        if key in WIND_MESHES:
            bind_field_material(mesh, palette['Silkgrass'], field)
        save(mesh)
        meshes[key] = mesh
    return meshes


class Garden:
    def __init__(self, world, meshes):
        self.world = world
        self.actors = ue.get_editor_subsystem(ue.EditorActorSubsystem)
        self.meshes = meshes
        self.cube = need(ue.load_asset('/Engine/BasicShapes/Cube'), '碰撞盒')

    def spawn(self, cls, name, xyz, group, angles=(0, 0, 0)):
        p, y, r = angles
        obj = need(
            self.actors.spawn_actor_from_class(cls, ue.Vector(*xyz), ue.Rotator(pitch=p, yaw=y, roll=r)), name
        )
        obj.set_actor_label(name)
        obj.set_folder_path('Eden/' + group)
        return obj

    def place(self, key, name, where, group, bp=None):
        a = self.spawn(bp or ue.StaticMeshActor, name, where, group)
        c = a.get_component_by_class(ue.StaticMeshComponent)
        c.set_mobility(ue.ComponentMobility.MOVABLE if bp else ue.ComponentMobility.STATIC)
        c.set_static_mesh(self.meshes[key])
        leaves.configure_canopy_component(c, key)
        if key in ('Pillar', 'PrismStep'):
            c.set_editor_property('bounds_scale', 2.3)
        c.set_collision_profile_name('BlockAll' if key == 'Meadow' else 'NoCollision')
        if key in (
            'Sky',
            'Spires',
            'Fireflies',
            'HangingStars',
            'WildGrass',
            'Moonfield',
            'PrismStep',
            'Springs',
            'CloudSea',
            'SolarGate',
            'Pillar',
            'DawnDust',
            'Sunshaft',
        ):
            c.set_cast_shadow(False)
        return a

    @staticmethod
    def stair_collision(c):
        # 从引擎的无碰撞预设取出忽略响应，避免 Python 中同名的碰撞结构体遮挡枚举。
        c.set_collision_profile_name('NoCollision')
        channel = ue.CollisionChannel.ECC_CAMERA
        ignore = c.get_collision_response_to_channel(channel)
        c.set_collision_profile_name('BlockAll')
        c.set_collision_response_to_channel(channel, ignore)

    def boundary(self, name, where, size, pitch=0):
        wall = self.spawn(ue.StaticMeshActor, name, where, 'Collision', (pitch, 0, 0))
        c = wall.static_mesh_component
        c.set_static_mesh(self.cube)
        c.set_collision_profile_name('BlockAll')
        if name.startswith(('阶梯', '起点', '终点')):
            self.stair_collision(c)
        c.set_cast_shadow(False)
        c.set_visibility(False)
        wall.set_actor_hidden_in_game(True)
        wall.set_actor_scale3d(ue.Vector(*(axis / 100 for axis in size)))

    def walk_surface(self):
        # 胶囊沿固定坡面行走，脚下的平均踏面高度不变，循环踏板不再充当角色移动基座。
        pitch = math.atan2(RISE, STRIDE)
        half_height = 9
        center = ((GOAL_X + FIRST_X) / 2, 0, (FIRST_Z + GOAL_Z) / 2 - half_height / math.cos(pitch))
        self.boundary(
            '阶梯承重坡',
            center,
            (COUNT * math.hypot(STRIDE, RISE) + 12, 480, 2 * half_height),
            math.degrees(pitch),
        )

    def place_crown(self):
        """大枝沿原来的枝尖续接，整组叶簇随外枝流送。"""
        host = self.place('CrownBranches', '神树外枝', (0, 0, 0), 'Tree')
        eden_canopy_instances.create(host, self.meshes['CrownBower'])

    def layout(self, steps, exit_gate):
        for k, name, group in [
            ('Sky', '极光与星幕', 'Sky'),
            ('Spires', '山谷与针叶林', 'Sky'),
            ('Meadow', '草地与浅池地形', 'Meadow'),
            ('Springs', '三处水面', 'Meadow'),
            ('WildGrass', '野草', 'Meadow'),
            ('Moonfield', '月白星花与贴地折叶', 'Meadow'),
            ('Starlilies', '野花与睡莲', 'Meadow'),
            ('Rosettes', '灌木', 'Meadow'),
            ('Banks', '溪石和入口小径', 'Meadow'),
            ('Fireflies', '萤火虫', 'Meadow'),
            ('Heartwood', '古树主干与盘根', 'Tree'),
            ('Apples', '苹果', 'Tree'),
            ('Sunshaft', '穿林光', 'Tree'),
            ('BlushingCrown', '绿冠', 'Tree'),
            ('HangingStars', '树下星灯', 'Tree'),
            ('Wisteria', '垂花与花瓣', 'Tree'),
        ]:
            self.place(k, name, (0, 0, 0), group)
        self.place_crown()
        for i in range(VISIBLE):
            self.place('PrismStep', '玻璃踏面_%02d' % (i + 1), position(i), 'Stairs', steps)
        self.place('CloudSea', '暖霞与云海', (-16900, 0, 9000), 'Stairs')
        self.place('DawnDust', '阶边星屑', (FIRST_X, 0, FIRST_Z), 'Stairs')
        for index in PILLARS:
            self.place('Pillar', '星柱_%02d' % (index + 1), position(index), 'Stairs')
        self.place('SolarGate', '白光尽头', (GOAL_X + 86, 0, GOAL_Z), 'Stairs')
        gate = self.spawn(exit_gate, '末级白光传送', (GOAL_X + 30, 0, GOAL_Z + 106), 'Stairs')
        gate.get_component_by_class(ue.BoxComponent).set_box_extent(ue.Vector(14, 252, 149))
        self.spawn(ue.PlayerStart, '阶梯起点', (FIRST_X, 0, FIRST_Z + 110), 'Stairs')
        self.walk_surface()
        self.boundary('终点止步', (GOAL_X + 67, 0, GOAL_Z + 105), (16, 520, 320))
        self.boundary('起点止步', (FIRST_X - 63, 0, FIRST_Z + 105), (16, 520, 320))
        for side in (-1, 1):
            self.boundary(
                '阶梯侧缘 ' + str(side),
                ((GOAL_X + FIRST_X) / 2, side * 250, (FIRST_Z + GOAL_Z) / 2 + 80),
                (6750, 15, 420),
                21.161,
            )
            self.boundary('林间边界 ' + str(side), (6100, side * 10300, 300), (23800, 50, 1300))
        self.boundary('树干碰撞', (12600, 200, 780), (1150, 1090, 1740))
        self.boundary('山谷后缘', (-5280, 0, 300), (50, 21400, 1300))
        self.boundary('山谷尽头', (17640, 0, 300), (50, 21400, 1300))
        from eden_lighting import illuminate

        illuminate(self)


def place_meadow(garden):
    from eden_lighting import light_meadow

    garden.spawn(breeze.breeze_class(), '星庭风与步迹', (6200, 0, 0), 'PCG')
    light_meadow(garden)


def build():
    verify()
    need(not AS.does_asset_exist(MAP), '已有星庭地图，拒绝覆盖')
    from eden_level_mode import GARDEN, inherit_project_mode
    from eden_streaming import migrate

    need(not AS.does_asset_exist(GARDEN), '已有庭园子关卡，拒绝覆盖')

    progress = progress_collection()
    stair = step_blueprint()
    gate = gate_blueprint(progress)
    meshes = make_meshes(progress)
    ecology = make_graph(SOURCE, meshes)
    world = need(ue.EditorLoadingAndSavingUtils.new_blank_map(False), '无法建立空地图')
    inherit_project_mode(world)
    garden = Garden(world, meshes)
    garden.layout(stair, gate)
    leaves.place(garden, import_one, save)
    place_ecology(garden, ecology)
    place_meadow(garden)
    need(len(ue.GameplayStatics.get_all_actors_of_class(world, stair)) == VISIBLE, '踏板数量与要求不符')
    need(ue.EditorLoadingAndSavingUtils.save_map(world, MAP), '地图保存失败')
    migrate(ue.get_editor_subsystem(ue.UnrealEditorSubsystem).get_editor_world())
    ue.log('EDEN_MAP_OK ' + MAP)


if __name__ == '__main__':
    import traceback

    try:
        build()
    except Exception:
        ue.log_error(traceback.format_exc())
    finally:
        ue.SystemLibrary.quit_editor()
