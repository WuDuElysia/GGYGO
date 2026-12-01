"""第三段三道空间切口背后的流焰，复用切口粒子的位置、行刀方向和寿命。"""
import json

import unreal as ue

from pyrios_multicut_marks import SCARS
from pyrios_source_slashes import save_authored_material
from zzz_fx_material_ue import configure_native_custom
from zzz_fx_niagara_ue import NiagaraBuilder


# Normal03_05 的高光和 Smoke_trail。03、09 也启用同样的高光，BlurFire 拖尾仅在 05 启用。
MATERIALS = '/Game/Characters/Shared/FX/ZZZ/MaterialInstances/'
HIGHLIGHT = 'MI_Eff_Objects_XL_GUID00285030f66023545b850373a220528c_80112536f42e'
TRAIL = 'MI_Eff_Objects_XL_GUID4540bbbc11759434085aa12d6a4aadd7_491c00fcd89c'
LAYERS = {
    HIGHLIGHT: [('Smoke','_MainTex','Eff_Smoke_340'),('Noise','_DistortionTex','Eff_Noise_148'),
                ('Rake','_MaskTex','Eff_MeleeTrail_116_YZ_06'),('Ramp','_RampTex','Eff_Color_156')],
    TRAIL: [('Tail','_MainTex','Eff_MeleeTrail_125_YZ_01'),('Fork','_Mask','Eff_MeleeTrail_237'),
            ('Flow','_FlowMapTex','Eff_Distortion_093'),('Dissolve','_Dissolve','Eff_Mask_067_01')],
}

WAKE = """
float along = lerp(UV.x,1.-UV.x,Clock.g);
float age = saturate(Age);
float rise = smoothstep(.035,.34,age);
float cool = 1.-smoothstep(.43,1.,age);
float y = (UV.y-.052) / (.46+.54*rise);
float id = Clock.b;
float middle = 1.-smoothstep(.06,.30,abs(id-.5));
float2 warp = Texture2DSample(Flow,FlowSampler,float2(.08+.79*along,.12+.58*saturate(y)+.10*age)).rg-.5;
float n = Texture2DSample(Noise,NoiseSampler,float2(.12+.67*along+.13*id,.16+.52*saturate(y)-.10*age)).r-.5;
float2 smokeUV = saturate(float2(.09+.79*along-.14*age,.06+.73*saturate(y)) + .058*n + middle*.10*warp);
float eddy = Texture2DSample(Smoke,SmokeSampler,smokeUV).r;
float rake = Texture2DSample(Rake,RakeSampler,float2(.41+.50*along,.025+.51*saturate(y))).r;
float tail = Texture2DSample(Tail,TailSampler,smokeUV).r;
float fork = Texture2DSample(Fork,ForkSampler,saturate(float2(.17+.74*along,.07+.78*y)+.10*warp)).r;
float fuel = lerp(eddy,tail*lerp(.25,1.,fork),middle);
float erosion = Texture2DSample(Dissolve,DissolveSampler,float2(saturate(.06+.74*age+.17*y),.50)).r;
float fold = .075*y+.095*y*y + (.034+.021*eddy)*sin(6.3*y-1.65*age+id*2.)*y;
float x = along + fold + .028*n*y + .033*(fuel-.45)*y -.044*age + .055*id;
// 各段有稀疏的卷起点；焰腹回卷，尖梢向刀背偏离。三道同时存在时也能读出各自方向。
float4 roots = float4(.14,.38,.64,.83)+float4(.018,-.029,.041,-.022)*id;
float4 width = float4(.074,.044,.086,.051);
float4 dist = (x-roots)/(width*lerp(1.28,.63,step(roots,x)));
// 笔锋处用有尖点的包络；副尖和主尖错开，焰根短暂相连。
float4 plumes = exp2(-abs(dist)*float4(2.1,1.7,2.35,1.9));
float4 barbDist = (x-roots-float4(.030,-.026,.044,-.031))/(width*.51);
float4 barbs = exp2(-2.25*abs(barbDist));
float4 heights = lerp(float4(.44,.72,.49,.31),float4(.74,.36,.83,.50),middle);
heights += .13*float4(id,-id,id,-id);
float4 peaks = max(plumes*heights,barbs*heights*float4(.39,.52,.56,.44));
float crest = .022+max(max(peaks.x,peaks.y),max(peaks.z,peaks.w));
crest *= (.78+.35*fuel+.20*n)*(.60+.40*cool);
float bite = crest-y;
float aa = max(.014,.60*fwidth(y));
float silhouette = smoothstep(-aa,.045+aa,bite);
float rim = exp2(-pow((bite-.015)/(.029+aa),2));
float flue = .16+.64*crest;
float hollow = exp2(-pow((y-flue)/(.05+.18*crest),2));
float branch = exp2(-pow((y-.54*crest-.035*n)/(.025+aa),2))*(.35+.65*fuel);
float seamGlow = exp2(-pow((y-.035)/(.060+aa),2));
float pen = smoothstep(.022,.11,along)*(1.-smoothstep(.90,.995,along));
float lead = smoothstep(-.025,.08,Clock.r-along);
float alive = pen*lead*saturate(Clock.a)*(.37+.63*cool)*smoothstep(-.045,.035,y);
float cloud = (.51+.41*fuel+.17*rake)*(1.-.86*hollow);
cloud *= lerp(1.,.55+.45*erosion,middle);
Coverage = alive*silhouette*saturate(.19+.85*cloud+.65*rim+.31*branch);
float glint = exp2(-pow((along-.12-.65*age)/.24,2));
float3 sourceRamp = Texture2DSample(Ramp,RampSampler,float2(.13+.57*saturate(y),.50)).rgb;
float3 field = float3(.012,.024,.32)*(.33+1.40*cloud) + .16*sourceRamp;
float3 lip = lerp(float3(.095,.19,2.2),float3(.59,1.07,4.15),glint);
return field + lip*(rim*(.69+.56*cool)+branch*.50)+seamGlow*float3(.055,.23,1.15)*(.3+.7*glint);
"""

