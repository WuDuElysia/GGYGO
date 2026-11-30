"""佩洛伊斯三段起手的空间斩痕。每刀留下一个收锋的切面。"""
import json
from math import sin, pi

import unreal as ue

from pyrios_blade_reach import CUT_BURSTS, CUT_CENTER, CUT_DIRECTION, CUT_LENGTH, CUT_LOCK, CUT_POSITION

from pyrios_authored_arc import cut_brush
from zzz_fx_material_ue import configure_native_custom
from zzz_fx_niagara_ue import EMPTY_EMITTER, NiagaraBuilder


SCARS = 'Pyrios_AftercutMarks'
VERSION = 'reference-diagonals-ground-7'
SURFACE_VERSION = 'source-edge-11'
# Normal03 的 03/09_MeleeTrail 原 andi_main 刀面，以及三次 MeleeTrail 共用的 light_edge 与高光遮罩。
TEXTURES = {'Face': 'Eff_MeleeTrail_239_4f346e732ad4', 'Edge': 'Eff_MeleeTrail_089_LYX_01_2d474876c2a0',
            'Highlight': 'Eff_MeleeTrail_116_YZ_06_f2c948b7ce36'}
SHADE = """
float u = saturate(UV.x);
float travel = lerp(u,1-u,Reverse);
float reveal = 1-smoothstep(Progress-.09,Progress,travel);
float life = saturate(Life);
float profile = saturate(Face.r);
float gloss = max(Edge.r,max(Edge.g,Edge.b));
float row = 1+floor(2*saturate(BrushIndex)+.5);
// 三种方向共用一张分区笔纹。按入刀方向采样，刀背的斜纹始终收向出刃端。
float y = clamp(UV.y+.026*(profile-.5),.004,.996);
float2 brushUV = float2(travel,(row+y)*.25);
float3 mark = Texture2DSample(Brush,BrushSampler,brushUV).rgb;
float outside = Texture2DSample(Brush,BrushSampler,float2(travel,(row+min(.997,y+.065))*.25)).r;
float edgeLip = saturate((mark.r-outside)*1.7);
float mass = mark.r;
float rim = mark.g;
float gouge = mark.b;
float t = saturate(.59*Progress+.33*(1-life));
float delta = travel-t;
float head = exp2(-pow(delta/(delta>0 ? .072 : .168),2));
float cut = pow(life,.53)*reveal;
float3 N = normalize(FacetNormal);
float wall = saturate(.5+.5*dot(N,normalize(float3(-.48,.28,.82))));
float grazing = 1-saturate(abs(dot(N,normalize(View))));
float back = mass*(.22+.78*wall)*(.35+.65*profile);
float3 color = back*lerp(float3(.006,.009,.045),float3(.024,.095,.49),Highlight.r);
color *= 1-.92*gouge;
float wake = exp2(-5.5*abs(delta));
color += rim*(.22+.78*wake)*(.33+.67*wall)*(.71+.29*gloss)*float3(.045,.36,1.42);
color += edgeLip*(.12+.88*wake)*float3(.12,.66,2.15);
color += (edgeLip+.27*rim)*head*(.55+.45*grazing)*float3(4.9,6.7,8.8);
color += head*back*(1-gouge)*float3(.36,.82,1.65);
// 锋线两侧共享带刻纹的刃腹，入刀和出刃处收尖。
float taper = saturate(4.0*u*(1.0-u));
float spineDist = abs(UV.y-.5-.038*(profile-.5)-.023*(gouge-.5));
float spine = exp2(-pow(spineDist/(.030+.10*taper),2));
float shoulder = exp2(-pow(spineDist/(.085+.20*taper),2));
float grain = .38+.62*saturate(.65*profile+.35*gloss);
float ridge = spine*grain*(.62+.38*wall);
// 239 形成刃腹的缺口，089 的亮线和 116 的高光决定哪段纹路向两侧发光。
float3 edgeColor = Edge.rgb / max(gloss,.015);
float glint = spine*head*(.52+.48*grazing)*(.22+.78*gloss);
float3 hotEdge = glint*lerp(float3(.30,.66,1.7),float3(3.8,5.0,7.2)*edgeColor,gloss);
float3 bleed = max(hotEdge-.45,0)*(.25+.75*Highlight.r);
float inkShoulder = shoulder * saturate(profile) * (.32+.68*mass);
Coverage = cut*taper*saturate(.95*spine + .84*inkShoulder + .12*rim);
// 光晕随笔锋掠过，刃心仍保留刻纹和暗槽。
float halo = max(shoulder-spine,0)*grain*(.35+.65*head);
return cut*taper*(halo*float3(.054,.15,1.12)*(.22+.78*profile)+bleed*shoulder+color*(.40*shoulder+.31*spine)
    +ridge*float3(.070,.18,1.42)*(.24+.76*profile)+hotEdge);
"""


