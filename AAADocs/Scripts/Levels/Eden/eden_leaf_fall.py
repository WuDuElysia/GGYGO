"""@file eden_leaf_fall.py
@brief 星庭神树专用的叶面材质、Niagara 落叶及关卡放置。仅在制作时运行。"""

import json
import unreal as ue

from eden_blueprints import AS, ROOT, need
from eden_breeze import collection

ED = ue.MaterialEditingLibrary
MP = ue.MaterialProperty
CM = ue.CustomMaterialOutputType
FX = ROOT + '/FX'
SYSTEM = FX + '/NS_EdenLeafFall'
EMITTER = 'CanopyDrift'
CENTER = (12600.0, 200.0, 0.0)
ATLAS = 'T_EdenLamina'
LIBRARY = ue.GGYGONiagaraCompileLibrary

# 组件距离以厘米为单位。内冠和垂藤保持树下近景细节，外冠直接使用不透明材质。
LEAF_DISTANCE = {'BlushingCrown': 5600, 'Wisteria': 8000}


# 保留叶片风动，允许投影沿用缓存。组件和灯光移动仍由引擎处理。
CROWN_SHADOW = ue.ShadowCacheInvalidationBehavior.RIGID


def crown_components(world):
    meshes = {ROOT + '/Meshes/SM_' + key + '.SM_' + key: key for key in LEAF_DISTANCE}
    components = {}
    for actor in ue.GameplayStatics.get_all_actors_of_class(world, ue.StaticMeshActor):
        component = actor.static_mesh_component
        mesh = component.get_editor_property('static_mesh')
        key = meshes.get(mesh.get_path_name()) if mesh else None
        if not key:
            continue
        need(key not in components, '神树冠层重复 ' + key)
        need(component.get_editor_property('mobility') == ue.ComponentMobility.STATIC, '冠层组件可移动 ' + key)
        need(component.get_editor_property('cast_shadow'), '冠层未投影 ' + key)
        need(component.get_editor_property('evaluate_world_position_offset'), '冠层已停风 ' + key)
        components[key] = component
    need(components.keys() == LEAF_DISTANCE.keys(), '神树冠层缺失 ' + str(LEAF_DISTANCE.keys() - components.keys()))
    return components


def configure_canopy_component(component, key):
    if key not in LEAF_DISTANCE:
        return
    component.set_editor_property('shadow_cache_invalidation_behavior', CROWN_SHADOW)
    distance = LEAF_DISTANCE[key]
    component.set_editor_property('world_position_offset_disable_distance', distance)
    if key != 'Wisteria':
        component.set_editor_property('nanite_pixel_programmable_distance', float(distance))


def custom(expr, link, label, code, sources, x, y, output=CM.CMOT_FLOAT3):
    pins = []
    for name in sources:
        pin = ue.CustomInput()
        pin.set_editor_property('input_name', name)
        pins.append(pin)
    node = expr(ue.MaterialExpressionCustom, x, y, inputs=pins, description=label, code=code, output_type=output)
    for name, (src, pin) in sources.items():
        link(src, node, name, pin)
    return node


# 使用草甸的流向、阵风相位和强度。根部不动，沿叶柄到叶尖逐渐增大，枝条使用独立 UV 区域。
SWAY = """
float reach = saturate((Sheet.y-.015625)/.46875);
float distanceFade = 1.-smoothstep(5200.,8000.,length(Eye-Pos));
float lever = (all(Sheet>=0.) && all(Sheet<.5)) ? reach*reach : 0.;
float3 p=Pos*.01;
float gust=sin(dot(p.xy,float2(.86,.63))-Clock*2.12+.85*sin(p.y*.45+Clock*.47));
float ripple=sin(dot(p.xy,float2(2.1,-1.47))-Clock*3.66+.91*gust+p.z);
float sway = 4.+4.9*gust+1.8*ripple;
return Wind*distanceFade*lever*float3(.815*sway,.579*sway,3.1*ripple+1.9*gust);
"""


