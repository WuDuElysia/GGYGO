# -*- coding: utf-8 -*-
"""读取 FModel 的 Kuhara 导出。仅沿系统当前版本的引用解析发射器、渲染器和材质。"""
from collections import Counter
from functools import lru_cache
import json
import os
from pathlib import Path

ROOT = Path(os.environ.get("NTE_EXPORT_CONTENT", "F:/FModel/Output/Exports/HT/Content"))
SYSTEMS = ROOT / "FX/Nia/Player/FX_Player_Kuhara"
PREFIX = "NS_Player_Kuhara_"


def package(ref):
    return ((ref or {}).get("ObjectPath") or (ref or {}).get("AssetPathName", "")).split(".")[0]


def disk(pkg, suffix):
    return (ROOT / pkg.removeprefix("/Game/")).with_suffix(suffix)


def read(path):
    return json.loads(path.read_bytes())


def system(path):
    objects = read(path)
    ns = next(o for o in objects if o["Type"] == "NiagaraSystem")
    def resolve(ref):
        p, _, idx = ref["ObjectPath"].rpartition(".")
        if p.rsplit("/", 1)[-1] != path.stem or not idx.isdecimal():
            raise ValueError("非包内引用 " + ref["ObjectPath"])
        return objects[int(idx)]
    layers = []
    curves = {}
    for o in objects:
        if o["Type"] != "NiagaraScript":
            continue
        for entry in o["Properties"].get("ResolvedDataInterfaces", []):
            ref = entry.get("ResolvedDataInterface")
            if not ref or package(ref).rsplit("/", 1)[-1] != path.stem:
                continue
            interface = resolve(ref)
            lut = interface.get("Properties", {}).get("ShaderLUT")
            if lut:
                name = entry["Name"]
                owner = entry.get("ResolvedSourceEmitterName") or name.split(".")[0]
                curves.setdefault(owner, {})[name] = (interface["Type"], lut)
    for h in ns["Properties"]["EmitterHandles"]:
        instance = h.get("VersionedInstance") or {}
        if not instance.get("Emitter"):
            layers.append(dict(name=h["Name"], enabled=h.get("bIsEnabled", True), renderers=[], curves={}, sim="无普通发射器", local=False))
            continue
        emitter = resolve(instance["Emitter"])
        versions = emitter["Properties"]["VersionData"]
        version = next((v for v in versions if v["Version"].get("VersionGuid") == instance["Version"]), None)
        if version is None:
            if len(versions) != 1:
                raise ValueError("缺少版本 " + h["Name"])
            version = versions[0]
        passes = []
        for r in version.get("RendererProperties", []):
            if not r:
                continue
            obj = resolve(r)
            p = obj["Properties"]
            passes.append(dict(kind=obj["Type"].removeprefix("Niagara").removesuffix("RendererProperties"),
                material=package(p.get("Material")), meshes=[package(m.get("Mesh")) for m in p.get("Meshes", [])],
                overrides=[package(m.get("ExplicitMat")) for m in p.get("OverrideMaterials", [])],
                properties=p))
        layers.append(dict(name=h["Name"], enabled=h.get("bIsEnabled", True), renderers=passes,
            curves=curves.get(h["Name"], {}), sim=version["SimTarget"].split("::")[-1], local=version["bLocalSpace"]))
    return layers


@lru_cache(maxsize=None)
def material(pkg):
    values = {"textures": {}, "colors": {}, "scalars": {}, "switches": {}}
    if not pkg.startswith("/Game/") or not disk(pkg, ".json").is_file():
        return values
    obj = next((o for o in read(disk(pkg, ".json")) if o["Type"] in ("MaterialInstanceConstant", "Material")), {})
    p = obj.get("Properties", {})
    parent = package(p.get("Parent"))
    if parent:
        values = {k: dict(v) if isinstance(v, dict) else v for k, v in material(parent).items()}
    cache = obj.get("CachedExpressionData", {})
    for kind, slot, field in (("switches","RuntimeEntries[8]","StaticSwitchValues"), ("textures", "RuntimeEntries[3]", "TextureValues"), ("colors", "RuntimeEntries[1]", "VectorValues"), ("scalars", "RuntimeEntries", "ScalarValues")):
        names = cache.get(slot, {}).get("ParameterInfoSet", [])
        data = cache.get(field, [])
        if len(data) == len(names):
            for param, value in zip(names, data):
                values[kind][param["Name"]] = package(value) if kind == "textures" else value
    for switch in p.get("StaticParametersRuntime", {}).get("StaticSwitchParameters", []):
        if switch.get("bOverride", True):
            values["switches"][switch["ParameterInfo"]["Name"]] = switch["Value"]
    values["blend"] = p.get("BasePropertyOverrides", {}).get("BlendMode", p.get("BlendMode", values.get("blend", "")))
    for kind, key in (("textures", "Texture"), ("colors", "Vector"), ("scalars", "Scalar")):
        for item in p.get(key + "ParameterValues", []):
            value = item.get("ParameterValue")
            if value is not None:
                values[kind][item["ParameterInfo"]["Name"]] = package(value) if kind == "textures" else value
    return values


