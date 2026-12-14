"""@file eden_water.py
@brief 星庭三池共用的单层水材质。以真实水下场景做透射，以星庭烘焙的湖岸和夜空补足画面外的反射。
"""

import unreal as ue

ED = ue.MaterialEditingLibrary
MP = ue.MaterialProperty
CM = ue.CustomMaterialOutputType

# 用世界坐标驱动长波，近处叠加被长波带动的细波。按投影足迹先过滤，再按距离衰减。
NORMAL = """
float2 p = Pos.xy * .01;
float t = Clock * WindSpeed;
float2 push = sin(float2(dot(p,float2(.71,.23)),dot(p,float2(-.37,1.21)))+float2(.44,-.31)*t);
float2 eddy = sin(p.yx*1.57+.31*t+push) + .55*cos(p*2.63-.47*t);
float2 q = p + .32*push + .15*eddy + .038*sin(p.yx*5.19+.72*t+push);
float2 grad = 0.;
float2 dir = float2(.396,.918);
float frequency = 2.28;
float weight = .0164;
float distanceM = length(Pos-Eye)*.01;
float nearWeight = 1. - smoothstep(9.,43.,distanceM);
[unroll] for(int i=0;i<9;++i){
    float phase = dot(q,dir)*frequency + t*(.76*sqrt(frequency)) + 1.81*i;
    float footprint = fwidth(phase);
    float gain = (1.-smoothstep(.55,2.96,footprint)) * (i<4 ? 1. : nearWeight);
    grad += dir*(cos(phase)*weight*gain);
    dir = mul(float2x2(-.6225,.7826,-.7826,-.6225),dir);
    frequency *= 1.721;
    weight *= .912;
}
float patches = .84+.24*sin(dot(p,float2(.52,-.47)) + .69*t+push.y);
return normalize(float3(grad*WaveStrength*patches,1.));
"""

# 底色缩放进入 Single Layer Water 的 ColorScaleBehindWater，仅对透过水面看到的水底生效。
# 把折射前的视线落点投回世界空间。两组速度不同的波面曲率形成明暗网纹。
BED = """
float range = length(Pos-Eye)*.01;
float focus = saturate(1.-smoothstep(4.,max(4.1,FocusDistance),range));
float2 floorPos = (Pos.xy - normalize(Eye-Pos).xy * min(160.,Thickness))*.01;
float2 u = floorPos*float2(6.05,7.24);
float t = Clock*.72;
float2 bend = sin(u.yx*.74+float2(-.86,1.33)*t)+.46*cos(u*.92-t+sin(u.yx*1.41));
float2 s = u + .89*bend + sin(u.yx*.26 + float2(1.,-.81)*t);
float3 curvature = sin(float3(s.x, .52*s.x+.86*s.y, .56*s.x-.83*s.y)+float3(.94,-.64,1.22)*t);
float2 j = 1. + float2(curvature.x,0.) + float2(.3,.74)*(curvature.y+curvature.z);
float d = j.x*j.y - .19*(curvature.y-curvature.z)*(curvature.y-curvature.z);
float w = max(.052,.67*fwidth(d));
float light = (1.-smoothstep(0.,.26+w,abs(d)))*(.13/(.075+w));
float grain = .65+.35*sin(.37*u.x-.21*u.y+bend.y+t);
return float3(.79,1.46,1.68)+float3(1.77,3.52,4.22)*FocusGain*focus*light*grain;
"""