def scar_material(directory):
    editor, edit = ue.EditorAssetLibrary, ue.MaterialEditingLibrary
    name = 'M_Pyrios_Aftercut'
    path = directory+'/'+name
    if editor.does_asset_exist(path):
        mat = ue.load_asset(path)
        if editor.get_metadata_tag(mat,'Pyrios.Aftercut') == SURFACE_VERSION:
            return mat
        if editor.get_metadata_tag(mat,'Pyrios.Aftercut') in ('etched-ridge-8', 'etched-ridge-9', 'source-edge-10'):
            # 仅更新原切面的发光和覆盖率，保留现有贴图、材质接线与参数。
            node = edit.get_material_property_input_node(mat, ue.MaterialProperty.MP_EMISSIVE_COLOR)
            if not isinstance(node, ue.MaterialExpressionCustom) or node.get_editor_property('description') != '源纹理切面与刃口':
                raise RuntimeError('现有斩痕的材质接线与制作记录不符')
            node.set_editor_property('code', SHADE)
            if edit.recompile_material(mat):
                raise RuntimeError('斩痕刃心编译失败')
            editor.set_metadata_tag(mat,'Pyrios.Aftercut',SURFACE_VERSION)
            if not editor.save_loaded_asset(mat,False):
                raise RuntimeError('斩痕材质保存失败')
            return mat
        if editor.get_metadata_tag(mat,'Pyrios.Aftercut') not in ('etched-ridge-7', 'painted-spine-6', 'three-incisions-1', 'source-edge-1', 'refracted-edge-1', 'refracted-edge-2', 'source-lamella-1', 'source-lamella-2', 'fluted-scar-1','rift-facets-2','slow-reference-edge-1','slow-reference-edge-2','three-incisions-2','reference-spine-1','travelling-spine-2','brushed-spine-3','brushed-spine-4','painted-spine-5','reference-diagonals-5', VERSION):
            raise RuntimeError('已有未识别的斩痕材质 '+path)
        edit.delete_all_material_expressions(mat)
    else:
        mat = ue.AssetToolsHelpers.get_asset_tools().create_asset(name,directory,ue.Material,ue.MaterialFactoryNew())
    textures = {k:ue.load_asset('/Game/Characters/Shared/FX/ZZZ/Textures/'+v) for k,v in TEXTURES.items()}
    if not all(isinstance(t,ue.Texture2D) for t in textures.values()):
        raise RuntimeError('缺少 Normal03 原刀面、亮刃或高光遮罩')
    mat.set_editor_properties(dict(blend_mode=ue.BlendMode.BLEND_ALPHA_COMPOSITE,
        shading_model=ue.MaterialShadingModel.MSM_UNLIT,two_sided=True,used_with_niagara_mesh_particles=True))
    uv = edit.create_material_expression(mat,ue.MaterialExpressionTextureCoordinate,-900,0)
    color = edit.create_material_expression(mat,ue.MaterialExpressionParticleColor,-600,380)
    node = edit.create_material_expression(mat,ue.MaterialExpressionCustom,-250,0)
    configure_native_custom(ue,node,['UV',*textures,'Life','Progress','Reverse','FacetNormal','View','Brush','BrushIndex'],SHADE,'CMOT_Float3','源纹理切面与刃口',
                            native_sync=lambda _,call:call(),additional_outputs=[('Coverage','CMOT_Float1')])
    def connect(src,pin,dst,field):
        if not edit.connect_material_expressions(src,pin,dst,field):
            raise RuntimeError('斩痕材质连接失败 '+field)
    connect(uv,'',node,'UV')
    # 亮边像素在 089 图顶端，两个刀面分别采样。镜像截面保留原图沿行刀方向的渐变。
    for i,(key,t) in enumerate(textures.items()):
        sample = edit.create_material_expression(mat,ue.MaterialExpressionTextureSample,-470,-280+i*140)
        sample.set_editor_properties(dict(texture=t,sampler_type=ue.MaterialSamplerType.SAMPLERTYPE_COLOR))
        coords = edit.create_material_expression(mat,ue.MaterialExpressionCustom,-740,-280+i*140)
        if key == 'Edge':
            mapping = 'return float2(lerp(.08,.91,UV.x),.008+.94*abs(2*UV.y-1));'
        elif key == 'Highlight':
            mapping = 'return float2(lerp(.12,.96,UV.x),.07+.85*abs(2*UV.y-1));'
        else:
            mapping = 'return float2(lerp(.12,.94,UV.x),.09+.88*abs(2*UV.y-1));'
        configure_native_custom(ue,coords,['UV'],mapping,'CMOT_Float2','原图切面展开',native_sync=lambda _,call:call())
        connect(uv,'',coords,'UV')
        connect(coords,'',sample,'Coordinates')
        connect(sample,'RGBA',node,key)
    for y,kind,slot in [(350,ue.MaterialExpressionPixelNormalWS,'FacetNormal'),(490,ue.MaterialExpressionCameraVectorWS,'View')]:
        connect(edit.create_material_expression(mat,kind,-450,y),'',node,slot)
    brush = edit.create_material_expression(mat,ue.MaterialExpressionTextureObjectParameter,-680,640)
    brush.set_editor_properties(dict(parameter_name='Brush',texture=cut_brush(directory),sampler_type=ue.MaterialSamplerType.SAMPLERTYPE_MASKS))
    connect(brush,'',node,'Brush')
    connect(color,'B',node,'BrushIndex')
    connect(color,'A',node,'Life')
    connect(color,'R',node,'Progress')
    connect(color,'G',node,'Reverse')
    if (not edit.connect_material_property(node,'',ue.MaterialProperty.MP_EMISSIVE_COLOR)
            or not edit.connect_material_property(node,'Coverage',ue.MaterialProperty.MP_OPACITY) or edit.recompile_material(mat)):
        raise RuntimeError('斩痕原纹理材质编译失败')
    editor.set_metadata_tag(mat,'Pyrios.Aftercut',SURFACE_VERSION)
    if not editor.save_loaded_asset(mat,False):
        raise RuntimeError('斩痕材质保存失败')
    return mat


