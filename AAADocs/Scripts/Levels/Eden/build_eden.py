"""@file build_eden.py
@brief 将 Blender 分层模型制作成独立可编辑地图。仅创建缺失的本场景资产，不覆盖已有地图。
"""

import math
import sys
from pathlib import Path

import unreal as ue

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
from eden_blueprints import AS, ROOT, gate_blueprint, need, step_blueprint
from eden_pcg import FLORA, make_graph, place_ecology
from eden_route import (
    COUNT,
    FIRST_X,
    FIRST_Z,
    GOAL_X,
    GOAL_Z,
    PILLARS,
    RISE,
    STRIDE,
    VISIBLE,
    position,
    verify,
)

MAP = ROOT + '/L_Eden'
SOURCE = HERE.parents[3] / 'Saved/Codex/Eden/FBX'
TOOLS = ue.AssetToolsHelpers.get_asset_tools()
ED = ue.MaterialEditingLibrary
MP = ue.MaterialProperty
CHANNEL = {
    'Sky': ['Firmament'],
    'SolarGate': ['Radiance'],
    'PrismStep': ['Glass', 'Iridescence', 'Underglow'],
    'Pillar': ['Marble', 'Iridescence'],
    'CloudSea': ['Cloudbank'],
    'DawnDust': ['Trail'],
    'Sunshaft': ['Shaft'],
    'Apples': ['Orchard'],
    'Meadow': ['Turf'],
    'Springs': ['Water'],
    'Ripples': ['PetalStars'],
    'Banks': ['Rock'],
    'Heartwood': ['Bark'],
    'BlushingCrown': ['Blossom'],
    'HangingStars': ['Fire'],
    'Wisteria': ['PetalStars'],
    'Rosettes': ['Reeds'],
    'WildGrass': ['Reeds'],
    'Starlilies': ['PetalStars'],
    'Fireflies': ['Fire'],
    'Spires': ['Mist'],
}
CHANNEL.update({key: [tag] for key, tag in FLORA.items()})
# 无透明度、无变形的密集网格交给 Nanite，玻璃、云、池面和风动小草仍走普通静态网格。
NANITE = {'Heartwood', 'BlushingCrown', 'Rosettes', 'Spires', 'Banks', 'Apples', 'Meadow'}
GAIN = {
    'Fire': 4.3,
    'PetalStars': 1.4,
    'Glass': 0.9,
    'Trail': 2.1,
    'Mist': 1.0,
    'Turf': 0.28,
    'Water': 0.44,
    'Orchard': 0.75,
    'Radiance': 4.9,
    'Shaft': 1.7,
    'Marble': 0.89,
    'Iridescence': 2.3,
    'Underglow': 1.52,
    'Cloudbank': 1.0,
    'Bark': 0.17,
    'Reeds': 0.21,
    'Rock': 0.19,
    'Blossom': 0.43,
}


def save(obj):
    need(AS.save_loaded_asset(obj, True), '保存失败 ' + obj.get_path_name())


