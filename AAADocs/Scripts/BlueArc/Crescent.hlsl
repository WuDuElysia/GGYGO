// 延用蓝火版的三层噪声。沿火舌长度平移纹理，焰心、焰尖和碎焰一起向外飞散。
struct PlasmaNoise
{
    float hash(float2 p) {
        float3 a = frac(p.xyx * float3(.1031,.11369,.13787));
        a += dot(a,a.yzx+19.19);
        return frac((a.x+a.y)*a.z);
    }
    float value(float2 p) {
        float2 cell = floor(p);
        float2 f = frac(p);
        f = f*f*(3.-2.*f);
        return lerp(lerp(hash(cell),hash(cell+float2(1,0)),f.x),
                    lerp(hash(cell+float2(0,1)),hash(cell+1.),f.x),f.y);
    }
    float fbm(float2 p) {
        return .57*value(p)+.28*value(p*2.15+8.7)+.15*value(p*4.3-17.);
    }
};
// 剑身扫角驱动前端，后缘最多落后约半圈。网格的外刃保持光滑。
float t = Particle.r * .39;
float u = UV.x;
float front = SWEEP_FRONT;
float local = t - SWEEP_TIME;
float tail = max(0., front - VISIBLE_FRACTION);
float along = saturate((u-tail)/max(.001, front-tail));
float endFade = smoothstep(0., .12, along) * smoothstep(0., .023, 1.-along);
float lens = pow(saturate(sin(3.141593*along)), .64);
float age = max(0.,local);
float phase = u*6.283185;
#ifdef SKETCH_FADE
// 手绘轨迹的横坐标就是相对时间。保留已经划过的暗线，三帧内收净余焰。
float release = 1.-smoothstep(SKETCH_END,SKETCH_FADE,t);
float attack = smoothstep(0.,.005,t-SKETCH_START);
float tip = 1.-smoothstep(.0,.009,local);
float shine = (.12+.88*(1.-smoothstep(.028,.063,age)))*release*attack;
endFade = smoothstep(0.,.025,u)*smoothstep(0.,.012,1.-u);
lens = smoothstep(0.,.009,age);
#endif
float3 indigo = float3(.011, .012, .69);
float3 azure = float3(.002, .21, 1.38);
float3 ice = float3(.025, .94, 2.6);
float3 white = float3(3.6, 5.7, 6.4);
if (!IS_RISING && UV.y>3.5)
{
    // 仅在起刀时沿剑轴引亮外刃，不改变主弧半径。
    float inset = UV.y-4.;
    float guide = smoothstep(0.,.003,front)*(1.-smoothstep(.100,.109,t));
    float core = abs(u-front+.001);
    float feather = (1.-smoothstep(.74,1.,inset))*guide;
    float halo = exp2(-core*123.);
    Coverage = feather*halo*.75;
    return feather*(azure*halo*1.6 + ice*exp2(-core*330.) + white*exp2(-core*860.));
}
if (IS_RISING)
{
    bool raised = UV.y > 1.5;
    float v = raised ? UV.y-2. : UV.y;
    float life = (1.-smoothstep(.042,.168,age))*(1.-smoothstep(.286,.355,t));
#ifdef SKETCH_FADE
    life = shine;
#endif
    // 挥过后焰根脱离刃口。焰尖按同样的方向继续散开，再逐渐变薄。
    float lift = smoothstep(.035,.152,age);
    float reach = .15+.85*lens;
    float drift = .34*lift*reach;
    float h = (v-drift)/reach;
    float ignite = smoothstep(0.,.006,local-v*.025);
    float falloff = smoothstep(.0,.082,v)*(1.-smoothstep(.80,1.,v));
    float energy = ignite * endFade * life * falloff;
    if (energy<=0.) { Coverage = 0.; return float3(0.,0.,0.); }

    PlasmaNoise n;
    float x = raised ? u*57.+13.7 : u*45.;
    float2 f = float2(x+.64*v+age*2.2,v*2.27-age*16.);
    float warp = n.fbm(f*.87+18.);
    f.x += (warp-.5)*(1.6+1.7*v)+.39*sin(8.*v-x*.6-age*28.);
    f.y += .67*warp;
    float turb = n.fbm(f*float2(1.87,1.1));
    float sheet = n.fbm(f*float2(.7,1.2)+22.);
    float lick = .44*warp+.35*turb+.21*sheet;
    float mask = lick*1.62-.427-h*.73+.105*sin(x*5.4+v*9.-age*42.+turb*6.);
    mask -= .315*(1.-life);
    energy *= smoothstep(-.057,.036,h+lift*(warp-.42)*.38);
    energy *= .64+.36*smoothstep(0.,.27,along);
    float contour = smoothstep(-.14,.025,mask);
    float body = smoothstep(.01,.21,mask);
    float burning = smoothstep(.19,.54,mask);
    float fringe = exp2(-abs(mask-.045)*27.);
    float3 blue = float3(.004,.013,.73);
    float3 sky = float3(.001,.155,1.12);
    float3 hot = float3(.012,.84,1.89);
    float3 col = blue*(1.75*contour+.56*fringe) + sky*(1.45*body+1.35*fringe*body)
               + hot*burning*1.53 + float3(.48,.94,1.)*pow(burning,3.)*.73;
    float ripple = abs(mask-.155+.067*sin(37.*v+6.*x-age*32.));
    float ridges = exp2(-ripple*56.)*smoothstep(.28,.75,turb);
    col += (hot*1.1+sky*.87)*ridges;
    col += (.19*blue+.075*sky)*exp2(-abs(mask)*7.);
    float curl = abs(h-(.20+.09*sin(49.*u+age*28.)+.135*warp-.17*sheet));
    col += hot*.8*exp2(-curl*81.)*smoothstep(.28,.63,turb);
    energy *= raised ? .82 : 1.;
    Coverage = .98*saturate(col.b*.91)*energy;
    return col*energy*.85;
}
bool underside = UV.y>1.5;
float radial = underside ? UV.y-2. : UV.y;
// 收剑比横扫慢。保留后半弧的余光，最后随前缘一同消退。
float held = clamp(t-.15,0.,.083)*.60*smoothstep(.116,.145,t-age);
float life = (1.-smoothstep(.024,.127,age-held))*(1.-smoothstep(.263,.342,t));
float width = (.038+.962*lens) * (.58+.42*life);
#ifdef SKETCH_FADE
life = shine;
width = (.055+.945*lens)*(.54+.46*life);
#endif
float v = radial/width;
float angle = phase*11. - t*22.;
float streak = sin(angle*.41+v*2.6) + .56*sin(angle+.31*sin(3.*angle)+v*3.6);
float split = abs(v-.37-.044*streak);
float inner = .87+.046*streak+.035*sin(angle*3.3+streak);
float band = 1.-smoothstep(inner-.32,inner+.1,v);
float facet = smoothstep(.22,.29,v)*(1.-smoothstep(.3,.49,v));
float3 color = indigo*(.86+.28*streak+.46*facet) + azure*(.065+.53*facet);
color += azure*exp2(-split*35.)*1.35;
color += ice*exp2(-abs(v-.67+.035*streak)*119.)*smoothstep(-.45,1.4,streak);
color += azure*exp2(-abs(v-.115)*20.)*1.22;
color *= band*(underside ? .43 : .96);
// 轮廓和亮脊分开，以免正反两面透叠成一整块白光。
color += ice*exp2(-v*14.)*1.74 + white*exp2(-abs(v-.041)*72.);
color += azure*exp2(-abs(v-.82)*69.)*.56;
float energy = life*endFade*smoothstep(0.,.00065,local);
#ifdef SKETCH_FADE
color += ice*tip*band*.72;
#endif
Coverage = .955*band*energy;
#ifdef SKETCH_FADE
#undef SKETCH_START
#undef SKETCH_END
#undef SKETCH_FADE
#endif
return color*energy;