# 水深由去除水面的深度缓存与当前像素共同决定。岸坡原有的第二套 UV 只控制水体浓度。
SURFACE = """
float3 v = normalize(Eye-Pos);
float3 p = Pos*.01;
float3 ray = reflect(-v,Wave);
float rangeM = length(Eye-Pos)*.01;
float contact = max(0.,Thickness) * max(.12,v.z);
float layer = saturate(contact/38.);
float fresnel = pow(1.-saturate(dot(v,Wave)),4.);
float2 xy = p.xy;
float t = Clock*.88;
float sway = sin(dot(xy,float2(2.33,-1.79))+.68*t)+.55*sin(dot(xy,float2(5.7,2.93))-1.41*t);
float edge = max(0.,contact + sway*.87);
float crest = .5+.5*cos(edge*.94+2.6*t+.6*sway);
float foam = (1.-smoothstep(1.,5.2,edge))+.39*pow(crest,6.)*(1.-smoothstep(3.,18.,edge));
foam *= smoothstep(-.62,1.,sway+.42*cos(p.y*13.1+p.x*8.4-t));
foam *= EdgeGain*(1.-smoothstep(7.,19.,rangeM));
// 按三个池心投影，使用烘焙的岸石和树冠遮住天空。
float idx = p.y>0.?1.:(p.x>89.?2.:0.);
float4 pool = idx==1.?float4(68.,72.,54.,21.):(idx==2.?float4(119.,-60.,32.,15.):float4(32.,-68.,50.,20.));
float2 radius = pool.zw*1.34;
float2 a = (xy-pool.xy)/radius;
float2 d = ray.xy/radius;
float prod = dot(a,d);
float dist = (-prod+sqrt(max(.0,prod*prod-dot(d,d)*(dot(a,a)-1.)))) / max(1e-7,dot(d,d));
float3 localDir = normalize(float3(xy-pool.xy+ray.xy*dist,max(.04,ray.z*dist)));
float2 probeUV = float2(.5+atan2(localDir.y,localDir.x)/6.283185,(idx+clamp(asin(saturate(localDir.z))*.63662,.008,.984))*.25);
float4 shore = Texture2DSampleLevel(Shore,ShoreSampler,probeUV,1.1);
float2 uv = float2(.5+atan2(ray.y,ray.x)/6.283185,.5-asin(clamp(ray.z,-1.,1.))/3.1415927);
float3 sky = Texture2DSampleLevel(SkyMap,SkyMapSampler,uv,1.65).rgb;
sky += Texture2DSampleLevel(Stars,StarsSampler,uv,1.45).rgb*1.37;
float3 lunar = normalize(float3(.8219,-.4927,.286));
float halo = pow(saturate(dot(ray,lunar)),152.);
float3 haze = float3(.062,.091,.216)*(1.-smoothstep(.0,.42,ray.z));
float3 reflection = lerp(sky*float3(.96,.91,1.1)+haze+halo*float3(.26,.31,.42),shore.rgb*float3(.4,.59,.75),shore.a);
float3 tint = lerp(float3(.001,.019,.061),float3(.003,.156,.136),Shallows);
// 浪尖只有一小片朝向天光时才闪亮，细波经过像素滤波后自然退去。
float skySide = saturate(.48*ray.x-.47*ray.y+.5);
float slope = dot(Wave.xy,float2(.746,-.666));
float stroke = smoothstep(.018,.047,slope)*smoothstep(-.3,1.37,sway);
float silver = stroke*stroke*(.14+.86*skySide)*smoothstep(.0,.45,layer);
float3 gleam = float3(.48,.87,1.)*silver;
float3 bank = float3(.29,.59,.57)*foam;
return bank + gleam + tint*layer + reflection*(.08+.83*fresnel)*MirrorGain;
"""


