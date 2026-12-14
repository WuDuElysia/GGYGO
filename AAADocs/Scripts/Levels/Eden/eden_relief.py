"""@file eden_relief.py
@brief 树皮、岸石与叶脉。保留星庭的美术配色，以扫描和烘焙纹理补足近景明暗与反光。
"""

import unreal as ue

from eden_soil import CM, ED, MP, ST, TC, load_texture_set

SCANS = {'Bark': 'Willow', 'Rock': 'Gneiss'}
CHANNELS = {
    'BC': (TC.TC_DEFAULT, ST.SAMPLERTYPE_COLOR),
    'N': (TC.TC_NORMALMAP, ST.SAMPLERTYPE_NORMAL),
    'ARM': (TC.TC_MASKS, ST.SAMPLERTYPE_MASKS),
}


def textures_for(key, import_one, save):
    if key in SCANS:
        sources = {f'T_Eden{SCANS[key]}_{slot}': spec[0] for slot, spec in CHANNELS.items()}
    else:
        sources = {'T_EdenVenation': TC.TC_MASKS, 'T_EdenVenation_N': TC.TC_NORMALMAP}
    return load_texture_set(import_one, save, sources)


# 三轴共用一套纹理。按世界顶点法线加权，在同一空间相加各投影面的斜率。
# 用未分支的屏幕导数取 mip，远景跳过法线、凹隙、粗糙度和二次微纹理采样。
PROJECTION = """
float3 p = WorldPos * .01;
float d = length(Eye - WorldPos) * .01;
float3 n = normalize(Parameters.TangentToWorld[2]);
float3 weight = abs(n);
weight *= weight;
weight *= weight;
weight /= max(dot(weight,float3(1.,1.,1.)),.0001);
float3 q = p + .083*sin(p.yzx*1.13 + p.zxy*.53) + .041*sin(p.zxy*2.12);
q /= max(.1,TileMeters);
float2 a = float2(q.y,-q.z);
float2 b = float2(q.x,-q.z) + float2(.217,.586);
float2 c = q.xy + float2(.34,.13);
float3 albedo = weight.x * Texture2DSample(Colour,ColourSampler,a).rgb
              + weight.y * Texture2DSample(Colour,ColourSampler,b).rgb
              + weight.z * Texture2DSample(Colour,ColourSampler,c).rgb;
float3 dx = ddx(q), dy = ddy(q);
float fade = 1.-smoothstep(NearMeters*.37, NearMeters, d);
float micro = 1.-smoothstep(1.7, 6.2, d);
float2 data = float2(1.,.81);
float3 bump = 0.;
[branch] if (fade > 0.) {
    float2 ax = dx.yz*float2(1.,-1.), ay = dy.yz*float2(1.,-1.);
    float2 bx = dx.xz*float2(1.,-1.), by = dy.xz*float2(1.,-1.);
    float2 cx = dx.xy, cy = dy.xy;
    data = Texture2DSampleGrad(Packed,PackedSampler,a,ax,ay).rg*weight.x
         + Texture2DSampleGrad(Packed,PackedSampler,b,bx,by).rg*weight.y
         + Texture2DSampleGrad(Packed,PackedSampler,c,cx,cy).rg*weight.z;
    float2 s = Texture2DSampleGrad(ReliefMap,ReliefMapSampler,a,ax,ay).rg*2.-1.;
    float2 t = Texture2DSampleGrad(ReliefMap,ReliefMapSampler,b,bx,by).rg*2.-1.;
    float2 u = Texture2DSampleGrad(ReliefMap,ReliefMapSampler,c,cx,cy).rg*2.-1.;
    [branch] if (micro > 0.) {
        s += (Texture2DSampleGrad(ReliefMap,ReliefMapSampler,a*4.3,ax*4.3,ay*4.3).rg*2.-1.)*.32*micro;
        t += (Texture2DSampleGrad(ReliefMap,ReliefMapSampler,b*4.3,bx*4.3,by*4.3).rg*2.-1.)*.32*micro;
        u += (Texture2DSampleGrad(ReliefMap,ReliefMapSampler,c*4.3,cx*4.3,cy*4.3).rg*2.-1.)*.32*micro;
    }
    bump = weight.x*float3(0.,s.x,-s.y) + weight.y*float3(t.x,0.,-t.y) + weight.z*float3(u,0.);
}
float3 col = max(0.,float3(C0.x,C0.y,C1.x));
float luma = dot(albedo,float3(.282,.61,.108));
float cavity = lerp(1.,data.r,fade);
Cavity = cavity;
SurfaceNormal = normalize(n+(bump-dot(n,bump)*n)*Relief*fade);
SurfaceRoughness = lerp(.82,clamp(data.g+.21*(.84-data.r),.44,.96),fade);
"""

