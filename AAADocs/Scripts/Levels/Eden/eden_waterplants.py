"""@file eden_waterplants.py
@brief 池中睡莲与浮叶共用近景叶脉和远景色彩。沿用庭园 PCG 的场景生命周期。
"""

import unreal as ue

from eden_blueprints import AS, ROOT, need
from eden_pcg import GRAPH, LAYERS, FLORA_LODS, POND_LAYERS, POND_MESHES, add_layers, check_flora_lods, import_plant_lod
from eden_pond_contact import ripple_collection
from eden_reeds import custom
from eden_soil import ED, MP, ST

MATERIALS = ("WaterLily", "WaterLily_Field")
LAND = {"Rosettes": "Rosette", "Starlilies": "PetalStars", "Fireflies": "Fire"}
COUNTS = {"WaterLily": 78, "LilyPad": 156}
ATLAS = {"T_EdenVenation": ST.SAMPLERTYPE_MASKS, "T_EdenVenation_N": ST.SAMPLERTYPE_NORMAL}

# 叶片、花瓣、金蕊各保留独立色域。叶脉贴图只在近景采样，远处用顶点色保存明暗。
COLOR = """
float3 pigment = float3(Tint.rg,Kind.r);
float bloom = step(.40,Kind.g);
float pollen = step(.80,Kind.g);
float3 shift = lerp(float3(.83,.98,1.06),float3(1.18,1.,.84),Variation);
pigment *= lerp(shift,lerp(float3(.94,.75,1.03),float3(1.,1.13,.93),Variation),bloom);
"""
DETAIL = """
float light = saturate(.51+.49*dot(Nw,normalize(float3(.55,-.76,.27))));
float2 q = (Chart.xy-float2(.25,.25))/.230;
float r = length(q);
float angle = atan2(q.y,q.x+.00001);
float ray = sin(5.5*angle+.18*sin(19.*r+angle)+.34*sin(3.*angle));
float rib = (1.-smoothstep(.028,.126,abs(ray)))*smoothstep(.09,.36,r);
float branch = abs(sin(11.*angle + 22.*r + .55*sin(5.*angle)));
float capillary = (1.-smoothstep(.015,.126,branch))*smoothstep(.32,.65,r);
float3 leaf = pigment*(.64+.31*Marks.g+.37*light+.075*capillary);
leaf += (float3(.093,.123,.044)*rib+float3(.056,.081,.024)*Marks.r)*smoothstep(.1,.51,r);
leaf += float3(.095,.122,.077)*smoothstep(.93,1.,r);
float opening = smoothstep(.525,.986,Chart.y);
float3 shell = pigment*(.51+.32*Marks.g+.39*light+.084*Marks.r);
shell *= lerp(float3(1.,.62,.94),float3(1.11,1.,1.18),opening);
shell += float3(.188,.078,.081)*Marks.r*Marks.g+float3(.144,.088,.096)*Marks.b;
shell += float3(.19,.152,.145)*opening*opening;
return lerp(lerp(leaf,shell,bloom),pigment*(.73+.33*light),pollen);
"""
FIELD = """
return pigment*lerp(1.,.91,bloom);
"""
GLOW = """
float bloom = step(.40,Kind.g);
float pollen = step(.80,Kind.g);
return Pigment*lerp(lerp(float3(.13,.16,.166),float3(.62,.42,.52),bloom),float3(.88,.65,.37),pollen);
"""
# 与水面共用当前世界的最近一次入水记录，叶面高度只做厘米级变化。
FLOAT = """
float2 delta = WorldPos.xy-Touch.xy;
float d = length(delta);
float age = Clock-Touch.b;
float t = age-d/156.;
float pulse = smoothstep(0.,.06,t)*(1.-smoothstep(.08,.49,t));
pulse *= (1.-smoothstep(41.,115.,d))*(1.-smoothstep(.59,.89,age));
float phase = Clock*1.87+dot(WorldPos.xy,float2(.019,-.026));
float lift = .24*sin(phase)+.092*sin(phase*1.72+.74)+pulse*.84*sin(t*17.);
return float3(0.,0.,lift*(1.-smoothstep(310.,560.,distance(Eye,WorldPos))));
"""