def foliage(mat):
    mat.set_editor_properties(
        dict(
            two_sided=True,
            blend_mode=ue.BlendMode.BLEND_MASKED,
            shading_model=ue.MaterialShadingModel.MSM_TWO_SIDED_FOLIAGE,
            opacity_mask_clip_value=0.35,
        )
    )


def canopy(mat, texture, colour, expr, link, apply):
    foliage(mat)
    mat.set_editor_property('max_world_position_offset_displacement', 15.0)
    uv = expr(ue.MaterialExpressionTextureCoordinate, -1920, 1730, coordinate_index=0)
    sheet = custom(
        expr,
        link,
        '首格阔叶与烘焙法线对齐',
        'return (UV-.015625)*( .5/.46875 );',
        {'UV': (uv, '')},
        -1480,
        1780,
        CM.CMOT_FLOAT2,
    )
    mask = expr(
        ue.MaterialExpressionTextureSample,
        -1070,
        1740,
        texture=texture,
        sampler_type=ue.MaterialSamplerType.SAMPLERTYPE_MASKS,
    )
    link(sheet, mask, 'UVs')
    sources = dict(
        UV=(uv, ''),
        Pattern=(mask, 'RGB'),
        Pos=(expr(ue.MaterialExpressionWorldPosition, -1430, 2260), ''),
        Eye=(expr(ue.MaterialExpressionCameraPositionWS, -1430, 2430), ''),
    )
    # 小枝占独立图块。承托分枝使用世界投影，含负 UV，两者都不能裁切或摆动。
    edge = custom(
        expr,
        link,
        '近处锯齿叶缘，远处保留轮廓',
        """
float fade = smoothstep(2500.,5400.,length(Pos-Eye));
return (all(UV>=0.) && all(UV<.5)) ? lerp(Pattern.r,1.,fade) : 1.;
""",
        sources,
        -510,
        1730,
        CM.CMOT_FLOAT1,
    )
    apply(edge, MP.MP_OPACITY_MASK)
    sources['Pigment'] = (colour, '')
    light = custom(
        expr,
        link,
        '暖色透光叶缘与主脉',
        """
float weight=1.-smoothstep(2200.,5600.,length(Pos-Eye));
float tint=lerp(.46,.24+.49*Pattern.g+.36*Pattern.b,weight);
return all(UV>=0.) && all(UV<.5) ? Pigment*float3(1.38,1.04,.65)*tint : float3(0.,0.,0.);
""",
        sources,
        -380,
        2170,
    )
    apply(light, MP.MP_SUBSURFACE_COLOR)
    motion = custom(
        expr,
        link,
        '草甸同向风，八十米停摆',
        SWAY,
        dict(
            Sheet=(uv, ''),
            Pos=sources['Pos'],
            Eye=sources['Eye'],
            Clock=(expr(ue.MaterialExpressionTime, -1380, 2630), ''),
            Wind=(
                expr(
                    ue.MaterialExpressionCollectionParameter,
                    -1380,
                    2870,
                    collection=collection(),
                    parameter_name='Wind',
                ),
                '',
            ),
        ),
        -480,
        2640,
    )
    apply(motion, MP.MP_WORLD_POSITION_OFFSET)


