"""佩洛伊斯普通攻击刃光。正式 Montage 窗口驱动定形月牙、上挑轨迹与空间切口。"""
import json
import sys
from pathlib import Path
import unreal as ue

PROJECT = Path(ue.Paths.convert_relative_path_to_full(ue.Paths.project_dir()))
sys.path.insert(0, str(PROJECT / 'AAADocs/Scripts'))
from pyrios_authored_arc import ARC, ground_sweep
from pyrios_blade_reach import fit_blade_meshes, update_locked_cuts, update_slash_inputs
from pyrios_combo_profiles import align_followup_swings, apply_combo_profile
from pyrios_source_slashes import SOURCE_SURFACES, align_slash_directions, disable_replaced_surface, restore_source_surfaces, set_project_surface_enabled
from pyrios_normal03_finisher import refine_normal03
from pyrios_multicut_marks import SCARS, VERSION as CUT_VERSION, add_cut_light, add_opening_marks, extend_space_cuts, refraction_material, scar_material
from pyrios_prism_material import build_prism_materials
from zzz_fx_material_ue import configure_native_custom
from zzz_fx_niagara_ue import NiagaraBuilder, TYPES, EMPTY_EMITTER, NS

EDITOR = ue.EditorAssetLibrary
LIB = ue.GGYGONiagaraCompileLibrary
EDIT = ue.MaterialEditingLibrary
DAWN = '/Game/Characters/Player/Pyrios/FX/Dawn'
SKILL = '/Game/Characters/Player/Pyrios/FX/Skill/'
EMITTER = 'Emberglow_LiveBlade'
STAMP = 'Pyrios.EmberglowBrush'
VERSION = 'live-v1'
SYSTEM_VERSION = 'weapon-filament-v6'
FINISHER_BLADE = 'Pyrios_FinalSweep'
UPPERCUT_TRAIL_LIFETIME = '0.155'
UPPERCUT_FIRST_SAMPLE = .115
UPPERCUT_COLOR = 'float4(1,1,1,1-.55*saturate((Particles.NormalizedAge-.08)/.67)-.45*saturate((Particles.NormalizedAge-.65)/.35))'
SYSTEMS = (
    ('NS_Pyrios_Normal01_MainComposition_2a7c90937cab', 0.23),
    ('NS_Pyrios_Normal02_MainComposition_d7bd1888f9a7', 0.245),
)
# 地面投影仍在原坐标系。关闭飘离斩击的烟团以及重复的刀弧和碎屑。
AIRBORNE_SMOKE = {'M00_Smoke_Cone01__2_', 'M01_root_Smoke_blur__1_', 'M03_root_smoke__2_',
                  'M03_root_Smoke_ci__1_', 'M03_root_An_Smoke_Ground__7_'}
SECONDARY_CUT = {'M01_root_lizi__1_', 'M01_root_Line_Trail__1_', 'M01_root_Line_Trail__1__ParticleTrail',
                 'M01_root_Particle_System', 'M02_X_WeaponTrailCustom', 'M02_X_WeaponTrailCustom_XWeaponTrailProxy',
                 'M03_root_Rocl__1_', 'M03_root_Particle_001', 'M03_root_Trail_Fire_02__5_'}
def require(ok, message):
    if not ok:
        raise RuntimeError(message)

def tool(full, **arguments):
    group, name = full.rsplit('.', 1)
    result = ue.ToolsetRegistry.execute_tool(group, name, json.dumps(arguments))
    require(result.is_complete and not result.error, name+' '+str(result.error))
    return json.loads(result.value or '{}').get('returnValue')