def shade(key, mat, import_one, expr, link, apply):
    near = key == MATERIALS[0]
    kind = expr(ue.MaterialExpressionTextureCoordinate, -1410, 170, coordinate_index=2)
    inputs = dict(Tint=expr(ue.MaterialExpressionTextureCoordinate, -1410, 0, coordinate_index=1),
                  Kind=kind, Variation=expr(ue.MaterialExpressionPerInstanceRandom, -1420, 380))
    if near:
        inputs["Chart"] = expr(ue.MaterialExpressionTextureCoordinate, -1450, 580, coordinate_index=0)
        for i, (name, sampler) in enumerate(ATLAS.items()):
            tex = expr(ue.MaterialExpressionTextureSampleParameter2D, -1800, -700+340*i,
                       texture=import_one(name, False), sampler_type=sampler, parameter_name=name, group="浮叶与花丝")
            if name.endswith("_N"):
                apply(tex, MP.MP_NORMAL)
            else:
                inputs["Marks"] = tex
        inputs["Nw"] = expr(ue.MaterialExpressionPixelNormalWS, -1410, 790)
    pigment = custom(expr, link, "睡莲花色与叶脉", 0, COLOR+(DETAIL if near else FIELD), inputs)
    apply(pigment, MP.MP_BASE_COLOR)
    apply(custom(expr, link, "花心透光", 220, GLOW, dict(Pigment=pigment, Kind=kind)), MP.MP_EMISSIVE_COLOR)
    apply(expr(ue.MaterialExpressionConstant, -280, -250, r=.49), MP.MP_ROUGHNESS)
    apply(expr(ue.MaterialExpressionConstant, -280, -410, r=.25), MP.MP_SPECULAR)
    if near:
        sources = dict(WorldPos=expr(ue.MaterialExpressionWorldPosition, -1440, 1090),
                       Eye=expr(ue.MaterialExpressionCameraPositionWS, -1440, 1290),
                       Clock=expr(ue.MaterialExpressionTime, -1440, 1490),
                       Touch=expr(ue.MaterialExpressionCollectionParameter, -1440, 1690,
                                  collection=ripple_collection(), parameter_name="Impact"))
        apply(custom(expr, link, "水波与触水抬升", 540, FLOAT, sources), MP.MP_WORLD_POSITION_OFFSET)
        mat.set_editor_property("max_world_position_offset_displacement", 1.3)
    ED.layout_material_expressions(mat)
    errors = ED.recompile_material(mat)
    need(not errors, f"{key} 材质错误 {errors}")


def inspect(key, mesh, *, allow_previous=False):
    check_flora_lods(key, mesh, allow_previous=allow_previous)
    sm = ue.get_editor_subsystem(ue.StaticMeshEditorSubsystem)
    for i in range(3):
        need(mesh.get_num_sections(i) == 1 and sm.get_num_uv_channels(mesh, i) == 3, key+" 截面或 UV 缺失")
        mat = need(mesh.get_material(sm.get_lod_material_slot(mesh, i, 0)), key+" 缺少材质")
        need(mat.get_outermost().get_name() == ROOT+"/Materials/M_Eden_"+MATERIALS[min(1, i)], key+" 材质错误")
        names = sorted(tex.get_name() for tex in ED.get_used_textures(mat))
        need(names == (sorted(ATLAS) if i == 0 else []), key+" 贴图错误 "+str(names))
        moving = bool(ED.get_material_property_input_node(mat, MP.MP_WORLD_POSITION_OFFSET))
        need(moving == (i == 0), key+" 水面位移错误")
        ue.log(f"EDEN_POND_PLANT {key} LOD{i} {mat.get_name()} textures={names} wpo={moving}")


def make_plant(key, source, import_one, make_material, save, *, update=False):
    path = f"{ROOT}/Meshes/Flora/SM_Eden_{key}"
    current = AS.load_asset(path) if AS.does_asset_exist(path) else None
    if current:
        inspect(key, current, allow_previous=update)
        if not update:
            return current
    sm = ue.get_editor_subsystem(ue.StaticMeshEditorSubsystem)
    mats = [make_material(k, None, None, None) for k in MATERIALS]
    mesh = import_one("SM_"+key, True, update_mesh=bool(current))
    mesh.modify()
    if sm.get_lod_count(mesh) > 1:
        need(sm.remove_lods(mesh), key+" 不能重建分级")
    for i in (1, 2):
        filename = source / f"WaterPlants/SM_Eden_{key}_LOD{i}.fbx"
        import_plant_lod(mesh, i, filename)
    need(sm.set_lod_screen_sizes(mesh, [1.]+[v[0] for v in FLORA_LODS[key]]), key+" 未写入屏占比")
    if len(mesh.get_editor_property("static_materials")) < 2:
        mesh.add_material(mats[1])
    for i in range(2):
        mesh.set_material(i, mats[i])
    for i in range(3):
        sm.set_lod_material_slot(mesh, min(1, i), i, 0)
    inspect(key, mesh)
    save(mesh)
    return mesh


def import_foreshore(import_one, key, slots):
    """更新庭园的无碰撞岸石与旧野草。保留各自原有的 Nanite 选择。"""
    need(key in ("SM_Banks", "SM_WildGrass"), "湿岸制作不接受其他网格")
    nanite = key == "SM_Banks"
    old = need(AS.load_asset(ROOT+"/Meshes/"+key), key)
    palette = [need(AS.load_asset(ROOT+"/Materials/M_Eden_"+tag), tag) for tag in slots]
    old_slots = [old.get_material(i) for i in range(len(old.get_editor_property("static_materials")))]
    need(old_slots in (palette[:1], palette), key+" 有自定义材质，保留现场")
    need(old.get_editor_property("nanite_settings").get_editor_property("enabled") == nanite, key+" 原 Nanite 设置有变化")
    center, extent = old.get_bounds().origin, old.get_bounds().box_extent
    mesh = import_one(key, True, update_mesh=True)
    names = [str(slot.get_editor_property("material_slot_name")) for slot in mesh.get_editor_property("static_materials")]
    ue.log(f"EDEN_FORESHORE_SLOTS {key} {names}")
    need(names == slots, key+" 湿岸 FBX 材质顺序不符")
    for index, material in enumerate(palette):
        mesh.set_material(index, material)
    bounds = mesh.get_bounds()
    need((bounds.origin-center).length() < 15. and (bounds.box_extent-extent).length() < 15.,
         key+" 网格范围超出预期")
    need(mesh.get_editor_property("nanite_settings").get_editor_property("enabled") == nanite, key+" Nanite 设置变化")
    need(mesh.get_num_sections(0) == len(slots), "湿岸网格分段缺失")
    return mesh