def fallen_material(textures, save):
    name = 'M_Eden_LeafFall'
    mat = need(
        ue.AssetToolsHelpers.get_asset_tools().create_asset(
            name, ROOT + '/Materials', ue.Material, ue.MaterialFactoryNew()
        ),
        name,
    )
    foliage(mat)
    mat.set_editor_property('used_with_niagara_mesh_particles', True)

    def expr(cls, x, y, **args):
        node = need(ED.create_material_expression(mat, cls, x, y), name)
        if args:
            node.set_editor_properties(args)
        return node

    def link(a, b, pin, output=''):
        need(ED.connect_material_expressions(a, output, b, pin), name + ' ' + pin)

    def apply(src, prop, pin=''):
        need(ED.connect_material_property(src, pin, prop), name + ' ' + str(prop))

    # 子图索引来自粒子。共享树冠烘焙法线，每个网格都有完整的一条主叶脉。
    atlas = expr(
        ue.MaterialExpressionParticleSubUV,
        -1140,
        -210,
        texture=textures[ATLAS],
        sampler_type=ue.MaterialSamplerType.SAMPLERTYPE_MASKS,
        blend=False,
    )
    apply(atlas, MP.MP_OPACITY_MASK, 'R')
    uv = expr(ue.MaterialExpressionTextureCoordinate, -1610, 250, u_tiling=0.46875, v_tiling=0.46875)
    chart = expr(ue.MaterialExpressionAdd, -1370, 230, const_b=0.015625)
    link(uv, chart, 'A')
    normal = expr(
        ue.MaterialExpressionTextureSample,
        -975,
        380,
        texture=textures['T_EdenVenation_N'],
        sampler_type=ue.MaterialSamplerType.SAMPLERTYPE_NORMAL,
    )
    link(chart, normal, 'UVs')
    apply(normal, MP.MP_NORMAL, 'RGB')
    particle = expr(ue.MaterialExpressionParticleColor, -1010, 70)
    dye = custom(
        expr,
        link,
        '叶肉、细脉和浅金边',
        """
float3 body=Tint*(.58+.69*Pattern.g);
return body + Pattern.b*(float3(.32,.32,.045)+.32*body);
""",
        dict(Tint=(particle, 'RGB'), Pattern=(atlas, 'RGB')),
        -585,
        20,
    )
    apply(dye, MP.MP_BASE_COLOR)
    for prop, gain, y in ((MP.MP_SUBSURFACE_COLOR, 0.74, 244), (MP.MP_EMISSIVE_COLOR, 0.39, -230)):
        contribution = expr(ue.MaterialExpressionMultiply, -280, y, const_b=gain)
        link(dye, contribution, 'A')
        apply(contribution, prop)
    apply(expr(ue.MaterialExpressionConstant, -260, 610, r=0.63), MP.MP_ROUGHNESS)
    ED.layout_material_expressions(mat)
    errors = ED.recompile_material(mat)
    need(not errors, name + ' ' + str(errors))
    save(mat)
    return mat


def tool(method, group='NiagaraToolsets.NiagaraToolset_System', **args):
    response = ue.ToolsetRegistry.execute_tool(group, method, json.dumps(args))
    need(response.is_complete and not response.error, method + ' ' + str(response.error))
    return json.loads(response.value)['returnValue']


def ref(path):
    return {'refPath': path + '.' + path.rsplit('/', 1)[1]}


def module(script, path, **inputs):
    return dict(
        kind='Module',
        emitterName=EMITTER,
        scriptName=script,
        moduleAsset=ref('/Niagara/Modules/' + path),
        inputs=[dict(namePath=[key], inputData=value) for key, value in inputs.items()],
    )


TYPES = dict(
    Float='Niagara.NiagaraFloat',
    Position='Niagara.NiagaraPosition',
    Vector='CoreUObject.Vector3f',
    Quat='CoreUObject.Quat4f',
    Vector4='CoreUObject.Vector4f',
    LinearColor='CoreUObject.LinearColor',
)


def assign(script, **values):
    rows = [
        dict(
            name='Particles.' + key,
            type={'classStructOrEnum': {'refPath': '/Script/' + TYPES[kind]}},
            hlslExpression=expr,
        )
        for key, (kind, expr) in values.items()
    ]
    return dict(kind='Assignments', emitterName=EMITTER, scriptName=script, assignments=rows)