def material(warm=False):
    texture_name = 'T_Pyrios_Emberglow_Stroke'
    name = 'M_Pyrios_Blade' if warm else 'M_Pyrios_Emberglow'
    path = DAWN + '/' + name
    mat = ue.load_asset(path) if EDITOR.does_asset_exist(path) else None
    if mat and EDITOR.get_metadata_tag(mat, STAMP) == VERSION:
        return mat
    tools = ue.AssetToolsHelpers.get_asset_tools()
    texture = ue.load_asset(DAWN+'/'+texture_name) if EDITOR.does_asset_exist(DAWN+'/'+texture_name) else None
    if not texture:
        task = ue.AssetImportTask()
        task.set_editor_properties(dict(filename=str(PROJECT/'AAADocs/Assets/Pyrios/FX'/(texture_name+'.png')),
                                        destination_path=DAWN, destination_name=texture_name, automated=True, save=False))
        tools.import_asset_tasks([task])
        texture = ue.load_asset(DAWN+'/'+texture_name)
    require(isinstance(texture, ue.Texture2D), '未导入笔触纹理')
    if not warm:
        texture.set_editor_properties(dict(srgb=False, compression_settings=ue.TextureCompressionSettings.TC_MASKS,
            address_x=ue.TextureAddress.TA_CLAMP, address_y=ue.TextureAddress.TA_CLAMP))
        require(EDITOR.save_loaded_asset(texture, False), '纹理保存失败')
    if mat:
        EDIT.delete_all_material_expressions(mat)
    else:
        mat = tools.create_asset(name, DAWN, ue.Material, ue.MaterialFactoryNew())
    mat.set_editor_properties(dict(blend_mode=ue.BlendMode.BLEND_ALPHA_COMPOSITE,
        shading_model=ue.MaterialShadingModel.MSM_UNLIT, two_sided=True,
        used_with_niagara_ribbons=True, used_with_niagara_mesh_particles=True, used_with_niagara_sprites=warm))
    sample=EDIT.create_material_expression(mat,ue.MaterialExpressionTextureSample,-650,0)
    sample.set_editor_properties(dict(texture=texture,sampler_type=ue.MaterialSamplerType.SAMPLERTYPE_MASKS))
    particle=EDIT.create_material_expression(mat,ue.MaterialExpressionParticleColor,-650,220)
    color=EDIT.create_material_expression(mat,ue.MaterialExpressionCustom,-290,0)
    edge, threads, body = ('2.6,1.9,0.92','1.2,0.42,0.08','0.35,0.075,0.024') if warm else (
        '1.75,2.15,3.75','0.26,0.31,1.05','0.085,0.079,0.32')
    emission = f'return Fade*(Ink.r*float3({edge})+Ink.g*float3({threads})+Ink.b*float3({body}));'
    configure_native_custom(ue,color,['Ink','Fade'],emission,'CMOT_Float3','外刃、丝纹和透光底色',
                            native_sync=lambda _,fn:fn())
    opacity=EDIT.create_material_expression(mat,ue.MaterialExpressionMultiply,-290,220)
    connect=EDIT.connect_material_expressions
    require(all([connect(sample,'RGB',color,'Ink'),connect(particle,'A',color,'Fade'),
                 connect(sample,'A',opacity,'A'),connect(particle,'A',opacity,'B'),
                 EDIT.connect_material_property(color,'',ue.MaterialProperty.MP_EMISSIVE_COLOR),
                 EDIT.connect_material_property(opacity,'',ue.MaterialProperty.MP_OPACITY)]),'刀光采样接线失败')
    require(not EDIT.recompile_material(mat),'笔触材质编译失败')
    EDITOR.set_metadata_tag(mat,STAMP,VERSION)
    require(EDITOR.save_loaded_asset(mat,False),'刀光材质保存失败')
    return mat

def ref(obj):
    return {'refPath': obj.get_path_name()}

def module(script, asset, *, emitter=EMITTER, **inputs):
    return dict(kind='Module',emitterName=emitter,scriptName=script,
        moduleAsset={'refPath':asset+'.'+asset.rsplit('/',1)[-1]},
        inputs=[dict(namePath=[name],inputData=value) for name,value in inputs.items()])

def target(name, kind):
    return dict(name='Particles.'+name, type={'classStructOrEnum':{'refPath':TYPES[kind]}})

def assign(script, *, emitter=EMITTER, **rows):
    return dict(kind='Assignments',emitterName=emitter,scriptName=script,
                assignments=[dict(**target(name,kind),hlslExpression=value) for name,(kind,value) in rows.items()])

def blade_section(uppercut=False, refraction=False):
    # V=.77 压在蒙皮刀尖。二段向刀根铺开刃腹，刀尖以外只给柔边留很窄的余量。
    profile = [(0,0),(.18,-.012),(.52,-.029),(.77,-.013),(1,0),
               (.77,.019),(.52,.047),(.18,.018)]
    inner_span, outer_span = (1.16, .28) if uppercut else (.48, .48)
    vertices = []
    for v, depth in profile:
        span = inner_span if v < .77 else outer_span
        x = .5 + (v-.77)*span
        if refraction:
            x = .5 + (x-.5)*(1.04 if uppercut else 1.34)
            depth *= 1.55
        vertices.append(dict(Position=dict(X=x, Y=depth), TextureV=v))
    return vertices


