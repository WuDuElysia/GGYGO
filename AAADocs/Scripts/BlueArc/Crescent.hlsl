// 剑身扫角驱动前端，后缘最多落后约半圈。网格的外刃保持光滑。
float t = Particle.r * .39;
float u = UV.x;
float front = SWEEP_FRONT;
float local = t - SWEEP_TIME;
float tail = max(0., front - .518);
float along = saturate((u-tail)/max(.001, front-tail));
float endFade = smoothstep(0., .12, along) * smoothstep(0., .023, 1.-along);
float lens = pow(saturate(sin(3.141593*along)), .64);
float age = max(0.,local);
float phase = u*6.283185;
float3 indigo = float3(.011, .012, .69);
float3 azure = float3(.002, .21, 1.38);
float3 ice = float3(.025, .94, 2.6);
float3 white = float3(3.6, 5.7, 6.4);
if (!IS_RISING && UV.y>3.5)
{
    // 仅在起刀时沿剑轴引亮外刃，不改变主弧半径。
    float inset = UV.y-4.;
    float guide = smoothstep(0.,.004,front)*(1.-smoothstep(.101,.116,t));
    float core = abs(u-front+.001);
    float feather = (1.-smoothstep(.54,1.,inset))*guide;
    float halo = exp2(-core*123.);
    Coverage = feather*halo*.75;
    return feather*(azure*halo*1.6 + ice*exp2(-core*330.) + white*exp2(-core*860.));
}
if (IS_RISING)
{
    // 火舌从弧内立起，向后卷曲。细亮边随火舌移动，保留刃面轮廓。
    float v = UV.y;
    float life = 1.-smoothstep(.045,.178,age);
    float x = phase*17. - age*28. + v*2.8;
    float y = v*6.8 - age*51.;
    float swirl = sin(.67*x+y*.71) + .44*sin(1.9*x-y+.83*sin(x+y));
    float flame = .49+.20*sin(x+swirl+y*.22)+.14*sin(x*2.74-y*.4+swirl*1.4);
    flame += .085*sin(5.7*x+1.2*y+swirl*2.3)+.05*sin(x*9.4-y+swirl*3.7);
    float edge = flame*life*lens - v;
    float hot = smoothstep(.04,.46,edge);
    float3 col = indigo*(.94 + .41*cos(y+swirl)) + azure*hot*1.41 + ice*hot*hot;
    col += azure*exp2(-abs(edge-.026)*55.)*.74;
    float alpha = smoothstep(.002,.012+v*.033,local)*smoothstep(.02,.16,v)*endFade*life;
    alpha *= smoothstep(-.045,.125,edge)*(1.-smoothstep(.84,1.,v));
    Coverage = .84*alpha;
    return col*alpha*1.06;
}
bool underside = UV.y>1.5;
float radial = underside ? UV.y-2. : UV.y;
float life = 1.-smoothstep(.024,.127,age);
float width = (.038+.962*lens) * (.58+.42*life);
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
Coverage = .955*band*energy;
return color*energy;