def scar_mesh(directory):
    path = directory+'/SM_Pyrios_Aftercut'
    if ue.EditorAssetLibrary.does_asset_exist(path):
        return ue.load_asset(path)
    # 稍偏向收刀端的刀腹，四个硬切面共用两端尖点。UV 沿行刀方向，不随相机旋转。
    verts, uvs, tris = [], [], []
    rings = [(0,0),(.085,.13),(.28,.56),(.50,.97),(.60,1),(.76,.66),(.92,.18),(1,0)]
    section = [(-.5,0,0),(.035,.5,.5),(.5,0,1),(.035,-.5,.5)]
    for side,a in enumerate(section):
        b = section[(side+1)%len(section)]
        for j in range(len(rings)-1):
            face=[]
            for i,(y,z,v) in [(j,a),(j+1,a),(j+1,b),(j,b)]:
                u,width = rings[i]
                point = ue.Vector(100*(u-.5),100*y*width,100*(z*width+.06*sin(pi*u)))
                if not any(point==prev[0] for prev in face):
                    face.append((point,ue.Vector2D(u,v if width else .5)))
            base=len(verts)
            for point,uv in face:
                verts.append(point)
                uvs.append(uv)
            for i in range(1,len(face)-1):
                tris.append(ue.IntVector(base,base+i,base+i+1))
    mesh = ue.DynamicMesh()
    buffers = ue.GeometryScriptSimpleMeshBuffers(vertices=verts,uv0=uvs,triangles=tris)
    ue.GeometryScript_MeshEdits.append_buffers_to_mesh(mesh,buffers)
    if mesh.get_triangle_count()!=len(tris):
        raise RuntimeError('斩痕截面生成失败')
    opts=ue.GeometryScriptCreateNewStaticMeshAssetOptions(enable_recompute_normals=True,enable_recompute_tangents=True,
                                                         enable_nanite=False,enable_collision=False)
    asset,result=ue.GeometryScript_NewAssetUtils.create_new_static_mesh_asset_from_mesh(mesh,path,opts)
    if result!=ue.GeometryScriptOutcomePins.SUCCESS or not asset or not ue.EditorAssetLibrary.save_loaded_asset(asset,False):
        raise RuntimeError('斩痕网格保存失败')
    return asset


