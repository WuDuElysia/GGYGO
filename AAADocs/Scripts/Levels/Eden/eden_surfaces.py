"""庭院的局部材质表达式。建图时写入材质，运行时没有文件或 Python 依赖。"""

# 多个风向的毛细波叠加在缓慢的长波之上。根据像素覆盖面积压掉远处的尖亮横线。
WAVE_NORMAL = """
float2 p=Pos.xy*.01;
float2 current=float2(sin(dot(p,float2(.37,.66))+Clock*.39),cos(dot(p,float2(.68,-.22))-Clock*.43));
float2 grad=0.;
float2 d=float2(.879,.477);
float k=2.7;
float amplitude=.012;
[unroll] for(int i=0;i<6;++i){
    float x=dot(p+current*.094,d)*k+Clock*sqrt(k)*.73;
    float footprint=abs(ddx(x))+abs(ddy(x));
    grad+=d*(amplitude*cos(x)*(1.-smoothstep(.50,3.1,footprint)));
    d=mul(float2x2(.363,.932,-.932,.363),d);
    k*=1.86;
    amplitude*=.886;
}
return normalize(float3(grad,1.));
"""

WATER = """
float3 ray=reflect(-normalize(ViewToEye),Ripples);
// 每层倒影以池心为基准，按扩大的岸线椭圆校正近岸视差。
float idx=p.y>0.?1.:(p.x>89.?2.:0.);
float4 pool=idx==1.?float4(68.,72.,54.,21.):(idx==2.?float4(119.,-60.,32.,15.):float4(32.,-68.,50.,20.));
float2 radius=pool.zw*1.34;
float2 a=(p.xy-pool.xy)/radius;
float2 d=ray.xy/radius;
float prod=dot(a,d);
float dist=(-prod+sqrt(max(.0,prod*prod-dot(d,d)*(dot(a,a)-1.))))/max(1e-7,dot(d,d));
float3 localDir=normalize(float3(p.xy-pool.xy+ray.xy*dist,max(.04,ray.z*dist)));
float2 probeUV=float2(.5+atan2(localDir.y,localDir.x)/6.283185,(idx+clamp(asin(saturate(localDir.z))*.63662,.008,.984))*.25);
float4 shore=Texture2DSampleLevel(Shore,ShoreSampler,probeUV,1.1);
float shallow=saturate((col.g-.026)/.264);
float f=pow(1.-saturate(dot(normalize(ViewToEye),Ripples)),3.);
ray.z=max(.003,ray.z)*2.21;
ray=normalize(ray);
float2 uv=float2(.5+atan2(ray.y,ray.x)/6.283185,.5-asin(clamp(ray.z,-1.,1.))/3.1415927);
float3 reflected=Texture2DSample(ReflectedSky,ReflectedSkySampler,uv).rgb;
reflected+=Texture2DSample(ReflectedStars,ReflectedStarsSampler,uv).rgb*1.9;
float sun=pow(saturate(dot(ray,normalize(float3(.8219,-.4927,.286)))),1100.);
float moonDrift=.5+.5*cos(p.x*2.61+p.y*1.9+Seconds*.49+3.*sin(.87*p.x+Seconds*.21));
float3 water=lerp(float3(.009,.055,.134),float3(.022,.29,.274),shallow);
float3 reflection=lerp(reflected*float3(.57,.84,1.08)+float3(.039,.075,.175),shore.rgb*float3(.45,.72,.93),shore.a);
col=lerp(water,reflection,.25+.62*f);
float crest=smoothstep(.96,1.,moonDrift)*smoothstep(.007,.021,Ripples.x);
float glint=crest*smoothstep(-.25,.7,cos(p.y*4.73-p.x*1.96+Seconds*.86));
float rim=smoothstep(.71,.96,shallow)*(.28+.72*moonDrift);
col+=float3(.17,.325,.49)*glint+float3(.061,.182,.157)*rim;
col+=float3(.82,.97,1.)*sun*(1.-shore.a);
"""