BARK = """
float moss = 1.-smoothstep(.1,3.65,p.z+sin(p.x*2.7+p.y*2.1)+1.3*(cavity-.71));
float fibre = clamp(luma/.039,.13,2.5);
col *= lerp(.91, .12+.84*fibre, .65+.35*fade);
col *= .63+.41*cavity;
col = lerp(col, col*float3(.43,1.14,.65)+float3(.01,.022,.005)*fibre,moss*.89);
return col*Tone;
"""

ROCK = """
float grain = clamp(luma/.16,.15,2.1);
float3 mica = float3(.062,.062,.058) * smoothstep(1.32,1.89,grain);
float moss = smoothstep(.54,.89,.44+.22*sin(p.x*1.1+p.y*.81)+.16*cos(p.y*2.3)+.38*(1.-cavity));
col = col*(.26+.73*grain)*(.42+.6*cavity)+mica;
col = lerp(col,col*float3(.55,.84,.43)+float3(.018,.046,.012)*grain,moss*.76);
return col*Tone;
"""


def connect_surface(nodes, label, code, expr, link, apply, scan):
    inputs = []
    for name in nodes:
        slot = ue.CustomInput()
        slot.set_editor_property('input_name', name)
        inputs.append(slot)
    outputs = []
    extra = [('SurfaceNormal', CM.CMOT_FLOAT3), ('SurfaceRoughness', CM.CMOT_FLOAT1)]
    if scan:
        extra.append(('Cavity', CM.CMOT_FLOAT1))
    for name, kind in extra:
        slot = ue.CustomOutput()
        slot.set_editor_properties(dict(output_name=name, output_type=kind))
        outputs.append(slot)
    shader = expr(ue.MaterialExpressionCustom, -605, -90, inputs=inputs, additional_outputs=outputs,
                  code=code, output_type=CM.CMOT_FLOAT3, description=label)
    for pin, node in nodes.items():
        link(node, shader, pin)
    apply(shader, MP.MP_NORMAL, 'SurfaceNormal')
    apply(shader, MP.MP_ROUGHNESS, 'SurfaceRoughness')
    if scan:
        apply(shader, MP.MP_BASE_COLOR)
        apply(shader, MP.MP_AMBIENT_OCCLUSION, 'Cavity')
    return shader


