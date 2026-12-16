"""仪玄使用项目 Toon 主材质和场景主光。面部采用单独的柔和色阶。"""

import json
import unreal as u
import pyrios_material_plan as plan
from source_assets import A, T, HOME, SRC, load, save

M = u.MaterialEditingLibrary
DIR = HOME + "/Materials/"
BASE = "/Game/Characters/Player/Pyrios/Materials/Generated/"
HIDDEN = ("Eff_Materials_FX_003", "MAT_YiXuan_Yuansy")


def get(o, k):
    return o.get_editor_property(k)


def put(o, k, v):
    o.set_editor_property(k, v)


def duplicate(src, dst):
    if A.does_asset_exist(dst):
        return load(dst)
    obj = A.duplicate_asset(src, dst)
    if not obj:
        raise RuntimeError("不能创建 " + dst)
    return obj


def master(src, name, description, code):
    mat = duplicate(BASE + src, DIR + name)
    (node,) = [
        e
        for e in M.get_material_expressions(mat)
        if isinstance(e, u.MaterialExpressionCustom) and description(e)
    ]
    if get(node, "code") != code:
        put(node, "code", code)
        M.recompile_material(mat)
        save(mat)
    return mat


FACE_CODE = """float3 albedo = Texture2DSample(MainTex, MainTexSampler, UV.xy).rgb;
float3 n = normalize(Parameters.TangentToWorld[2].xyz);
float lit = smoothstep(-0.32,-0.05,dot(n,normalize(KeyLightDirectionWS.xyz))) * min(KeyLightVisibility,PixelShadowVisibility);
float3 key = saturate(KeyLightColor.rgb * SceneLightStrength);
RimRaw = float3(0,0,0);
BloomWeight = 0;
return albedo * (float3(.75,.667,.696) + lit * (.15 + key * .21) + saturate(VertexAdditionalLight) * .24);"""


def dormant():
    name = "M_YiXuan_Dormant"
    if A.does_asset_exist(DIR + name):
        return load(DIR + name)
    m = T.create_asset(name, DIR.rstrip("/"), u.Material, u.MaterialFactoryNew())
    put(m, "blend_mode", u.BlendMode.BLEND_MASKED)
    put(m, "shading_model", u.MaterialShadingModel.MSM_UNLIT)
    for usage in (u.MaterialUsage.MATUSAGE_SKELETAL_MESH, u.MaterialUsage.MATUSAGE_MORPH_TARGETS):
        M.set_material_usage(m, usage)
    zero = M.create_material_expression(m, u.MaterialExpressionConstant, -260, 0)
    put(zero, "r", 0.0)
    if not M.connect_material_property(zero, "", u.MaterialProperty.MP_OPACITY_MASK):
        raise RuntimeError(name)
    M.recompile_material(m)
    save(m)
    return m


def params(props):
    inputs, colors = plan.load_inputs()
    values = {}
    for i in inputs:
        if i["kind"] != "material":
            continue
        k = i["name"]
        if k.startswith("_SpecialWeapon"):
            if k == "_SpecialWeaponEmission":
                values[k] = (0, 0, 0, 0)
            continue
        if k == "_DecolorizationContrast" and k not in props["m_Colors"]:
            values[k] = (1, 1, 0, 0)
        else:
            values[k] = plan.material_value(props, k, colors)
    tx = props["m_TexEnvs"]
    textures = {slot: plan.texture_name(tx[src], src, True) for slot, src in plan.TEXTURE_SOURCES.items()}
    f = props["m_Floats"]
    for g, s in enumerate(plan.GROUP_SUFFIX, 1):
        matcap = tx.get("_MatCapTex" + s, {}).get("m_Texture", {}).get("Name")
        if not (matcap and f.get("_MatCap", 0) > 0.5):
            values["MC_A%d" % g] = (plan.MATCAP_UNASSIGNED, 0, 0, 0)
            continue
        textures["MatCapTex%d" % g] = matcap
        values["MC_A%d" % g] = (
            float(g - 1),
            f["_MatCapColorBurst" + s],
            f["_MatCapAlphaBurst" + s],
            f["_MatCapUSpeed" + s],
        )
        values["MC_B%d" % g] = tuple(
            f[k + s] for k in ("_MatCapVSpeed", "_MatCapBlendMode", "_MatCapRefract", "_RefractDepth")
        )
        for slot, key in [("MC_Tint", "_MatCapColorTint"), ("MC_Refract", "_RefractParam")]:
            values[slot + str(g)] = plan.material_value(props, key + s, colors)
    values.update(
        EntitySkinAmbient=(0.60, 0.61, 0.65, 0),
        EntityAmbient=(0.48, 0.51, 0.60, 0),
        _CharacterAmbient=(0.36, 0.37, 0.42, 0),
    )
    return textures, values