def add_opening_marks(system,directory,mat,tool,target,assign,module,weapon_frame):
    lib=ue.GGYGONiagaraCompileLibrary
    mesh=scar_mesh(directory)
    made=lib.authoring_add_emitter(system,ue.load_asset(EMPTY_EMITTER),SCARS)
    if not made.succeeded:
        raise RuntimeError(made.error)
    data=lib.authoring_set_emitter_data(system,SCARS,json.dumps({'bLocalSpace':False,'CalculateBoundsMode':'Dynamic',
                                                                'AttributesToPreserve':['Particles.UniqueID']}))
    if not data.succeeded:
        raise RuntimeError(data.error)
    eu,ps,pu='EmitterUpdateScript','ParticleSpawnScript','ParticleUpdateScript'
    num=NiagaraBuilder.num
    work=[module(eu,'/Niagara/Modules/Emitter/EmitterState',emitter=SCARS,**{
        'Life Cycle Mode':NiagaraBuilder.enum('/Niagara/Enums/ENiagaraEmitterLifeCycleMode.ENiagaraEmitterLifeCycleMode','NewEnumerator1','Self'),
        'Loop Behavior':NiagaraBuilder.enum('/Niagara/Enums/ENiagara_EmitterStateOptions.ENiagara_EmitterStateOptions','NewEnumerator1','Once'),
        'Loop Duration':num('Float',.60)})]
    for t in CUT_BURSTS:
        work.append(module(eu,'/Niagara/Modules/Emitter/SpawnBurst_Instantaneous',emitter=SCARS,
                           **{'Spawn Time':num('Float',t),'Spawn Count':num('Int32',1)}))
    di,sample=weapon_frame()
    sample += """
{{OUT:Particles.HasContact}} = Count == 2 && Base >= 0 && Tip >= 0 && Width > 1;
{{OUT:Particles.Contact}} = A + Axis*.55;
"""
    def sample_weapon(stage):
        return dict(kind='ParticleRead', emitterName=SCARS, scriptName=stage,
                    interfaceTemplate={'refPath':di.get_path_name()}, hlslBodyTemplate=sample,
                    outputTargets=[target('HasContact','Bool'), target('Contact','Position')])

    work.extend([sample_weapon(ps),assign(ps,emitter=SCARS,Alive=('Bool','Particles.Alive && Particles.HasContact'),
        Lifetime=('Float','Particles.UniqueID == 0 ? .255 : (Particles.UniqueID == 1 ? .224 : .190)'),
        CutStart=('Position',CUT_CENTER),CutFixed=('Bool','false'),CutReverse=('Bool','false'),
        Position=('Position','Particles.Contact'),Scale=('Vector','float3(0,0,0)'),
        MeshOrientation=('Quat','float4(0,0,0,1)'),Color=('LinearColor','float4(0,0,0,0)')),
        module(pu,'/Niagara/Modules/Update/Lifetime/ParticleState',emitter=SCARS),sample_weapon(pu)])
    # 在实拍穿切的中点落痕，沿这一刀的入刃方向显影。
    # 锁定以后只显影和退光。角色转身、刀骨回摆都不再更新这道切口。
    work.extend([assign(pu,emitter=SCARS,
        CutLockNow=('Bool',CUT_LOCK)),
        assign(pu,emitter=SCARS,
        CutDirection=('Vector',CUT_DIRECTION),
        CutLength=('Float',CUT_LENGTH)),
        assign(pu,emitter=SCARS,
        Position=('Position',CUT_POSITION),
        Scale=('Vector','Particles.CutLockNow ? float3(Particles.CutLength,Particles.UniqueID==1 ? 32.0 : 27.0,18.0)*.01 : Particles.Scale'),
        MeshOrientation=('Quat','Particles.CutLockNow ? (Particles.CutDirection.x < -.9999 ? float4(0,0,1,0) : normalize(float4(0,-Particles.CutDirection.z,Particles.CutDirection.y,1+Particles.CutDirection.x))) : Particles.MeshOrientation'),
        CutReverse=('Bool','false'),
        CutFixed=('Bool','Particles.CutFixed || Particles.CutLockNow')),
        assign(pu,emitter=SCARS,Color=('LinearColor','float4(saturate((Particles.Age-.016)/.031)*1.10,Particles.CutReverse ? 1.0 : 0.0,1,Particles.CutFixed ? saturate((1.0-Particles.NormalizedAge)/.49) : 0.0)'))])
    res=tool('GGYGOEditor.GGYGONiagaraCompileLibrary.ApplyAuthoringStackBatch',system={'refPath':system.get_path_name()},workItems=work)
    if not res.get('bApplied'):
        raise RuntimeError(res.get('error','空间斩痕制作失败'))
    renderer=lib.authoring_add_renderer(system,SCARS,ue.load_class(None,'/Script/Niagara.NiagaraMeshRendererProperties'))
    if not renderer.succeeded:
        raise RuntimeError(renderer.error)
    bind=NiagaraBuilder.attribute_binding
    for props in ({'bOverrideMaterials':True},dict(Meshes=[dict(Mesh=mesh.get_path_name())],OverrideMaterials=[dict(ExplicitMat=mat.get_path_name())],
                PositionBinding=bind('Particles.Position'),ScaleBinding=bind('Particles.Scale'),
                MeshOrientationBinding=bind('Particles.MeshOrientation'),ColorBinding=bind('Particles.Color'))):
        result=lib.authoring_set_renderer_data(system,SCARS,renderer.renderer_index,json.dumps(props))
        if not result.succeeded:
            raise RuntimeError(result.error)