def import_one(name, mesh):
    key = name.removeprefix('SM_')
    if key in FLORA:
        name = 'SM_Eden_' + key
    dest = ROOT + ('/Meshes/Flora' if key in FLORA else '/Meshes' if mesh else '/Textures')
    path = dest + '/' + name
    kind = ue.StaticMesh if mesh else ue.Texture2D
    if AS.does_asset_exist(path):
        item = AS.load_asset(path)
        need(isinstance(item, kind), path + ' 已被其他类型占用')
        return item
    f = SOURCE / (name + ('.fbx' if mesh else '.png'))
    need(f.is_file(), str(f))
    task = ue.AssetImportTask()
    task.set_editor_properties(
        dict(
            automated=True,
            save=False,
            replace_existing=False,
            destination_path=dest,
            destination_name=name,
            filename=str(f),
        )
    )
    if mesh:
        opt = ue.FbxImportUI()
        opt.set_editor_properties(
            dict(
                automated_import_should_detect_type=False,
                import_as_skeletal=False,
                import_mesh=True,
                import_materials=False,
                import_textures=False,
                import_animations=False,
                mesh_type_to_import=ue.FBXImportType.FBXIT_STATIC_MESH,
            )
        )
        details = opt.get_editor_property('static_mesh_import_data')
        details.set_editor_properties(
            dict(
                combine_meshes=True,
                auto_generate_collision=False,
                build_nanite=key in NANITE,
                convert_scene=False,
                convert_scene_unit=True,
                generate_lightmap_u_vs=False,
                import_uniform_scale=1.0,
                normal_import_method=ue.FBXNormalImportMethod.FBXNIM_IMPORT_NORMALS,
            )
        )
        task.set_editor_property('options', opt)
        task.set_editor_property('factory', ue.FbxFactory())
    TOOLS.import_asset_tasks([task])
    objects = task.get_objects()
    item = next((o for o in objects if isinstance(o, kind) and o.get_name() == name), None)
    need(item, '未能导入 ' + name + ' ' + str([o.get_path_name() for o in objects]))
    if mesh:
        bounds = item.get_bounds()
        ue.log('EDEN_MESH ' + name + ' ' + str(bounds.origin) + ' ' + str(bounds.box_extent))
        if name == 'SM_PrismStep':
            size = bounds.box_extent
            need(abs(size.x - 29.5) < 1 and abs(size.y - 242) < 1, '台阶导入单位或朝向错误')
            # 光幕比踏板深 1.35 m，只给玻璃实心部分配置简单碰撞。
            body = need(item.get_editor_property('body_setup'), '踏面物理体')
            geometry = body.get_editor_property('agg_geom')
            solid = ue.KBoxElem()
            solid.set_editor_properties(dict(center=ue.Vector(0.0, 0.0, -5.0), x=59.0, y=480.0, z=10.0))
            geometry.set_editor_property('box_elems', [solid])
            body.set_editor_property('agg_geom', geometry)
            need(
                len(body.get_editor_property('agg_geom').get_editor_property('box_elems')) == 1, '踏面碰撞体数量'
            )
        if name == 'SM_SolarGate':
            need(abs(bounds.origin.x - 86.93) < 1, '白光应在踏板前方')
        if name == 'SM_Meadow':
            need(abs(bounds.origin.x - 6384) < 4, '地面单位或轴向错误')
            body = need(item.get_editor_property('body_setup'), '地面物理体')
            body.set_editor_property('collision_trace_flag', ue.CollisionTraceFlag.CTF_USE_COMPLEX_AS_SIMPLE)
    if not mesh:
        save(item)
    return item


def progress_collection():
    name = 'MPC_EdenAscent'
    path = ROOT + '/Materials/' + name
    if AS.does_asset_exist(path):
        obj = need(AS.load_asset(path), path)
        names = [
            str(it.get_editor_property('parameter_name')) for it in obj.get_editor_property('scalar_parameters')
        ]
        need(names == ['Progress'], path + ' 参数冲突')
        return obj
    obj = need(
        TOOLS.create_asset(
            name, ROOT + '/Materials', ue.MaterialParameterCollection, ue.MaterialParameterCollectionFactoryNew()
        ),
        path,
    )
    entry = ue.CollectionScalarParameter()
    entry.set_editor_properties(dict(parameter_name='Progress', default_value=0.0))
    obj.set_editor_property('scalar_parameters', [entry])
    save(obj)
    return obj