def configure_blade_geometry(system, emitter, index, uppercut, refraction=False):
    # UE 先按当前编辑条件校验输入。先启用自定义截面与细分，再设置对应参数。
    mode = dict(Shape='Custom')
    props = dict(CustomVertices=blade_section(uppercut, refraction))
    if uppercut:
        mode['TessellationMode'] = 'Custom'
        props.update(bUseConstantFactor=True, TessellationFactor=8)
    for change in (mode, props):
        result = LIB.authoring_set_renderer_data(system, emitter, index, json.dumps(change))
        require(result.succeeded, result.error)


def weapon_frame():
    di=ue.new_object(ue.load_class(None,'/Script/Niagara.NiagaraDataInterfaceSkeletalMesh'))
    state={'SourceMode':'AttachParent','bRequireCurrentFrameData':True,'FilteredBones':['Ctr_Weapon_A_02','Ctr_Weapon_B_05']}
    require(tool('EditorToolset.ObjectToolset.SetProperties',instance=ref(di),values=json.dumps(state)), '武器骨绑定失败')
    # 使用 Mesh 的世界空间骨位；场地层的 -64 cm 不参与刀光定位。
    # LOD0 参考网格的刀尖顶点对 B_05 的权重为 99.84%。CustomSideVector 以朝向的反向为纹理 V 正方向。
    # UE 5.9 的世界骨采样会把缩放向量一并旋转。用组件内、世界两份旋转消去这一旋转，再应用刀尖局部偏移。
    body = """
int Count; {{DI}}.GetFilteredBoneCount(Count);
int Base; int Tip; {{DI}}.GetFilteredBone(0,Base); {{DI}}.GetFilteredBone(1,Tip);
float3 A; float3 B; float3 AS; float3 BS; float3 AV; float3 BV;
float4 AR; float4 BR;
{{DI}}.GetSkinnedBoneDataWS(Base,A,AR,AS,AV);
{{DI}}.GetSkinnedBoneDataWS(Tip,B,BR,BS,BV);
float3 LocalB; float4 LocalBR; float3 LocalBS; float3 LocalBV;
{{DI}}.GetSkinnedBoneData(Tip,LocalB,LocalBR,LocalBS,LocalBV);
float3 InBoneAxes = BS + 2.0*cross(-BR.xyz, cross(-BR.xyz,BS)+BR.w*BS);
float3 BoneScale = InBoneAxes + 2.0*cross(LocalBR.xyz,cross(LocalBR.xyz,InBoneAxes)+LocalBR.w*InBoneAxes);
float3 Offset = float3(40.55396,-1.86295,0.0)*BoneScale;
float3 EndPoint = B + Offset + 2.0*cross(BR.xyz,cross(BR.xyz,Offset)+BR.w*Offset);
float3 Axis=EndPoint-A; float Width=length(Axis);
"""
    return di, body