def connect_scan(key, mat, textures, gain, expr, link, apply):
    bark = key == 'Bark'
    mat.set_editor_property('tangent_space_normal', False)
    nodes = {
        'WorldPos': expr(ue.MaterialExpressionWorldPosition, -1330, -740),
        'Eye': expr(ue.MaterialExpressionCameraPositionWS, -1330, -565),
        'C0': expr(ue.MaterialExpressionTextureCoordinate, -1330, -375, coordinate_index=1),
        'C1': expr(ue.MaterialExpressionTextureCoordinate, -1330, -180, coordinate_index=2),
    }
    for i, (pin, suffix) in enumerate((('Colour', 'BC'), ('Packed', 'ARM'), ('ReliefMap', 'N'))):
        name = f'T_Eden{SCANS[key]}_{suffix}'
        nodes[pin] = expr(ue.MaterialExpressionTextureObjectParameter, -1020, -680+i*300,
                          parameter_name=name, texture=textures[name], sampler_type=CHANNELS[suffix][1],
                          group='01 扫描纹理')
    for i, (name, default, limit) in enumerate((
        ('TileMeters', 2.72 if bark else 1.56, 6.), ('Relief', .98 if bark else 1.16, 2.),
        ('Tone', .91 if bark else .98, 2.), ('NearMeters', 37. if bark else 23., 80.),
    )):
        nodes[name] = expr(ue.MaterialExpressionScalarParameter, -945, 258+175*i,
                           parameter_name=name, group='02 尺度与层次', default_value=default,
                           slider_min=.1, slider_max=limit)
    label = '树干 · 柳皮沟壑' if bark else '踏石与岸石 · 晶粒和苔痕'
    shader = connect_surface(nodes, label, PROJECTION+(BARK if bark else ROCK), expr, link, apply, True)
    apply(expr(ue.MaterialExpressionConstant, -185, 230, r=.18), MP.MP_SPECULAR)
    bounce = expr(ue.MaterialExpressionMultiply, -185, 385, const_b=gain)
    link(shader, bounce, 'A')
    apply(bounce, MP.MP_EMISSIVE_COLOR)
    errors = ED.recompile_material(mat)
    if errors:
        raise RuntimeError(mat.get_name()+' '+str(errors))


# 叶面法线的 XY 沿模型 UV0 切线转回世界空间。远景回到原受光方式，避免细密草甸闪点。
LEAF = """
float2 gradientX=ddx(Chart), gradientY=ddy(Chart);
float falloff = 1.-smoothstep(2.6,11.,length(WorldPos-Eye)*.01);
float3 ink = float3(0.,.5,0.);
float2 slope = 0.;
[branch] if (falloff > 0.) {
    ink = Texture2DSampleGrad(Veins,VeinsSampler,Chart,gradientX,gradientY).rgb;
    slope = Texture2DSampleGrad(Baked,BakedSampler,Chart,gradientX,gradientY).rg*2.-1.;
}
float3 n = Parameters.TangentToWorld[2];
float3 tangentDelta = mul(float3(slope,0.),Parameters.TangentToWorld);
float3 baseline = $BASE;
SurfaceNormal = normalize(baseline+falloff*tangentDelta*1.14);
SurfaceRoughness = lerp($ROUGH,clamp(.79-.21*ink.y-.12*ink.x,.44,.83),falloff);
return (ink-float3(0.,.5,0.))*falloff;
"""


def connect_leaf(key, mat, textures, expr, link, apply):
    mat.set_editor_property('tangent_space_normal', False)
    nodes = {
        'Chart': expr(ue.MaterialExpressionTextureCoordinate, -1670, -850, coordinate_index=0),
        'WorldPos': expr(ue.MaterialExpressionWorldPosition, -1670, -675),
        'Eye': expr(ue.MaterialExpressionCameraPositionWS, -1670, -480),
    }
    for i, (pin, name, sampler) in enumerate((
        ('Veins', 'T_EdenVenation', ST.SAMPLERTYPE_MASKS),
        ('Baked', 'T_EdenVenation_N', ST.SAMPLERTYPE_NORMAL),
    )):
        nodes[pin] = expr(ue.MaterialExpressionTextureObjectParameter, -1270, -853+i*310,
                          parameter_name=name, texture=textures[name], sampler_type=sampler, group='叶面细节')
    grass = key == 'Silkgrass'
    code = LEAF.replace('$BASE', 'float3(0.,0.,1.)' if grass else 'n').replace('$ROUGH', '.81' if grass else '.66')
    return connect_surface(nodes, '叶脉、卷边和烘焙法线', code, expr, link, apply, False)
