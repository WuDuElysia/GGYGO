"""庭院的局部材质表达式。建图时写入材质，运行时没有文件或 Python 依赖。"""

# 多个风向的毛细波叠加在缓慢的长波之上。根据像素覆盖面积压掉远处的尖亮横线。
WAVE_NORMAL = """
float2 p=Pos.xy*.01;
float2 current=float2(sin(dot(p,float2(.37,.66))+Clock*.39),cos(dot(p,float2(.68,-.22))-Clock*.43));
float2 grad=0.;
float2 d=float2(.879,.477);
float k=2.7;
float amplitude=.028;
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
float f=pow(1.-saturate(dot(normalize(ViewToEye),Ripples)),3.);
ray.z=max(.003,ray.z)*2.21;
ray=normalize(ray);
float2 uv=float2(.5+atan2(ray.y,ray.x)/6.283185,.5-asin(clamp(ray.z,-1.,1.))/3.1415927);
float3 reflected=Texture2DSample(ReflectedSky,ReflectedSkySampler,uv).rgb;
reflected+=Texture2DSample(ReflectedStars,ReflectedStarsSampler,uv).rgb*1.9;
float sun=pow(saturate(dot(ray,normalize(float3(.62,-.71,.34)))),1100.);
float moonDrift=.5+.5*cos(p.x*2.61+p.y*1.9+Seconds*.49+3.*sin(.87*p.x+Seconds*.21));
col=lerp(col*float3(.39,.72,.76)+float3(.002,.017,.025),reflected*float3(.45,.76,.99),.32+.53*f);
col+=.36*float3(.028,.14,.16)*pow(moonDrift,7.)*(1.-f);
col+=float3(.82,.97,1.)*sun;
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
col=lerp(col,float3(.026,.050,.111),.22);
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