def extend_space_cuts(system, directory):
    """共用原三刀的落点、方向与寿命。在同一斩痕周围折射场地背景。"""
    lib = ue.GGYGONiagaraCompileLibrary
    editor = ue.EditorAssetLibrary
    tag = 'Pyrios.AftercutRefraction'
    sheath = refraction_material(directory)
    if editor.get_metadata_tag(system, tag) == 'volume-cut-1':
        return False
    renderers = lib.authoring_get_renderer_identities(system, SCARS).renderers
    if len(renderers) not in (1,2) or any(not r.renderer_class.endswith('NiagaraMeshRendererProperties') for r in renderers):
        raise RuntimeError('缺少三刀的切面渲染器 '+system.get_name())
    mesh = scar_mesh(directory)
    core = renderers[0].renderer_index
    def configure(index, props):
        result = lib.authoring_set_renderer_data(system, SCARS, index, json.dumps(props))
        if not result.succeeded:
            raise RuntimeError(result.error)
    def shape(width, depth):
        return [dict(Mesh=mesh.get_path_name(), Scale=dict(X=1.85,Y=width,Z=depth))]
    configure(core, dict(Meshes=shape(1.40,1.65)))
    if len(renderers)==1:
        layer = lib.authoring_add_renderer(system, SCARS, ue.load_class(None, '/Script/Niagara.NiagaraMeshRendererProperties'))
        if not layer.succeeded:
            raise RuntimeError(layer.error)
        field_index=layer.renderer_index
    else:
        field_index=renderers[1].renderer_index
        data=lib.authoring_get_renderer_data(system,SCARS,field_index)
        if not data.succeeded or sheath.get_path_name() not in data.property_values:
            raise RuntimeError('现有斩痕折射层与配置不符')
    configure(field_index, {'bOverrideMaterials':True})
    bind = NiagaraBuilder.attribute_binding
    configure(field_index, dict(Meshes=shape(3.6,3.1),
        OverrideMaterials=[dict(ExplicitMat=sheath.get_path_name())],
        PositionBinding=bind('Particles.Position'), MeshOrientationBinding=bind('Particles.MeshOrientation'),
        ScaleBinding=bind('Particles.Scale'),ColorBinding=bind('Particles.Color'),SortOrderHint=-1))
    editor.set_metadata_tag(system, tag, 'volume-cut-1')
    return True


