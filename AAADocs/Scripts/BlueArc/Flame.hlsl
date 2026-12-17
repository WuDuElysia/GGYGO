// 弧面与立面共享一条扫过时间线。横截面由青白焰心过渡到钴蓝焰尖。
struct PlasmaNoise
{
    float hash(float2 p) {
        float3 t = frac(p.xyx * float3(.1031,.11369,.13787));
        t += dot(t,t.yzx+19.19);
        return frac((t.x+t.y)*t.z);
    }
    float value(float2 p) {
        float2 i = floor(p);
        float2 f = frac(p);
        f = f*f*(3.-2.*f);
        return lerp(lerp(hash(i),hash(i+float2(1,0)),f.x),
                    lerp(hash(i+float2(0,1)),hash(i+1.),f.x), f.y);
    }
    float fbm(float2 p) {
        return .57*value(p)+.28*value(p*2.15+8.7)+.15*value(p*4.3-17.);
    }
};
PlasmaNoise n;
const bool up = IS_RISING;
float u = UV.x;
float t = Particle.r*.39;
float local = t - (.099 + .042*u + .003*sin(4.7*u));
float age = max(local,0.);
float v = up ? UV.y : (.75-UV.y)*1.33333;
float taper = pow(saturate(sin(3.141593*u)), .46);
float life = 1.-smoothstep(up?.058:.032,up?.185:.139, age);
float w = (.035+.965*taper)*(.39+.61*life);
float h = max(v,0.)/w;
float x = u*32.;
float2 f = float2(x + h*1.7 - t*8., h*2.6 - t*22.);
float warp = n.fbm(f*.87+18.);
f.x += (warp-.5)*(1.6+2.*h)+.5*sin(8.*h-x*.6+t*19.);
f.y += .67*warp;
float turb = n.fbm(f*float2(1.87,1.1));
float sheet = n.fbm(f*float2(.7,1.2)+22.);
float lick = .44*warp+.35*turb+.21*sheet;
float mask = lick*1.5 - .40 - h*.72;
mask += .10*sin(x*5.4+h*9.-t*27.+turb*6.);
mask -= .36*(1.-life);
float ignition = smoothstep(-.001,.005+.024*h,local);
float contour = smoothstep(-.14,.025,mask);
float body = smoothstep(.01,.21,mask);
float burning = smoothstep(.19,.54,mask);
float fringe = exp2(-abs(mask-.045)*27.);
float3 blue = float3(.008,.044,1.);
float3 azure = float3(.003,.31,1.);
float3 hot = float3(.064,1.,1.95);
float3 plasma = blue*(1.75*contour+.56*fringe) + azure*(1.45*body+1.35*fringe*body)
               + hot*burning*1.85 + float3(.55,1.,1.)*pow(burning,3.)*.97;
float rise = smoothstep(-.03,.075,v)*(1.-smoothstep(.85,1.,v));
float3 col = plasma*rise;
float ripple = abs(mask-.155+.067*sin(37.*h+6.*x+t*32.));
float ridges = exp2(-ripple*56.)*rise*smoothstep(.28,.75,turb);
col += (hot*1.1+azure*.87)*ridges;
col += (.19*blue+.075*azure)*exp2(-abs(mask)*7.)*rise;
float curl = abs(v-w*(.20+.09*sin(49.*u+t*28.)+.135*warp-.17*sheet));
col += hot*.8*exp2(-curl*81.)*smoothstep(.28,.63,turb)*rise;
col += blue*exp2(-abs(v)*6.)*.48;
if (up) {
    col *= smoothstep(0.,.079,v)*.76*smoothstep(.04,.21,u)*(1.-smoothstep(.75,.93,u));
} else {
    float cut = abs(v-.018*(turb-.5)-.033*(1.-life));
    col += (blue+azure*.24)*exp2(-cut*17.)*1.46;
    col += hot*exp2(-cut*56.)*3.3;
    col += azure*exp2(-abs(v+.105+.035*sin(u*23.+t*8.)+.048*turb)*210.)*smoothstep(.34,.7,sheet)*1.84;
    col += float3(3.8,4.3,4.8)*exp2(-cut*139.);
    float split = abs(v + .066*w*(.77+.21*sin(43.*u+10.*t)+.23*warp));
    col += azure*exp2(-split*195.)*2.*smoothstep(.25,.7,turb);
    col += (.59*azure+.16*hot)*exp2(-abs(v-.155*warp)*54.);
    col *= smoothstep(-.318,-.15,v);
}
col *= 1.-smoothstep(.86,.99,u + .14*max(v,.0));
float energy = ignition*life*smoothstep(0.,.08,u)*(1.-smoothstep(.92,1.,u))*(.35+.69*taper);
float3 fire = col * energy;
Coverage = .78*saturate(fire.b*.82);
return fire;