# 以已锁定的切口轴为中心展开。镜头斜看时仍有侧影，正对刃尖时自然收薄。
WAKE_OFFSET = """
float2 uv = saturate(UV);
float h = uv.y-.052;
float3x3 transform = (float3x3)GetInstanceToWorldDF(Parameters).M;
float3 along = mul(float3(1,0,0),transform);
along *= rsqrt(max(dot(along,along),.0001));
float3 across = cross(ResolvedView.ViewForward,along);
across *= rsqrt(max(dot(across,across),.12));
float scaleZ = length(mul(float3(0,0,1),transform));
float3 up = float3(0,0,1)-along*along.z;
up *= rsqrt(max(dot(up,up),.01));
float facing = dot(across,up);
float3 bladeSide = lerp(up,across*sign(facing),smoothstep(.08,.46,abs(facing)));
float height = min(77.,403.*scaleZ);
float3 baseShift = mul(float3(100.*(uv.x-.5),0,0)-Parameters.PreSkinnedPosition,transform);
return baseShift + bladeSide*(h*height) - ResolvedView.ViewForward*(.13*h*h*height);
"""


def wake_material(directory):
    editor, edit = ue.EditorAssetLibrary, ue.MaterialEditingLibrary
    name = 'M_Pyrios_AftercutWake'
    path = directory+'/'+name
    label = '空间斩刃背流焰'
    prop = ue.MaterialProperty.MP_EMISSIVE_COLOR
    if editor.does_asset_exist(path):
        mat = ue.load_asset(path)
        node = edit.get_material_property_input_node(mat,prop)
        if not isinstance(node,ue.MaterialExpressionCustom) or node.get_editor_property('description') != label:
            raise RuntimeError('已有不同的刃背流焰材质 '+path)
        changed = node.get_editor_property('code') != WAKE
        if changed:
            node.set_editor_property('code',WAKE)
        offset = edit.get_material_property_input_node(mat,ue.MaterialProperty.MP_WORLD_POSITION_OFFSET)
        if not isinstance(offset,ue.MaterialExpressionCustom) or offset.get_editor_property('description') != '沿锁定刃口卷起':
            raise RuntimeError('刃背流焰缺少原位展开节点')
        if offset.get_editor_property('code') != WAKE_OFFSET:
            offset.set_editor_property('code',WAKE_OFFSET)
            changed = True
        save_authored_material(mat,changed)
        return mat
    textures = {}
    for instance, slots in LAYERS.items():
        source = ue.load_asset(MATERIALS+instance)
        if not isinstance(source,ue.MaterialInstanceConstant):
            raise RuntimeError('缺少空间斩原材质 '+instance)
        for pin,slot,expected in slots:
            tex = edit.get_material_instance_texture_parameter_value(source,slot)
            if not isinstance(tex,ue.Texture2D) or not tex.get_name().startswith(expected+'_'):
                raise RuntimeError('空间斩原纹理不符 '+source.get_name()+' '+slot)
            textures[pin] = tex
    mat = ue.AssetToolsHelpers.get_asset_tools().create_asset(name,directory,ue.Material,ue.MaterialFactoryNew())
    if not mat:
        raise RuntimeError('空间斩流焰材质创建失败')
    mat.set_editor_properties(dict(blend_mode=ue.BlendMode.BLEND_TRANSLUCENT,shading_model=ue.MaterialShadingModel.MSM_UNLIT,
                                   two_sided=True,used_with_niagara_mesh_particles=True))
    uv = edit.create_material_expression(mat,ue.MaterialExpressionTextureCoordinate,-550,0)
    color = edit.create_material_expression(mat,ue.MaterialExpressionParticleColor,-550,120)
    age = edit.create_material_expression(mat,ue.MaterialExpressionParticleRelativeTime,-550,240)
    inputs = [(uv,'','UV'),(color,'RGBA','Clock'),(age,'','Age')]
    for i,(slot,tex) in enumerate(textures.items()):
        obj = edit.create_material_expression(mat,ue.MaterialExpressionTextureObject,-550,400+135*i)
        obj.set_editor_properties(dict(texture=tex,sampler_type=ue.MaterialSamplerType.SAMPLERTYPE_COLOR))
        inputs.append((obj,'',slot))
    node = edit.create_material_expression(mat,ue.MaterialExpressionCustom,0,0)
    configure_native_custom(ue,node,[slot for _,_,slot in inputs],WAKE,'CMOT_Float3',label,
                            native_sync=lambda _,call:call(),additional_outputs=[('Coverage','CMOT_Float1')])
    for expr,pin,slot in inputs:
        if not edit.connect_material_expressions(expr,pin,node,slot):
            raise RuntimeError('空间斩流焰输入接线失败 '+slot)
    if not edit.connect_material_property(node,'',prop) or not edit.connect_material_property(node,'Coverage',ue.MaterialProperty.MP_OPACITY):
        raise RuntimeError('空间斩流焰输出接线失败')
    # 基础平面的 UV 明确映到切口坐标。焰根贴住原刀口，上沿朝视线与切线的垂直方向展开。
    offset = edit.create_material_expression(mat,ue.MaterialExpressionCustom,0,480)
    configure_native_custom(ue,offset,['UV'],WAKE_OFFSET,'CMOT_Float3','沿锁定刃口卷起',native_sync=lambda _,call:call())
    if not edit.connect_material_expressions(uv,'',offset,'UV') or not edit.connect_material_property(offset,'',ue.MaterialProperty.MP_WORLD_POSITION_OFFSET):
        raise RuntimeError('刃背流焰网格展开失败')
    save_authored_material(mat,True)
    return mat


