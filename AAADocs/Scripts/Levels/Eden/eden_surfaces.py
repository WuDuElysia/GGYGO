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
RIDGE = """
float3 n=normalize(cross(ddy(p),ddx(p)));
float side=saturate(dot(n,normalize(float3(.56,-.72,.5))));
float snow=smoothstep(19.,46.,p.z)*smoothstep(.38,.93,abs(n.z));
float caustic=.5+.5*sin(.44*p.z+.13*p.x+.22*p.y+.7*sin(p.y*.83));
float2 st=float2(p.x+p.y*.47+p.z*.21, p.z*.88+.16*p.y);
float grit=0.;
float weight=.52;
[unroll] for(int j=0;j<4;j++){
    float2 g=frac(st);
    g=g*g*(3.-2.*g);
    float idx=dot(floor(st),float2(1.,37.));
    float4 rn=frac(sin(idx+float4(0.,1.,37.,38.))*6493.07);
    grit+=lerp(lerp(rn.x,rn.y,g.x),lerp(rn.z,rn.w,g.x),g.y)*weight;
    st=mul(float2x2(1.68,1.11,-1.11,1.68),st);
    weight*=.47;
}
float snowMask=smoothstep(23.,47.,p.z+13.*(grit-.5)+2.*caustic);
col=col*float3(.61,.66,.91)*(.37+.51*side+.13*caustic)*(.49+.68*grit);
col+=float3(.073,.094,.16)*snow*snowMask*(.32+.68*side);
float band=smoothstep(.25,.41,side)*.56+smoothstep(.58,.73,side)*.44;
float3 vapor=lerp(float3(.091,.122,.263),float3(.178,.26,.401),band);
col=lerp(col*(.7+.57*band),vapor,.56-.23*snowMask);
col+=float3(.012,.025,.046)*exp(-max(0.,p.z)*.145);
"""

BARK = """
float2 z=p.xy+float2(sin(.77*p.z+p.x*.64),sin(.58*p.z+p.y*.8))*.124;
float broad=sin(z.x*5.2+sin(z.y*4.7)+.31*p.z)+sin(z.y*6.15-.44*p.z);
float knots=sin(3.*broad+p.z*1.87+sin(2.*p.x));
float fine=.5+.5*cos(z.y*23.+37.*z.x+1.6*broad+knots);
float splits=smoothstep(.7,.989,fine);
float moss=1.-smoothstep(.19,3.84,p.z+1.17*broad);
col*=.68+.12*broad+.10*knots-.29*splits;
col=lerp(col,col*float3(.49,1.22,.71)+float3(.011,.025,.006),moss);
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
float3 sky=EdenSky*float3(.97,.91,1.11)+stellar;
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
float transmission=back*clear*(.26+crown*.34+rim*.4);
col+=float3(.53,.59,.098)*transmission;
col+=float3(.69,.84,.39)*contour*(.12+.62*clear)*(.42+.58*crown);
col+=float3(.019,.038,.046)*(.44+.56*dapple);
"""
)

STEMS = (
    LEAVES
    + """
float tip=smoothstep(.07,.7,p.z);
col+=lightness*(.17+.33*tip)*float3(.49,.85,.31);
col+=float3(.78,.93,.416)*contour*tip*(.29+.51*dapple);
"""
)

# 低饱和的蓝紫暗部和有方向的亮面，沿地表形成不规则明暗区。
MEADOW = """
float2 field=p.xy*float2(.098,.36);
float wash=.5+.21*sin(field.x+field.y)+.12*sin(.37*field.x-.91*field.y+.43*sin(field.x*3.9));
wash+=.075*cos(2.07*field.y-field.x+.67*sin(field.x*3.3))+.24*(v-.28);
float under=smoothstep(.325,.41,wash);
float breakLight=smoothstep(.614,.73,wash);
float3 shade=lerp(float3(.46,.685,1.17),float3(.89,1.13,1.016),under);
shade=lerp(shade,float3(1.31,1.31,.68),breakLight);
col*=shade;
col+=float3(.008,.017,.036)*(1.-under);
col+=float3(.061,.092,.019)*breakLight*(.47+v);
"""