# 距离雾负责山谷的近层空气，岩脊的积雪和坡面随自身法线变化。
# 三圈山体沿用插值法线和顶点色。把岸石的裂隙放大到山体尺度，沿两侧岩壁投影。
# 世界空间采样含径向变化，相邻山峰不会因前后重叠而出现相同的积雪边缘。
RIDGE = """
float2 radial = p.xy-float2(62.,0.);
float depth = smoothstep(146.,216.,length(radial));
float3 n = normalize(Parameters.TangentToWorld[2]);
float3 inward = normalize(float3(-radial,90.));
n *= dot(n,inward)<0. ? -1. : 1.;
float blend = smoothstep(.34,.87,abs(inward.x));
float2 faceX = float2(.015*p.y+.007*p.x-.006*p.z,-.011*p.z+.003*p.y+.004*p.x);
float2 faceY = float2(.016*p.x-.009*p.y+.004*p.z,-.012*p.z-.004*p.x+.003*p.y);
float3 pigment = lerp(Texture2DSample(Cliff,CliffSampler,faceY).rgb,
                      Texture2DSample(Cliff,CliffSampler,faceX).rgb,blend);
float2 bevel = lerp(Texture2DSample(Fracture,FractureSampler,faceY).rg,
                    Texture2DSample(Fracture,FractureSampler,faceX).rg,blend)*2.-1.;
float seam = saturate((.164-dot(pigment,float3(.28,.62,.10)))*8.7);
float rise = clamp(bevel.x*1.1-bevel.y*2.3,-.55,.55);
float3 moon = float3(.72,-.48,.50);
float lit = smoothstep(-.38,.89,dot(n,moon)+rise*.62);
float shade = saturate(col.b*1.15+.43*lit-.25*seam+.12*rise);
float3 night = lerp(float3(.016,.025,.071),float3(.063,.082,.160),shade);
float3 faces = lerp(float3(.040,.051,.126),float3(.123,.166,.266),shade);
float3 rockColor=lerp(night,faces,depth)*(.90+.26*rise+.21*lit-.14*seam);
float snowLine = p.z+8.*n.z+11.*rise-15.*seam;
float cap = smoothstep(24.,46.,snowLine)*smoothstep(.24,.97,n.z+rise+.21*col.b-.26*seam);
float3 snowColor = lerp(float3(.103,.144,.241),float3(.263,.316,.442),lit);
rockColor=lerp(rockColor,snowColor,cap*(.45+.47*shade));
float floorMist = 1.-smoothstep(-1.,22.+depth*11.,p.z+1.6*rise);
float3 haze = lerp(float3(.092,.128,.227),float3(.189,.211,.333),depth);
col=lerp(rockColor,haze,.07+.16*depth+.47*floorMist);
"""

ROSETTE = """
col *= max(.25,1.+.89*Etch.g-.16*Etch.r);
col += float3(.116,.194,.057)*Etch.r+float3(.15,.18,.066)*Etch.b;
"""

CLOUDS = """
float2 uv=p.xy*.34;
float turbulence=0.;
float scale=.51;
[unroll] for(int j=0;j<4;j++){
    float2 q=uv+float2(.045,-.012)*Seconds;
    float2 fracUV=frac(q);
    fracUV=fracUV*fracUV*(3.-2.*fracUV);
    float s=dot(floor(q),float2(1.,61.));
    float4 rn=frac(sin(s+float4(0.,1.,61.,62.))*3764.125);
    turbulence+=scale*lerp(lerp(rn.x,rn.y,fracUV.x),lerp(rn.z,rn.w,fracUV.x),fracUV.y);
    uv=1.98*mul(float2x2(.77,.638,-.638,.77),uv);
    scale*=.52;
}
float facing=clamp(dot(normalize(CloudNormal),normalize(float3(.6,-.5,.5))),-1.,1.);
float moisture=saturate(.14+.72*turbulence+.18*facing+.047*(p.z-86.));
col=lerp(float3(.119,.116,.32),col,moisture);
col+=float3(1.,.73,.54)*pow(moisture,4.)*.86;
col=lerp(col,float3(.004,.008,.026),.98*smoothstep(43.,78.,Route));
"""

# 维持原星幕和极光。低空有散射亮带，树后和两侧天空的明度分开。
MOONLIGHT = """
// 与 paint_sky 的月面使用同一经纬位置，随天球 UV 移动，避免出现第二个月亮。
float2 moonDelta=(SphereUV-float2(.5-.54/6.283185,.5-.29/3.141593))*float2(6.02082,3.141593);
float radius2=dot(moonDelta,moonDelta);
float alignment=saturate(1.-.5*radius2);
float elevation=saturate(-Look.z);
float3 halo=float3(.66,.79,1.)*(.36*pow(alignment,28.)+.98*pow(alignment,476.));
// 月光、近地雾与极光压低局部星光的对比度，不让星点穿透发亮的月面。
float moonClear=smoothstep(.0025,.205,radius2);
float visibility=smoothstep(.015,.32,elevation)*moonClear/(1.+8.*EdenSky.g+1.7*EdenSky.b);
float3 sky=EdenSky*float3(.97,.91,1.11)+stellar*visibility;
float low=1.-smoothstep(.0,.398,elevation);
float3 mist=lerp(float3(.196,.183,.42),float3(.35,.314,.445),pow(alignment,9.));
sky+=low*low*mist;
sky+=halo+float3(1.84,1.62,1.26)*(1.-smoothstep(.000279,.000405,radius2));
return lerp(sky,ascent,smoothstep(7700.,8500.,Eye.z));
"""

