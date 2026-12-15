"""@file eden_soil.py
@brief 星庭地表的 UE 材质图。每层共用一组世界坐标，颜色、法线和线性数据独立采样。
"""

import unreal as ue

from eden_blueprints import AS, ROOT, need
from eden_soil_layers import LAYERS, TEXTURES

ED = ue.MaterialEditingLibrary
MP = ue.MaterialProperty
CM = ue.CustomMaterialOutputType
TC = ue.TextureCompressionSettings
ST = ue.MaterialSamplerType

CHANNELS = {
    'BC': (TC.TC_DEFAULT, ST.SAMPLERTYPE_COLOR),
    'N': (TC.TC_NORMALMAP, ST.SAMPLERTYPE_NORMAL),
    'ARH': (TC.TC_MASKS, ST.SAMPLERTYPE_MASKS),
}


def load_textures(import_one, save):
    """仅给新导入的地表纹理配置压缩格式。已有包的采样约定不一致时给出资产名。"""
    sources = {name: CHANNELS[channel][0] for name, channel in TEXTURES.items()}
    return load_texture_set(import_one, save, sources)


def load_texture_set(import_one, save, sources):
    """保持纹理流送与引擎的 mip 链。已有贴图若关闭分级则明确指出冲突。"""
    result = {}
    for name, compression in sources.items():
        path = ROOT + '/Textures/' + name
        fresh = not AS.does_asset_exist(path)
        tex = import_one(name, False, defer_save=True)
        size = 4096 if name.startswith('T_EdenLoam_') else 2048
        if name.startswith('T_EdenCattail_'):
            size = 1024
        if name in ('T_EdenHeartwood_N', 'T_EdenHeartwood_Age'):
            size = 4096
        # 冷载异步编译期间，渲染用的资源可能仍是占位纹理。这里核对当前平台实际构建的最高级。
        built = tex.blueprint_get_built_texture_size()
        width, height = (4096, 512) if name == 'T_EdenTreeline' else (size, size)
        need(built.x == width and built.y == height,
             f'{path} 纹理期望 {width}×{height}，实际 {built.x}×{built.y}')
        srgb = compression == TC.TC_DEFAULT
        if fresh:
            tex.set_editor_properties(dict(compression_settings=compression, srgb=srgb))
            save(tex)
        need(tex.get_editor_property('compression_settings') == compression
             and tex.get_editor_property('srgb') == srgb, path + ' 压缩格式或色彩空间不符')
        need(not tex.get_editor_property('never_stream')
             and tex.get_editor_property('mip_gen_settings') != ue.TextureMipGenSettings.TMGS_NO_MIPMAPS,
             path + ' 未启用纹理分级或流送')
        result[name] = tex
    return result