def connect_water(mat, volume, sky, stars, shore, expr, link, apply):
    """池底透光交给 UE 水体通道，材质实例可分组调整吸收、散射、焦散、风和倒影。"""
    mat.set_editor_properties(dict(
        shading_model=ue.MaterialShadingModel.MSM_SINGLE_LAYER_WATER,
        blend_mode=ue.BlendMode.BLEND_MASKED,
        refraction_method=ue.RefractionMode.RM_PIXEL_NORMAL_OFFSET,
        tangent_space_normal=False,
    ))

    def scalar(name, group, value, maximum, y):
        return expr(ue.MaterialExpressionScalarParameter, -2760, y, parameter_name=name, group=group,
                    default_value=value, slider_min=0., slider_max=maximum)

    def custom(label, source, nodes, x, y, kind=CM.CMOT_FLOAT3):
        inputs = []
        for name in nodes:
            slot = ue.CustomInput()
            slot.set_editor_property("input_name", name)
            inputs.append(slot)
        out = expr(ue.MaterialExpressionCustom, x, y, inputs=inputs, code=source,
                   output_type=kind, description=label)
        for pin, node in nodes.items():
            link(node, out, pin)
        return out

    common = dict(Pos=expr(ue.MaterialExpressionWorldPosition, -2750, -380),
                  Eye=expr(ue.MaterialExpressionCameraPositionWS, -2750, -220),
                  Clock=expr(ue.MaterialExpressionTime, -2750, -60))
    wave = custom("风场与分级细波", NORMAL, dict(
        **common, WindSpeed=scalar("WindSpeed", "01 风与反射", 1., 3., 110),
        WaveStrength=scalar("WaveStrength", "01 风与反射", 1.06, 3., 310)), -1420, -180)
    apply(wave, MP.MP_NORMAL)
    apply(scalar("Roughness", "01 风与反射", .178, .65, 510), MP.MP_ROUGHNESS)
    apply(scalar("RefractionOffset", "02 透射与水色", 1.11, 1.5, 710), MP.MP_REFRACTION)
    apply(scalar("SurfaceOpacity", "02 透射与水色", .058, 1., 910), MP.MP_OPACITY)
    apply(expr(ue.MaterialExpressionConstant, -320, -400, r=.155), MP.MP_SPECULAR)
    apply(expr(ue.MaterialExpressionConstant3Vector, -320, -580,
               constant=ue.LinearColor(.012, .105, .136, 1.)), MP.MP_BASE_COLOR)
    profile = custom("池岸到深水的浓度", "return saturate((Slope.y-.026)/.264);",
                     dict(Slope=expr(ue.MaterialExpressionTextureCoordinate, -2700, 1170, coordinate_index=1)),
                     -2100, 1170, CM.CMOT_FLOAT1)
    depth = custom("实际水下光程（厘米）", "return max(0.,Bottom-SurfaceZ);", dict(
        Bottom=expr(ue.MaterialExpressionSceneDepthWithoutWater, -2260, -570),
        SurfaceZ=expr(ue.MaterialExpressionPixelDepth, -2260, -685)), -1580, -605, CM.CMOT_FLOAT1)
    glow = custom("夜空倒影与接触水线", SURFACE, dict(
        **common, Wave=wave, Thickness=depth, Shallows=profile,
        MirrorGain=scalar("MirrorGain", "01 风与反射", 1., 3., 1370),
        EdgeGain=scalar("EdgeGain", "03 浅滩", 1.06, 2., 1570),
        Shore=expr(ue.MaterialExpressionTextureObject, -1850, -1070, texture=shore),
        SkyMap=expr(ue.MaterialExpressionTextureObject, -1850, -1420, texture=sky),
        Stars=expr(ue.MaterialExpressionTextureObject, -1850, -1770, texture=stars)), -910, -990)
    apply(glow, MP.MP_EMISSIVE_COLOR)
    bed = custom("焦散 · 只调制水下场景", BED, dict(
        **common, Thickness=depth, FocusDistance=scalar("FocusDistance", "03 浅滩", 19., 45., 1770),
        FocusGain=scalar("FocusGain", "03 浅滩", 1.59, 3., 1970)), -1260, 1760)
    absorb = custom("深浅分区 · 每厘米吸收率", "return Attenuation.rgb*lerp(1.67,.29,Shallows);",
                    dict(Shallows=profile, Attenuation=expr(
                        ue.MaterialExpressionVectorParameter, -1980, 1440, parameter_name="Absorption",
                        group="02 透射与水色", default_value=ue.LinearColor(.043, .012, .008, 1.))),
                    -1180, 1340)
    scatter = expr(ue.MaterialExpressionVectorParameter, -1160, 970, parameter_name="Scattering",
                   group="02 透射与水色", default_value=ue.LinearColor(.0012, .0041, .0077, 1.))
    phase = scalar("PhaseG", "02 透射与水色", .15, 1., 2180)
    pins = ED.get_material_expression_input_names(volume)
    values = (scatter, absorb, phase, bed)
    if len(pins) != len(values):
        raise ValueError(f"水体体积输入不匹配 {pins}")
    for node, name in zip(values, pins):
        link(node, volume, str(name))
    if list(ED.get_inputs_for_material_expression(mat, volume)) != list(values):
        raise ValueError("水体体积输入顺序异常")
    errors = ED.recompile_material(mat)
    if errors:
        raise RuntimeError(mat.get_name() + " " + str(errors))


def inspect_water(mat):
    """从水面实际输出和材质用图检查制作结果，避免只读到未连接的表达式。"""
    assert mat.get_editor_property("shading_model") == ue.MaterialShadingModel.MSM_SINGLE_LAYER_WATER
    assert mat.get_editor_property("refraction_method") == ue.RefractionMode.RM_PIXEL_NORMAL_OFFSET
    for pin, source in ((MP.MP_NORMAL, NORMAL), (MP.MP_EMISSIVE_COLOR, SURFACE)):
        node = ED.get_material_property_input_node(mat, pin)
        assert isinstance(node, ue.MaterialExpressionCustom), node
        assert node.get_editor_property("code").replace("\r\n", "\n").strip() == source.strip(), pin
    (volume,) = [node for node in ED.get_material_expressions(mat)
                 if isinstance(node, ue.MaterialExpressionSingleLayerWaterMaterialOutput)]
    scattering, absorption, phase, bed = ED.get_inputs_for_material_expression(mat, volume)
    assert all((scattering, absorption, phase, bed))
    assert bed.get_editor_property("code").replace("\r\n", "\n").strip() == BED.strip()
    textures = {tex.get_name() for tex in ED.get_material_used_textures(mat)}
    assert textures == {"T_EdenSky", "T_EdenStars", "T_EdenShore"}, textures
    ue.log("EDEN_WATER " + mat.get_path_name() + " SingleLayerWater " + str(sorted(textures)))
