"""用一个弧面粒子绘制上挑的刃纹、辉光与消散。"""
import json

import unreal as ue

from pyrios_authored_arc import apply_stack, configure
from pyrios_blade_reach import update_slash_inputs
from pyrios_source_slashes import BLADE_MESH, LIB, save_authored_material
from zzz_fx_niagara_ue import EMPTY_EMITTER, NiagaraBuilder

from zzz_fx_material_ue import configure_native_custom


DIRECTORY = '/Game/Characters/Player/Pyrios/FX/Dawn'
# 弧面的几何留边同时换算回材质 UV，让刀刃外侧有足够空间承载远晕。
RADIAL_SCALE = 1.22
SHADER = f"""
// 原网格的这一段从近地端向上绕过剑尖。两端在可见轮廓内自然收尖。
float u = saturate((UV.x-.197)/.513);
float age = saturate(Age);
float span = lerp(.075,1.04,smoothstep(0,.38,age));
float ends = smoothstep(0,.065,u)*(1-smoothstep(.84,1,u));
float mask = ends*(1-smoothstep(span-.11,span,u))*(1-smoothstep(.61,.99,age));
float pulse = 1-smoothstep(.36,.91,age);
float taper = lerp(.18,1.,pow(max(0.,sin(3.14159*u)),.63));

// FXMD_DAO_001 的弧面外径 150、内径 50。向外留给光晕的余量换回原 UV，锋线仍在原处。
float v = 1.5-(1.5-UV.y)*{RADIAL_SCALE};
float head = lerp(.18,.78,smoothstep(.06,.68,age));
float lag = u-head;
float focus = exp2(-pow(lag/(lag<0 ? .21:.145),2));
float strokeU = saturate(.17+.73*u-.06*age);
float flow = Texture2DSample(Wake,WakeSampler,float2(strokeU,.27)).r;
float d = v-(.12+.015*(flow-.5));
float aa = max(.004,.50*fwidth(d));
float inside = max(d,0);
float outside = max(-d,0);

// 089 的颜色集中在纹理顶部约十分之一，分别取锋尖的冷白和刃侧的色差。
float2 edgeUV = float2(.15+.74*u, .013+.082*saturate(inside/.15));
float3 edge = Texture2DSample(Edge,EdgeSampler,edgeUV).rgb;
float3 sideColor = Texture2DSample(Edge,EdgeSampler,float2(edgeUV.x,.057)).rgb;
float iridescence = saturate(2.4*(sideColor.r-sideColor.b)+.32);
float nib = Texture2DSample(Ink,InkSampler,float2(.40+.52*u,.052+.23*inside)).r;

// 125 提供随挥动掠过的长烟纹。237 的笔尖分叉在厚刃腹里切出透光的缺口。
float shoulder = smoothstep(.33,.61,u)*(1-smoothstep(.77,.99,u));
float flank = inside/((.45+.155*shoulder)*taper+.038);
float brush = Texture2DSample(Wake,WakeSampler,saturate(float2(strokeU,.10+.73*flank))).r;
float fork = Texture2DSample(Fork,ForkSampler,saturate(float2(.38+.54*u-.065*age,.09+.75*flank))).r;
float bellyLife = 1-smoothstep(.53,.94,age);
float face = smoothstep(-.016,.038,d)*(1-smoothstep(.46,1.10,flank))*bellyLife;
float grain = smoothstep(.07,.78,fork)*(.36+.64*sqrt(saturate(brush)));
// 长的紫纹沿刃背舒展，中段晶蓝笔锋从紫纹内侧分出，两笔在不同弧段收尽。
float feather = Texture2DSample(Fork,ForkSampler,saturate(float2(.53+.41*u-.05*age,.14+.76*flank))).r;
float seam = .115+.31*u+.13*(1-feather)-.068*age;
float footprint = max(.014, .45*fwidth(flank));
float longInk = exp2(-pow((flank-seam)/(.028+.041*feather+footprint),2));
float edgeVein = longInk*(.18+.82*sqrt(feather))*smoothstep(.035,.29,u)*(1-smoothstep(.74,1,u));
float forkCenter = seam+.36-.59*(u-.43)+.073*(1-brush);
float splitInk = exp2(-pow((flank-forkCenter)/(.068+footprint),2));
float branch = splitInk*smoothstep(.27,.54,u)*(1-smoothstep(.77,.97,u))*(.25+.75*sqrt(fork));
// 笔锋的内侧用 237 原图截出几个宽窄不同的齿口，掠过肩部时才露出斜向亮丝。
float cutU = saturate(.40+.48*u-.07*age);
float cutV = saturate(.04+.79*flank+.21*u);
float cut = Texture2DSample(Fork,ForkSampler,float2(cutU,cutV)).r;
float cutSide = Texture2DSample(Fork,ForkSampler,float2(cutU,saturate(cutV+.071))).r;
float filament = saturate(3.7*(cut-cutSide))*smoothstep(.10,.38,flank)*shoulder;
// 三处焰根贴着刃背，宽根沿上挑方向拖出尖梢；各自的弯曲、长度与熄灭时刻不同。
float3 roots = float3(.19,.43,.67)+age*float3(.038,.094,.052);
float3 along = (u-roots)/float3(.235,.30,.21);
float3 travel = saturate(along);
float3 tongueGate = smoothstep(-.10,.10,along)*(1-smoothstep(.82,1.,along));
float3 curl = travel*travel*float3(.40,.67,.52)+sin(6.28*travel)*float3(.055,-.09,.064);
float flameGrain = Texture2DSample(Wake,WakeSampler,saturate(float2(.15+.79*u-.17*age,.08+.70*inside))).r;
float3 middle = .021+curl+travel*(.11*(flameGrain-.5)+.085*(feather-.5));
float3 breadth = (.043+float3(.098,.147,.12)*sin(3.14159*travel))*(1-.80*travel);
// 焰尖被挥动拉长后轻轻翻卷，同一处的边缘也会逐渐变薄透光。
float3 flutter = sin(9.*travel+age*float3(13.,-8.,12.)+float3(1.1,2.8,.5));
middle += travel*travel*flutter*float3(.047,.092,.066);
float3 profile = (d-middle)/(breadth+aa);
float3 tornTip = lerp(1.,.30+.70*sqrt(saturate(fork)),smoothstep(.53,.97,travel));
float3 tongues = exp2(-1.90*profile*profile)*tongueGate*tornTip;
float3 wick = exp2(-5.8*(profile+.37)*(profile+.37))*tongueGate*tornTip;
float3 kindle = smoothstep(float3(.04,.13,.27),float3(.23,.34,.46),age)
              *(1-smoothstep(float3(.46,.55,.61),float3(.80,.87,.91),age));
float flame = max(tongues.x*kindle.x,max(tongues.y*kindle.y,tongues.z*kindle.z))*(.59+.41*fork);
float lick = max(wick.x*kindle.x,max(wick.y*kindle.y,wick.z*kindle.z))*(.16+.84*sqrt(brush));
float groove = exp2(-pow((flank-seam-.13)/(.080+footprint),2))*(.31+.69*grain);
float edgeLife = smoothstep(-.49,-.12,lag);
float coreWidth = (.009+.014*focus)*taper;
float core = exp2(-pow(d/(aa+coreWidth),2))*coreWidth/(aa+coreWidth);
float coreEnergy = (.39+.75*edgeLife+6.65*focus*pulse)*(.70+.30*saturate(edge.b+nib));
float3 coreTint = lerp(float3(.35,.68,2.5),float3(1.16,1.45,1.9),focus*pulse);
// 散射主要在弧外。峰值经过时扩展远晕，刃腹只取很短的近晕，保留笔纹亮暗。
float source = (.22+.78*focus)*(.78+.22*flow)*pulse;
float fringe = exp2(-pow(outside/(.056+.085*source),2)-pow(inside/.051,2));
float air = exp2(-pow(outside/(.10+.24*sqrt(source)),2)-pow(inside/.033,2));
air *= smoothstep(0,.08,UV.y);
float3 blush = lerp(float3(.16,.29,.91),float3(.48,.24,.66),iridescence);
float3 faceLight = lerp(float3(.019,.029,.125),float3(.068,.10,.35),grain)*(1-.72*groove);
float3 surface = face*(faceLight+edgeVein*(.64+1.55*focus)*blush
                     +branch*(.56+1.30*focus)*float3(.13,.36,.92)
                     +filament*(.31+.82*focus)*float3(.19,.39,.68));
float3 wakeFire = flame*float3(.15,.18,.94)+lick*float3(.41,.69,1.07);
float3 mist = fringe*float3(.046,.115,1.32)*(.34+1.85*source)
            + air*float3(.024,.036,.76)*(.24+1.42*source);
Coverage = mask*saturate(core*.93 + fringe*.56 + air*(.34+.30*source) + face*(.76+.16*grain) + flame*.72);
return mask*(core*coreEnergy*coreTint+mist+surface+wakeFire);
"""