def make_material(key, sky, stars, progress, *, rebuild=False):
    dest = ROOT + '/Materials'
    name = 'M_Eden_' + key
    path = dest + '/' + name
    if AS.does_asset_exist(path):
        mat = need(AS.load_asset(path), path)
        if not rebuild:
            return mat
        mat.modify()
        ED.delete_all_material_expressions(mat)
    else:
        mat = need(TOOLS.create_asset(name, dest, ue.Material, ue.MaterialFactoryNew()), name)
    if any(key in CHANNEL[k] for k in NANITE):
        ED.set_base_material_usage(mat, ue.MaterialUsage.MATUSAGE_NANITE, True)
    if key in FLORA.values():
        ED.set_base_material_usage(mat, ue.MaterialUsage.MATUSAGE_INSTANCED_STATIC_MESHES, True)
    mat.set_editor_property('two_sided', key != 'Cloudbank')
    lit = key in ('Rock', 'Reeds', 'Turf', 'Water', 'Blossom', 'Bark', 'Orchard')
    if not lit:
        mat.set_editor_property('shading_model', ue.MaterialShadingModel.MSM_UNLIT)
    if key in ('Glass', 'Radiance', 'Underglow', 'Shaft'):
        mat.set_editor_property('blend_mode', ue.BlendMode.BLEND_TRANSLUCENT)
    if key in ('Marble', 'Iridescence'):
        mat.set_editor_property('blend_mode', ue.BlendMode.BLEND_OPAQUE)

    def expr(cls, x, y, **fields):
        node = need(ED.create_material_expression(mat, cls, x, y), name)
        if fields:
            node.set_editor_properties(fields)
        return node

    def link(src, dest, pin, output=''):
        need(ED.connect_material_expressions(src, output, dest, pin), name + ' ' + pin)

    def apply(src, prop, output=''):
        need(ED.connect_material_property(src, output, prop), name + ' ' + str(prop))

    def constant(v, y):
        return expr(ue.MaterialExpressionConstant, -190, y, r=float(v))

    if key == 'Firmament':
        base = expr(ue.MaterialExpressionTextureSample, -870, -240, texture=sky)
        starsrc = expr(ue.MaterialExpressionTextureSample, -870, 150, texture=stars)
        uv = expr(ue.MaterialExpressionTextureCoordinate, -840, 550)
        tempo = expr(ue.MaterialExpressionTime, -840, 750)
        terms = {
            'EdenSky': (base, 'RGB'),
            'StarField': (starsrc, 'RGB'),
            'SphereUV': (uv, ''),
            'Seconds': (tempo, ''),
            'Eye': (expr(ue.MaterialExpressionCameraPositionWS, -855, 930), ''),
            'Look': (expr(ue.MaterialExpressionCameraVectorWS, -850, 1100), ''),
            'Route': (
                expr(
                    ue.MaterialExpressionCollectionParameter,
                    -860,
                    1390,
                    collection=progress,
                    parameter_name='Progress',
                ),
                '',
            ),
        }
        code = """float2 st=floor(SphereUV*float2(880,440));
float seed=frac(sin(dot(st,float2(32.3,80.1)))*1986.63);
float pulse=.5+.5*sin(Seconds*(1.4+seed*1.8)+seed*35.);
float3 stellar=StarField*(1.35+4.0*pulse*pulse);
float3 dawn=lerp(float3(1.,.4,.34),float3(.006,.061,.26),smoothstep(-.08,.76,-Look.z));
float3 deep=lerp(float3(.003,.009,.045),float3(.0005,.001,.003),smoothstep(0.,.8,-Look.z));
float s=saturate(Route/99.);
float space=saturate((s-.5)/.45);
float3 later=lerp(float3(1.,.52,.395),float3(.012,.013,.039),smoothstep(-.1,.77,-Look.z));
dawn=lerp(dawn,later,saturate((s-.2)/.25));
float3 ascent=lerp(dawn,deep,space)+stellar*pow(space,2.7);
float angle=-Look.y*.7+Look.z*.44+.02*sin(Look.x*12.+Seconds*.12);
float beam=.48+.18*sin(49.*angle+Seconds*.51)+.1*sin(140.*angle-Seconds*.4);
ascent+=float3(1.6,1.14,1.)*beam*smoothstep(.76,1.,s)*smoothstep(-.25,.7,-Look.z-.23*Look.x);
return lerp(EdenSky*1.12+stellar,ascent,smoothstep(7700.,8500.,Eye.z));"""
    else:
        terms = {
            'C0': (expr(ue.MaterialExpressionTextureCoordinate, -840, 0, coordinate_index=1), ''),
            'C1': (expr(ue.MaterialExpressionTextureCoordinate, -840, 200, coordinate_index=2), ''),
        }
        code = 'float3 col=max(0,float3(C0.x,C0.y,C1.x));\n'
        if key in (
            'Turf',
            'Rock',
            'Bark',
            'Water',
            'Fire',
            'PetalStars',
            'Cloudbank',
            'Orchard',
            'Iridescence',
            'Marble',
            'Glass',
        ):
            terms['CoordWS'] = (expr(ue.MaterialExpressionWorldPosition, -870, 450), '')
            terms['Seconds'] = (expr(ue.MaterialExpressionTime, -870, 640), '')
            code += 'float3 p=CoordWS*.01;\n'
        if key == 'Turf':
            code += '''float2 z=p.xy*1.6;
float v=.0;float amp=.32;
for(int i=0;i<4;++i){
  float2 f=frac(z);f=f*f*(3.-2.*f);
  float2 id=floor(z);float r=dot(id,float2(1,61));
  float4 h=frac(sin(r+float4(0,1,61,62))*4275.733);
  v+=amp*lerp(lerp(h.x,h.y,f.x),lerp(h.z,h.w,f.x),f.y);
  z=z*2.37+12.;amp*=.53;}
col*=.47+v;
// 距离变远时衰减单叶笔触，避免远处细纹闪烁。
float2 q=p.xy*8.4;
float span=length(fwidth(q));
float coverage=1.-smoothstep(.24,.92,span);
float2 swath=sin(p.yx*.71+p.xy*1.27)+sin(p.xy*3.04-.9*p.yx);
col*=float3(.94,1.,.96)+float3(.093,.042,-.04)*swath.y;
if(coverage>0.001){
  float blade=0.;
  [unroll] for(int j=0;j<3;j++){
    float2 tile=q+float2(.331,.57)*j;
    float2 local=frac(tile)-.5;
    float3 h=frac(float3(floor(tile).xyx)*float3(.1031,.11369,.13787));
    h+=dot(h,h.yzx+19.19);
    float2 seed=frac((h.xx+h.yz)*h.zy);
    float a=seed.x*4.1+swath.x*.55;
    float2 dir=float2(cos(a),sin(a));
    float2 uv=float2(dot(local,dir),dot(local,float2(-dir.y,dir.x)));
    uv.y+=uv.x*uv.x*.21;
    float len=.18+.25*seed.y;
    float weight=saturate(1.-abs(uv.x)/len);
    blade+=weight*(1.-smoothstep(0.,.038+span*.45,abs(uv.y)))*(.12/(.12+span))*(seed.x-.29);
  }
  col+=coverage*blade*float3(.100,.165,.049);
}
'''
        elif key == 'Rock':
            code += '''float2 uv=p.xy+float2(.57,-.69)*p.z;
float2 grid=uv*5.;
float noiseSum=0.;
float power=.49;
[unroll] for(int i=0;i<5;i++) {
    float2 f=frac(grid);
    f=f*f*(3.-2.*f);
    float s=dot(floor(grid),float2(1.,53.));
    float4 r=frac(sin(s+float4(0.,1.,53.,54.))*3654.357);
    noiseSum+=power*lerp(lerp(r.x,r.y,f.x),lerp(r.z,r.w,f.x),f.y);
    power*=.53;
    grid=2.08*mul(float2x2(.8,.6,-.6,.8),grid);
}
float stripe=dot(p,float3(2.6,-2.1,18.))+noiseSum*4.;
float vein=1.-smoothstep(.015,.151+fwidth(stripe)*.24,abs(sin(stripe)));
float moss=smoothstep(.49,.76,noiseSum+.12*sin(uv.x*2.+uv.y)-.05);
col*=.32+.98*noiseSum+.18*sin(stripe*.78);
col+=float3(.052,.050,.044)*vein*(1.-smoothstep(.34,1.3,fwidth(stripe)));
col=lerp(col,float3(.048,.101,.039)*(.53+noiseSum),.76*moss);
'''
        elif key == 'Water':
            terms['ViewToEye'] = (expr(ue.MaterialExpressionCameraVectorWS, -840, 875), '')
            terms['ReflectedSky'] = (expr(ue.MaterialExpressionTextureObject, -840, 1160, texture=sky), '')
            terms['ReflectedStars'] = (expr(ue.MaterialExpressionTextureObject, -840, 1450, texture=stars), '')
            code += '''float v=sin(p.y*10+sin(p.x*3+Seconds)+Seconds*1.1)+sin(p.x*5+p.y*22-Seconds*1.42);
float3 ray=normalize(ViewToEye*float3(-1.,-1.,2.85));
float2 uv=float2(.5+atan2(ray.y,ray.x)/6.283185,.5-asin(clamp(ray.z,-1.,1.))/3.1415927);
uv.y+=.004*v;
col=lerp(col,Texture2DSample(ReflectedSky,ReflectedSkySampler,uv).rgb,.69);
col+=Texture2DSample(ReflectedStars,ReflectedStarsSampler,uv).rgb*1.65;
col+=pow(saturate(v*.5),14.)*float3(.1,.57,.65);'''
        elif key == 'Bark':
            code += '''float2 z=p.xy+float2(sin(.7*p.z+p.x*.7),sin(.58*p.z+p.y*.8))*.107;
float broad=sin(z.x*6.+sin(z.y*8.)+.54*p.z)+sin(z.y*7.5-.5*p.z);
float fine=abs(sin(z.y*45.+22.*z.x+2.*broad+sin(p.z*3.)));
col*=.49+.16*broad+.23*smoothstep(.08,.34,fine);'''
        elif key == 'Cloudbank':
            terms['Route'] = (
                expr(
                    ue.MaterialExpressionCollectionParameter,
                    -860,
                    875,
                    collection=progress,
                    parameter_name='Progress',
                ),
                '',
            )
            code += 'col=lerp(col,float3(.003,.006,.016),.98*smoothstep(49.5,74.25,Route));'
        elif key == 'Orchard':
            code += 'col*=1.+.28*cos(Seconds*.8+p.x*.43+float3(0.,2.094,4.188));'
        elif key in ('Glass', 'Iridescence', 'Marble'):
            code += 'float3 prism=.82+.17*cos(p.x*.44+Seconds*.32+float3(.0,2.094,4.188));'
            code += 'col=prism;' if key == 'Iridescence' else 'col*=prism;'
        elif key == 'Radiance':
            terms['Route'] = (
                expr(
                    ue.MaterialExpressionCollectionParameter,
                    -860,
                    875,
                    collection=progress,
                    parameter_name='Progress',
                ),
                '',
            )
            code += 'col=float3(1.,.89,.78)*(.015+.985*smoothstep(73.,97.,Route));'
        elif key == 'Shaft':
            code += 'col=float3(1.,.72,.38);'
        elif key == 'Underglow':
            code += 'col=float3(.65,.84,1.);'
        elif key in ('Fire', 'PetalStars'):
            code += 'col*=.92+.18*sin(Seconds*2.2+dot(p,float3(2,1,1)));'
        code += '\nreturn col;'
    shader = expr(ue.MaterialExpressionCustom, -520, 15)
    inp = []
    for keyname in terms:
        slot = ue.CustomInput()
        slot.set_editor_property('input_name', keyname)
        inp.append(slot)
    shader.set_editor_properties(
        dict(
            inputs=inp,
            code=code,
            description='星空与极光' if key == 'Firmament' else '星庭线性色彩和表面变化',
            output_type=ue.CustomMaterialOutputType.CMOT_FLOAT3,
        )
    )
    for k, (src, pin) in terms.items():
        link(src, shader, k, pin)
    if lit:
        apply(shader, MP.MP_BASE_COLOR)
        apply(constant(0.13 if key == 'Water' else 0.81, 310), MP.MP_ROUGHNESS)
        if key == 'Water':
            apply(constant(0.59, 510), MP.MP_METALLIC)
    # 升降只影响边缘显示网格。脚下六阶保持原位，碰撞不随材质变化。
    if key in ('Glass', 'Iridescence', 'Marble', 'Underglow'):
        center = expr(ue.MaterialExpressionActorPositionWS, -1110, -450)
        phase = expr(
            ue.MaterialExpressionCollectionParameter, -1110, -740, collection=progress, parameter_name='Progress'
        )

        def motion_node(y, kind, body):
            inputs = []
            for name_in in ('Anchor', 'PlayerStep'):
                prop = ue.CustomInput()
                prop.set_editor_property('input_name', name_in)
                inputs.append(prop)
            n = expr(
                ue.MaterialExpressionCustom,
                -650,
                y,
                inputs=inputs,
                code=body,
                output_type=kind,
                description='边缘阶梯',
            )
            link(center, n, 'Anchor')
            link(phase, n, 'PlayerStep')
            return n

        basis = f'''float t=clamp(PlayerStep,0.,{COUNT - 1}.);
float i=round((Anchor.x-({FIRST_X}.))/{STRIDE}.);
float d=max(i-max(9.,t),min(89.,t)-i);
'''
        motion = (
            basis
            + '''float factor=saturate((d-6.)/4.6);
float dir=abs(fmod(i+1.,30.)-15.)<1.5?-1.:1.;
return float3(0.,0.,dir*240.*factor*factor*factor);'''
        )
        apply(motion_node(-465, ue.CustomMaterialOutputType.CMOT_FLOAT3, motion), MP.MP_WORLD_POSITION_OFFSET)
        if key in ('Glass', 'Underglow'):
            attenuation = motion_node(
                -850,
                ue.CustomMaterialOutputType.CMOT_FLOAT1,
                basis + 'return (1.-smoothstep(9.5,10.5,d))*(1.-.64*smoothstep(6.,10.,d));',
            )
    if key in ('Radiance', 'Shaft', 'Underglow'):
        red = expr(ue.MaterialExpressionComponentMask, -300, 510, r=True, g=False, b=False, a=False)
        link(terms['C0'][0], red, '')
        if key == 'Underglow':
            glow = expr(ue.MaterialExpressionMultiply, 5, 490)
            link(red, glow, 'A')
            link(attenuation, glow, 'B')
            apply(glow, MP.MP_OPACITY)
        elif key == 'Radiance':
            channels = []
            for name in ('Level', 'Journey'):
                slot = ue.CustomInput()
                slot.set_editor_property('input_name', name)
                channels.append(slot)
            soft = expr(
                ue.MaterialExpressionCustom,
                -520,
                800,
                code='return Level*(.01+.99*smoothstep(73.,97.,Journey));',
                output_type=ue.CustomMaterialOutputType.CMOT_FLOAT1,
                inputs=channels,
            )
            link(red, soft, 'Level')
            link(terms['Route'][0], soft, 'Journey')
            apply(soft, MP.MP_OPACITY)
        else:
            apply(red, MP.MP_OPACITY)
    if key == 'Glass':
        edge = expr(ue.MaterialExpressionFresnel, -540, 530, exponent=2.4, base_reflect_fraction=0.3)
        blend = expr(ue.MaterialExpressionMultiply, -260, 600)
        link(edge, blend, 'A')
        link(attenuation, blend, 'B')
        apply(blend, MP.MP_OPACITY)
    if key == 'Firmament':
        apply(shader, MP.MP_EMISSIVE_COLOR)
    else:
        scale = expr(ue.MaterialExpressionMultiply, -175, 45, const_b=GAIN[key])
        link(shader, scale, 'A')
        apply(scale, MP.MP_EMISSIVE_COLOR)
    ED.layout_material_expressions(mat)
    errors = ED.recompile_material(mat)
    if errors:
        raise RuntimeError(name + ' ' + str(errors))
    save(mat)
    return mat


