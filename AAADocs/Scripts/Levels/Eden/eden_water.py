"""@file eden_water.py
@brief 星庭三池共用的单层水材质。以真实水下场景做透射，以星庭烘焙的湖岸和夜空补足画面外的反射。
"""

import unreal as ue

from eden_breeze import PARAMETERS, collection
from eden_pad_occlusion import UV
from eden_pond_contact import POINTS, ripple_collection

ED = ue.MaterialEditingLibrary
MP = ue.MaterialProperty
CM = ue.CustomMaterialOutputType

# 世界坐标下的有限波列。点波扰动倒影，连续入水点之间的斜浪沿路径向外推进。
RIPPLES = """
float pixelCM = length(fwidth(Pos.xy));
float fresh = Clock - Impact.b;
[branch] if (fresh < -.04 || fresh >= .89 || Gain <= 0.)
    return float3(0.,0.,0.);
float fade = (1.-smoothstep(970.,2350.,length(Eye-Pos))) * (1.-smoothstep(2.,8.,pixelCM));
float3 result = 0.;
float2 local = Pos.xy - Impact.xy;
[branch] if (fade > 0. && dot(local,local) < 1400.*1400.)
{
    float4 samples[5] = {Impact, Trail1, Trail2, Trail3, Trail4};
    float2 chop = sin(Pos.xy*float2(.124,.16)+Pos.yx*.069+float2(1.3,-2.1)*Clock);
    float grain = .5+.5*sin(dot(Pos.xy,float2(.37,-.21))+chop.x*2.3+Clock*.82);
    float froth = smoothstep(-.58,.98,chop.y+chop.x*.47+grain*.52);
    [unroll] for(int i=0;i<5;++i)
    {
        float4 pulseSample = samples[i];
        float age = Clock - pulseSample.b;
        float2 d = Pos.xy - pulseSample.xy;
        float r2 = dot(d,d);
        [branch] if (age >= 0. && age < .89 && r2 < 182.*182.)
        {
            float r = sqrt(r2);
            float2 outward = d / max(4.,r);
            float life = smoothstep(.0,.043,age)*(1.-smoothstep(.13,.89,age));
            float radius = 9.+age*(168.-41.*age);
            float x = (r-radius+dot(chop,outward)*(1.7+age*1.92))/(1.+age*.63);
            float crest = exp2(-.071*x*x);
            float shoulder = exp2(-.023*(x+11.)*(x+11.));
            float back = exp2(-.019*(x+22.)*(x+22.));
            float pulse = life*pulseSample.a*(.69+.24*chop.x);
            float slope = .041*x*crest - .013*(x+11.)*shoulder + .006*(x+22.)*back;
            result.xy += pulse*outward*slope;
            // 只让朝向亮部的短弧显色，其余波纹由法线驱动，随背景变色。
            float glint = smoothstep(.08,.94,dot(outward,float2(.77,-.64))+.39*chop.y);
            result.z += pulse*glint*froth*(.21*crest+.05*shoulder);
        }
        // 对相邻采样点的水龄做插值，不连接传送、长时间停步或换人的两端。
        float4 older = samples[min(i+1,4)];
        float2 stepVec = older.xy - pulseSample.xy;
        float step2 = dot(stepVec, stepVec);
        [branch] if (step2 > 1. && step2 < 320.*320. && pulseSample.b-older.b < .39 &&
                     r2 < 402.*402. && age >= 0. && age < .82)
        {
            float t = dot(d,stepVec)/step2;
            float a = age + saturate(t)*(pulseSample.b-older.b);
            float2 side = float2(-stepVec.y,stepVec.x)*rsqrt(step2);
            float crossD = dot(d,side);
            float waveD = abs(crossD) - (13.+a*(151.-46.*a)) + 2.7*chop.x + 1.6*chop.y;
            float envelope = smoothstep(-.08,.04,t)*(1.-smoothstep(.92,1.08,t));
            float wakeLife = envelope*(1.-smoothstep(.12,.82,a))*lerp(pulseSample.a,older.a,saturate(t));
            float foremost = exp2(-.031*waveD*waveD);
            float secondary = exp2(-.027*(waveD+13.)*(waveD+13.));
            result.xy += wakeLife*side*sign(crossD)*(.037*waveD*foremost - .019*(waveD+13.)*secondary);
            result.z += wakeLife*(.12+.73*froth)*(.65*foremost+.18*secondary);
        }
    }
    // 紧贴腿部的短波随移动速度增强，角色停稳或上岸后只保留已经发出的波。
    float2 tail = Wake.xy - Footprint.xy;
    float lag = length(tail);
    float2 axis = tail / max(1.,lag);
    float2 q = Pos.xy - Footprint.xy;
    float immersion = 1.-smoothstep(82.,88.,Footprint.z-Pos.z);
    float skim = smoothstep(7.,61.,lag)*(1.-smoothstep(202.,270.,lag))*immersion;
    float along = dot(q,axis);
    float2 side = float2(-axis.y,axis.x);
    float across = dot(q,side);
    float span = 14.+.23*along;
    float b = abs(across)-span+chop.y*3.2;
    float trail = skim*smoothstep(-24.,6.,along)*(1.-smoothstep(15.,156.,along));
    float ridge = trail*exp2(-.012*b*b);
    float center = trail*exp2(-.0016*across*across);
    result.xy += ridge*(.019*b)*(side*sign(across)-.28*axis) + center*.071*chop;
    result.z += ridge*(.19+.86*grain)+center*froth*(.19+.58*grain);
}
return result*(fade*Gain);
"""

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
return normalize(float3(grad*WaveStrength*patches+Ripple.xy,1.));
"""

# 底色缩放进入 Single Layer Water 的 ColorScaleBehindWater，仅对透过水面看到的水底生效。
# 用屏幕深度差把视线延伸到池底，世界空间寻址。8×8 帧逐格采样，避免整张图集插值串帧。
BED = """
float3 view = Eye - Pos;
float3 through = view * (Thickness / max(1.,SurfaceZ));
float2 floorCM = Pos.xy - through.xy;
float rangeM = length(view)*.01;
float depth = smoothstep(1.6,14.,through.z);
float weight = depth * (1.-smoothstep(4., max(4.1,FocusDistance), rangeM));
float scaleCM = max(1.,CellScale);
float pixel = length(fwidth(floorCM)) * (240. / scaleCM);
weight *= 1.-smoothstep(1.8,5.5,pixel);
float3 shade = lerp(1.,float3(.25,.34,.44), Cover);
float3 bed = float3(.79,1.46,1.68);
[branch] if (weight > .001 && FocusGain > 0.)
{
    // 两组斜向长波改变局部间距，减弱五米外相同亮纹的重复。
    float2 q = floorCM*.01;
    float2 warp = sin(q.yx*1.27 + float2(.47,-.53)*q + float2(.37,-.45)*Clock);
    float spread = .78 + .22*cos(dot(q,float2(1.73,-.79))+.61*Clock);
    float2 tile = (8.+240.*frac((floorCM+warp*9.)/scaleCM))/256.;
    float cursor = frac(Clock*(20./64.))*64.;
    float a = floor(cursor);
    float b = a+1. < 64. ? a+1. : 0.;
    float2 uv0 = (float2(fmod(a,8.),floor(a*.125)) + tile)*.125;
    float2 uv1 = (float2(fmod(b,8.),floor(b*.125)) + tile)*.125;
    // 每侧八像素周期护边，只在护边仍覆盖过滤足迹的范围采样。
    float mip = clamp(log2(max(1.,pixel)),0.,2.);
    float startLight = Texture2DSampleLevel(Caustic,CausticSampler,uv0,mip).r;
    float endLight = Texture2DSampleLevel(Caustic,CausticSampler,uv1,mip).r;
    float flux = lerp(startLight,endLight,frac(cursor));
    bed += float3(2.8,4.58,4.85)*FocusGain*weight*flux*spread;
}
return bed*shade;
"""

# 水面特写收敛方向光高光。低视角与中远景保留原有树影，不影响其他场景或全局反射。
NEAR_GLARE = """
float3 view = Eye-Pos;
float distanceCm = max(1.,length(view));
return Strength*(1.-smoothstep(460.,1150.,distanceCm))*smoothstep(.11,.31,view.z/distanceCm);
"""

# 林带处于战区外侧。按最远树梢投影的水平距离平滑限定近岸合成，不改池心与低视角的镜面反射。
CANOPY_WEIGHT = """
float2 q = Pos.xy*.01-float2(62.,0.);
float reach = max(length(q),length(q+float2(46.,-23.4)));
float band = smoothstep(94.,105.,reach);
return saturate(Gain)*NearView*band;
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
// 以水深等值线生成贴岸的细浪，泥线本身保留透色。短波只在朝光的一侧连成弧。
float width = max(.19,min(1.6,fwidth(contact)));
float2 curl = sin(xy*float2(14.7,19.1)+xy.yx*float2(-6.1,7.4)+float2(.61,-.88)*t+sway);
float sheet = contact - 1.65 - .78*sway - .52*curl.x - .28*curl.y;
float bead = smoothstep(-.5,1.2,curl.x+.69*curl.y+.53*sway);
float margin = (1.-smoothstep(.05,.76+width,abs(sheet)))*smoothstep(.15,1.3,contact);
float trace = cos(sheet*1.43+t*1.93+.62*curl.y);
float flecks = smoothstep(.8,1.,trace)*smoothstep(2.4,4.6,contact)*(1.-smoothstep(5.,11.,contact));
float foam = (.54*margin+.14*flecks)*bead*smoothstep(-.35,1.1,sway+.35*curl.y);
foam *= EdgeGain*(1.-smoothstep(7.,19.,rangeM))*(1.-.68*Cover);
// T_EdenShore 各行在离地 6.5 厘米的池心烘焙。按池心到古树的距离投影，避免树冠跟着近岸漂移。
struct PondProjection
{
    float2 Project(float3 pt, float3 direction, float2 center, float row)
    {
        float3 offset = pt-float3(center,.065);
        float2 tree = float2(126.,2.)-center;
        float b = dot(offset,direction);
        float hit = sqrt(max(0.,b*b+dot(tree,tree)-dot(offset,offset)))-b;
        float3 local = normalize(offset+direction*hit);
        float azimuth = .5+atan2(local.y,local.x)/6.283185;
        float height = clamp(asin(saturate(local.z))*.63662,.008,.984);
        return float2(azimuth,(row+height)*.25);
    }
};
PondProjection probe;
float2 center = p.y>0. ? float2(68.,72.) : (p.x>89. ? float2(119.,-60.) : float2(32.,-68.));
float row = p.y>0. ? 1. : (p.x>89. ? 2. : 0.);
float2 probeUV = probe.Project(p,ray,center,row);
float4 shore = Texture2DSampleLevel(Shore,ShoreSampler,probeUV,.65);
// 南侧两片池网格在 87 至 90 米间相交，两行分别采样后过渡，禁止在图集行之间插值。
[branch] if (p.y<0. && abs(p.x-89.)<5.)
{
    float2 otherCenter = p.x>89. ? float2(32.,-68.) : float2(119.,-60.);
    float2 neighborUV = probe.Project(p,ray,otherCenter,2.-row);
    float4 neighbor = Texture2DSampleLevel(Shore,ShoreSampler,neighborUV,.65);
    float mixValue = smoothstep(84.,94.,p.x);
    shore = lerp(shore,neighbor,p.x>89. ? 1.-mixValue : mixValue);
}
float2 uv = float2(.5+atan2(ray.y,ray.x)/6.283185,.5-asin(clamp(ray.z,-1.,1.))/3.1415927);
float3 sky = Texture2DSampleLevel(SkyMap,SkyMapSampler,uv,1.65).rgb;
sky += Texture2DSampleLevel(Stars,StarsSampler,uv,1.45).rgb*1.37;
float3 lunar = normalize(float3(.8219,-.4927,.286));
float halo = pow(saturate(dot(ray,lunar)),152.);
float3 haze = float3(.062,.091,.216)*(1.-smoothstep(.0,.42,ray.z));
// 按烘焙图本身的色差区分暖色木纹、冷绿树冠与中性的远山，保留掠射角的轮廓。
float leaf = smoothstep(.01,.104,shore.g-shore.r);
float bark = smoothstep(.004,.05,shore.r-shore.g);
float3 bankLight = shore.rgb*(float3(.42,.54,.7)+leaf*float3(.12,.93,.31)+bark*float3(1.92,.81,.19));
float3 reflection = lerp(sky*float3(.96,.91,1.1)+haze+halo*float3(.26,.31,.42),bankLight,shore.a);
// 四排树影来自庭园 PCG 的实际树位。反射射线和同心圆柱求交，行走时近岸与远岸有不同视差。
// 视线离开林带高度后不再读取。覆盖率和颜色以预乘形式由远至近合成。
float2 baseXY = p.xy-float2(62.,0.);
float invLength = rsqrt(max(.0001,dot(ray.xy,ray.xy)));
float2 viewXY = ray.xy*invLength;
float rise = max(.0,ray.z)*invLength;
float parallel = dot(viewXY,baseXY);
float lateral2 = dot(baseXY,baseXY)-parallel*parallel;
// 林带在古树外侧。保留近处树冠和暖色树干对远山与针叶林的遮挡。
float canopy = 1.-saturate(leaf+bark)*shore.a;
[branch] if (TreeGain > 0. && canopy > .01 && rise*max(.0,99.-length(baseXY)) < 22.)
{
    [unroll] for (int band = 3; band >= 0; --band)
    {
        float radius = 99.+(band+.5)*8.25;
        float run = sqrt(max(.0,radius*radius-lateral2))-parallel;
        float z = p.z+rise*run;
        [branch] if (run>0. && z<21.6 && lateral2 < radius*radius)
        {
            float2 column = baseXY+viewXY*run;
            float2 atlas = float2(.5+atan2(column.y,column.x)*.15915494,(band+(23.-z)/26.)*.25);
            float3 fir = Texture2DSampleLevel(Trees,TreesSampler,atlas,.56+saturate(run*.008)).rgb;
            float3 shade = float3(.006,.018,.028)*fir.g+float3(.009,.024,.046)*fir.r
                         + float3(.019,.069,.079)*fir.b;
            float distant = smoothstep(41.,186.,run);
            shade += float3(.042,.058,.111)*distant*fir.g;
            float blend = canopy*TreeGain*(1.-.21*distant)*smoothstep(.1,2.,run);
            reflection += (shade-reflection*fir.g)*blend;
        }
    }
}
float3 tint = lerp(float3(.001,.019,.061),float3(.003,.156,.136),Shallows);
// 浪尖只有一小片朝向天光时才闪亮，细波经过像素滤波后自然退去。
float skySide = saturate(.48*ray.x-.47*ray.y+.5);
float slope = dot(Wave.xy,float2(.746,-.666));
float stroke = smoothstep(.018,.047,slope)*smoothstep(-.3,1.37,sway);
float silver = stroke*stroke*(.14+.86*skySide)*smoothstep(.0,.45,layer);
float3 gleam = float3(.48,.87,1.)*silver;
// 近处植物压住水面，距离来自实机落位图。风与来波把边缘亮弧打散，离开岸边渐隐。
float3 rim = 0.;
[branch] if (Footprints.r > .035 && rangeM < 13. && RimGain > .0)
{
    float gap = (.75-Footprints.r)*.72;
    float phase = 1.6*sway+.7*curl.y+dot(xy,float2(4.6,2.9))-1.3*t;
    float drift = .008*curl.x+.005*sin(phase)+dot(Wave.xy,float2(.25,.18));
    float edge = gap - drift;
    float crest = 1.-smoothstep(.001,.016,abs(edge-.029));
    float echo = 1.-smoothstep(.001,.025,abs(edge-.105-.018*cos(phase)));
    float lit = smoothstep(.14,1.06,cos(phase)+.4*curl.x-.34*curl.y);
    float fade = (1.-smoothstep(4.5,13.,rangeM))*smoothstep(.3,5.5,contact);
    rim = float3(.095,.225,.24)*RimGain*fade*(.04+.96*lit)*(.68*crest+.21*echo*lit);
}
float3 bank = float3(.29,.59,.57)*foam;
float3 crestLight = float3(.34,.82,.96)*Ripple.z*smoothstep(0.,.095,layer);
// 掠射角以环境光为主，降低这部分额外水色，保留俯看时的池底透射和焦散。
float3 transmitted = tint*layer*(1.-.79*fresnel) + reflection*(.08+.83*fresnel)*MirrorGain;
// 以近模的针叶覆盖和月光半影近似水下的散射。地面透射、人物遮挡与原生高光仍由水体通道计算。
[branch] if (Soft > .001)
{
    // 浮叶图上下分池，林带 A 通道左右分池。护边防止在低级 mip 把另一个池的透光读进来。
    float north = step(0.,Pos.y);
    float2 lightUV = float2(.5*(PondUV.x+north), PondUV.y*2.-north);
    float2 drift = clamp(Wave.xy*float2(.00072,.0048),-.002,.002);
    float visibility = Texture2DSampleLevel(Trees,TreesSampler,lightUV+drift,0.).a;
    float3 extinction = max(Absorb+Scatter,.00001);
    float3 volume = Scatter*(1.-exp(-extinction*max(0.,Thickness)))/extinction;
    float3 skyFill = float3(.028,.043,.068);
    float3 shaft = visibility*float3(.28,.355,.42)*(.95+1.2*slope);
    transmitted += Soft*volume*(skyFill+shaft);
}
return crestLight + bank + rim + (gleam+transmitted)*lerp(1.,float3(.24,.34,.42),Cover);
"""


def connect_water(mat, volume, sky, stars, shore, pad_shade, trees, caustic, expr, link, apply):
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
    movement = dict(common)
    for mpc, names, start in ((ripple_collection(), POINTS, -1890), (collection(), PARAMETERS, -640)):
        for i, name in enumerate(names):
            movement[name] = expr(ue.MaterialExpressionCollectionParameter, -3870, start + i*214,
                                  collection=mpc, parameter_name=name)
    movement["Gain"] = scalar("ContactGain", "04 涉水", 1., 2., -1900)
    ripple = custom("涉水 · 五处波源与近身水脊", RIPPLES, movement, -2440, -1350)
    wave = custom("风场与分级细波", NORMAL, dict(
        **common, Ripple=ripple, WindSpeed=scalar("WindSpeed", "01 风与反射", 1., 3., 110),
        WaveStrength=scalar("WaveStrength", "01 风与反射", 1.06, 3., 310)), -1420, -180)
    apply(wave, MP.MP_NORMAL)
    close = custom("近处俯视高光衰减", NEAR_GLARE, dict(
        Eye=common["Eye"], Pos=common["Pos"], Strength=scalar("NearGlareControl", "01 风与反射", 1., 1., 2360)),
        -1870, 310, CM.CMOT_FLOAT1)
    gloss = scalar("Roughness", "01 风与反射", .178, .65, 510)
    apply(custom("近景高光展宽", "return lerp(Base, max(Base,.64), Fade);", dict(Base=gloss, Fade=close),
                 -1320, 420, CM.CMOT_FLOAT1), MP.MP_ROUGHNESS)
    apply(scalar("RefractionOffset", "02 透射与水色", 1.11, 1.5, 710), MP.MP_REFRACTION)
    apply(scalar("SurfaceOpacity", "02 透射与水色", .058, 1., 910), MP.MP_OPACITY)
    soft = custom("近岸林带投影范围", CANOPY_WEIGHT, dict(
        Pos=common["Pos"], NearView=close, Gain=scalar("CanopyFilter", "01 风与反射", 1., 1., 2540)),
        -1340, 180, CM.CMOT_FLOAT1)
    apply(custom("保留掠射光", "return lerp(.155,.024,Fade)*(1.-.91*Soft);", dict(Fade=close, Soft=soft),
                 -870, -420, CM.CMOT_FLOAT1), MP.MP_SPECULAR)
    apply(expr(ue.MaterialExpressionConstant3Vector, -320, -580,
               constant=ue.LinearColor(.012, .105, .136, 1.)), MP.MP_BASE_COLOR)
    profile = custom("池岸到深水的浓度", "return saturate((Slope.y-.026)/.264);",
                     dict(Slope=expr(ue.MaterialExpressionTextureCoordinate, -2700, 1170, coordinate_index=1)),
                     -2100, 1170, CM.CMOT_FLOAT1)
    surface_z = expr(ue.MaterialExpressionPixelDepth, -2260, -685)
    depth = custom("实际水下光程（厘米）", "return max(0.,Bottom-SurfaceZ);", dict(
        Bottom=expr(ue.MaterialExpressionSceneDepthWithoutWater, -2260, -570),
        SurfaceZ=surface_z), -1580, -605, CM.CMOT_FLOAT1)
    # 同一份线性遮光值驱动倒影和水下透光。先于最短的浮叶剔除距离消隐。
    coords = custom("南北池分区", UV, dict(Pos=common["Pos"]), -2240, -2390, CM.CMOT_FLOAT2)
    mask = expr(ue.MaterialExpressionTextureSample, -1800, -2400, texture=pad_shade,
                sampler_type=ue.MaterialSamplerType.SAMPLERTYPE_LINEAR_GRAYSCALE)
    link(coords, mask, "UVs")
    cover = custom("浮叶与香蒲下方的柔和遮光",
                   "return smoothstep(.5,.8611,Shade.r)*(1.-smoothstep(1350.,3050.,length(Eye-Pos)));",
                   dict(Shade=mask, Eye=common["Eye"], Pos=common["Pos"]), -1400, -2340, CM.CMOT_FLOAT1)
    absorb = custom("深浅分区 · 每厘米吸收率", "return Attenuation.rgb*lerp(1.67,.29,Shallows);",
                    dict(Shallows=profile, Attenuation=expr(
                        ue.MaterialExpressionVectorParameter, -1980, 1440, parameter_name="Absorption",
                        group="02 透射与水色", default_value=ue.LinearColor(.043, .012, .008, 1.))),
                    -1180, 1340)
    scatter = expr(ue.MaterialExpressionVectorParameter, -1160, 970, parameter_name="Scattering",
                   group="02 透射与水色", default_value=ue.LinearColor(.0012, .0041, .0077, 1.))
    glow = custom("夜空倒影与接触水线", SURFACE, dict(
        Soft=soft, PondUV=coords, Absorb=absorb, Scatter=scatter,
        **common, Wave=wave, Ripple=ripple, Thickness=depth, Shallows=profile, Cover=cover,
        Footprints=mask, RimGain=scalar("PlantRimGain", "03 浅滩", 1., 2., 2170),
        MirrorGain=scalar("MirrorGain", "01 风与反射", 1., 3., 1370),
        EdgeGain=scalar("EdgeGain", "03 浅滩", 1.06, 2., 1570),
        TreeGain=scalar("TreelineGain", "01 风与反射", .92, 1., 1990),
        Trees=expr(ue.MaterialExpressionTextureObject, -1850, -2060, texture=trees,
                   sampler_type=ue.MaterialSamplerType.SAMPLERTYPE_MASKS),
        Shore=expr(ue.MaterialExpressionTextureObject, -1850, -1070, texture=shore),
        SkyMap=expr(ue.MaterialExpressionTextureObject, -1850, -1420, texture=sky),
        Stars=expr(ue.MaterialExpressionTextureObject, -1850, -1770, texture=stars)), -910, -990)
    apply(glow, MP.MP_EMISSIVE_COLOR)
    bed = custom("池底焦散 · 64 帧折射光强", BED, dict(
        **common, SurfaceZ=surface_z, Thickness=depth, Cover=cover,
        Caustic=expr(ue.MaterialExpressionTextureObject, -1960, 1850, texture=caustic,
                     sampler_type=ue.MaterialSamplerType.SAMPLERTYPE_LINEAR_GRAYSCALE),
        CellScale=scalar("CausticsScaleCM", "03 浅滩", 550., 1200., 2730),
        FocusDistance=scalar("FocusDistance", "03 浅滩", 19., 45., 1770),
        FocusGain=scalar("FocusGain", "03 浅滩", 8., 12., 1970)), -1260, 1760)
    # 近岸散射转交树冠透光图的部分同时计入吸收项，使两项之和及池底透射距离保持不变。
    direct = custom("保留实时散射", "return Scatter*(1.-.94*Soft);",
                    dict(Scatter=scatter, Soft=soft), -560, 970)
    extinction = custom("保持原光程衰减", "return Absorb+Scatter*.94*Soft;",
                        dict(Absorb=absorb, Scatter=scatter, Soft=soft), -560, 1340)
    phase = scalar("PhaseG", "02 透射与水色", .15, 1., 2180)
    pins = ED.get_material_expression_input_names(volume)
    values = (direct, extinction, phase, bed)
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
    for pin in (MP.MP_ROUGHNESS, MP.MP_SPECULAR):
        inputs = ED.get_inputs_for_material_expression(mat, ED.get_material_property_input_node(mat, pin))
        assert any(isinstance(n, ue.MaterialExpressionCustom)
                   and n.get_editor_property("code").replace("\r\n", "\n").strip() == NEAR_GLARE.strip()
                   for n in inputs), pin
    glow = ED.get_material_property_input_node(mat, MP.MP_EMISSIVE_COLOR)
    (ripple,) = [n for n in ED.get_inputs_for_material_expression(mat, glow)
                 if isinstance(n, ue.MaterialExpressionCustom)
                 and n.get_editor_property("code").replace("\r\n", "\n").strip() == RIPPLES.strip()]
    assert ripple in ED.get_inputs_for_material_expression(mat, ED.get_material_property_input_node(mat, MP.MP_NORMAL))
    fields = [n for n in ED.get_inputs_for_material_expression(mat, ripple)
              if isinstance(n, ue.MaterialExpressionCollectionParameter)]
    assert tuple(str(n.get_editor_property("parameter_name")) for n in fields) == (*POINTS, *PARAMETERS)
    (volume,) = [node for node in ED.get_material_expressions(mat)
                 if isinstance(node, ue.MaterialExpressionSingleLayerWaterMaterialOutput)]
    scattering, absorption, phase, bed = ED.get_inputs_for_material_expression(mat, volume)
    assert all((scattering, absorption, phase, bed))
    (soft,) = [n for n in ED.get_inputs_for_material_expression(mat, glow)
               if isinstance(n, ue.MaterialExpressionCustom)
               and n.get_editor_property("code").replace("\r\n", "\n").strip() == CANOPY_WEIGHT.strip()]
    for node in (scattering, absorption, ED.get_material_property_input_node(mat, MP.MP_SPECULAR)):
        assert soft in ED.get_inputs_for_material_expression(mat, node), node
    assert bed.get_editor_property("code").replace("\r\n", "\n").strip() == BED.strip()
    textures = {tex.get_name() for tex in ED.get_material_used_textures(mat)}
    assert textures == {"T_EdenSky", "T_EdenStars", "T_EdenShore", "T_EdenPondShade",
                        "T_EdenTreeline", "T_EdenCaustics"}, textures
    (atlas,) = [n for n in ED.get_inputs_for_material_expression(mat, bed)
                if isinstance(n, ue.MaterialExpressionTextureObject)]
    texture = atlas.get_editor_property("texture")
    assert texture.get_name() == "T_EdenCaustics" and not texture.get_editor_property("srgb")
    assert texture.get_editor_property("compression_settings") == ue.TextureCompressionSettings.TC_GRAYSCALE
    assert not texture.get_editor_property("never_stream")
    assert texture.get_editor_property("mip_gen_settings") != ue.TextureMipGenSettings.TMGS_NO_MIPMAPS
    size = texture.blueprint_get_built_texture_size()
    assert size.x == 2048 and size.y == 2048, size
    (cover,) = [x for x in ED.get_inputs_for_material_expression(mat, glow)
                if isinstance(x, ue.MaterialExpressionCustom) and x in ED.get_inputs_for_material_expression(mat, bed)
                and "Shade.r" in x.get_editor_property("code")]
    (mask,) = [x for x in ED.get_inputs_for_material_expression(mat, cover)
               if isinstance(x, ue.MaterialExpressionTextureSample)]
    assert mask.get_editor_property("texture").get_name() == "T_EdenPondShade"
    assert mask in ED.get_inputs_for_material_expression(mat, glow)
    (coords,) = [x for x in ED.get_inputs_for_material_expression(mat, mask) if x]
    assert coords.get_editor_property("code").replace("\r\n", "\n").strip() == UV.strip()
    ue.log("EDEN_WATER " + mat.get_path_name() + " SingleLayerWater " + str(sorted(textures)))
