"""用一个弧面粒子绘制上挑的刃纹、辉光与消散。"""
import json

import unreal as ue

from pyrios_authored_arc import apply_stack, configure
from pyrios_blade_reach import update_slash_inputs
from pyrios_source_slashes import BLADE_MESH, LIB, save_authored_material
from zzz_fx_niagara_ue import EMPTY_EMITTER, NiagaraBuilder

from zzz_fx_material_ue import configure_native_custom


DIRECTORY = '/Game/Characters/Player/Pyrios/FX/Dawn'
SHADER = """
float u = saturate(UV.x / .71), v = saturate(UV.y), age = saturate(Age);
// 网格给出弧度。颜色从弧端展向尾端，举剑时刃腹先透底，锋线再退去。
float span = lerp(.075,1.04,smoothstep(0,.38,age));
float tail = 1-smoothstep(span-.11,span,u);
float ends = smoothstep(0,.065,u)*(1-smoothstep(.84,1,u));
float pulse = 1-smoothstep(.36,.91,age);
float release = 1-smoothstep(.61,.99,age);
float2 inkUV = saturate(float2(.06+.88*u-.045*age,.08+.82*v));
float3 edge = Texture2DSample(Edge,EdgeSampler,inkUV).rgb;
float vein = Texture2DSample(Ink,InkSampler,inkUV).r;
float taper = lerp(.18,1.,pow(max(0.,sin(3.14159*u)),.63));
float d = v-(.12+.019*(vein-.5));
float aa = max(.003,.55*fwidth(d));
float core = exp2(-pow(d/(aa+.013*taper),2));
float nearGlow = exp2(-pow(d/(.075*taper+aa),2));
// 刃脊内侧是一面透蓝的笔触，宽度在弧中段达到峰值，刀尖收成细线。
float strip = exp2(-pow(abs(d - .085*taper)/(.19*taper+aa),1.65));
float pigment = strip*smoothstep(-.036,.047,d)*(.77+.23*vein)*pulse;
float haze = exp2(-pow(d/(.135*taper+aa),2))*(.45+.55*pulse);
float accent = exp2(-pow((u-.28-.27*age)/.23,2));
float ridge = max(edge.r,max(edge.g,edge.b));
float3 rim = lerp(float3(.32,.75,4.1),float3(5.8,7.3,10),accent*pulse);
float3 tint = lerp(float3(.014,.031,.29),float3(.11,.095,.91),saturate(vein*1.35));
float mask = tail*ends*release;
Coverage = mask*saturate(core*.90 + nearGlow*.42 + pigment*.96 + haze*.32);
return mask*(core*rim*(.66+.34*ridge) + nearGlow*float3(.045,.10,1.25)
             + haze*float3(.008,.021,.27) + pigment*tint);
"""


def uppercut_arc_material():
    name = 'M_Pyrios_UppercutArc'
    path = DIRECTORY + '/' + name
    editor, edit = ue.EditorAssetLibrary, ue.MaterialEditingLibrary
    prop = ue.MaterialProperty
    mat = ue.load_asset(path) if editor.does_asset_exist(path) else None
    if mat:
        node = edit.get_material_property_input_node(mat, prop.MP_EMISSIVE_COLOR)
        if not isinstance(node, ue.MaterialExpressionCustom) or node.get_editor_property('description') != '上挑弧面的刃纹与辉光':
            raise RuntimeError('已有的上挑材质与制作图不符 ' + path)
        changed = node.get_editor_property('code') != SHADER
        if changed:
            node.set_editor_property('code', SHADER)
        save_authored_material(mat, changed)
        return mat

    mat = ue.AssetToolsHelpers.get_asset_tools().create_asset(name, DIRECTORY, ue.Material, ue.MaterialFactoryNew())
    mat.set_editor_properties(dict(blend_mode=ue.BlendMode.BLEND_ALPHA_COMPOSITE, two_sided=True,
                                   shading_model=ue.MaterialShadingModel.MSM_UNLIT, used_with_niagara_mesh_particles=True))
    uv = edit.create_material_expression(mat, ue.MaterialExpressionTextureCoordinate, -520, -200)
    age = edit.create_material_expression(mat, ue.MaterialExpressionParticleRelativeTime, -520, -90)
    inputs = {'UV': uv, 'Age': age}
    for y, (pin, filename) in enumerate((
            ('Edge', 'Eff_MeleeTrail_089_LYX_01_2d474876c2a0'),
            ('Ink', 'Eff_MeleeTrail_116_YZ_06_f2c948b7ce36'))):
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
    save_authored_material(mat, True)
    return mat


EMITTER = 'Pyrios_UppercutArc'


def draw_uppercut_arc(system, tool, assign, module):
    mat = uppercut_arc_material()
    summary = LIB.authoring_get_system_summary(system)
    if not summary.succeeded:
        raise RuntimeError(summary.error)
    emitter_names = {entry.emitter_name for entry in summary.emitters}
    center, scale = 'float3(0,14,151)', 'float3(1.095,1.14,1)'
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
    # 原模型的 U 绕 XY 平面展开，转入角色前方的竖直面。低点落在脚边，上端越过举剑姿态。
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