def uppercut_arc_material():
    name = 'M_Pyrios_UppercutArc'
    path = DIRECTORY + '/' + name
    editor, edit = ue.EditorAssetLibrary, ue.MaterialEditingLibrary
    prop = ue.MaterialProperty
    mat = ue.load_asset(path) if editor.does_asset_exist(path) else None
    previous = None
    inputs = {}
    if mat:
        previous = edit.get_material_property_input_node(mat, prop.MP_EMISSIVE_COLOR)
        if not isinstance(previous, ue.MaterialExpressionCustom) or previous.get_editor_property('description') != '上挑弧面的刃纹与辉光':
            raise RuntimeError('已有的上挑材质与制作图不符 ' + path)
        pins = [str(pin.get_editor_property('input_name')) for pin in previous.get_editor_property('inputs')]
        if pins == ['UV','Age','Edge','Ink','Wake','Fork']:
            changed = previous.get_editor_property('code') != SHADER
            if changed:
                previous.set_editor_property('code', SHADER)
            save_authored_material(mat, changed)
            return mat
        sources = list(edit.get_inputs_for_material_expression(mat, previous))
        if pins != ['UV','Age','Edge','Ink'] or len(sources) != len(pins) or not all(sources):
            raise RuntimeError('已有上挑材质的刀纹输入与原图不符')
        inputs = dict(zip(pins, sources))
    else:
        mat = ue.AssetToolsHelpers.get_asset_tools().create_asset(name, DIRECTORY, ue.Material, ue.MaterialFactoryNew())
        mat.set_editor_properties(dict(blend_mode=ue.BlendMode.BLEND_ALPHA_COMPOSITE, two_sided=True,
                                       shading_model=ue.MaterialShadingModel.MSM_UNLIT, used_with_niagara_mesh_particles=True))
        inputs['UV'] = edit.create_material_expression(mat, ue.MaterialExpressionTextureCoordinate, -520, -200)
        inputs['Age'] = edit.create_material_expression(mat, ue.MaterialExpressionParticleRelativeTime, -520, -90)

    for y, (pin, filename) in enumerate((
            ('Edge', 'Eff_MeleeTrail_089_LYX_01_2d474876c2a0'),
            ('Ink', 'Eff_MeleeTrail_116_YZ_06_f2c948b7ce36'),
            ('Wake', 'Eff_MeleeTrail_125_YZ_01_318015ec2a80'),
            ('Fork', 'Eff_MeleeTrail_237_148ae2cbe983'))):
        if pin in inputs:
            continue
        texture = ue.load_asset('/Game/Characters/Shared/FX/ZZZ/Textures/' + filename)
        if not isinstance(texture, ue.Texture2D):
            raise RuntimeError('上挑缺少原刃纹 ' + filename)
        sampler = edit.create_material_expression(mat, ue.MaterialExpressionTextureObject, -520, 60+y*170)
        sampler.set_editor_properties(dict(texture=texture, sampler_type=ue.MaterialSamplerType.SAMPLERTYPE_COLOR))
        inputs[pin] = sampler
    shader = edit.create_material_expression(mat, ue.MaterialExpressionCustom, -70, 10)
    configure_native_custom(ue, shader, list(inputs), SHADER, 'CMOT_Float3', '上挑弧面的刃纹与辉光',
                            native_sync=lambda _, fn: fn(), additional_outputs=[('Coverage','CMOT_Float1')])
    for pin, source in inputs.items():
        if not edit.connect_material_expressions(source, '', shader, pin):
            raise RuntimeError('上挑材质输入未连接 ' + pin)
    if not (edit.connect_material_property(shader, '', prop.MP_EMISSIVE_COLOR)
            and edit.connect_material_property(shader, 'Coverage', prop.MP_OPACITY)):
        raise RuntimeError('上挑材质输出未连接')
    if previous:
        edit.delete_material_expression(mat, previous)
    save_authored_material(mat, True)
    return mat