def add_aftercut_wake(system,directory):
    """平面沿切口自身的 X 轴展开，绕轴倾向刃背。共享三刀的推进、变窄和收笔。"""
    lib = ue.GGYGONiagaraCompileLibrary
    mat = wake_material(directory)
    plane = ue.load_asset('/Engine/BasicShapes/Plane')
    if not isinstance(plane,ue.StaticMesh):
        raise RuntimeError('缺少焰缘承载平面')
    ids = lib.authoring_get_renderer_identities(system,SCARS)
    if not ids.succeeded:
        raise RuntimeError(ids.error)
    core = None
    layer = None
    for item in ids.renderers:
        data = lib.authoring_get_renderer_data(system,SCARS,item.renderer_index)
        if not data.succeeded:
            raise RuntimeError(data.error)
        if mat.get_path_name() in data.property_values:
            layer = item.renderer_index
        if 'M_Pyrios_Aftercut.M_Pyrios_Aftercut' in data.property_values:
            core = json.loads(data.property_values)
    if core is None or len(core['Meshes']) != 1:
        raise RuntimeError('缺少空间切口的原网格绑定')
    if layer is None:
        result = lib.authoring_add_renderer(system,SCARS,ue.load_class(None,'/Script/Niagara.NiagaraMeshRendererProperties'))
        if not result.succeeded:
            raise RuntimeError(result.error)
        layer = result.renderer_index
    scale_x = core['Meshes'][0]['scale']['x']
    props = dict(bOverrideMaterials=True,Meshes=[dict(Mesh=plane.get_path_name(),Scale=dict(X=scale_x,Y=2.6,Z=1.))],
                 OverrideMaterials=[dict(ExplicitMat=mat.get_path_name())],SortOrderHint=1)
    bindings = ('PositionBinding', 'ScaleBinding', 'MeshOrientationBinding', 'ColorBinding')
    for slot in bindings:
        attribute = core[slot]['paramMapVariable']['name']
        props[slot] = NiagaraBuilder.attribute_binding(attribute)
    current = lib.authoring_get_renderer_data(system,SCARS,layer)
    if not current.succeeded:
        raise RuntimeError(current.error)
    previous = json.loads(current.property_values)
    meshes = previous.get('Meshes',[])
    if (previous.get('bOverrideMaterials') and mat.get_path_name() in current.property_values and len(meshes)==1
            and meshes[0].get('mesh',{}).get('refPath')==plane.get_path_name() and meshes[0]['scale']['x']==scale_x
            and abs(meshes[0]['scale']['y']-2.6)<.001 and previous.get('SortOrderHint')==1
            and all(previous[slot]['paramMapVariable']['name']==core[slot]['paramMapVariable']['name'] for slot in bindings)):
        return False
    if not previous.get('bOverrideMaterials'):
        enabled = lib.authoring_set_renderer_data(system,SCARS,layer,json.dumps({'bOverrideMaterials':True}))
        if not enabled.succeeded:
            raise RuntimeError(enabled.error)
    result=lib.authoring_set_renderer_data(system,SCARS,layer,json.dumps(props))
    if not result.succeeded:
        raise RuntimeError(result.error)
    return True
