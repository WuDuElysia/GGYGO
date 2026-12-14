"""@file eden_reeds.py
@brief 制作香蒲近景绒面、带风中景及远景静态材质。三档独立网格共用一个 PCG 原型。
"""

import unreal as ue

from eden_blueprints import AS, ROOT, need
from eden_breeze import collection
from eden_pcg import FLORA_LODS, check_flora_lods
from eden_soil import CM, ED, MP, ST, TC, load_texture_set

MATERIALS = ("Cattail", "Cattail_Wind", "Cattail_Field")
MESH = ROOT + "/Meshes/Flora/SM_Eden_Cattail"
GRAIN = "T_EdenCattail_Grain"
NORMAL = "T_EdenCattail_N"


def custom(expr, link, label, y, code, sources):
    inputs = []
    for name in sources:
        slot = ue.CustomInput()
        slot.set_editor_property("input_name", name)
        inputs.append(slot)
    result = expr(ue.MaterialExpressionCustom, -510, y, inputs=inputs, output_type=CM.CMOT_FLOAT3,
                  description=label, code=code)
    for name, node in sources.items():
        link(node, result, name)
    return result


# 只在穗轴和近叶上读取纹理。叶面沿脊显出透光，种粒挤压处积暗，丝毛掠射时泛出暖光。
DETAIL = """
float nap = smoothstep(.1,.8,Blade.y);
float3 c = float3(Tint.xy,Blade.x);
float3 g = Grain.rgb;
float3 fiber = float3(1.,.68,.28);
float3 fleck = c*(.52+.87*g.r)*(1.-.09*g.b);
fleck += fiber*(.165*g.g+.022*g.r);
float3 rib = c*(.69+.58*g.r)+float3(.075,.105,.031)*g.g;
float3 pigment = lerp(rib,fleck,nap);
float3 edge = lerp(float3(.055,.129,.081),fiber*(.51+.195*g.g),nap);
// 月光侧强调纤维切向反射，背侧保留红赭色。轻微色温差跟随实例。
float light = smoothstep(-.75,.95,dot(Surface,float3(-.82,-.28,.5)));
float3 diffuse = lerp(float3(.70,.57,.59),float3(1.05,1.08,.91),light);
pigment *= lerp(float3(1.,1.,1.),diffuse,nap);
return (pigment+edge*Rim)*lerp(float3(.94,.82,.87),float3(1.05,1.09,1.02),Variation);
"""

# 局部高度保持硬茎的连续弯曲。与草地共用阵风传播方向、接触点和强度。
BEND = """
float h = max(0.,Local.z);
float2 axis = float2(.815,.579);
float2 p = Pos.xy*.01;
float gust = sin(dot(p,float2(.86,.63))-Clock*2.12+.85*sin(p.y*.45+Clock*.47));
float t = saturate(h*.009);
float2 delta = Pos.xy-Footprint.xy;
float d = length(delta);
float sway = (.032+.043*gust)*Wind;
float push = (1.-smoothstep(14.,80.,d))*(1.-smoothstep(105.,152.,abs(Pos.z-Footprint.z)))*Contact;
float2 tilt = axis*sway+push*.41*delta/max(20.,d);
float weight = t*(1.-smoothstep(1050.,1710.,distance(Eye,Pos)));
return min(h,154.)*weight*float3(tilt,-.5*weight*dot(tilt,tilt));
"""


def shade(key, material, import_one, save, expr, link, apply):
    """近景共用两张图，中景只保留运动和配色，远景省去贴图及顶点位移。"""
    detail, motion = key == MATERIALS[0], key != MATERIALS[2]
    tones = dict(Tint=expr(ue.MaterialExpressionTextureCoordinate, -1140, 70, coordinate_index=1),
                 Blade=expr(ue.MaterialExpressionTextureCoordinate, -1140, 240, coordinate_index=2))
    if detail:
        textures = load_texture_set(import_one, save, {GRAIN: TC.TC_MASKS, NORMAL: TC.TC_NORMALMAP})
        for i, (name, sampler) in enumerate(((GRAIN, ST.SAMPLERTYPE_MASKS), (NORMAL, ST.SAMPLERTYPE_NORMAL))):
            tex = expr(ue.MaterialExpressionTextureSampleParameter2D, -1460, -800+i*400,
                       texture=textures[name], sampler_type=sampler, parameter_name=name, group="穗粒与叶脉")
            if name == NORMAL:
                apply(tex, MP.MP_NORMAL)
            else:
                tones["Grain"] = tex
        tones["Surface"] = expr(ue.MaterialExpressionPixelNormalWS, -1440, 425)
        tones["Variation"] = expr(ue.MaterialExpressionPerInstanceRandom, -1420, 615)
        tones["Rim"] = expr(ue.MaterialExpressionFresnel, -1110, 475, exponent=2.2, base_reflect_fraction=.018)
        color = custom(expr, link, "金棕种粒、绒毛和青叶脉络", 40, DETAIL, tones)
    else:
        color = custom(expr, link, "远处保留穗叶原色", 40,
                       "return float3(Tint.xy,Blade.x)+Blade.y*float3(.066,.044,.018);", tones)
    apply(color, MP.MP_BASE_COLOR)
    fill = expr(ue.MaterialExpressionMultiply, -220, 155, const_b=.228)
    link(color, fill, "A")
    apply(fill, MP.MP_EMISSIVE_COLOR)
    for i, (prop, scalar) in enumerate(((MP.MP_ROUGHNESS, .78), (MP.MP_SPECULAR, .19))):
        apply(expr(ue.MaterialExpressionConstant, -280, 350+125*i, r=scalar), prop)
    if motion:
        mpc = collection()
        sources = dict(Pos=expr(ue.MaterialExpressionWorldPosition, -1850, 680),
                       Local=expr(ue.MaterialExpressionLocalPosition, -1850, 875),
                       Eye=expr(ue.MaterialExpressionCameraPositionWS, -1850, 1090),
                       Clock=expr(ue.MaterialExpressionTime, -1850, 1290))
        for i, name in enumerate(("Wind", "Contact", "Footprint")):
            sources[name] = expr(ue.MaterialExpressionCollectionParameter, -1380, 745+i*215,
                                 collection=mpc, parameter_name=name)
        apply(custom(expr, link, "水岸风动与近身拨叶", 960, BEND, sources), MP.MP_WORLD_POSITION_OFFSET)
        material.set_editor_property("max_world_position_offset_displacement", 80.)
    ED.layout_material_expressions(material)
    errors = ED.recompile_material(material)
    need(not errors, f"{key} 材质错误 {errors}")