def import_banks(source, import_one, save):
    """只替换水面和花丛网格，保留关卡实例、碰撞设置、独立睡莲和原材质。"""
    surfaces = {"Springs": "Water", "Rosettes": "Rosette", "Starlilies": "PetalStars"}
    originals = {}
    for key, tag in surfaces.items():
        path = source / f"WaterPlants/SM_{key}.fbx"
        need(path.is_file(), str(path))
        mesh = need(AS.load_asset(ROOT+"/Meshes/SM_"+key), key)
        mat = need(AS.load_asset(ROOT+"/Materials/M_Eden_"+tag), tag)
        need(mesh.get_material(0) == mat and mesh.get_num_sections(0) == 1, key+" 材质已修改")
        need(mesh.get_editor_property("nanite_settings").get_editor_property("enabled") == (key == "Rosettes"),
             key+" Nanite 配置变化")
        originals[key] = mat, mesh.get_bounds().origin, mesh.get_bounds().box_extent
    items = []
    for key, (mat, center, extent) in originals.items():
        mesh = import_one("SM_"+key, True, update_mesh=True)
        mesh.set_material(0, mat)
        bounds = mesh.get_bounds()
        if key == "Starlilies":
            # 最外圈花点已随原枝迁入 Rosettes。按原稿剩余 1410 朵五瓣野花的独立范围检查。
            need(mesh.get_num_triangles(0) == 21150, "野花数量变化")
            center = ue.Vector(6556.448, -24.098, 142.954)
            extent = ue.Vector(8975.578, 8802.215, 140.947)
        need((bounds.origin-center).length() < 15. and (bounds.box_extent-extent).length() < 15.,
             key+" 包围盒变化超过 15 厘米，检查单位和落位")
        need(mesh.get_editor_property("nanite_settings").get_editor_property("enabled") == (key == "Rosettes"),
             key+" Nanite 状态不符")
        need(mesh.get_num_sections(0) == 1 and mesh.get_material(0) == mat, key+" 导入失败")
        ue.log(f"EDEN_BANK {key} tris={mesh.get_num_triangles(0)} mat={mat.get_name()}")
        items.append(mesh)
    for mesh in items:
        save(mesh)


def make_waterplants(source, import_one, make_material, save, only_shade):
    """更新现有星庭的三个陆地网格，原位给八层 PCG 加入两层浮叶，已有层不重建。"""
    graph = need(AS.load_asset(GRAPH), "缺少星庭生态图")
    layers = len(LAYERS)
    first = len(graph.nodes) == (layers-len(POND_LAYERS))*4
    need(first or len(graph.nodes) == layers*4, "星庭生态图节点数变化")
    titles = {str(n.get_editor_property("node_title")) for n in graph.nodes}
    for key, (title, *_) in LAYERS.items():
        need((title+" · 实例" in titles) == (key not in POND_LAYERS or not first), "已有层次冲突 "+key)
    for key in MATERIALS:
        make_material(key, None, None, None, rebuild=True)
    if only_shade:
        return
    plants = {key: make_plant(key, source, import_one, make_material, save, update=True)
              for key in sorted(POND_MESHES)}
    if first:
        landscape = {}
        for key, tag in LAND.items():
            mesh = need(AS.load_asset(ROOT+"/Meshes/SM_"+key), key)
            mat = need(AS.load_asset(ROOT+"/Materials/M_Eden_"+tag), tag)
            need(mesh.get_material(0) == mat and mesh.get_num_sections(0) == 1, key+" 材质已被修改")
            landscape[key] = mat
        items = []
        for key, mat in landscape.items():
            mesh = import_one("SM_"+key, True, update_mesh=True)
            mesh.set_material(0, mat)
            need(mesh.get_num_sections(0) == 1 and mesh.get_material(0) == mat, key+" 导入失败")
            need(mesh.get_editor_property("nanite_settings").get_editor_property("enabled") == (key == "Rosettes"),
                 key+" Nanite 状态不符")
            ue.log(f"EDEN_LAND {key} tris={mesh.get_num_triangles(0)} mat={mat.get_name()}")
            items.append(mesh)
        for mesh in items:
            save(mesh)
        graph.modify()
        add_layers(graph, source, plants, POND_LAYERS)
    need(len(graph.nodes) == layers*4, "未生成睡莲和浮叶")
    ue.log(f"EDEN_AQUATIC_GRAPH layers={layers} new={first}")
