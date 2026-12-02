"""将原包 FX AnimationClip 的节点与材质动画转成 UE 原生可采样曲线。"""
import math
from pathlib import Path
import re
import sys

import unreal as ue


ROOT = Path(ue.Paths.convert_relative_path_to_full(ue.Paths.project_dir()))
SOURCE = ROOT / "Saved/Codex/PyriosOriginalPresentation"
DEST = "/Game/Characters/Player/Pyrios/FX/SourceMotion"
sys.path.insert(0, str(SOURCE / "python"))
import yaml


def number(value):
    return float(str(value).replace("∞", "inf"))


def value(key, name, component):
    val = key[name]
    return number(val[component] if component else val)


def rich_curve(track, component, multiplier):
    curve = track["curve"]
    if (curve["m_PreInfinity"], curve["m_PostInfinity"]) != (2, 2):
        raise ValueError("未知的端点外推模式")
    keys = curve["m_Curve"]
    result = []
    for index, key in enumerate(keys):
        entry = ue.RichCurveKey()
        entry.time = key["time"]
        entry.value = value(key, "value", component)*multiplier
        slope_in = value(key, "inSlope", component)*multiplier
        slope_out = value(key, "outSlope", component)*multiplier
        entry.arrive_tangent = slope_in if math.isfinite(slope_in) else 0
        entry.leave_tangent = slope_out if math.isfinite(slope_out) else 0
        stepped = not math.isfinite(slope_out) or (index+1<len(keys) and not
                    math.isfinite(value(keys[index+1], "inSlope", component)))
        entry.interp_mode = ue.RichCurveInterpMode.RCIM_CONSTANT if stepped else ue.RichCurveInterpMode.RCIM_CUBIC
        entry.tangent_mode = ue.RichCurveTangentMode.RCTM_BREAK
        weight = key["weightedMode"]
        if weight not in (0, 1, 2, 3):
            raise ValueError("未知的切线权重")
        modes = ue.RichCurveTangentWeightMode
        entry.tangent_weight_mode = [modes.RCTWM_WEIGHTED_NONE, modes.RCTWM_WEIGHTED_ARRIVE,
                                     modes.RCTWM_WEIGHTED_LEAVE, modes.RCTWM_WEIGHTED_BOTH][weight]
        if (weight & 1) and index:
            dt = key["time"] - keys[index-1]["time"]
            entry.arrive_tangent_weight = value(key, "inWeight", component)*dt*math.hypot(1,entry.arrive_tangent)
        if (weight & 2) and index+1 < len(keys):
            dt = keys[index+1]["time"] - key["time"]
            entry.leave_tangent_weight = value(key,"outWeight",component)*dt*math.hypot(1,entry.leave_tangent)
        result.append(entry)
    rich = ue.RichCurve()
    rich.set_keys(result)
    return rich


def make_curve(directory, name, node, prop, clip, channels):
    lib = ue.EditorAssetLibrary
    path = directory + "/" + name
    if lib.does_asset_exist(path):
        asset = lib.load_asset(path)
        if (lib.get_metadata_tag(asset,"OriginalClip"),lib.get_metadata_tag(asset,"OriginalNode"),
                lib.get_metadata_tag(asset,"OriginalProperty")) != (clip,node,prop):
            raise RuntimeError("原曲线目标冲突：" + path)
        return asset
    classes = {1: ue.CurveFloat, 3: ue.CurveVector, 4: ue.CurveLinearColor}
    cls = classes[len(channels)]
    factory = ue.CurveFactory()
    factory.set_editor_property("curve_class", cls)
    asset = ue.AssetToolsHelpers.get_asset_tools().create_asset(name, directory, cls, factory)
    if not asset:
        raise RuntimeError("曲线创建失败：" + path)
    if len(channels) == 1:
        asset.set_editor_property("float_curve", channels[0])
    else:
        asset.set_editor_property("float_curves", channels)
    for k,v in [("OriginalClip",clip),("OriginalNode",node),("OriginalProperty",prop)]:
        lib.set_metadata_tag(asset,k,v)
    if not lib.save_loaded_asset(asset, only_if_is_dirty=False):
        raise RuntimeError("曲线保存失败：" + path)
    return asset


def assemble(clip):
    groups = {}
    for src, prop, layout in [
        ("m_PositionCurves","Position",[("x",-100),("z",100),("y",100)]),
        ("m_ScaleCurves","Scale",[("x",1),("z",1),("y",1)]),
        ("m_RotationCurves","QuatXYZ",[("x",-1),("z",1),("y",1)]),
        ("m_RotationCurves","QuatW",[("w",1)])]:
        for tr in clip[src]:
            key = (tr.get("path") or "",prop)
            if key in groups: raise ValueError("重复变换曲线")
            groups[key] = [(tr,c,m) for c,m in layout]
    colors = {}
    for tr in clip["m_FloatCurves"]:
        node, prop = tr.get("path") or "", tr["attribute"]
        if prop.endswith((".r",".g",".b",".a")):
            base,c = prop.rsplit(".",1)
            comps = colors.setdefault((node,base),{})
            if c in comps: raise ValueError("重复颜色通道")
            comps[c]=tr
        else:
            if (node,prop) in groups: raise ValueError("重复标量曲线")
            groups[node,prop] = [(tr,"",1)]
    for key, components in colors.items():
        if set(components) != set("rgba"): raise ValueError("原颜色通道不完整")
        groups[key] = [(components[c],"",1) for c in "rgba"]
    return groups


def main():
    count = keys = 0
    for file in sorted((SOURCE/"CompanionClips").glob("Eff_Pyrois_*.anim")):
        s = file.read_text(encoding="utf-8-sig")
        clip = yaml.load(s[s.index("AnimationClip:"):],Loader=getattr(yaml,"CSafeLoader",yaml.SafeLoader))["AnimationClip"]
        if not clip["m_Legacy"] or clip["m_EulerCurves"] or clip["m_PPtrCurves"]:
            raise ValueError("特效动画带有未处理的轨道：" + file.stem)
        dir_name = file.stem.removeprefix("Eff_Pyrois_")
        for i,((node,prop),layout) in enumerate(assemble(clip).items(),1):
            leaf = re.sub(r"[^A-Za-z0-9_]+","_",node.rsplit("/",1)[-1]).strip("_") or "Root"
            name = f"CRV_{i:02d}_{leaf}_{prop.removeprefix('material.').strip('_')}"
            channels = [rich_curve(t,c,m) for t,c,m in layout]
            asset = make_curve(DEST+"/"+dir_name,name,node,prop,clip["m_Name"],channels)
            stored = [asset.float_curve] if len(channels)==1 else asset.float_curves
            for loaded, original in zip(stored,channels):
                a,b = loaded.get_keys(), original.get_keys()
                if len(a)!=len(b) or any(x!=y for x,y in zip(a,b)):
                    raise RuntimeError("写入的关键帧或切线不符：" + asset.get_path_name())
                keys += len(a)
            count += 1
        ue.log("PYRIOS_FX_CLIP " + file.stem)
    if not count: raise RuntimeError("没有找到源特效动画")
    ue.log(f"PYRIOS_FX_CURVES assets={count} scalar_keys={keys}")


if __name__ == "__main__":
    main()