def add_live_blade(system, mat, end, combo_finisher=False):
    emitter = FINISHER_BLADE if combo_finisher else EMITTER
    made=LIB.authoring_add_emitter(system,ue.load_asset(EMPTY_EMITTER),emitter)
    require(made.succeeded,made.error)
    data=LIB.authoring_set_emitter_data(system,emitter,json.dumps({'bLocalSpace':False,'CalculateBoundsMode':'Dynamic',
        'AttributesToPreserve':['Particles.UniqueID']}))
    require(data.succeeded,data.error)
    di, body = weapon_frame()
    body += """
{{OUT:Particles.BladeHasSample}} = Count==2 && Base>=0 && Tip>=0 && Width>1;
{{OUT:Particles.Position}} = 0.5*(A+EndPoint);
{{OUT:Particles.RibbonFacing}} = -Axis/max(Width,0.001);
{{OUT:Particles.RibbonWidth}} = Width;
"""
    outputs = [target('BladeHasSample','Bool'),target('Position','Position'),
               target('RibbonFacing','Vector'),target('RibbonWidth','Float')]
    if combo_finisher:
        # 每次变招重新接带，前一刀的余光独立消散。分段只划分表现，不驱动动作。
        body += '''
float phase = Emitter.Age;
{{OUT:Particles.RibbonWidth}} = phase < 0.40 ? 0.0 : Width;
{{OUT:Particles.BladeStroke}}.Index =
    (phase < 0.095) ? 0 :
    (phase < 0.20)  ? 1 :
    (phase < 0.40)  ? 2 :
    (phase < 0.54)  ? 3 :
    (phase < 0.73)  ? 4 : 5;
{{OUT:Particles.BladeStroke}}.AcquireTag = 0;
'''
        outputs.append(target('BladeStroke','ID'))
    ps,pu,eu='ParticleSpawnScript','ParticleUpdateScript','EmitterUpdateScript'
    num=NiagaraBuilder.num
    lifetime = '0.18' if combo_finisher else UPPERCUT_TRAIL_LIFETIME
    # 第二刀绕身蓄势结束时才记录剑锋，第三段另有自己的收刀窗口。
    first_sample = .40 if combo_finisher else UPPERCUT_FIRST_SAMPLE
    color = 'float4(1,1,1,pow(saturate(1.0-Particles.NormalizedAge),1.15))' if combo_finisher else UPPERCUT_COLOR
    work=[module(eu,'/Niagara/Modules/Emitter/EmitterState',emitter=emitter,**{
        'Life Cycle Mode':NiagaraBuilder.enum('/Niagara/Enums/ENiagaraEmitterLifeCycleMode.ENiagaraEmitterLifeCycleMode','NewEnumerator1','Self'),
        'Loop Behavior':NiagaraBuilder.enum('/Niagara/Enums/ENiagara_EmitterStateOptions.ENiagara_EmitterStateOptions','NewEnumerator1','Once'),
        'Loop Duration':num('Float',end)}),
        module(eu,'/Niagara/Modules/Emitter/SpawnPerFrame',emitter=emitter,**{'Spawn Count':NiagaraBuilder.hlsl(f'Emitter.Age >= {first_sample} ? 1 : 0')}),
        assign(ps,emitter=emitter,Lifetime=('Float',lifetime),Color=('LinearColor','float4(1,1,1,1)')),
        dict(kind='ParticleRead',emitterName=emitter,scriptName=ps,interfaceTemplate=ref(di),
             outputTargets=outputs,
             hlslBodyTemplate=body),
        assign(ps,emitter=emitter,Alive=('Bool','Particles.Alive && Particles.BladeHasSample')),
        module(pu,'/Niagara/Modules/Update/Lifetime/ParticleState',emitter=emitter),
        assign(pu,emitter=emitter,Color=('LinearColor',color))]
    res=tool('GGYGOEditor.GGYGONiagaraCompileLibrary.ApplyAuthoringStackBatch',system=ref(system),workItems=work)
    require(res.get('bApplied'),res.get('error','刀光栈制作失败'))
    renderer = LIB.authoring_add_renderer(system, emitter, ue.load_class(None, '/Script/Niagara.NiagaraRibbonRendererProperties'))
    require(renderer.succeeded, renderer.error)
    index = renderer.renderer_index
    configure_blade_geometry(system, emitter, index, uppercut=not combo_finisher)
    binding = NiagaraBuilder.attribute_binding
    props = dict(Material=mat.get_path_name(), FacingMode='CustomSideVector', Shape='Custom',
                 bCustomShapeClosed=True,
                 MaxNumRibbons=6 if combo_finisher else 1, bUseGPUInit=False,
                 PositionBinding=binding('Particles.Position'), RibbonWidthBinding=binding('Particles.RibbonWidth'),
                 RibbonFacingBinding=binding('Particles.RibbonFacing'))
    result = LIB.authoring_set_renderer_data(system, emitter, index, json.dumps(props))
    require(result.succeeded, result.error)
    link = LIB.configure_ribbon_unique_id(system, emitter, index, 'Particles.BladeStroke' if combo_finisher else '')
    require(link.applied, link.error)


def system_emitters(system):
    summary = LIB.authoring_get_system_summary(system)
    if not summary.succeeded:
        raise RuntimeError(f'{system.get_path_name()} 查询发射器失败：{summary.error}')
    return summary.emitters


def style_existing(system, mat, live):
    changed=False
    uppercut = live and system.get_name() == SYSTEMS[1][0]
    for em in system_emitters(system):
        name=em.emitter_name
        if (name == EMITTER and not uppercut) or name in (FINISHER_BLADE, SCARS) or name in SOURCE_SURFACES.get(system.get_name(), {}):
            continue
        # 固定的可见刀弧由活刃带替代。签名场仍由原动作场配置验证并消费。
        suppress=live and (name.startswith('M00_root_Trail_rot_') or name in SECONDARY_CUT or name in AIRBORNE_SMOKE)
        identities = LIB.authoring_get_renderer_identities(system, name)
        if not identities.succeeded:
            raise RuntimeError(f'{system.get_path_name()} / {name} 查询渲染器失败：{identities.error}')
        for renderer in identities.renderers:
            data = LIB.authoring_get_renderer_data(system, name, renderer.renderer_index)
            if not data.succeeded:
                raise RuntimeError(f'{system.get_path_name()} / {name}[{renderer.renderer_index}] 读取渲染器失败：{data.error}')
            old = json.loads(data.property_values)
            update={}
            if name == EMITTER:
                # 旧二段资产还带有偏离剑尖的外弦和闪片。实际刀带及其同轨折射继续使用。
                material = (old.get('Material') or {}).get('refPath', '').rsplit('.', 1)[-1]
                if material in ('MI_Pyrios_Prism_Echo', 'MI_Pyrios_Prism_Flare') and old.get('bIsEnabled', True):
                    update = {'bIsEnabled': False}
            elif live and 'SignedField' in renderer.renderer_class:
                if name == 'M00_root_Trail_rot_Main_Distor' and old.get('bIsEnabled') is False:
                    update = {'bIsEnabled': True}
            elif suppress:
                if old.get('bIsEnabled',True):
                    update={'bIsEnabled':False}
            elif not live and any(previous in json.dumps(old) for previous in ('/M_Pyrios_Blade.', '/M_Pyrios_Emberglow.')):
                if renderer.renderer_class.endswith('NiagaraMeshRendererProperties'):
                    update={'bOverrideMaterials':True,'OverrideMaterials':[{'ExplicitMat':mat.get_path_name()}]}
                else:
                    update={'Material':mat.get_path_name()}
            if update:
                out=LIB.authoring_set_renderer_data(system,name,renderer.renderer_index,json.dumps(update))
                require(out.succeeded,out.error)
                changed=True
    return changed

