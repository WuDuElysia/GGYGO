// 首刀按草绘时刻向前扫。整笔超过一圈，只让随剑前行的一弯月牙同时发亮。
struct MoonField
{
    float angle(float u)
    {
        float s = saturate(u)*ANGLE_STEPS;
        return ANGLE_RAMP;
    }
    float hash(float2 p)
    {
        float3 a = frac(p.xyx*float3(.1031,.11369,.13787));
        a += dot(a,a.yzx+19.19);
        return frac((a.x+a.y)*a.z);
    }
    float noise(float2 p)
    {
        float2 c = floor(p);
        float2 f = frac(p);
        f = f*f*(3.-2.*f);
        return lerp(lerp(hash(c),hash(c+float2(1,0)),f.x),
                    lerp(hash(c+float2(0,1)),hash(c+1.),f.x),f.y);
    }
    float fbm(float2 p)
    {
        return .57*noise(p)+.28*noise(p*2.15+8.7)+.15*noise(p*4.3-17.);
    }
};

MoonField field;
float t = Particle.r*.39;
float u = saturate(UV.x);
float head = saturate((t-MOON_START)/(MOON_END-MOON_START));
float age = t-lerp(MOON_START,MOON_END,u);
float endLight = 1.-smoothstep(MOON_END+.008,MOON_FADE,t);
float release = smoothstep(MOON_END,MOON_FADE,t);
float angle = field.angle(u);
float arc = field.angle(head);
float sweep = min(3.46,arc);
float behind = arc-angle;
float along = saturate(behind/max(.013,sweep));
float middle = saturate(4.*along*(1.-along));
float taper = pow(middle,.72);
float entry = smoothstep(0.,.024,t-MOON_START);
float life = endLight*entry*smoothstep(0.,.00075,age);
float2 ends = float2(behind,sweep-behind);
life *= smoothstep(0.,.025,ends.x)*smoothstep(0.,.115,ends.y);
Coverage = 0.;
if (life<.0001) return float3(0.,0.,0.);

bool second = UV.y>1.5;
float v = saturate(UV.y-(second ? 2. : 0.));
if (IS_RISING)
{
    // 火焰根部与刃脊重合。两层错开火舌，焰尖外卷，收招时根部最后熄灭。
    float reach = (.12+.88*taper)*(.54+.46*entry)*(1.-.27*release);
    float h = v/reach;
    float ignition = smoothstep(0.,.0045,age-.011*v);
    float energy = life*ignition*(1.-smoothstep(.74,1.,h));
    if (energy<.0001) return float3(0.,0.,0.);
    float x = second ? angle*6.5+17. : angle*5.2;
    float2 f = float2(x+.67*h+age*4.,h*2.17-age*22.);
    float warp = field.fbm(f*.84+18.);
    f.x += (warp-.5)*(1.35+1.6*h)+.32*sin(7.*h-.55*x-age*32.);
    f.y += .7*warp;
    float turb = field.fbm(f*float2(1.78,1.1));
    float sheet = field.fbm(f*float2(.72,1.28)+22.);
    float plume = .44*warp+.35*turb+.21*sheet;
    float mask = plume*1.78-.477-h*.85+.09*sin(x*5.4+h*9.-age*42.+turb*6.);
    mask += .10*(1.-smoothstep(.0,.18,h))-.14*release;
    float veil = smoothstep(-.086,.012,mask);
    float fire = smoothstep(.042,.32,mask);
    float hot = smoothstep(.25,.58,mask);
    float trim = exp2(-abs(mask-.048)*29.);
    float ribbon = exp2(-abs(mask-.16+.064*sin(40.*h+x*5.-age*37.))*51.)*smoothstep(.24,.72,turb);
    // 在亮背景上保留深蓝的火舌边缘，青色只沿着弯曲的等值线上提亮。
    float3 blue = float3(.004,.006,.73);
    float3 sky = float3(.001,.158,1.86);
    float3 ice = float3(.016,1.49,3.24);
    float3 col = blue*(1.2*veil+.52*trim)+sky*(1.16*fire+.55*trim*fire)
               + ice*(.88*hot+1.12*ribbon)+float3(.41,1.22,2.47)*pow(hot,5.);
    float curl = abs(h-(.20+.085*sin(9.*angle+age*24.)+.17*warp-.21*sheet));
    col += ice*.79*exp2(-curl*72.)*smoothstep(.25,.69,turb);
    col += sky*.28*exp2(-abs(mask)*17.);
    float foot = 1.-smoothstep(.02,.16,h);
    col = lerp(col, blue*.71+sky*.34,foot*.76);
    energy *= second ? .92 : 1.;
    Coverage = saturate(veil*1.26+.38*fire)*energy;
    return col*energy;
}

// 光滑的外弧在 v=0。向内依次过渡到冰青、天蓝和钴蓝，末端逐渐透出背景。
float width = max(.002,taper*(.46+.54*smoothstep(.0,2.1,arc))*(1.-.24*release));
float r = v/width;
if (r>1.05) return float3(0.,0.,0.);
float edge = exp2(-abs(r-.062)*57.);
float body = 1.-smoothstep(.86,1.,r);
float spine = exp2(-r*11.);
float3 deep = float3(.003,.004,.22);
float3 blue = float3(.001,.047,1.26);
float3 cyan = float3(.004,.64,3.15);
float3 col = lerp(cyan,blue,smoothstep(.015,.39,r));
col = lerp(col,deep,smoothstep(.27,.79,r));
float drift = .014*sin(6.*angle-17.*t);
float fillet = exp2(-abs(r-.71+.08*along+drift)*109.)*smoothstep(.2,.92,middle);
col += cyan*.70*fillet;
float strand = abs(r-.49+.088*along+.009*sin(5.*angle-t*17.));
col += float3(.002,.26,1.2)*exp2(-strand*87.)*middle;
col *= body*(second ? .79 : 1.);
col += float3(.06,1.84,3.7)*spine+float3(2.65,4.5,6.1)*edge;
col += blue*.56*exp2(-abs(r-.90)*65.);
Coverage = .99*body*life;
return col*life;