# 单片叶的法线决定亮面和背面。再用树冠自身的高度和外沿控制透光，避免整树统一提亮。
LEAVES = """
float3 lightDir=normalize(float3(.84,-.426,.32));
float3 N=normalize(LeafNormal);
float3 V=normalize(LeafView);
float diffuse=dot(N,lightDir);
float edge=1.-saturate(abs(dot(N,V)));
float3 lightSide=float3(1.26,1.15,.61);
float3 darkSide=float3(.56,.732,1.18);
float lightness=dot(col,float3(.258,.647,.095));
float3 bodyColor=lerp(col,lightness*float3(.52,.98,.76),.27);
float litBand=smoothstep(-.03,.105,diffuse);
float topBand=smoothstep(.55,.79,diffuse);
float dapple=.48+.21*cos(p.z*1.05+p.y*.74)+.18*sin(.81*p.x+p.y*.76)+.17*sin(p.y*2.43-p.z*.87);
float plane=.67+.28*litBand+.27*topBand;
float3 dye=lerp(darkSide,lightSide,litBand*.74+.26*dapple);
float back=smoothstep(-.2,.75,dot(-V,lightDir));
float contour=smoothstep(.54,.935,edge)*back;
col=bodyColor*dye*plane;
"""

CANOPY = (
    LEAVES
    + """
float crown=smoothstep(19.,57.,p.z+.26*p.x-29.);
float rim=saturate(length((p.xy-float2(126.,2.))*float2(.031,.026)));
float clear=smoothstep(.28,.83,lightness+.34*dapple+.22*crown);
float transmission=back*clear*(.22+crown*.31+rim*.35);
col+=float3(.35,.58,.090)*transmission;
col+=float3(.69,.84,.39)*contour*(.12+.62*clear)*(.42+.58*crown);
// 叠叶暗处偏青，受光薄边偏暖，近处的主脉和侧脉来自叶片烘焙。
float canopyLight=saturate(.38*dapple+.42*crown+.24*topBand);
col *= lerp(float3(.55,.97,.91),float3(1.12,1.12,.62),canopyLight);
col *= 1.+.83*Etch.g-.16*Etch.r;
col += float3(.129,.202,.044)*Etch.r*(.46+.61*canopyLight);
col += float3(.219,.245,.077)*Etch.b*(.25+.63*canopyLight);
col += float3(.009,.042,.026)*(.44+.56*dapple);
// 新树冠网格把承托叶扇的小枝合并到同一个槽，小枝保留木色。
if(C0.x>C0.y) col=float3(C0.x,C0.y,C1.x)*(.66+.44*litBand);
"""
)

STEMS = (
    LEAVES
    + """
float tip=smoothstep(.07,.7,p.z);
// 草场中的短叶向上受光。与地表保持相近的暗部，避免反向三角面远看成为黑点。
float shortBlade=(1.-smoothstep(44.,47.,length(p.xy-float2(62.,0.))))*(1.-smoothstep(.13,.28,p.z));
float edgeLight=smoothstep(.008,.099,p.z)*(.58+.42*dapple);
float grassWave=.5+.26*sin(.38*p.x+.67*p.y+sin(p.y*.74))+.24*cos(.19*p.x-.51*p.y);
float3 baseLeaf=lerp(float3(.053,.203,.177),float3(.169,.281,.127),grassWave);
float3 sunTip=lerp(float3(.112,.243,.128),float3(.39,.4,.098),grassWave);
col=lerp(col,baseLeaf+sunTip*(.18+1.64*edgeLight),shortBlade*.95);
col+=lightness*(.17+.33*tip)*float3(.49,.85,.31);
col+=float3(.78,.93,.416)*contour*tip*(.29+.51*dapple);
"""
)

