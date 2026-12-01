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
HEAD = 'MI_Eff_Objects_XL_GUIDf89734372226fdb41b12a90a98795850_a04cadf5876c'
BLUR = 'MI_Eff_Objects_XL_GUID2dc51ca3720d3174b9fcec2a4732cb04_ffb610859b07'
BLOOM = 'MI_Eff_Objects_XL_GUID48748ac0b3b323e4f90d945391c805eb_55cbcf7ef222'
OUTER_BLOOM = 'MI_Eff_Objects_XL_GUID250fc1a9ac56ec24a934f415085358c9_ecb302b3d28a'
LAYERS = {
    HIGHLIGHT: [('Smoke','_MainTex','Eff_Smoke_340'),('Noise','_DistortionTex','Eff_Noise_148'),
                ('Rake','_MaskTex','Eff_MeleeTrail_116_YZ_06'),('Ramp','_RampTex','Eff_Color_156')],
    TRAIL: [('Tail','_MainTex','Eff_MeleeTrail_125_YZ_01'),('Fork','_Mask','Eff_MeleeTrail_237'),
            ('Flow','_FlowMapTex','Eff_Distortion_093'),('Dissolve','_Dissolve','Eff_Mask_067_01'),
            ('FireRamp','_RampColor','Eff_Color_158')],
    HEAD: [('Nose','_MainTex','Eff_MeleeTrail_097_YZ_08'),('NoseMask','_Mask','Eff_MeleeTrail_191'),
           ('NoseErode','_Dissolve','Eff_Noise_020_ZMH_01')],
    BLUR: [('Blur','_MainTex','Eff_MeleeTrail_192_LKJ_01')],
    BLOOM: [('MidBloom','_MainTex','Eff_MeleeTrail_119_LKJ_01')],
    OUTER_BLOOM: [('SideBloom','_MainTex','Eff_MeleeTrail_100')],
}

