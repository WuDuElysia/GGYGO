"""首刀材质将刀纹、色带和高频细节分别采样。父材质图未随 cooked 数据导出。"""

from pathlib import Path
import json
import unreal as u
from build_combat_fx import (
    MEL,
    TOOLS,
    EDIT,
    FX,
    ROOT,
    asset,
    save,
    import_one,
    remaining_path,
    records,
    mask_keys,
)
from functools import lru_cache

folder = FX + "/FirstCut/Materials"


@lru_cache(None)
def material(rel):
    name = Path(rel).name
    path = folder + "/" + name
    props = next(x["Properties"] for x in records(rel) if x["Type"] == "MaterialInstanceConstant")
    textures = {
        i["ParameterInfo"]["Name"]: remaining_path(i["ParameterValue"])
        for i in props.get("TextureParameterValues", [])
    }
    scalars = {
        i["ParameterInfo"]["Name"]: i["ParameterValue"] for i in props.get("ScalarParameterValues", [])
    }
    vectors = {
        i["ParameterInfo"]["Name"]: i["ParameterValue"] for i in props.get("VectorParameterValues", [])
    }
    parent = (ROOT / remaining_path(props["Parent"])).with_suffix(".json")
    if parent.is_file():
        raw = json.loads(parent.read_bytes())
        cache = next((x.get("CachedExpressionData", {}) for x in raw if x.get("Type") == "Material"), {})
        for props_by_name, entries, values in (
            (scalars, "RuntimeEntries", "ScalarValues"),
            (vectors, "RuntimeEntries[1]", "VectorValues"),
        ):
            for key, value in zip(cache.get(entries, {}).get("ParameterInfoSet", []), cache.get(values, [])):
                props_by_name.setdefault(key["Name"], value)
    mat = (
        asset(path)
        if EDIT.does_asset_exist(path)
        else TOOLS.create_asset(name, folder, u.Material, u.MaterialFactoryNew())
    )
    MEL.delete_all_material_expressions(mat)
    mat.set_editor_property("blend_mode", u.BlendMode.BLEND_TRANSLUCENT)
    mat.set_editor_property("shading_model", u.MaterialShadingModel.MSM_UNLIT)
    mat.set_editor_property("two_sided", True)
    for prop in ("used_with_niagara_mesh_particles", "used_with_niagara_sprites"):
        mat.set_editor_property(prop, True)

    def node(cls, x, y, **settings):
        e = MEL.create_material_expression(mat, cls, x, y)
        for k, v in settings.items():
            e.set_editor_property(k, v)
        return e

    def link(src, dest, pin, channel=""):
        if not MEL.connect_material_expressions(src, channel, dest, pin):
            raise RuntimeError((name, pin, channel))

    def binary(cls, a, b, x, y, ca="", cb=""):
        e = node(cls, x, y)
        link(a, e, "A", ca)
        link(b, e, "B", cb)
        return e

    uv = node(u.MaterialExpressionTextureCoordinate, -1500, 0)
    particle = node(u.MaterialExpressionParticleColor, -700, -550)
    dy = node(u.MaterialExpressionDynamicParameter, -1250, 460, parameter_index=0)
    age = node(u.MaterialExpressionParticleRelativeTime, -1500, 350)

    def uvset(key, y):
        val = vectors.get(key, {"R": 1, "G": 1, "B": 0, "A": 0})
        scale = node(u.MaterialExpressionConstant2Vector, -1520, y, r=val["R"], g=val["G"])
        shift = node(u.MaterialExpressionConstant2Vector, -1520, y + 120, r=val["B"], g=val["A"])
        coords = binary(u.MaterialExpressionMultiply, uv, scale, -1250, y)
        pan = binary(u.MaterialExpressionMultiply, age, shift, -1250, y + 120)
        return binary(u.MaterialExpressionAdd, coords, pan, -1020, y)

    def sample(k, coords, y):
        reltex = textures[k]
        src = (ROOT / reltex).with_suffix(".png")
        tex = import_one(src, FX + "/Source/" + Path(reltex).parent.as_posix())
        e = node(u.MaterialExpressionTextureSampleParameter2D, -750, y, texture=tex, parameter_name=k)
        link(coords, e, "Coordinates")
        return e

    shape_key = next(
        (k for k in ("KLTex", "OpacityTex", "Base_Tex", "Mask", "Twitch_Tex2d", *mask_keys) if k in textures),
        None,
    )
    if not shape_key:
        raise ValueError(name + " 缺少形状纹理")

    def custom(label, code, inputs, x, y, kind=u.CustomMaterialOutputType.CMOT_FLOAT1):
        expr = node(u.MaterialExpressionCustom, x, y, description=label, output_type=kind)
        pins = []
        for key, src, channel in inputs:
            pin = u.CustomInput()
            pin.set_editor_property("input_name", key)
            pins.append(pin)
        expr.set_editor_property("inputs", pins)
        expr.set_editor_property("code", code)
        for key, src, channel in inputs:
            link(src, expr, key, channel)
        return expr

    if shape_key == "KLTex":
        maskuv = custom(
            "刀纹推进",
            "return float2(UV.x+Slide,UV.y);",
            [("UV", uv, ""), ("Slide", dy, "Param1")],
            -980,
            80,
            u.CustomMaterialOutputType.CMOT_FLOAT2,
        )
    else:
        maskuv = uv
    shape = sample(shape_key, maskuv, 120)
    if shape_key == "Twitch_Tex2d":
        shape = node(
            u.MaterialExpressionParticleSubUV, -740, 300, texture=shape.get_editor_property("texture")
        )
    edge_mask = shape
    edge_channel = "G"
    tint_key = next(
        (
            k
            for k in ("Color_Tex_Color", "ColorTexColor", "Main Color", "EmissiveColor")
            if k in {i["ParameterInfo"]["Name"] for i in props.get("VectorParameterValues", [])}
        ),
        None,
    )
    c = vectors.get(tint_key, dict(R=1, G=1, B=1, A=1))
    tint = node(
        u.MaterialExpressionVectorParameter,
        -720,
        -300,
        parameter_name="Tint",
        default_value=u.LinearColor(*(c[k] for k in "RGBA")),
    )
    color = binary(u.MaterialExpressionMultiply, tint, particle, -440, -300, "", "RGB")
    if "Color_Tex" in textures:
        band = sample("Color_Tex", uvset("Color_Tex_UV", -260), -110)
        end = vectors.get("Color_Tex_Color_Gradient", c)
        edge = node(
            u.MaterialExpressionVectorParameter,
            -500,
            -680,
            parameter_name="EdgeTint",
            default_value=u.LinearColor(*(end[k] for k in "RGBA")),
        )
        ramp = node(u.MaterialExpressionLinearInterpolate, -160, -480)
        link(tint, ramp, "A")
        link(edge, ramp, "B")
        gradient = custom(
            "刀缘分色",
            "return saturate(pow(saturate(Edge*Band),"
            + str(float(scalars.get("Color_Tex_Color_Gradient_Power", 2)))
            + ")*"
            + str(float(scalars.get("Color_Tex_Color_Gradient_Str", 1)))
            + ");",
            [("Edge", edge_mask, edge_channel), ("Band", band, "R")],
            -420,
            -100,
        )
        link(gradient, ramp, "Alpha")
        color = binary(u.MaterialExpressionMultiply, ramp, particle, 60, -380, "", "RGB")
        if scalars.get("Use_Color_Tex", 0):
            # 实例的色带可以只有红通道。保留三个通道及其原来的动态范围。
            lo, hi, gain = (float(scalars[k]) for k in ("Color_Tex_Min", "Color_Tex_Max", "Color_Tex_Mul"))
            levels = custom(
                "色带通道",
                f"return clamp(Band*{gain},{lo},{hi});",
                [("Band", band, "RGB")],
                0,
                -80,
                u.CustomMaterialOutputType.CMOT_FLOAT3,
            )
            color = binary(u.MaterialExpressionMultiply, color, levels, 240, -400)

    if shape_key == "KLTex":
        # 源图 B 是完整剪影，R 为切开的刀缘，G 为纹理，A 为边缘渐隐。
        # 负细节增益的墨色材质以剪影为底；正增益材质以发光边缘为底。
        body = "B" if scalars.get("Details_Tex_Mul", 1) < 0 else "max(R,G)"
        mask = custom(
            "刀纹分通道",
            "return saturate((" + body + ")*A);",
            [("R", shape, "R"), ("G", shape, "G"), ("B", shape, "B"), ("A", shape, "A")],
            -340,
            140,
        )
    elif shape_key == "Base_Tex":
        mask = custom("叶片裁切", "return Leaf;", [("Leaf", shape, "A")], -340, 140)
        mat.set_editor_property("shading_model", u.MaterialShadingModel.MSM_DEFAULT_LIT)
        MEL.connect_material_property(shape, "RGB", u.MaterialProperty.MP_BASE_COLOR)
        normal = sample("Normal_Tex", uv, 990)
        normal.set_editor_property("sampler_type", u.MaterialSamplerType.SAMPLERTYPE_NORMAL)
        MEL.connect_material_property(normal, "RGB", u.MaterialProperty.MP_NORMAL)
        emission = sample("EmissiveMask", uv, 1260)
        noise = sample("Tex_EmissiveColor", uv, 1560)
        strength = node(
            u.MaterialExpressionConstant, -480, 1330, r=scalars["Emissive(0_1)"] * scalars["ParticleMul"]
        )
        veins = binary(u.MaterialExpressionMultiply, emission, noise, -260, 1200, "R", "R")
        brightness = binary(u.MaterialExpressionMultiply, veins, strength, -80, 1200)
        color = binary(u.MaterialExpressionMultiply, color, brightness, 80, -200)
    elif shape_key == "Twitch_Tex2d":
        mask = custom("切分光点", "return saturate(B);", [("B", shape, "B")], -340, 140)
    else:
        mask = custom("形状", "return Mask;", [("Mask", shape, "R")], -340, 140)
    alpha = custom(
        "粒子覆盖",
        "return saturate(Opacity)*Mask;",
        [("Mask", mask, ""), ("Opacity", particle, "A")],
        -90,
        160,
    )
    if "MaskTex" in textures:
        extra = sample("MaskTex", uvset("MaskTexUVTilingSpeed", 1080), 1060)
        alpha = custom(
            "辅助遮罩",
            "return Coverage*lerp(0.22,1.0,Mask);",
            [("Coverage", alpha, ""), ("Mask", extra, "R")],
            130,
            380,
        )
    if "Details_Tex" in textures:
        detail = sample("Details_Tex", uvset("Details_TexUVTilingSpeed", 580), 540)
        # 两组实例对同一类纹理给了相反的增益；增益只作用于细节采样。
        amt = scalars.get("Details_Tex_Mul", 1)
        detail_expr = node(
            u.MaterialExpressionCustom,
            10,
            160,
            description="刀纹随生命周期显隐",
            output_type=u.CustomMaterialOutputType.CMOT_FLOAT1,
        )
        args = []
        for key in ("Mask", "Detail", "Drive"):
            pin = u.CustomInput()
            pin.set_editor_property("input_name", key)
            args.append(pin)
        detail_expr.set_editor_property("inputs", args)
        detail_expr.set_editor_property(
            "code", "return Mask * saturate(1.0 + " + str(float(amt)) + " * Detail + Drive);"
        )
        link(alpha, detail_expr, "Mask")
        link(detail, detail_expr, "Detail", "R")
        link(dy, detail_expr, "Drive", "Param3")
        alpha = detail_expr
    if "ColorTex" in textures and shape_key != "ColorTex":
        strip = sample("ColorTex", uvset("ColorTexUVTilingSpeed", 840), 800)
        color = binary(u.MaterialExpressionMultiply, color, strip, 220, -210, "", "RGB")
        if scalars.get("ColorTex_Mul_OpacityTex(0_1)", 0):
            power = float(scalars["ColorTexOpacityPower"])
            alpha = custom(
                "色谱覆盖",
                f"return Coverage*pow(saturate(dot(Spectrum,float3(0.2126,0.7152,0.0722))),{power});",
                [("Coverage", alpha, ""), ("Spectrum", strip, "RGB")],
                390,
                140,
            )

    light = node(
        u.MaterialExpressionScalarParameter,
        -20,
        -700,
        parameter_name="Light",
        default_value=scalars.get("Light", 1)
        * (scalars.get("ParticleMul", 1) if shape_key != "Base_Tex" else 1.0),
    )
    if name == "M_Refraction_Zankou_001":
        mat.set_editor_property("refraction_method", u.RefractionMode.RM_PIXEL_NORMAL_OFFSET)
        bend = custom(
            "折射位移",
            "return 1.0 + Mask*Drive*Gain;",
            [
                ("Mask", alpha, ""),
                ("Drive", dy, "Param3"),
                ("Gain", node(u.MaterialExpressionConstant, 100, 730, r=scalars["RefMul"]), ""),
            ],
            570,
            450,
        )
        MEL.connect_material_property(bend, "", u.MaterialProperty.MP_REFRACTION)
    bright = binary(u.MaterialExpressionMultiply, color, light, 390, -300)
    for e, k in ((bright, u.MaterialProperty.MP_EMISSIVE_COLOR), (alpha, u.MaterialProperty.MP_OPACITY)):
        if not MEL.connect_material_property(e, "", k):
            raise RuntimeError(str(k))
    MEL.recompile_material(mat)
    save(mat)
    return mat