def grip():
    # 动作角色占用的 CPD 0–8 保留给主光预览。
    mat = duplicate(BASE + "M_Pyrois_Toon", DIR + "M_YiXuan_Grip")
    if not M.get_material_property_input_node(mat, u.MaterialProperty.MP_WORLD_POSITION_OFFSET):
        delta = M.create_material_expression(mat, u.MaterialExpressionVectorParameter, -480, 810)
        put(delta, "parameter_name", "HandCorrection")
        put(delta, "use_custom_primitive_data", True)
        put(delta, "primitive_data_index", 12)
        if not M.connect_material_property(delta, "RGB", u.MaterialProperty.MP_WORLD_POSITION_OFFSET):
            raise RuntimeError("握点修正不可用")
        M.recompile_material(mat)
        save(mat)
    mi = duplicate(BASE + "MI_Pyrois_Weapon01", DIR + "MI_YiXuan_Grip")
    M.set_material_instance_parent(mi, mat)
    M.update_material_instance(mi)
    save(mi)
    return mi


def toon():
    source = load(BASE + "M_Pyrois_Toon")
    (custom,) = [
        e
        for e in M.get_material_expressions(source)
        if isinstance(e, u.MaterialExpressionCustom) and len(get(e, "code")) > 20000
    ]
    body = get(custom, "code")
    # 在项目的高光和色阶下给背光侧保留固有色，补足测试地图缺少的环境漫反射。
    tail = """float3 cloth = Texture2DSample(MainTex, MainTexSampler, UV.xy).rgb;
  float3 normalWS = normalize(Parameters.TangentToWorld[2].xyz);
  float wrap = smoothstep(-0.25,0.15,dot(normalWS,normalize(KeyLightDirectionWS.xyz)));
  float lightWeight = saturate(wrap * min(PixelShadowVisibility,KeyLightVisibility) * SceneLightStrength);
  float3 fill = lerp(float3(.51,.54,.63),float3(.79,.78,.79),lightWeight);
  return o0.xyz * .53 + cloth * fill;"""
    if body.count("return o0.xyz;") != 1:
        raise RuntimeError("项目表面材质输出变动")
    return master(
        "M_Pyrois_Toon",
        "M_YiXuan_Toon",
        lambda e: len(get(e, "code")) > 20000,
        body.replace("return o0.xyz;", tail),
    )


def surface(slot, face, body):
    props = json.loads((SRC / "Materials" / (slot + ".json")).read_bytes())["m_SavedProperties"]
    is_face = slot.rsplit("_", 1)[1] in ("Face", "Eyebrows", "Eye")
    name = "MI_YiXuan_Face" if is_face else slot.replace("MAT_", "MI_")
    mi = duplicate(BASE + "MI_Pyrois_Body_1", DIR + name)
    if is_face:
        M.set_material_instance_parent(mi, face)
        textures = {"MainTex": plan.texture_name(props["m_TexEnvs"]["_MainTex"], "_MainTex", True)}
        values = {}
    else:
        M.set_material_instance_parent(mi, body)
        textures, values = params(props)
    for k, v in textures.items():
        if not M.set_material_instance_texture_parameter_value(mi, k, load(DIR + "Textures/" + v)):
            raise RuntimeError((slot, k))
    for k, v in values.items():
        if not M.set_material_instance_vector_parameter_value(mi, k, u.LinearColor(*v)):
            raise RuntimeError((slot, k))
    ov = u.MaterialInstanceBasePropertyOverrides()
    ov.import_text("(bOverride_TwoSided=True,TwoSided=True)")
    put(mi, "base_property_overrides", ov)
    M.update_material_instance(mi)
    save(mi)
    return mi


def build(mesh):
    master(
        "M_Pyrois_Outline",
        "M_YiXuan_Outline",
        lambda e: get(e, "description") == "Pyrios weapon form visibility",
        "return Hull;",
    )
    face = master(
        "M_Pyrois_Toon",
        "M_YiXuan_Face",
        lambda e: len(get(e, "code")) > 20000 or "float3 albedo = Texture2DSample(MainTex" in get(e, "code"),
        FACE_CODE,
    )
    blank = dormant()
    body = toon()
    grip()
    items = list(mesh.materials)
    for i in items:
        slot = str(i.material_slot_name)
        i.material_interface = blank if slot in HIDDEN else surface(slot, face, body)
    put(mesh, "materials", items)
    save(mesh)
    return [i.material_interface.get_name() for i in mesh.materials]