EMITTER = 'Pyrios_UppercutArc'


def draw_uppercut_arc(system, tool, assign, module):
    mat = uppercut_arc_material()
    summary = LIB.authoring_get_system_summary(system)
    if not summary.succeeded:
        raise RuntimeError(summary.error)
    emitter_names = {entry.emitter_name for entry in summary.emitters}
    # 低位前探和举剑过顶的剑尖实测确定椭圆中心与两轴，单位为特效组件局部厘米。
    center = 'float3(0,7,116)'
    scale = f'float3({1.80*RADIAL_SCALE:.4f},{1.74*RADIAL_SCALE:.4f},1)'
    if EMITTER in emitter_names:
        ids = LIB.authoring_get_renderer_identities(system, EMITTER)
        if not ids.succeeded or len(ids.renderers) != 1 or not ids.renderers[0].renderer_class.endswith('.NiagaraMeshRendererProperties'):
            raise RuntimeError('上挑弧面需要一个网格渲染器')
        row = LIB.authoring_get_renderer_data(system, EMITTER, ids.renderers[0].renderer_index)
        if not row.succeeded:
            raise RuntimeError(row.error)
        props = json.loads(row.property_values)
        if (not props.get('bIsEnabled',True) or props['Meshes'][0]['mesh']['refPath'] != BLADE_MESH or
                props['OverrideMaterials'][0]['explicitMat']['refPath'] != mat.get_path_name()):
            raise RuntimeError('已有上挑弧面的网格或材质与招式配置不符')
        spawn = dict(system={'refPath':system.get_path_name()}, emitterName=EMITTER, scriptName='ParticleSpawnScript')
        return update_slash_inputs(tool, spawn, {'Particles.Position':center, 'Particles.Scale':scale})

    added = LIB.authoring_add_emitter(system, ue.load_asset(EMPTY_EMITTER), EMITTER)
    if not added.succeeded:
        raise RuntimeError(added.error)
    settings = LIB.authoring_set_emitter_data(system, EMITTER, json.dumps(dict(bLocalSpace=True, CalculateBoundsMode='Dynamic')))
    if not settings.succeeded:
        raise RuntimeError(settings.error)
    num, enum = NiagaraBuilder.num, NiagaraBuilder.enum
    eu, ps, pu = 'EmitterUpdateScript', 'ParticleSpawnScript', 'ParticleUpdateScript'
    # 原模型的 U 绕 XY 平面展开，转入角色前方的竖直面。低端在身前近地处起刀，上端越过举剑姿态。
    rotation = 'float4(0,.70710678,0,.70710678)'
    work = [
        module(eu, '/Niagara/Modules/Emitter/EmitterState', emitter=EMITTER, **{
            'Life Cycle Mode': enum('/Niagara/Enums/ENiagaraEmitterLifeCycleMode.ENiagaraEmitterLifeCycleMode','NewEnumerator1','Self'),
            'Loop Behavior': enum('/Niagara/Enums/ENiagara_EmitterStateOptions.ENiagara_EmitterStateOptions','NewEnumerator1','Once'),
            'Loop Duration': num('Float', .34)}),
        module(eu, '/Niagara/Modules/Emitter/SpawnBurst_Instantaneous', emitter=EMITTER,
               **{'Spawn Count': num('Int32',1), 'Spawn Time': num('Float',.108)}),
        assign(ps, emitter=EMITTER, Lifetime=('Float','.176'), Position=('Position',center),
               MeshOrientation=('Quat',rotation), Scale=('Vector',scale), Color=('LinearColor','float4(1,1,1,1)')),
        module(pu, '/Niagara/Modules/Update/Lifetime/ParticleState', emitter=EMITTER)]
    apply_stack(system, tool, work)
    renderer = LIB.authoring_add_renderer(system, EMITTER, ue.NiagaraMeshRendererProperties)
    if not renderer.succeeded:
        raise RuntimeError(renderer.error)
    configure(system, EMITTER, renderer.renderer_index, {'bOverrideMaterials':True})
    configure(system, EMITTER, renderer.renderer_index, dict(Meshes=[dict(Mesh=BLADE_MESH)],
                                                             OverrideMaterials=[dict(ExplicitMat=mat.get_path_name())]))
    return True