WAKE = """
float along = Clock.g<0. ? 1.-UV.x : UV.x;
float seconds = abs(Clock.g);
float age = saturate(Age);
float id = Clock.b;
float middle = 1.-smoothstep(.06,.30,abs(id-.5));
float heat = 1.-smoothstep(.31,.78,age);
float lift = smoothstep(.055,.49,age);
float y = (UV.y-.052)/(.52+.48*lift);
float v = saturate(y);
// 340 是横向烟纹。流向图只扭曲带 BlurFire 的第二道，另外两道保持各自的笔势。
float2 flow = Texture2DSample(Flow,SmokeSampler,float2(.12+.72*along,.18+.56*v+.12*age)).rg-.5;
float noise = Texture2DSample(Noise,SmokeSampler,float2(.13+.67*along+.11*id,.20+.45*v-.19*age)).r-.5;
float trailT = saturate(seconds/.15);
float noseT = saturate(seconds/.18);
float trailAlpha = lerp(.70196,.71373,saturate((trailT-.0862)/.602))*saturate(trailT/.0862)*saturate((1.-trailT)/.3118);
float noseAlpha = saturate(noseT/.0287)*saturate((1.-noseT)/.1415);
float trailCut = saturate((trailT-.414907)/.585093);
// 焰头溶解为原曲线两键间的 Hermite 插值，焰尾是另一条线性曲线。
float t = saturate((noseT-.628647)/.371353);
float noseCut = lerp(.066689,1.,t*t*(3.-2.*t))+.371353*t*(1.-t)*(.213892*(1.-t)-.705084*t);
float2 coord = saturate(float2(.09+.77*along-.14*age,.06+.72*v)+.077*noise+middle*.14*flow);
float smoke = Texture2DSample(Smoke,SmokeSampler,coord).r;
float rake = Texture2DSample(Rake,SmokeSampler,float2(.42+.49*along,.024+.54*v)).r;
float tail = Texture2DSample(Tail,SmokeSampler,coord).r;
float fork = Texture2DSample(Fork,SmokeSampler,saturate(coord+.11*flow)).r;
float tailCoverage = tail*fork;
float fuel = lerp(smoke,tailCoverage,middle);
float erosion = Texture2DSample(Dissolve,SmokeSampler,float2(saturate(.03+.82*age+.13*v),.50)).r;
// 四束并不同时燃起。焰尖向后掠，焰腰再卷回；沿这一曲线收细，焰腹之间留空。
float4 root = float4(.153,.411,.55,.815)+id*float4(.073,-.093,.054,-.048);
float4 height = lerp(float4(.34,.78,.40,.54),float4(.67,.41,.85,.47),middle);
float4 ignition = smoothstep(root*.28,root*.28+.18,age+.055);
height *= ignition*(.77+.43*fuel+.12*noise)*(.88+.12*lift);
float4 level = saturate(v/max(height,.025));
float4 bend = (level*level*float4(.108,.195,.142,.17)-sin(level*5.4)*level*.035)*(.58+.62*lift);
float4 center = root-bend-.037*age+(.033*noise+.037*(fuel-.45))*level;
float4 span = lerp(float4(.076,.067,.051,.093),float4(.005,.003,.004,.006),pow(level,.74));
float4 d = (along-center)/span;
float4 endFade = 1.-smoothstep(height*.67,max(height+.014,.025),v);
float4 soft = exp2(-1.50*d*d)*endFade;
float4 lipDist = (d-.52)/(.16+.23*(1.-level));
float4 lip = exp2(-lipDist*lipDist)*endFade;
float4 hairDist = (d+.68-.34*sin(4.1*level))/.19;
float4 hair = exp2(-hairDist*hairDist)*endFade*level;
float belly = max(max(soft.x,soft.y),max(soft.z,soft.w));
float filament = max(max(lip.x,lip.y),max(lip.z,lip.w));
float hairline = max(max(hair.x,hair.y),max(hair.z,hair.w));
float drift = .045+.073*fuel+.044*lift+.018*noise;
float mist = exp2(-1.58*pow((y-drift)/(.070+.068*smoke+.052*lift),2))*(.25+.75*smoke);
float bank = exp2(-1.9*pow((y-.035)/(.064+.053*fuel),2));
float after = saturate(Clock.a)*(1.-smoothstep(.82,1.,age));
float exposure = smoothstep(-.05,.04,Clock.r-along);
float ends = smoothstep(.015,.11,along)*(1.-smoothstep(.91,.999,along));
float mask = ends*after*exposure*smoothstep(-.042,.006,y);
float paper = saturate(fuel*.69+.19*rake+.12*(.5+noise));
float3 ramp = Texture2DSample(Ramp,SmokeSampler,float2(.16+.60*v,.50)).rgb;
float burning = smoothstep(.10,.29,age)*(.58+.42*heat);
float wave = exp2(-pow((along-.17-.62*age)/.22,2));
// 焰头、焰尾、散射和泛光共享切面，分别读取原材质的图及独立的透明度。
// 原 Clip 的 root/Trail/rot 在 0.1 秒内有七个四元数键。用相邻键的角行程
// 驱动焰头掠过刀背的进度，锁定在场地里的切口自身不再跟着旋转。
float frame = 60.*seconds;
float angularTravel = dot(saturate(frame-float4(0,1,2,3)),float4(.24075,.23185,.20741,.16740))
                    + dot(saturate(frame-float2(4,5)),float2(.11185,.04074));
float2 headUV = saturate(float2(.08+.70*along+.095*angularTravel,.05+.79*v) + .10*flow);
float nose = Texture2DSample(Nose,SmokeSampler,headUV).r*Texture2DSample(NoseMask,SmokeSampler,headUV).r;
float noseGrain = Texture2DSample(NoseErode,SmokeSampler,headUV).r;
float leading = exp2(-pow((along-.13-.72*angularTravel)/.21,2));
float noseLight = middle*noseAlpha*nose*leading*smoothstep(noseCut-.599,noseCut+.599,noseGrain);
float tailLight = trailAlpha*smoothstep(trailCut-.197,trailCut+.197,erosion);
float mistTex = Texture2DSample(Blur,SmokeSampler,coord).r;
float outerBloom = Texture2DSample(SideBloom,SmokeSampler,coord).r;
float innerBloom = Texture2DSample(MidBloom,SmokeSampler,coord).r;
float bloomT = saturate(seconds/lerp(.06,.15,middle));
float bloomAlpha = saturate(bloomT/.0862)*saturate((1.-bloomT)/.3118);
float glow = bloomAlpha*lerp(outerBloom,innerBloom,middle)*exp2(-v*v*18.);
float fumes = mist*lerp(.70,.45+1.40*mistTex,middle)*(.37+.63*bloomAlpha);
float flames = lerp(.66,tailLight,middle);
Coverage = mask*saturate(fumes+flames*(1.16*belly+1.05*filament+.49*hairline)+.48*bank+.68*noseLight+.30*glow);
float3 indigo = lerp(float3(.008,.004,.043),float3(.032,.022,.17),paper) + .055*ramp;
float3 fringe = lerp(float3(.17,.088,1.32),float3(.58,.61,3.60),wave);
float3 fireColor = Texture2DSample(FireRamp,SmokeSampler,float2(saturate(.08+.65*fuel),.5)).rgb;
return indigo + middle*.20*fireColor*tailLight + fringe*(filament+.35*hairline)*burning*flames
    + noseLight*float3(1.05,1.17,3.75)+glow*float3(.14,.20,.87)+bank*float3(.035,.045,.35)*(.33+.67*heat);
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
float height = min(120.,621.*scaleZ);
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
        pins = [str(key) for key in edit.get_material_expression_input_names(node)]
        wanted = ['UV','Clock','Age',*(pin for group in LAYERS.values() for pin,_,_ in group)]
        old = ['UV','Clock','Age','Smoke','Noise','Rake','Ramp','Tail','Fork','Flow','Dissolve']
        offset = edit.get_material_property_input_node(mat,ue.MaterialProperty.MP_WORLD_POSITION_OFFSET)
        if not isinstance(offset,ue.MaterialExpressionCustom) or offset.get_editor_property('description') != '沿锁定刃口卷起':
            raise RuntimeError('刃背流焰缺少原位展开节点')
        if pins == wanted:
            changed = False
            for expr,code in ((node,WAKE),(offset,WAKE_OFFSET)):
                if expr.get_editor_property('code') != code:
                    expr.set_editor_property('code',code)
                    changed = True
            save_authored_material(mat,changed)
            return mat
        if pins != old:
            raise RuntimeError('未识别的刃背流焰纹理输入 '+str(pins))
    else:
        mat = None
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
    if mat:
        edit.delete_all_material_expressions(mat)
    else:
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