def stack():
    """同一发射器依次处理散布、随风下落、翻面与贴地。运动只用 Niagara 原生年龄。"""
    eu, ps, pu = 'EmitterUpdateScript', 'ParticleSpawnScript', 'ParticleUpdateScript'

    def number(value):
        return {'struct': {'refPath': '/Script/Niagara.NiagaraFloat'}, 'value': {'value': value}}

    def option(asset, field, label):
        return {
            'struct': {'refPath': '/Script/NiagaraEditor.NiagaraExt_StackInputData_Enum'},
            'value': {'enum': ref('/Niagara/Enums/' + asset), 'enumName': field, 'displayName': label},
        }

    # 每片只在生成时选一次颜色、子图、方位、半径和风相位。内侧让出树干与板根。
    emit = module(
        eu,
        'Emitter/EmitterState',
        **{
            'Life Cycle Mode': option('ENiagaraEmitterLifeCycleMode', 'NewEnumerator1', 'Self'),
            'Loop Behavior': option('ENiagara_EmitterStateOptions', 'NewEnumerator0', 'Infinite'),
            'Loop Duration': number(18.0),
        },
    )
    seeds = assign(
        ps,
        Seed=('Vector4', 'frac((float(Particles.UniqueID)+0.5)*float4(.754877666,.569840296,.43857902,.328173))'),
        Lifetime=('Float', '13.5+5.8*Particles.Seed.z'),
        SubImageIndex=('Float', 'floor(4.*Particles.Seed.w)'),
        Color=(
            'LinearColor',
            'float4(lerp(float3(.071,.42,.082),float3(.55,.94,.085),Particles.Seed.y*Particles.Seed.y),1.)',
        ),
        Position=('Position', 'Engine.Owner.Position'),
    )
    # 风场沿草甸的方向，偏移不逐帧累加。后段收拢翻转，叶柄落低之后短暂停留。
    fall = assign(
        pu,
        Phase=('Float', '6.283185*Particles.Seed.x'),
        Descent=('Float', 'saturate(Particles.NormalizedAge*1.105)'),
        Wave=('Float', 'Particles.Seed.w*6.283185+Particles.Age*(1.43+Particles.Seed.y)'),
        Height=('Float', '(1700.+540.*Particles.Seed.w)*(1.-Particles.Descent)'),
        Air=('Float', 'smoothstep(0.,115.,Particles.Height)'),
        Drift=('Float', 'Particles.Descent*(145.+490.*Particles.Seed.y)+Particles.Air*57.*sin(Particles.Wave)'),
        Position=(
            'Position',
            """Engine.Owner.Position+float3(
            (1100.+2690.*sqrt(Particles.Seed.y))*float2(cos(Particles.Phase),sin(Particles.Phase))
            +float2(.815,.579)*Particles.Drift
            +float2(-.579,.815)*Particles.Air*83.*sin(.62*Particles.Wave+Particles.Phase),
            4.+Particles.Height+Particles.Air*17.*sin(2.*Particles.Wave))""",
        ),
    )
    pose = assign(
        pu,
        YawHalf=('Float', 'Particles.Phase+.26*Particles.Age+.47*sin(Particles.Wave)'),
        RollHalf=('Float', 'Particles.Air*(.53*sin(Particles.Wave)+.86*sin(.34*Particles.Wave+Particles.Phase))'),
        MeshOrientation=(
            'Quat',
            """float4(
            sin(Particles.RollHalf)*cos(Particles.YawHalf),sin(Particles.RollHalf)*sin(Particles.YawHalf),
            cos(Particles.RollHalf)*sin(Particles.YawHalf),cos(Particles.RollHalf)*cos(Particles.YawHalf))""",
        ),
        Scale=(
            'Vector',
            """float3(1.,1.,1.)*(.72+.61*Particles.Seed.z)*smoothstep(0.,.055,Particles.NormalizedAge)
            *(1.-smoothstep(.936,1.,Particles.NormalizedAge))""",
        ),
    )
    return [
        emit,
        module(eu, 'Emitter/SpawnRate', SpawnRate=number(54.0)),
        seeds,
        module(pu, 'Update/Lifetime/ParticleState'),
        fall,
        pose,
    ]