def sprite_texture(pkg):
    textures = material(pkg)["textures"]
    for name in ("Main", "OpacityTex", "ColorTex", "T_M1", "Base_Tex", "BaseTex", "AddBaseTexture", "Tex", "MaskTex", "Mask", "Main_Tex2d", "Main Tex", "MainTex", "Main_Tex", "Twitch_Tex2d", "Mask_Tex2d"):
        for key, tex in textures.items():
            if key.casefold() == name.casefold() and tex and disk(tex, ".png").is_file():
                return key, tex
    return None


def curve_plot(kind, values):
    channels = {"NiagaraDataInterfaceColorCurve":4, "NiagaraDataInterfaceVector2DCurve":2, "NiagaraDataInterfaceVectorCurve":3, "NiagaraDataInterfaceCurve":1}.get(kind)
    if not channels or len(values) < 2*channels or len(values) % channels:
        return ""
    count = len(values)//channels
    lo, hi = min(values), max(values)
    ids = sorted({round(i*(count-1)/min(39,count-1)) for i in range(min(40,count))})
    lines = []
    for c in range(channels):
        points = " ".join(f"{i*100/(count-1):.1f},{26-(values[i*channels+c]-lo)*23/max(hi-lo,0.000001):.1f}" for i in ids)
        color = ("#f59898","#93e5a5","#8bbcff","#f5f3d1")[c]
        lines.append(f'<polyline stroke="{color}" fill="none" stroke-width="1.4" points="{points}"/>')
    return f'<svg width="100" height="28" viewBox="0 0 100 28" role="img" aria-label="数值范围 {lo:.3g} 至 {hi:.3g}">' + "".join(lines) + f'</svg> <small>{lo:.3g}…{hi:.3g}</small>'


def catalog(output):
    from html import escape as esc
    page = ['<!doctype html><html lang="zh"><meta charset="utf-8"><title>055 Kuhara · 特效分层</title>',
        '<style>body{background:#181b20;color:#eceff5;font:15px/1.6 system-ui;max-width:1150px;margin:4vh auto;padding:0 3vw}a{color:#94d9ff}details{margin:8px 0;border-top:1px solid #47505c;padding:8px}summary{cursor:pointer}td,th{text-align:left;padding:5px 12px;border-bottom:1px solid #333}small{color:#b5bdca}td{overflow-wrap:anywhere}table{width:100%}</style>',
        '<h1>055 Kuhara · 特效分层</h1><p>展开招式查看原包引用的发射器、每层的绘制方式与材质。材质名打开原导出，纹理名打开本地像素图。多个绘制项表示同一批粒子可被绘制多次。曲线横轴为查找表采样位置，'
        '每张图的最小、最大值标在右侧。RGBA 依次用红、绿、蓝、浅黄显示。</p>',
        '<p>例如 Muzzle_Flash_01 的 Sprite_Bomb_01 共用一组尺寸与颜色曲线，随后用两份不同的材质实例绘制。'
        '展开同一系统，还能找到单独的花朵网格、风形网格与灯光。'
        '原层级和资源引用来自导出。UE 学习关卡另行设置了预览寿命与展示尺寸。</p>']
    totals = Counter()
    for path in sorted(SYSTEMS.glob(PREFIX + "*.json")):
        layers = system(path)
        totals["systems"] += 1
        totals["layers"] += len(layers)
        page.append(f'<details><summary><b>{esc(path.stem[len(PREFIX):])}</b> · {len(layers)} 层</summary><a href="{path.as_uri()}">系统导出</a><table><tr><th>发射器</th><th>渲染与材质</th><th>曲线输入</th></tr>')
        for layer in layers:
            cells = []
            for r in layer["renderers"]:
                totals[r["kind"]] += 1
                refs = []
                for ref in filter(None, [r["material"], *r["overrides"], *r["meshes"]]):
                    target = disk(ref, ".json")
                    name = esc(ref.split("/")[-1])
                    refs.append(f'<a href="{target.as_uri()}">{name}</a>' if target.is_file() else name)
                    if ref == r["material"]:
                        tex = sprite_texture(ref)
                        if tex:
                            uri = disk(tex[1], ".png").as_uri()
                            refs.append(f'<a href="{uri}"><img loading="lazy" width="42" height="42" style="vertical-align:middle;object-fit:contain" src="{uri}" alt=""> {esc(tex[1].split("/")[-1])}</a>')
                cells.append(esc(r["kind"]) + " · " + " / ".join(refs))
            state = "" if layer["enabled"] else " · 已关闭"
            page.append('<tr><td>' + esc(layer["name"] + state) + '</td><td>' + '<br>'.join(cells) + '</td><td><small>' + '<br>'.join(esc(c.split(".", 1)[-1]) + '<br>' + curve_plot(*data) for c,data in layer["curves"].items()) + '</small></td></tr>')
        page.append('</table></details>')
    output.parent.mkdir(parents=True, exist_ok=True)
    output.write_text("\n".join(page) + "</html>", encoding="utf-8")
    print(dict(totals))


if __name__ == "__main__":
    import argparse
    parser = argparse.ArgumentParser()
    parser.add_argument("output", type=Path)
    catalog(parser.parse_args().output)