def make_meshes(progress):
    sky = import_one('T_EdenSky', False)
    stars = import_one('T_EdenStars', False)
    palette = {
        k: make_material(k, sky, stars, progress) for k in sorted({v for vs in CHANNEL.values() for v in vs})
    }
    meshes = {}
    for key, slots in CHANNEL.items():
        mesh = import_one('SM_' + key, True)
        array = mesh.get_editor_property('static_materials')
        need(len(array) >= len(slots), '缺少材质槽 ' + key)
        used = set()
        for i, slot in enumerate(array):
            tag = str(slot.get_editor_property('material_slot_name'))
            if len(slots) == 1:
                tag = slots[0]
            need(tag in palette, '未识别材质槽 ' + key + ' ' + tag)
            used.add(tag)
            if mesh.get_material(i) != palette[tag]:
                mesh.set_material(i, palette[tag])
        need(set(slots).issubset(used), '槽名与模型不一致 ' + key)
        save(mesh)
        meshes[key] = mesh
    return meshes


class Garden:
    def __init__(self, world, meshes):
        self.world = world
        self.actors = ue.get_editor_subsystem(ue.EditorActorSubsystem)
        self.meshes = meshes
        self.cube = need(ue.load_asset('/Engine/BasicShapes/Cube'), '碰撞盒')

    def spawn(self, cls, name, xyz, group, angles=(0, 0, 0)):
        p, y, r = angles
        obj = need(
            self.actors.spawn_actor_from_class(cls, ue.Vector(*xyz), ue.Rotator(pitch=p, yaw=y, roll=r)), name
        )
        obj.set_actor_label(name)
        obj.set_folder_path('Eden/' + group)
        return obj

    def place(self, key, name, where, group, bp=None):
        a = self.spawn(bp or ue.StaticMeshActor, name, where, group)
        c = a.get_component_by_class(ue.StaticMeshComponent)
        c.set_mobility(ue.ComponentMobility.MOVABLE if bp else ue.ComponentMobility.STATIC)
        c.set_static_mesh(self.meshes[key])
        if key in ('Pillar', 'PrismStep'):
            c.set_editor_property('bounds_scale', 2.3)
        c.set_collision_profile_name('BlockAll' if key == 'Meadow' else 'NoCollision')
        if key in (
            'Sky',
            'Spires',
            'Fireflies',
            'HangingStars',
            'Ripples',
            'WildGrass',
            'PrismStep',
            'Springs',
            'CloudSea',
            'SolarGate',
            'Pillar',
            'DawnDust',
            'Sunshaft',
        ):
            c.set_cast_shadow(False)
        return a

    @staticmethod
    def stair_collision(c):
        # 从引擎的无碰撞预设取出忽略响应，避免 Python 中同名的碰撞结构体遮挡枚举。
        c.set_collision_profile_name('NoCollision')
        channel = ue.CollisionChannel.ECC_CAMERA
        ignore = c.get_collision_response_to_channel(channel)
        c.set_collision_profile_name('BlockAll')
        c.set_collision_response_to_channel(channel, ignore)

    def boundary(self, name, where, size, pitch=0):
        wall = self.spawn(ue.StaticMeshActor, name, where, 'Collision', (pitch, 0, 0))
        c = wall.static_mesh_component
        c.set_static_mesh(self.cube)
        c.set_collision_profile_name('BlockAll')
        if name.startswith(('阶梯', '起点', '终点')):
            self.stair_collision(c)
        c.set_cast_shadow(False)
        c.set_visibility(False)
        wall.set_actor_hidden_in_game(True)
        wall.set_actor_scale3d(ue.Vector(*(axis / 100 for axis in size)))

    def walk_surface(self):
        # 胶囊沿固定坡面行走，脚下的平均踏面高度不变，循环踏板不再充当角色移动基座。
        pitch = math.atan2(RISE, STRIDE)
        half_height = 9
        center = ((GOAL_X + FIRST_X) / 2, 0, (FIRST_Z + GOAL_Z) / 2 - half_height / math.cos(pitch))
        self.boundary(
            '阶梯承重坡',
            center,
            (COUNT * math.hypot(STRIDE, RISE) + 12, 480, 2 * half_height),
            math.degrees(pitch),
        )

    def light(self):
        sun = self.spawn(ue.DirectionalLight, '月光', (0, 0, 9000), 'Light', (-43, 39, 0))
        c = sun.get_component_by_class(ue.DirectionalLightComponent)
        c.set_mobility(ue.ComponentMobility.MOVABLE)
        c.set_intensity(1.75)
        c.set_light_color(ue.LinearColor(0.56, 0.76, 1))
        ambient = self.spawn(ue.SkyLight, '星夜环境光', (0, 0, 2300), 'Light')
        fill = ambient.light_component
        fill.set_mobility(ue.ComponentMobility.MOVABLE)
        fill.set_editor_property('source_type', ue.SkyLightSourceType.SLS_SPECIFIED_CUBEMAP)
        fill.set_cubemap(need(ue.load_asset('/Engine/MapTemplates/Sky/DaylightAmbientCubemap'), '漫反射环境'))
        fill.set_editor_property('lower_hemisphere_is_black', False)
        fill.set_light_color(ue.LinearColor(0.5, 0.72, 1))
        fill.set_intensity(0.39)
        for label, xyz, radius, power, col in [
            ('心木', (11400, -500, 1500), 3920, 560, (1, 0.56, 0.32)),
            ('花穗', (9600, 2200, 2800), 5300, 820, (1, 0.74, 0.35)),
            ('池光', (4000, -5600, 600), 3300, 340, (0.1, 0.78, 1)),
            ('晨露', (620, -530, 330), 1200, 55, (0.31, 0.73, 1)),
        ]:
            o = self.spawn(ue.PointLight, label, xyz, 'Light')
            lamp = o.light_component
            lamp.set_mobility(ue.ComponentMobility.MOVABLE)
            lamp.set_light_color(ue.LinearColor(*col))
            lamp.set_intensity(power)
            lamp.set_attenuation_radius(radius)
            lamp.set_cast_shadows(False)
        pp = self.spawn(ue.PostProcessVolume, '夜景曝光与柔光', (0, 0, 0), 'Light')
        pp.set_editor_property('unbound', True)
        settings = pp.get_editor_property('settings')
        for field, value in [
            ('auto_exposure_min_brightness', 0.0),
            ('auto_exposure_max_brightness', 0.0),
            ('auto_exposure_bias', 0.05),
            ('bloom_intensity', 0.58),
            ('vignette_intensity', 0.29),
        ]:
            settings.set_editor_property('override_' + field, True)
            settings.set_editor_property(field, value)
        pp.set_editor_property('settings', settings)

    def layout(self, steps, exit_gate):
        for k, name, group in [
            ('Sky', '极光与星幕', 'Sky'),
            ('Spires', '山谷与针叶林', 'Sky'),
            ('Meadow', '草地与浅池地形', 'Meadow'),
            ('Springs', '三处水面', 'Meadow'),
            ('Ripples', '碎光', 'Meadow'),
            ('WildGrass', '野草', 'Meadow'),
            ('Starlilies', '野花与睡莲', 'Meadow'),
            ('Rosettes', '灌木', 'Meadow'),
            ('Banks', '溪石和入口小径', 'Meadow'),
            ('Fireflies', '萤火虫', 'Meadow'),
            ('Heartwood', '古树主干与盘根', 'Tree'),
            ('Apples', '苹果', 'Tree'),
            ('Sunshaft', '穿林光', 'Tree'),
            ('BlushingCrown', '绿冠', 'Tree'),
            ('HangingStars', '树下星灯', 'Tree'),
            ('Wisteria', '垂花与花瓣', 'Tree'),
        ]:
            self.place(k, name, (0, 0, 0), group)
        for i in range(VISIBLE):
            self.place('PrismStep', '玻璃踏面_%02d' % (i + 1), position(i), 'Stairs', steps)
        self.place('CloudSea', '暖霞与云海', (-16900, 0, 9000), 'Stairs')
        self.place('DawnDust', '阶边星屑', (FIRST_X, 0, FIRST_Z), 'Stairs')
        for index in PILLARS:
            self.place('Pillar', '星柱_%02d' % (index + 1), position(index), 'Stairs')
        self.place('SolarGate', '白光尽头', (GOAL_X + 86, 0, GOAL_Z), 'Stairs')
        gate = self.spawn(exit_gate, '末级白光传送', (GOAL_X + 30, 0, GOAL_Z + 106), 'Stairs')
        gate.get_component_by_class(ue.BoxComponent).set_box_extent(ue.Vector(14, 252, 149))
        self.spawn(ue.PlayerStart, '阶梯起点', (FIRST_X, 0, FIRST_Z + 110), 'Stairs')
        self.walk_surface()
        self.boundary('终点止步', (GOAL_X + 67, 0, GOAL_Z + 105), (16, 520, 320))
        self.boundary('起点止步', (FIRST_X - 63, 0, FIRST_Z + 105), (16, 520, 320))
        for side in (-1, 1):
            self.boundary(
                '阶梯侧缘 ' + str(side),
                ((GOAL_X + FIRST_X) / 2, side * 250, (FIRST_Z + GOAL_Z) / 2 + 80),
                (6750, 15, 420),
                21.161,
            )
            self.boundary('林间边界 ' + str(side), (6100, side * 10300, 300), (23800, 50, 1300))
        self.boundary('树干碰撞', (12600, 200, 780), (1150, 1090, 1740))
        self.boundary('山谷后缘', (-5280, 0, 300), (50, 21400, 1300))
        self.boundary('山谷尽头', (17640, 0, 300), (50, 21400, 1300))
        self.light()


def build():
    verify()
    need(not AS.does_asset_exist(MAP), '已有星庭地图，拒绝覆盖')
    mode = need(ue.load_class(None, '/Game/BP/GamePlay/BP_GameMode.BP_GameMode_C'), '项目 GameMode')
    progress = progress_collection()
    stair = step_blueprint()
    gate = gate_blueprint(progress)
    meshes = make_meshes(progress)
    ecology = make_graph(SOURCE, meshes)
    world = need(ue.EditorLoadingAndSavingUtils.new_blank_map(False), '无法建立空地图')
    world.get_world_settings().set_editor_property('default_game_mode', mode)
    garden = Garden(world, meshes)
    garden.layout(stair, gate)
    place_ecology(garden, ecology)
    need(len(ue.GameplayStatics.get_all_actors_of_class(world, stair)) == VISIBLE, '踏板数量与要求不符')
    need(ue.EditorLoadingAndSavingUtils.save_map(world, MAP), '地图保存失败')
    ue.log('EDEN_MAP_OK ' + MAP)


if __name__ == '__main__':
    import traceback

    try:
        build()
    except Exception:
        ue.log_error(traceback.format_exc())
    finally:
        ue.SystemLibrary.quit_editor()