def add_refraction_shell(system, emitter, field):
    """刀身与折射共用世界空间武器采样、分刀 ID 和寿命。波面围在刃腹外侧。"""
    tag='Pyrios.BladeVolume'
    if EDITOR.get_metadata_tag(system,tag)=='wake-1':
        return False
    renderers=LIB.authoring_get_renderer_identities(system,emitter).renderers
    for renderer in renderers:
        if not renderer.renderer_class.endswith('NiagaraRibbonRendererProperties'):
            continue
        props=json.loads(LIB.authoring_get_renderer_data(system,emitter,renderer.renderer_index).property_values)
        if not props.get('bCustomShapeClosed') or not any(label in str(props.get('Material')) for label in
                ('MI_Pyrios_Prism_Draw','MI_Pyrios_Prism_Crescent','MI_Pyrios_Prism_Cross')):
            continue
        def configure(index,values):
            result=LIB.authoring_set_renderer_data(system,emitter,index,json.dumps(values))
            require(result.succeeded,result.error)
        uppercut = emitter == EMITTER and system.get_name() == SYSTEMS[1][0]
        configure_blade_geometry(system, emitter, renderer.renderer_index, uppercut)
        wave=LIB.authoring_add_renderer(system,emitter,ue.load_class(None,'/Script/Niagara.NiagaraRibbonRendererProperties'))
        require(wave.succeeded,wave.error)
        index=wave.renderer_index
        configure_blade_geometry(system, emitter, index, uppercut, refraction=True)
        bind=NiagaraBuilder.attribute_binding
        configure(index,dict(bCustomShapeClosed=True,Material=field.get_path_name(),
                FacingMode='CustomSideVector',MaxNumRibbons=6 if emitter==FINISHER_BLADE else 1,bUseGPUInit=False,
                PositionBinding=bind('Particles.Position'),RibbonWidthBinding=bind('Particles.RibbonWidth'),
                RibbonFacingBinding=bind('Particles.RibbonFacing'),ColorBinding=bind('Particles.Color'),SortOrderHint=-1))
        link=LIB.configure_ribbon_unique_id(system,emitter,index,'Particles.BladeStroke' if emitter==FINISHER_BLADE else '')
        require(link.applied,link.error)
        EDITOR.set_metadata_tag(system,tag,'wake-1')
        return True
    raise RuntimeError('当前武器的闭合刃面缺失 '+system.get_name())


def bind_animated_shape(system, emitter, work, indices, bindings):
    result = tool('GGYGOEditor.GGYGONiagaraCompileLibrary.ApplyAuthoringStackBatch', system=ref(system), workItems=work)
    require(result.get('bApplied'), result.get('error','刀痕粒子栈制作失败'))
    props = {key:NiagaraBuilder.attribute_binding('Particles.'+value) for key,value in bindings.items()}
    for index in indices:
        result = LIB.authoring_set_renderer_data(system,emitter,index,json.dumps(props))
        require(result.succeeded,result.error)