def add_cut_light(system, tool, assign):
    """让场地实际接收斩痕掠过的蓝光，每道切口只产生一盏短命粒子灯。"""
    editor, lib = ue.EditorAssetLibrary, ue.GGYGONiagaraCompileLibrary
    tag = 'Pyrios.CutLight'
    if editor.get_metadata_tag(system,tag)=='passing-glint-1':
        return False
    travel = '(Particles.CutReverse ? -1.0 : 1.0) * Particles.CutLength * .47 * (2.0*saturate(Particles.NormalizedAge/.58)-1.0)'
    work = [assign('ParticleUpdateScript',emitter=SCARS,
        CutLightOrigin=('Position',f'Particles.CutDrawCenter + Particles.CutDirection * ({travel})'),
        CutLightTint=('LinearColor','float4(.22,.59,2.8,Particles.Color.a*(1.0-Particles.NormalizedAge)*(1.0-Particles.NormalizedAge))'),
        CutLightRadius=('Float','Particles.CutFixed ? 270.0 : 0.0'),
        CutLightExponent=('Float','3.0 + Particles.NormalizedAge'))]
    applied = tool('GGYGOEditor.GGYGONiagaraCompileLibrary.ApplyAuthoringStackBatch',
                   system={'refPath':system.get_path_name()},workItems=work)
    if not applied.get('bApplied'):
        raise RuntimeError(applied.get('error','空间斩受光位置制作失败'))
    light = lib.authoring_add_renderer(system,SCARS,ue.load_class(None,'/Script/Niagara.NiagaraLightRendererProperties'))
    if not light.succeeded:
        raise RuntimeError(light.error)
    mode = lib.authoring_set_renderer_data(system,SCARS,light.renderer_index,json.dumps({'bUseInverseSquaredFalloff':False}))
    if not mode.succeeded:
        raise RuntimeError(mode.error)
    bind = NiagaraBuilder.attribute_binding
    props = dict(PositionBinding=bind('Particles.CutLightOrigin'),RadiusBinding=bind('Particles.CutLightRadius'),
                 ColorBinding=bind('Particles.CutLightTint'),LightRenderingEnabledBinding=bind('Particles.CutFixed'),
                 RendererVisibilityTagBinding=bind(None),LightExponentBinding=bind('Particles.CutLightExponent'),
                 bAlphaScalesBrightness=True,bAffectsTranslucency=False,bAllowMegaLights=False,
                 DefaultExponent=3.5,SpecularScale=1.4,DiffuseScale=.85)
    result=lib.authoring_set_renderer_data(system,SCARS,light.renderer_index,json.dumps(props))
    if not result.succeeded:
        raise RuntimeError(result.error)
    editor.set_metadata_tag(system,tag,'passing-glint-1')
    return True