def checked(result):
    need(result.succeeded, result.error)
    return result


def make_system(mesh, mat, save):
    tool(
        'CreateNiagaraSystem',
        assetName=SYSTEM.rsplit('/', 1)[1],
        assetPath=FX,
        templateSystem=ref('/Niagara/DefaultAssets/DefaultSystem'),
    )
    system = need(AS.load_asset(SYSTEM), SYSTEM)
    target = ref(SYSTEM)
    for emitter in tool('GetSystemSummary', system=target)['emitters']:
        tool(
            'RemoveEmitter', emitterRef=dict(system=target, emitterName=emitter['emitterName'], rendererIndex=-1)
        )
    bounds = dict(Min=dict(x=-4800.0, y=-4800.0, z=-60.0), Max=dict(x=4800.0, y=4800.0, z=2350.0), IsValid=1)
    # 编辑器先求值 EditCondition，再写它控制的字段。
    for props in (dict(bFixedBounds=True), dict(FixedBounds=bounds)):
        tool('SetSystemData', system=target, systemData=dict(propertyValues=json.dumps(props)))
    template = need(
        AS.load_asset('/Niagara/DefaultAssets/Templates/CascadeConversion/CompletelyEmpty'), '空发射器'
    )
    checked(LIBRARY.authoring_add_emitter(system, template, EMITTER))
    data = dict(
        bLocalSpace=False, SimTarget='GPUComputeSim', CalculateBoundsMode='Fixed', AllocationMode='FixedCount'
    )
    checked(LIBRARY.authoring_set_emitter_data(system, EMITTER, json.dumps(data)))
    checked(
        LIBRARY.authoring_set_emitter_data(
            system, EMITTER, json.dumps(dict(FixedBounds=bounds, PreAllocationCount=1088))
        )
    )
    status = tool(
        'ApplyAuthoringStackBatch', 'GGYGOEditor.GGYGONiagaraCompileLibrary', system=target, workItems=stack()
    )
    need(status['bApplied'], status['error'])
    renderer = checked(LIBRARY.authoring_add_renderer(system, EMITTER, ue.NiagaraMeshRendererProperties))
    switches = dict(bOverrideMaterials=True, bEnableCameraDistanceCulling=True)
    checked(LIBRARY.authoring_set_renderer_data(system, EMITTER, renderer.renderer_index, json.dumps(switches)))
    props = dict(
        Meshes=[dict(Mesh=mesh.get_path_name())],
        OverrideMaterials=[dict(ExplicitMat=mat.get_path_name())],
        SubImageSize=dict(x=2.0, y=2.0),
        bSubImageBlend=False,
        bEnableFrustumCulling=True,
        MaxCameraDistance=11000.0,
        MotionVectorSetting='Precise',
    )
    checked(LIBRARY.authoring_set_renderer_data(system, EMITTER, renderer.renderer_index, json.dumps(props)))
    compiled = LIBRARY.force_compile(system)
    need(
        compiled.system_valid and compiled.native_ready and compiled.emitter_count == 1,
        '落叶系统编译未就绪 ' + str(compiled),
    )
    save(system)
    ue.log('EDEN_LEAVES_COMPILED ' + str(compiled))
    return system


def leaf_system(import_one, save):
    if AS.does_asset_exist(SYSTEM):
        return need(AS.load_asset(SYSTEM), SYSTEM)
    import eden_relief

    textures = eden_relief.textures_for('Blossom', import_one, save)
    mat = fallen_material(textures, save)
    mesh = import_one('SM_EdenLeaf', True, defer_save=True)
    mesh.set_material(0, mat)
    save(mesh)
    return make_system(mesh, mat, save)


def place(garden, import_one, save):
    system = leaf_system(import_one, save)
    actor = garden.spawn(ue.NiagaraActor, '古树风落叶', CENTER, 'Tree')
    actor.niagara_component.set_asset(system)
    return actor