# R 为泥砾、G 为落花、B 为草、A 为岸边湿度。不同扫描的高度零点不同，先相对中值对齐。
BLEND = """
float2 p = WorldPos.xy * .01;
float2 flow = float2(sin(.77*p.y+.19*p.x), cos(.65*p.x-.13*p.y));
float wash = sin(dot(float2(.18,.33),p+flow*2.1)) * cos(dot(float2(.39,-.15),p));
float4 h = float4(LoamARH.b, ShingleARH.b, PetalsARH.b, SodARH.b);
h = clamp((h - float4(.38,.48,.545,.365)) * float4(3.1,1.8,3.6,1.87), -.6, .6);
float wet = saturate(Shore * Moisture);
// 踏石之间保留一线暖色细土。平地上让贴地苔草贯通，池岸依旧露出湿砾。
float road = (1.-smoothstep(.6,1.86,abs(p.y-1.6*sin(.144*p.x))+.18*wash))*(1.-smoothstep(17.,27.,p.x));
float glade = (1.-road)*(1.-smoothstep(.06,.92,wet));
float rubble = smoothstep(.29,.72, Zones.r + .38*(h.y-h.x) + .08*wash) * (1.-.87*glade);
float debris = smoothstep(.32,.74, Zones.g + .39*(h.z-h.x) - .34*rubble);
float turf = smoothstep(.28,.71, Zones.b + CoverBias + .42*(h.w-h.x) - .13*rubble);
turf = lerp(turf, .93 + .035*wash, glade*.56);
float4 w = float4((1.-rubble)*(1.-debris),rubble*(1.-debris),debris,0.) * (1.-turf);
w.w = turf;

// 同一组权重驱动各通道。水沿凹处加深，在凸起的砾石顶部保留干燥的粗糙面。
float damp = saturate(wet*(1.07-.67*dot(h,w)) + .06*rubble);
float shade = .93+.14*wash+.09*flow.x;
float3 earth = LoamBC*float3(1.62,1.43,1.1)+float3(.043,.032,.016)*road;
float3 gravel = ShingleBC*float3(1.95,1.59,1.36);
float3 petals = PetalsBC*float3(1.27,1.2,1.35);
float3 meadow = SodBC*float3(.68,1.05,.74);
meadow = lerp(meadow, float3(.09,.23,.132), .44);
meadow *= lerp(float3(.65,.93,1.18),float3(1.47,1.16,.76),.5+.5*wash);
float3 colour = earth*w.x + gravel*w.y + petals*w.z + meadow*w.w;
colour = lerp(colour, earth, .14*(w.z+w.y));
// 水线附近的浅色冲积物能透过湿土露出来，保留原扫描的细碎明暗。
float silt = wet * smoothstep(.025,.16,-WorldPos.z*.01+.034*h.y+.023*wash);
colour *= shade * Tone * lerp(float3(1.,1.,1.), float3(.52,.59,.72), damp);
colour = lerp(colour, gravel * float3(.94,1.21,1.29), silt*.64);

// 各层切线方向先转回草地的统一轴，再叠加斜率。远景由纹理 mip 和像素覆盖共同衰减。
float2 slope = $NORMALS;
float footprint = max(length(ddx(p)),length(ddy(p)));
float nearField = 1.-smoothstep(3.5,18.,length(Eye-WorldPos)*.01);
float fade = (1.-smoothstep(.026,.21,footprint))*(.48+.64*nearField);
SurfaceNormal = normalize(float3(slope*Relief*fade*(1.-.58*glade),1.));
float ao = dot(float4(LoamARH.r,ShingleARH.r,PetalsARH.r,SodARH.r),w);
Cavity = lerp(1.,ao,.91);
float rough = dot(float4(LoamARH.g,ShingleARH.g,PetalsARH.g,SodARH.g),w);
SurfaceRoughness = clamp(rough*(1.-.34*damp)+.08*(1.-fade),lerp(.68,.28,wet),.98);
SpecularLevel = lerp(.075,.37,wet);
// 干地补天光。湿岸沿水位叠一层偏青的漫反射补色，用扫描高度分开砾石和泥缝。
GrassBounce = colour * float3(.82,1.,.92) * (GladeFill * glade * Cavity * (.6+.4*turf));
float bank = wet * (1.-road) * smoothstep(-.33,-.12,WorldPos.z*.01) * (1.-smoothstep(.03,.18,WorldPos.z*.01));
float mineral = smoothstep(-.51,.49,h.y+.2*wash);
float3 shoreTint = lerp(float3(.041,.068,.052),float3(.121,.145,.109),mineral);
GrassBounce += (colour*.56+shoreTint) * (ShoreFill*bank*Cavity*(.64+.45*ao));
return colour;
"""


