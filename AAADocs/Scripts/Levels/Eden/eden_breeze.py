"""@file eden_breeze.py
@brief 星庭低草和花簇的风与让行。蓝图采样一次玩家位置，实例材质执行弯折。
"""

import unreal as ue

from eden_blueprints import AS, Graph, ROOT, need

FIELD = ROOT + '/Blueprints/BP_EdenBreeze'
COLLECTION = ROOT + '/Materials/MPC_EdenBreeze'
PARAMETERS = ('Footprint', 'Wake')


def collection():
    if AS.does_asset_exist(COLLECTION):
        obj = need(AS.load_asset(COLLECTION), COLLECTION)
        for field, names in [('vector_parameters', PARAMETERS), ('scalar_parameters', ('Wind', 'Contact'))]:
            values = tuple(str(p.get_editor_property('parameter_name')) for p in obj.get_editor_property(field))
            need(values == names, COLLECTION + ' 参数不匹配 ' + str(values))
        return obj
    obj = need(ue.AssetToolsHelpers.get_asset_tools().create_asset(
        'MPC_EdenBreeze', ROOT + '/Materials', ue.MaterialParameterCollection,
        ue.MaterialParameterCollectionFactoryNew()), COLLECTION)
    vectors = []
    for name in PARAMETERS:
        vector = ue.CollectionVectorParameter()
        vector.set_editor_properties(dict(parameter_name=name, default_value=ue.LinearColor(0, 0, -5000, 0)))
        vectors.append(vector)
    scalars = []
    for name in ('Wind', 'Contact'):
        scalar = ue.CollectionScalarParameter()
        scalar.set_editor_properties(dict(parameter_name=name, default_value=1.))
        scalars.append(scalar)
    obj.set_editor_properties(dict(vector_parameters=vectors, scalar_parameters=scalars))
    need(AS.save_loaded_asset(obj, False), COLLECTION)
    return obj


def breeze_class():
    """单机关卡只跟踪本地玩家。失去 Pawn 时清除影响，换人或传送不在两点间画出长痕。"""
    if AS.does_asset_exist(FIELD):
        return need(AS.load_asset(FIELD).generated_class(), FIELD)
    mpc = collection().get_path_name()
    g = Graph(FIELD, ue.Actor, 'ReceiveTick')
    pawn = g.call('GameplayStatics.GetPlayerPawn', 0, 270)
    valid = g.call('KismetSystemLibrary.IsValid', 335, 165, Object=(pawn, 'ReturnValue'))
    update = g.branch(610, 0, (g.event, 'then'), (valid, 'ReturnValue'))
    position = g.call('Actor.K2_GetActorLocation', 580, 345, self=(pawn, 'ReturnValue'))
    center = g.math('Conv_VectorToLinearColor', 920, 320, InVec=(position, 'ReturnValue'))

    def publish(prior, field, value, x, y):
        return g.call('KismetMaterialLibrary.SetVectorParameterValue', x, y, execute=prior,
                      Collection=mpc, ParameterName=field, ParameterValue=value)

    prev = g.call('KismetMaterialLibrary.GetVectorParameterValue', 945, 0, execute=(update, 'then'),
                  Collection=mpc, ParameterName='Wake')
    follower = g.math('CInterpTo', 1390, 370, Current=(prev, 'ReturnValue'), Target=center,
                      DeltaTime=(g.event, 'DeltaSeconds'), InterpSpeed=5.8)
    foot = publish((prev, 'then'), 'Footprint', center, 1420, 0)
    publish((foot, 'then'), 'Wake', follower, 1900, 0)
    empty = g.math('MakeColor', 860, -530, B=-5000., A=0.)
    clear = publish((update, 'else'), 'Footprint', empty, 1280, -360)
    publish((clear, 'then'), 'Wake', empty, 1740, -360)
    from eden_pond_contact import wire_contacts
    wire_contacts(g.asset)
    return g.finish()