def apply_blade_volume(system, emitter, field):
    installed = add_refraction_shell(system,emitter,field)
    uppercut = emitter == EMITTER and system.get_name() == SYSTEMS[1][0]
    tag = 'Pyrios.BladeTrailTaper'
    version = 'uppercut-full-edge-2' if uppercut else 'tip-anchored-1'
    previous = EDITOR.get_metadata_tag(system,tag)
    if previous == version:
        return installed
    blade_indices, field_indices = [], []
    for entry in LIB.authoring_get_renderer_identities(system,emitter).renderers:
        if entry.renderer_class.endswith('NiagaraRibbonRendererProperties'):
            rd = LIB.authoring_get_renderer_data(system,emitter,entry.renderer_index)
            require(rd.succeeded,rd.error)
            props = json.loads(rd.property_values)
            surface = str(props.get('Material',''))
            if props.get('bCustomShapeClosed') and field.get_path_name() in surface:
                field_indices.append(entry.renderer_index)
            elif props.get('bCustomShapeClosed') and any(name in surface for name in
                    ('MI_Pyrios_Prism_Draw.','MI_Pyrios_Prism_Crescent.','MI_Pyrios_Prism_Cross.')):
                blade_indices.append(entry.renderer_index)
    require(len(blade_indices)==len(field_indices)==1,'武器刀面和折射应各有一个闭合 Ribbon：'+system.get_name())
    # 新采样保留全刃，旧采样的刀根向该帧刀尖收拢。原始中心与宽度仍供外弦和闪点读取。
    center = 'Particles.Position - Particles.RibbonFacing * (.5*(Particles.RibbonWidth-Particles.TrailWidth))'
    retract = 'saturate((Particles.NormalizedAge-.42)/.58)' if uppercut else 'saturate((Particles.NormalizedAge-.075)/.795)'
    narrowing = '.60' if uppercut else '.95'
    width = (f'Particles.RibbonWidth * (1.0 - {narrowing}*Particles.TrailRetraction*'
             'Particles.TrailRetraction*(3.0-2.0*Particles.TrailRetraction))')
    if uppercut and previous in ('tip-anchored-1', 'uppercut-full-edge-1'):
        # 就地更新已有武器采样，保留共享折射绑定及同一条 Ribbon 的身份。
        script = dict(system=ref(system), emitterName=emitter)
        update_slash_inputs(tool, dict(script, scriptName='ParticleSpawnScript'), {'Particles.Lifetime': UPPERCUT_TRAIL_LIFETIME})
        update_slash_inputs(tool, dict(script, scriptName='ParticleUpdateScript'), {
            'Particles.TrailRetraction': retract, 'Particles.TrailWidth': width, 'Particles.Color': UPPERCUT_COLOR})
        tool(NS + 'SetStackInputData',
             stackInputRef=dict(script, scriptName='EmitterUpdateScript',moduleName='SpawnPerFrame', inputNameStack=['Spawn Count']),
             inputData=NiagaraBuilder.hlsl(f'Emitter.Age >= {UPPERCUT_FIRST_SAMPLE} ? 1 : 0'))
        for index in blade_indices + field_indices:
            configure_blade_geometry(system, emitter, index, uppercut=True, refraction=index in field_indices)
        EDITOR.set_metadata_tag(system,tag,version)
        return True
    work = [assign('ParticleSpawnScript',emitter=emitter,
                   TrailCenter=('Position','Particles.Position'),TrailWidth=('Float','Particles.RibbonWidth')),
            assign('ParticleUpdateScript',emitter=emitter,
                   TrailRetraction=('Float',retract)),
            assign('ParticleUpdateScript',emitter=emitter,
                   TrailWidth=('Float',width)),
            assign('ParticleUpdateScript',emitter=emitter,
                   TrailCenter=('Position',center))]
    bind_animated_shape(system,emitter,work,blade_indices+field_indices,dict(PositionBinding='TrailCenter', RibbonWidthBinding='TrailWidth'))
    EDITOR.set_metadata_tag(system,tag,version)
    return True