def connect_soil(material, textures, expr, link, apply):
    """把分层地表接入 Default Lit。高度只用于混合，不改变网格及碰撞。"""
    def parameter(name, group, value, low, high, x, y):
        return expr(ue.MaterialExpressionScalarParameter, x, y, parameter_name=name, group=group,
                    default_value=value, slider_min=low, slider_max=high)

    def custom(label, x, y, code, inputs, output_type, extra=()):
        slots = []
        for name in inputs:
            slot = ue.CustomInput()
            slot.set_editor_property('input_name', name)
            slots.append(slot)
        outputs = []
        for name, kind in extra:
            slot = ue.CustomOutput()
            slot.set_editor_properties(dict(output_name=name, output_type=kind))
            outputs.append(slot)
        node = expr(ue.MaterialExpressionCustom, x, y, description=label, code=code, inputs=slots,
                    output_type=output_type, additional_outputs=outputs)
        for name, (src, pin) in inputs.items():
            link(src, node, name, pin)
        return node

    def sample(name, group, sampler, uv, x, y):
        node = expr(ue.MaterialExpressionTextureSampleParameter2D, x, y, texture=textures[name],
                    parameter_name=name, group=group, sampler_type=sampler,
                    sampler_source=ue.SamplerSourceMode.SSM_WRAP_WORLD_GROUP_SETTINGS)
        link(uv, node, 'UVs')
        return node

    # 给每一组参数保留独立的编辑空间，三张图共享同一个 UV 输出。
    world = expr(ue.MaterialExpressionWorldPosition, -2480, 0)
    fields = {'WorldPos': (world, ''), 'Eye': (expr(ue.MaterialExpressionCameraPositionWS, -2480, 220), '')}
    zone_uv = custom('整张地表 · 256 米', -1740, -1480, 'return (Pos.xy*.01+float2(64.,128.))/256.;',
                     {'Pos': (world, '')}, CM.CMOT_FLOAT2)
    distribution = sample('T_EdenSoilRegions', '00 地表分区', ST.SAMPLERTYPE_MASKS, zone_uv, -1120, -1500)
    fields.update(Zones=(distribution, 'RGB'), Shore=(distribution, 'A'))
    normals = []
    for i, (key, group, size, (c, s)) in enumerate(LAYERS):
        y = i * 900 - 1180
        meter = parameter(key + 'Meters', group, size, .5, 12., -2120, y + 300)
        code = f"""float2 p=Pos.xy*.01;
p+=.14*float2(sin(p.y*.83+p.x*.31),cos(p.x*.74-p.y*.42));
return mul(float2x2({c},{-s},{s},{c}),p)/max(.1,Meters);"""
        uv = custom(group + ' · 世界投影', -1700, y + 220, code,
                    {'Pos': (world, ''), 'Meters': (meter, '')}, CM.CMOT_FLOAT2)
        for j, (suffix, (_, sampler)) in enumerate(CHANNELS.items()):
            node = sample(f'T_Eden{key}_{suffix}', group, sampler, uv, -1120, y + j * 283)
            fields[key + suffix] = (node, 'RGB')
        normals.append(f'mul(float2x2({c},{s},{-s},{c}),{key}N.xy) * w.{"xyzw"[i]}')

    for i, (name, value, lo, hi) in enumerate((
        ('CoverBias', 0., -.45, .45), ('Moisture', 1., 0., 1.5),
        ('Tone', 1.16, .3, 2.), ('Relief', .93, 0., 2.), ('GladeFill', .172, 0., .4),
        ('ShoreFill', .178, 0., .4),
    )):
        fields[name] = (parameter(name, '00 地表分区', value, lo, hi, -785, 1280 + i * 165), '')
    blend = custom('按高度混合泥土、碎石、落瓣和低草', -410, -100, BLEND.replace('$NORMALS', ' +\n    '.join(normals)),
                   fields, CM.CMOT_FLOAT3, [('SurfaceNormal', CM.CMOT_FLOAT3),
                   ('SurfaceRoughness', CM.CMOT_FLOAT1), ('Cavity', CM.CMOT_FLOAT1),
                   ('SpecularLevel', CM.CMOT_FLOAT1), ('GrassBounce', CM.CMOT_FLOAT3)])
    apply(blend, MP.MP_BASE_COLOR)
    apply(blend, MP.MP_NORMAL, 'SurfaceNormal')
    apply(blend, MP.MP_ROUGHNESS, 'SurfaceRoughness')
    apply(blend, MP.MP_AMBIENT_OCCLUSION, 'Cavity')
    apply(blend, MP.MP_SPECULAR, 'SpecularLevel')
    apply(blend, MP.MP_EMISSIVE_COLOR, 'GrassBounce')
    errors = ED.recompile_material(material)
    if errors:
        raise RuntimeError(material.get_name() + ' ' + str(errors))