# 亮星独立闪烁，稠密的暗星由星图采样。银河和尘带与星图共用天球坐标，旋转镜头时星位不变。
STELLAR = """
float2 dome=(SphereUV-.5)*float2(6.2831853,-3.1415927);
float parallel=cos(dome.y);
float3 ray=float3(parallel*cos(dome.x),parallel*sin(dome.x),sin(dome.y));

// 用天球方向投影出银河盘面。随尺度旋转采样，低频决定星团疏密，高频刻画尘埃边缘。
float3 along=normalize(float3(-.415,.819,-.502));
float3 across=normalize(float3(-1.12,.045,1.));
float latitude=dot(ray,across);
float3 clouds=float3(dot(ray,along),latitude,dot(ray,cross(along,across)))*10.2+float3(15.3,7.2,2.6);
float cloud=0.;
float weight=.63;
[unroll] for (int octave=0;octave<5;++octave) {
    float2 cell=floor(clouds.xy);
    float2 q=frac(clouds.xy);
    q=q*q*(3.-2.*q);
    float4 h=frac(dot(cell,float2(.1031,.13787))+float4(0.,.1031,.13787,.24097));
    h*=h+33.33;
    h=frac(2.*h*h);
    cloud+=weight*(lerp(lerp(h.x,h.y,q.x),lerp(h.z,h.w,q.x),q.y)-.5);
    // 让下一层使用不同的投影平面，避免垂直于视线的噪声被拉成长条。
    clouds=mul(float3x3(.8,-.6,0., .36,.48,.8, -.48,-.64,.6),clouds)*2.19+.73;
    weight*=.68;
}
float band=latitude+.136*cloud;
float split=latitude-.017+.218*cloud+.019*sin(17.*ray.y);
float rift=exp2(-split*split*1380.);
float cluster=exp2(-band*band*57.)*smoothstep(-.38,.42,cloud+.13)*(1.-.81*rift);
float3 dust=lerp(float3(.019,.033,.075),float3(.097,.084,.126),smoothstep(-.15,.36,cloud));
float3 stellar=dust*cluster*.91;
float3 faint=lerp(StarField,dot(StarField,float3(.25,.65,.10)).xxx,.48);
stellar+=faint*(1.16+1.17*cloud+2.1*cluster);

// 极暗星群只在银河的亮部出现。缩小到像素以下时，光能并入背景。
float footprint=max(length(ddx(ray)),length(ddy(ray)));
// 扰动天球上的采样位置，避免等距的行列延伸进视野。经度接缝两侧的方向连续。
float2 grainUV=SphereUV*float2(576.,288.);
grainUV+=.27*sin(float2(dot(ray,float3(31.,72.,37.)),dot(ray,float3(-73.,19.,60.))));
float3 grain=frac(floor(grainUV).xyx*float3(.1271,.11369,.1099));
grain+=dot(grain,grain.yzx+17.37);
grain=frac((grain.xxy+grain.yzz)*grain.zyx);
float2 grainDelta=(frac(grainUV)-.5+(grain.xy-.5)*.82)*float2(parallel,1.)*(6.2831853/576.);
float speckRadius2=.00039*.00039;
float grainArea=speckRadius2+.18*footprint*footprint;
float speck=exp2(-dot(grainDelta,grainDelta)/grainArea)*(speckRadius2/grainArea);
float grainFlux=lerp(speck*pow(grain.z,9.),.00058,smoothstep(.0028,.007,footprint));
stellar+=float3(.84,.91,1.)*grainFlux*cluster*2.8;

// 亮星按星等分布，大部分只有微弱星核。按像素覆盖摊开光通量，闪烁不改变轮廓。
float2 tile=SphereUV*float2(108.,54.);
float3 seed=frac(floor(tile).xyx*float3(.1031,.11369,.13787));
seed+=dot(seed,seed.yzx+19.19);
float3 star=frac((seed.xxy+seed.yzz)*seed.zyx);
float2 offset=(frac(tile)-.5+(star.xy-.5)*.72)*float2(parallel,1.)*(6.2831853/108.);
float dist2=dot(offset,offset);
float flux=pow(star.z,9.);
float sigma=.00070+.00078*flux;
float variance=sigma*sigma+.18*footprint*footprint;
float core=exp2(-dist2/variance)*(sigma*sigma/variance);
float starHalo=exp2(-dist2/(sigma*sigma*9.))*.028*flux;
float phase=Seconds*(2.8+3.9*star.y)+star.x*45.7;
float scintillation=.63*sin(phase+.68*sin(phase*.63))+.37*sin(2.38*phase+star.z*17.);
float strength=(.11*star.z+7.2*flux)*(1.+(.41+.28*saturate(1.-ray.z))*scintillation);
float3 tint=lerp(float3(.54,.75,1.),float3(1.,.84,.65),smoothstep(.24,.96,frac(star.z*43.3)));
float polarFade=smoothstep(.18,.67,parallel);
stellar+=tint*strength*(core+starHalo)*polarFade;
"""

# 只有矮花的花冠带微光，近地短叶跟随地面色带。
MOONFLOWER = """
float bloom=smoothstep(.32,.72,max(col.b,col.r));
float sunlit=.5+.5*sin(.41*p.x+.67*p.y+.81*sin(.3*p.y)-Seconds*.79);
col*=lerp(float3(.62,.91,.94),float3(1.18,1.1,.86),sunlit);
col*=.68+.75*bloom;
"""