def inspect(mesh):
    """检查真正参与绘制的截面、纹理以及各档预算。"""
    sm = ue.get_editor_subsystem(ue.StaticMeshEditorSubsystem)
    check_flora_lods("Cattail", mesh)
    for i, (key, budget) in enumerate(zip(MATERIALS, (4384, 572, 106))):
        faces = mesh.get_num_triangles(i)
        need(faces == budget, f"香蒲第 {i} 档面数异常 {faces}")
        need(mesh.get_num_sections(i) == 1 and sm.get_num_uv_channels(mesh, i) == 3, "香蒲截面或 UV 缺失")
        mat = mesh.get_material(sm.get_lod_material_slot(mesh, i, 0))
        need(mat and mat.get_outermost().get_name() == ROOT + "/Materials/M_Eden_" + key, "香蒲材质层级错误")
        names = sorted(tex.get_name() for tex in ED.get_used_textures(mat))
        need(names == ([GRAIN, NORMAL] if not i else []), "香蒲纹理错误 " + str(names))
        moving = bool(ED.get_material_property_input_node(mat, MP.MP_WORLD_POSITION_OFFSET))
        need(moving == (i < 2), "香蒲运动层级不符")
        ue.log(f"EDEN_REEDS lod={i} triangles={faces} material={key} textures={names} wpo={moving}")


def make_reeds(folder, import_one, make_material, save, *, update=False):
    """只对星庭的香蒲包做替换。中远景用同轴手工拓扑，避免自动减面删掉细茎。"""
    sm = ue.get_editor_subsystem(ue.StaticMeshEditorSubsystem)
    mesh = AS.load_asset(MESH) if AS.does_asset_exist(MESH) else None
    if mesh and not update:
        inspect(mesh)
        return mesh
    if mesh:
        need(isinstance(mesh, ue.StaticMesh), MESH)
        allowed = {"M_Eden_Reeds"} | {"M_Eden_"+key for key in MATERIALS}
        for index in range(len(mesh.get_editor_property("static_materials"))):
            original = mesh.get_material(index)
            need(original and original.get_name() in allowed, "香蒲存在其它材质")
    name = MESH.rsplit("/", 1)[-1]
    files = [folder / (name+suffix+".fbx") for suffix in ("", "_LOD1", "_LOD2")]
    for path in files + [folder / (k+".png") for k in (GRAIN, NORMAL)]:
        need(path.is_file(), "缺少香蒲源文件 " + str(path))
    materials = [make_material(k, None, None, None, rebuild=update) for k in MATERIALS]
    mesh = import_one("SM_Cattail", True, update_mesh=bool(mesh))
    mesh.modify()
    if sm.get_lod_count(mesh) > 1:
        need(sm.remove_lods(mesh), "无法清除旧版自动减面")
    for i in (1, 2):
        need(sm.import_lod(mesh, i, str(files[i])) == i, f"第 {i} 档导入失败")
    sizes = [1.] + [size for size, _ in FLORA_LODS["Cattail"]]
    need(sm.set_lod_screen_sizes(mesh, sizes), "写入香蒲切换距离失败")
    for i, mat in enumerate(materials):
        if i == len(mesh.get_editor_property("static_materials")):
            mesh.add_material(mat)
        mesh.set_material(i, mat)
        sm.set_lod_material_slot(mesh, i, i, 0)
    inspect(mesh)
    save(mesh)
    return mesh
