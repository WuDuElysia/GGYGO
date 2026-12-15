// 细长火屑沿法线方向升起。外蓝内白，尖端微卷。
float2 p = (UV*2.-1.)*(.94+1.7*Particle.b*Particle.b);
p.x += sin(4.*p.y+Particle.r*24.)*.104*p.y;
float r = length(p*float2(3.5,1.2));
float core = saturate(1.-2.*r);
float shell = saturate(1.-r);
float3 flare = float3(.004,.24,1.6)*shell*1.8 + float3(.84,1.53,1.8)*core*3.;
return (flare+float3(.014,.16,1.)*.45*exp2(-length(p)*6.))*Particle.a*(1.-smoothstep(.75,1.,length(p)));