def animate_opening_marks(system):
    tag = 'Pyrios.AftercutTravel'
    if EDITOR.get_metadata_tag(system,tag)=='entry-to-tip-1':
        return False
    renderers = LIB.authoring_get_renderer_identities(system,SCARS).renderers
    require(len(renderers)==2 and all(r.renderer_class.endswith('NiagaraMeshRendererProperties') for r in renderers),
            '三道斩痕的刀面与折射网格缺失：'+system.get_name())
    rd = LIB.authoring_get_renderer_data(system,SCARS,renderers[0].renderer_index)
    require(rd.succeeded,rd.error)
    length_scale = json.loads(rd.property_values)['Meshes'][0]['scale']['x']
    # 原始切面中心和朝向保持锁定。推进两端时固定入刀点，再让刀腹和折射面一起收窄。
    work = [assign('ParticleSpawnScript',emitter=SCARS,
                   CutDrawCenter=('Position','Particles.Position'),CutDrawScale=('Vector','float3(0,0,0)')),
            assign('ParticleUpdateScript',emitter=SCARS,
                   CutReach=('Float','1.0-.86*pow(1.0-saturate((Particles.NormalizedAge-.06)/.31),2)'),
                   CutGirth=('Float','lerp(1.0,.085,saturate((Particles.NormalizedAge-.34)/.58))')),
            assign('ParticleUpdateScript',emitter=SCARS,
                   CutDrawScale=('Vector','Particles.Scale * float3(Particles.CutReach,Particles.CutGirth,sqrt(Particles.CutGirth))'),
                   CutDrawCenter=('Position',f'Particles.Position - Particles.CutDirection * ((Particles.CutReverse ? -1.0 : 1.0) * {50.0*length_scale:.6f} * Particles.Scale.x * (1.0-Particles.CutReach))'))]
    bind_animated_shape(system,SCARS,work,[r.renderer_index for r in renderers],
                        dict(PositionBinding='CutDrawCenter',ScaleBinding='CutDrawScale'))
    EDITOR.set_metadata_tag(system,tag,'entry-to-tip-1')
    return True


def bind_cut_brushes(system):
    tag = 'Pyrios.AftercutBrush'
    if EDITOR.get_metadata_tag(system,tag)=='three-strokes-1':
        return False
    renderers=LIB.authoring_get_renderer_identities(system,SCARS).renderers
    faces=[]
    for entry in renderers:
        data=LIB.authoring_get_renderer_data(system,SCARS,entry.renderer_index)
        require(data.succeeded,data.error)
        if 'M_Pyrios_Aftercut.M_Pyrios_Aftercut' in data.property_values:
            faces.append(entry.renderer_index)
    require(len(faces)==1,'未找到唯一的三连切面渲染器')
    # 用 B 通道选原画的行，R/G/A 仍分别是显影、方向和退光；折射读取原粒子色。
    work=[assign('ParticleUpdateScript',emitter=SCARS,CutBrushColor=('LinearColor',
          'float4(Particles.Color.rg,Particles.UniqueID*.5,Particles.Color.a)'))]
    bind_animated_shape(system,SCARS,work,faces,dict(ColorBinding='CutBrushColor'))
    EDITOR.set_metadata_tag(system,tag,'three-strokes-1')
    return True


def finish(system):
    state=LIB.compile_authoring_batch(system)
    if not state.native_ready or not state.system_valid:
        diagnostics=LIB.read_system_compile_diagnostics(system)
        raise RuntimeError('Niagara 编译失败 '+system.get_name()+' '+diagnostics.export_text())
    EDITOR.set_metadata_tag(system,STAMP,SYSTEM_VERSION)
    require(EDITOR.save_loaded_asset(system,False),'未保存 '+system.get_name())
    ue.log('EMBERGLOW_SAVED '+system.get_name())