# 厘米制。以自身高度作弯曲杠杆，过膝高度不再放大位移。把偏折换算成垂直缩短，保持叶片弧长。
BEND = """
float height = clamp(LocalPos.z,0.,52.);
float2 p = Pos.xy*.01;
float2 axis = float2(.815,.579);
float2 normalToWind = float2(-axis.y,axis.x);
float age = Seconds;
float gust = sin(dot(p,float2(.86,.63))-age*2.12 + .85*sin(p.y*.45+age*.47));
float ripple = sin(dot(p,float2(2.1,-1.47))-age*3.66 + .91*gust);
float flutter = sin(dot(p,float2(10.8,7.36))-age*5.6);
float2 bend = Wind*(axis*(.139+.139*gust+.063*ripple) + normalToWind*(.077*ripple+.033*flutter));
float2 delta = Pos.xy-Footprint.xy;
float press = 0.;
if (dot(delta,delta)<160000. && abs(Pos.z-Footprint.z)<155.) {
    // 采样点在胶囊中心。只让当前高度附近的植被响应，淡出过远的历史位置。
    float gate = (1.-smoothstep(108.,149.,Footprint.z-Pos.z)) * Contact;
    float2 trailing = Wake.xy-Footprint.xy;
    float lag = length(trailing);
    float keep = (1.-smoothstep(232.,325.,lag))*(1.-smoothstep(50.,150.,abs(Footprint.z-Wake.z)));
    float t = saturate(dot(delta,trailing)/max(1.,dot(trailing,trailing))) * keep;
    float2 side = delta - trailing*t;
    float r = length(side);
    press = (1.-smoothstep(15.,91.,r)) * (1.-smoothstep(.02,1.,t)) * gate;
    float2 away = side/max(13.,r);
    float2 drag = -trailing/max(68.,lag);
    bend = lerp(bend, .88*away + .28*drag*keep, press);
}
float hf = saturate(height*.045);
float2 tilt = bend * hf;
float drop = 1.-sqrt(max(.09,1.-dot(tilt,tilt)));
return height*float3(tilt,-drop-.19*press*hf);
"""

# 叶根冷青，受风的叶梢显出浅金边。花冠保留独立的象牙白和金蕊。
COLOUR = """
float tip = smoothstep(.22,.84, pigment.g);
float petal = smoothstep(.69,1.01,max(pigment.r,pigment.b));
float wave = .5+.5*sin(dot(p,float2(.86,.63))-Seconds*2.12+.85*sin(p.y*.45+Seconds*.47));
float ribbon = .5+.5*sin(.32*p.x+.51*p.y+1.1*sin(p.x*.2+p.y*.14));
float3 jade = lerp(float3(.034,.122,.104),float3(.191,.49,.239),saturate(pigment.g*1.21));
float3 dew = lerp(float3(.265,.713,.494),float3(.882,.857,.39),saturate(.27*ribbon+.72*pigment.r+.24*wave));
// 用原型每片叶子的红蓝差及连续地块共同控制新叶、老叶色相。避免按整簇随机换色。
float maturity = saturate(.5+3.9*(pigment.r-pigment.b));
float patchTone = .5+.5*sin(.56*p.x-.31*p.y+1.5*sin(.67*p.y+.19*p.x));
float young = saturate(.45*maturity+.39*patchTone+.16*ribbon);
float3 leaf = lerp(jade,dew,tip*(.43+.34*young+.23*wave));
leaf *= lerp(float3(.70,.87,1.03),float3(1.31,1.09,.74),young);
leaf *= .60+.37*tip+.20*ribbon;
leaf *= 1.+.9*Etch.g-.13*Etch.r;
leaf += float3(.115,.159,.054)*Etch.r+float3(.085,.088,.042)*Etch.b;
float3 silk=pigment*float3(1.5,1.39,1.13);
silk *= 1.+Etch.g*float3(.66,.78,.94);
silk *= 1.-Etch.r*float3(.08,.37,.61);
silk += Etch.b*float3(.34,.43,.55);
return lerp(leaf, silk, petal);
"""


def bend_grass(expr, link, apply):
    """只让 PCG 原型使用实例的局部高度，石径及贴地装饰保持静止。"""
    mpc = collection()
    position = expr(ue.MaterialExpressionWorldPosition, -1860, 1150)
    height = expr(ue.MaterialExpressionLocalPosition, -1860, 1390)
    sources = dict(Pos=position, LocalPos=height, Seconds=expr(ue.MaterialExpressionTime, -1860, 1650))
    for i, name in enumerate(('Wind', 'Contact', *PARAMETERS)):
        sources[name] = expr(ue.MaterialExpressionCollectionParameter, -1370, 910 + i*231,
                             collection=mpc, parameter_name=name)
    pins = []
    for name in sources:
        pin = ue.CustomInput()
        pin.set_editor_property('input_name', name)
        pins.append(pin)
    wpo = expr(ue.MaterialExpressionCustom, -540, 1250, code=BEND, inputs=pins,
               output_type=ue.CustomMaterialOutputType.CMOT_FLOAT3, description='风浪、角色让行和脚后回弹')
    for key, source in sources.items():
        link(source, wpo, key)
    apply(wpo, ue.MaterialProperty.MP_WORLD_POSITION_OFFSET)