def refraction_material(directory):
    """用原 Distor 层的扰动与遮罩，按刀线在视口的实际方向偏移背景采样。"""
    editor, edit = ue.EditorAssetLibrary, ue.MaterialEditingLibrary
    name = 'M_Pyrios_AftercutRefraction'
    path = directory+'/'+name
    if editor.does_asset_exist(path):
        material = ue.load_asset(path)
        stamp = editor.get_metadata_tag(material, 'Pyrios.AftercutRefraction')
        if stamp == 'reference-local-wave-2':
            return material
        if stamp not in ('cut-field-1','cut-field-2','travelling-wave-1'):
            raise RuntimeError('已有未识别的空间斩折射材质 '+path)
        edit.delete_all_material_expressions(material)
    else:
        material = ue.AssetToolsHelpers.get_asset_tools().create_asset(name,directory,ue.Material,ue.MaterialFactoryNew())
    material.set_editor_properties(dict(blend_mode=ue.BlendMode.BLEND_TRANSLUCENT,shading_model=ue.MaterialShadingModel.MSM_UNLIT,
        two_sided=False,used_with_niagara_mesh_particles=True,used_with_niagara_ribbons=True,refraction_method=ue.RefractionMode.RM_2D_OFFSET,
        translucency_pass=ue.MaterialTranslucencyPass.MTP_BEFORE_DOF))
    def connect(a, pin, b, field):
        if not edit.connect_material_expressions(a,pin,b,field):
            raise RuntimeError('空间斩折射输入失败 '+field)
    uv = edit.create_material_expression(material,ue.MaterialExpressionTextureCoordinate,-970,0)
    coords = edit.create_material_expression(material,ue.MaterialExpressionCustom,-740,-200)
    configure_native_custom(ue,coords,['UV'],'return float2(UV.x,.015+.50*abs(UV.y*2-1));',
        'CMOT_Float2','展开原折射遮罩',native_sync=lambda _,f:f())
    connect(uv,'',coords,'UV')
    node = edit.create_material_expression(material,ue.MaterialExpressionCustom,-230,0)
    code = """
float s = UV.y*2-1;
float across = abs(s);
float belly = smoothstep(0,.12,UV.x)*(1-smoothstep(.86,1,UV.x));
float reveal = 1-smoothstep(Clock.r-.085,Clock.r,lerp(UV.x,1-UV.x,Clock.g));
float width = 1-smoothstep(.25,.98,across);
float etching = .28+.72*sqrt(saturate(Mask.r));
float field = Life*belly*width*reveal*etching;
// 由屏幕导数求刀宽的投影方向。刀脊两侧偏移相反，切面退光时位移同时归零。
float2 gradient = float2(ddx(s),ddy(s));
float2 normal = gradient*rsqrt(max(dot(gradient,gradient),1e-9));
// 前缘推出、后缘回吸；相位随粒子老化远离刀脊，角色停下后波峰仍继续传播。
float phase = saturate(1-Life);
float travel = lerp(UV.x,1-UV.x,Clock.g);
float front = .13+.62*phase+.085*Noise.r+.09*(travel-.5);
float distanceToFront = across-front;
float outward = exp2(-72*distanceToFront*distanceToFront);
float trailing = exp2(-130*(distanceToFront+.22)*(distanceToFront+.22));
float displacement = (outward-.73*trailing)*s/(.075+across);
float curl = (Noise.r-.42)*sin(3.14159*travel);
float2 tangent = float2(-normal.y,normal.x);
Offset = (normal*displacement+tangent*(.16*curl*outward))*field*(Size.y*.013/max(Size,float2(1,1)));
Haze = field*(.018+.10*outward+.028*trailing);
return lerp(float3(.05,.08,.32),float3(.28,.53,1.15),outward);

"""
    configure_native_custom(ue,node,['UV','Clock','Life','Size','Mask','Noise'],code,'CMOT_Float3','刀线两侧的屏幕折射',
        native_sync=lambda _,f:f(),additional_outputs=[('Offset','CMOT_Float2'),('Haze','CMOT_Float1')])
    connect(uv,'',node,'UV')
    color=edit.create_material_expression(material,ue.MaterialExpressionParticleColor,-660,360)
    connect(color,'',node,'Clock')
    connect(color,'A',node,'Life')
    view=edit.create_material_expression(material,ue.MaterialExpressionViewSize,-680,480)
    connect(view,'',node,'Size')
    directory_tex='/Game/Characters/Shared/FX/ZZZ/Textures/'
    for i,(key,asset) in enumerate((('Mask','Eff_MeleeTrail_244_18e1e41208b4'),('Noise','Eff_Noise_098_c0bd347eec31'))):
        texture=ue.load_asset(directory_tex+asset)
        if not isinstance(texture,ue.Texture2D):
            raise RuntimeError('缺少原折射纹理 '+asset)
        sample=edit.create_material_expression(material,ue.MaterialExpressionTextureSample,-510,-220+i*140)
        sample.set_editor_properties(dict(texture=texture,sampler_type=ue.MaterialSamplerType.SAMPLERTYPE_COLOR if texture.srgb
            else ue.MaterialSamplerType.SAMPLERTYPE_LINEAR_COLOR))
        connect(coords,'',sample,'Coordinates')
        connect(sample,'RGB',node,key)
    for pin,prop in (('',ue.MaterialProperty.MP_EMISSIVE_COLOR),('Offset',ue.MaterialProperty.MP_REFRACTION),('Haze',ue.MaterialProperty.MP_OPACITY)):
        if not edit.connect_material_property(node,pin,prop):
            raise RuntimeError('空间斩折射输出失败 '+pin)
    errors=edit.recompile_material(material)
    if errors:
        raise RuntimeError('空间斩折射材质编译失败 '+str(errors))
    editor.set_metadata_tag(material,'Pyrios.AftercutRefraction','reference-local-wave-2')
    if not editor.save_loaded_asset(material,False):
        raise RuntimeError('空间斩折射材质保存失败')
    return material