def build():
    material()  # 保留既有笔触材质供其它引用者使用。
    variants = build_prism_materials(DAWN)
    cut_surface = scar_material(DAWN)
    field = refraction_material(DAWN)
    for (name,end), style in zip(SYSTEMS, ('Draw','Crescent')):
        system=ue.load_asset(SKILL+name)
        require(system is not None,'缺正式普攻系统 '+name)
        if style=='Draw':
            installed=restore_source_surfaces(system)
            installed=align_slash_directions(system,tool,assign) or installed
            installed=apply_combo_profile(system,tool,assign) or installed
            installed=fit_blade_meshes(system) or installed
            old={row.emitter_name for row in system_emitters(system)}
            if ARC in old:
                installed = disable_replaced_surface(system, ARC, 'M_Pyrios_OpeningCrescent') or installed
            if EMITTER in old:
                require(EDITOR.get_metadata_tag(system,STAMP) in ('live-v1','live-v2','live-v3','live-v4','live-v5','prism-v1','prism-v2','weapon-bevel-v3','weapon-filament-v4','weapon-filament-v5',SYSTEM_VERSION),'首刀旧发射器来源不明')
                tool('NiagaraToolsets.NiagaraToolset_System.RemoveEmitter',emitterRef={'system':ref(system),'emitterName':EMITTER})
                installed=True
            styled=style_existing(system,variants[style],True)
            if installed or styled:
                finish(system)
            continue
        # 第二刀所有可见刀纹来自同一条武器骨采样带。
        restored = restore_source_surfaces(system)
        restored = apply_combo_profile(system,tool,assign) or restored
        restored = align_followup_swings(system,tool,assign) or restored
        restored = fit_blade_meshes(system) or restored
        if EDITOR.get_metadata_tag(system,STAMP)==SYSTEM_VERSION:
            styled = style_existing(system, variants[style], True)
            if apply_blade_volume(system,EMITTER,field) or styled or restored:
                finish(system)
            continue
        existing = [entry.emitter_name for entry in system_emitters(system)]
        if EMITTER in existing:
            require(EDITOR.get_metadata_tag(system,STAMP) in ('live-v1','live-v2','live-v3','live-v4','live-v5','prism-v1','prism-v2','weapon-bevel-v3','weapon-filament-v4','weapon-filament-v5'), '已有同名刀带且来源不明')
            tool('NiagaraToolsets.NiagaraToolset_System.RemoveEmitter',emitterRef={'system':ref(system),'emitterName':EMITTER})
        EDITOR.set_metadata_tag(system,'Pyrios.BladeVolume','')
        EDITOR.set_metadata_tag(system,'Pyrios.BladeTrailTaper','')
        add_live_blade(system, variants[style], end)
        style_existing(system, variants[style], True)
        apply_blade_volume(system,EMITTER,field)
        finish(system)
    bp=ue.load_asset('/Game/Characters/Player/Pyrios/Abilities/GA_Pyrios_Attack_Combo')
    fx=ue.get_default_object(bp.generated_class()).get_editor_property('combo_steps')[2].get_editor_property('fx')
    for unit in [fx,*list(fx.get_editor_property('system_units'))]:
        system=unit.get_editor_property('system')
        if not system:
            continue
        # Unit04 的末斩环使用金白掠光，其余实际刀弧使用蓝紫交叉斩材质。
        style = 'Crown' if '_Unit04_' in system.get_name() else 'Cross'
        styled = style_existing(system, variants[style], False)
        ground_or_sweep = refine_normal03(system, DAWN, tool, target, assign, weapon_frame)
        weapon_added = False
        if '_Unit00_' in system.get_name() and EDITOR.get_metadata_tag(system,'Pyrios.Normal03MultiCut') != CUT_VERSION:
            existing = {entry.emitter_name for entry in system_emitters(system)}
            for previous in ('Pyrios_FinisherBlade', EMITTER, FINISHER_BLADE, SCARS):
                if previous in existing:
                    require(EDITOR.get_metadata_tag(system,STAMP) in ('weapon-bevel-v3','weapon-filament-v4',SYSTEM_VERSION),'三段刀带来源不符 '+system.get_name())
                    tool('NiagaraToolsets.NiagaraToolset_System.RemoveEmitter',emitterRef={'system':ref(system),'emitterName':previous})
            for tag in ('Pyrios.BladeVolume','Pyrios.BladeTrailTaper','Pyrios.AftercutTravel','Pyrios.AftercutRefraction','Pyrios.CutLight','Pyrios.GroundBlueSweep','Pyrios.AftercutBrush'):
                EDITOR.set_metadata_tag(system,tag,'')
            add_live_blade(system, variants['Cross'], 0.84, combo_finisher=True)
            add_opening_marks(system, DAWN, cut_surface, tool, target, assign, module, weapon_frame)
            EDITOR.set_metadata_tag(system,'Pyrios.Normal03MultiCut',CUT_VERSION)
            weapon_added = True
        extended = '_Unit00_' in system.get_name() and extend_space_cuts(system, DAWN)
        volume = '_Unit00_' in system.get_name() and apply_blade_volume(system,FINISHER_BLADE,field)
        travel = '_Unit00_' in system.get_name() and animate_opening_marks(system)
        light = '_Unit00_' in system.get_name() and add_cut_light(system,tool,assign)
        wash = '_Unit00_' in system.get_name() and ground_sweep(system,DAWN,SCARS,tool,target,assign)
        brush = '_Unit00_' in system.get_name() and bind_cut_brushes(system)
        restored = restore_source_surfaces(system)
        restored = align_slash_directions(system,tool,assign) or restored
        restored = apply_combo_profile(system,tool,assign) or restored
        restored = align_followup_swings(system,tool,assign) or restored
        restored = fit_blade_meshes(system) or restored
        if '_Unit00_' in system.get_name():
            restored = update_locked_cuts(system,tool) or restored
            restored = set_project_surface_enabled(system, SCARS, 'M_Pyrios_Aftercut', True) or restored
        if restored or brush or wash or light or travel or volume or extended or weapon_added or ground_or_sweep or styled:
            finish(system)
    # 兼容仍引用暖金笔触的资产。特殊技的逐层材质由 style_actions 配置。
    material(warm=True)
    ue.log('EMBERGLOW_COMPLETE')

if __name__=='__main__':
    build()
