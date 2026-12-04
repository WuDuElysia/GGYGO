"""把普攻、特殊技和强化特殊技 Prefab 自动播放的原曲线接入 Niagara，并保留现有挂点和粒子坐标空间。"""
import json
import os
from pathlib import Path
import re
import sys

import unreal as ue

sys.path.insert(0, str(Path(__file__).resolve().parent))
from apply_pyrios_combo_source_curves import OPENINGS, SOURCE, read_source
from author_pyrios_fx_clip_curves import DEST, make_curve, rich_curve
from pyrios_blade_reach import update_slash_inputs
from refine_pyrios_blade import tool
from refine_pyrios_combat import systems
from restore_pyrios_exported_fx import emitters, read_plans
from zzz_fx_niagara_ue import NS, COMPILE, TYPES, NiagaraBuilder

LIB = ue.EditorAssetLibrary
COMBO = "Eff_Pyrois_Attack_Normal_"
IMPACT = COMBO + "03_16_Boom"
STAGES = (("spawn", "ParticleSpawnScript"), ("update", "ParticleUpdateScript"))
FLOAT = r"[-+\d.eE]+"
VEC = re.compile(r"float3\(("+FLOAT+r"),\s*("+FLOAT+r"),\s*("+FLOAT+r")\)")


def source_tracks(skills):
    library = read_source("materials_and_resources.json")
    tracks = {}
    pattern = r"Eff_Pyrois_Attack_(?:Ex)?Special_01_" if skills else COMBO + "0[123]_"
    for file in sorted((SOURCE / "Prefabs").glob("Eff_Pyrois_Attack_*.json")):
        if not re.match(pattern, file.stem):
            continue
        for owner in json.loads(file.read_bytes())["nodes"]:
            anim = owner.get("animation")
            if not anim or not owner["activeHierarchy"] or not anim["m_Enabled"] or not anim["m_PlayAutomatically"]:
                continue
            if owner["path"] != "/" + file.stem or file.stem in tracks:
                raise ValueError("未处理的 Prefab 动画层级：" + owner["path"])
            clip = library[anim["defaultClip"]]
            attrs = {}
            directory = DEST + "/" + clip["name"].removeprefix("Eff_Pyrois_")
            for path in LIB.list_assets(directory, recursive=False, include_folder=False):
                asset = ue.load_asset(path)
                if LIB.get_metadata_tag(asset, "OriginalClip") != clip["name"]:
                    raise ValueError("曲线来源不匹配：" + path)
                key = (LIB.get_metadata_tag(asset, "OriginalNode"), LIB.get_metadata_tag(asset, "OriginalProperty"))
                if key in attrs:
                    raise ValueError("同节点曲线重复：" + path)
                attrs[key] = asset
            needed = {(t["path"], key) for field, keys in (("m_PositionCurves", ["Position"]),
                      ("m_RotationCurves", ["QuatXYZ","QuatW"])) for t in clip[field] for key in keys}
            if not needed or needed != set(attrs):
                raise ValueError("原动画与已导出曲线不一致：" + clip["name"])
            tracks[file.stem] = clip, attrs
    if len(tracks) != (8 if skills else 9):
        raise ValueError("本版制作清单中的自动播放 Prefab 未全部定位")
    return tracks


def inputs_in(loc):
    result = {}
    for mod in tool(NS + "GetScriptStackTopology", scriptRef=loc)["modules"]:
        if mod.get("bIsSetParametersModule"):
            for i in mod["inputs"]:
                result.setdefault(i["name"], []).append(mod["moduleName"])
    return result


def stack_value(loc):
    return tool(NS + "GetStackInputData", stackInputRef=loc)


def set_value(loc, data):
    tool(NS + "SetStackInputData", stackInputRef=loc, inputData=data)


def curve_input(loc, parameter, asset, time):
    kind = {ue.CurveVector: "Vector", ue.CurveFloat: "Float", ue.CurveLinearColor: "Vector4"}[type(asset)]
    sampler = kind + "FromCurve"
    ref = {"refPath": "/Niagara/DynamicInputs/ValueFromCurve/" + sampler + "." + sampler}
    pin = dict(loc, inputNameStack=[parameter])
    changed = False
    if stack_value(pin)["value"].get("dynamicInputAsset") != ref:
        set_value(pin, {"struct":{"refPath":"/Script/NiagaraEditor.NiagaraExt_StackInputData_DynamicInput"},
                        "value":{"dynamicInputAsset":ref}})
        changed = True
    di = dict(loc, inputNameStack=[parameter,kind+"Curve"])
    def props():
        return json.loads(stack_value(di)["value"]["propertyValues"])
    curve = {"refPath":asset.get_path_name()}
    actual = props()
    if actual.get("CurveAsset") != curve or actual.get("bUseLUT") != False:
        set_value(di, {"struct":{"refPath":"/Script/NiagaraEditor.NiagaraExt_StackInputData_DataInterface"},
                       "value":{"propertyValues":json.dumps({"CurveAsset":curve,"bUseLUT":False})}})
        actual = props()
        if actual.get("CurveAsset") != curve or actual["bUseLUT"]:
            raise RuntimeError("Niagara 未保存外部曲线：" + str(actual.get("CurveAsset")))
        changed = True
    index = dict(loc, inputNameStack=[parameter,"CurveIndex"])
    if stack_value(index)["value"].get("hlslExpression") != time:
        set_value(index, NiagaraBuilder.hlsl(time))
        changed = True
    return changed


def attr_name(clip, prop):
    return "System.Original" + clip["name"].removeprefix("Eff_Pyrois_Attack_").removeprefix("Normal_").replace("_","") + prop


def bind_clock(ref, sources):
    changed = False
    for stage in ("SystemSpawnScript", "SystemUpdateScript"):
        loc = dict(system=ref, emitterName="", scriptName=stage)
        modules = inputs_in(loc)
        seeds = []
        for attr, (asset, _) in sources.items():
            if attr not in modules:
                vec = isinstance(asset, ue.CurveVector)
                seeds.append(dict(name=attr,type={"classStructOrEnum":{"refPath":TYPES["Vector" if vec else "Float"]}},
                                  hlslExpression="float3(0,0,0)" if vec else "0.0"))
        if seeds:
            result = tool(COMPILE+"ApplyAuthoringStackBatch", system=ref, workItems=[
                dict(kind="Assignments", emitterName="", scriptName=stage, assignments=seeds)])
            if not result.get("bApplied"):
                raise RuntimeError(str(result["error"]))
            modules = inputs_in(loc)
            changed = True
        for attr, (asset, start) in sources.items():
            module, = modules[attr]
            time = "0.0" if stage=="SystemSpawnScript" else f"max(0.0, System.Age - {start:.12g})"
            changed |= curve_input(dict(loc,moduleName=module), attr,asset,time)
    return changed


def local_position(expr, track, position):
    # 普通链先累计父缩放；仿射链在父矩阵中使用一次局部平移。
    if expr.startswith("float3(") and " * " in expr:
        fields = re.findall(r"(?:^float3\(|, )("+FLOAT+r") \* ", expr)
        if len(fields) == 3:
            return "float3(" + ",".join(fields) + ")*" + position
    keys = track["curve"]["m_Curve"]
    if len(keys) == 1:
        value = [keys[0]["value"][axis] for axis in "XYZ"]
        def substitute(match):
            return position if all(abs(float(a)-b)<1e-13 for a,b in zip(match.groups(),value)) else match[0]
        return VEC.sub(substitute, expr)
    # 非均匀缩放路径中，一个局部位置 float3 会在三个基向量上各取一分量。
    prefix = "float3(("
    if len(keys) > 1 and prefix in expr:
        offset = 0
        parts = []
        while (start := expr.find(prefix,offset)) != -1:
            pos = start + len("float3(")
            depth = 1
            while depth and pos < len(expr):
                depth += (expr[pos]=="(") - (expr[pos]==")")
                pos += 1
            if depth:
                raise ValueError("位置曲线表达式括号不完整")
            literal = expr[start:pos]
            parts.append(expr[offset:start])
            parts.append(position if "System.Age" in literal and "?" in literal else literal)
            offset = pos
        return "".join(parts) + expr[offset:]
    return expr


def particle_inputs(spec, stage, clip):
    out = {}
    for track in clip["m_RotationCurves"]:
        if not (spec["path"]+"/").startswith(track["path"]+"/"):
            continue
        xyz = attr_name(clip,"QuatXYZ")
        expr = f"normalize(float4(-{xyz}.x,{xyz}.z,{xyz}.y,{attr_name(clip,'QuatW')}))"
        for name, kind, old in spec[stage]:
            if kind=="Quat" and old.startswith("normalize(float4(") and "System.Age" in old:
                out[name] = expr
    for track in clip["m_PositionCurves"]:
        if not (spec["path"]+"/").startswith(track["path"]+"/"):
            continue
        pos = attr_name(clip,"Position")
        converted = f"(float3(-{pos}.x,{pos}.z,{pos}.y)*0.01)"
        for name, kind, old in spec[stage]:
            if kind != "Vector" or not (name=="Particles.UChain0P" or name.startswith("Particles.UAffine")):
                continue
            new = local_position(old, track, converted)
            if new != old:
                out[name] = new
    return out


def ground_curves(prefabs=None):
    layouts = {IMPACT: {"floor_Lightning", "Glow_Decal_Big", "PBR_tuohen (3)"},
               COMBO+"03_15_Decal": {"PBR_tuohen (4)","decal (1)"}}
    result = {}
    for prefab, leaves in layouts.items():
        if prefabs is not None and prefab not in prefabs:
            continue
        nodes = read_source("Prefabs/" + prefab + ".json")["nodes"]
        for node in nodes:
            leaf = node["path"].split("/")[-1]
            if leaf not in leaves:
                continue
            mod = node["modules"]["CustomDataModule"]
            if not mod["enabled"] or mod["mode0"]!=1 or mod["vectorComponentCount0"]!=4:
                raise ValueError("落地粒子自定义通道布局不符")
            channels = []
            for i in range(4):
                param = mod[f"vector0_{i}"]
                if param["minMaxState"]==1:
                    channels.append(rich_curve({"curve":param["maxCurve"]},"",param["scalar"]))
                elif param["minMaxState"]==0:
                    curve = ue.RichCurve()
                    key = ue.RichCurveKey()
                    key.value = param["scalar"]
                    curve.set_keys([key])
                    channels.append(curve)
                else:
                    raise ValueError("落地曲线使用了随机区间")
            path = node["path"].split("/",2)[2]
            asset = make_curve(DEST + "/" + prefab.removeprefix("Eff_Pyrois_"),"CRV_" + re.sub(r"[^A-Za-z0-9_]+","_",leaf).strip("_") + "_Custom1",path,
                               "CustomDataModule.vector0",prefab,channels)
            if any(a.get_keys()!=b.get_keys() for a,b in zip(asset.float_curves,channels)):
                raise ValueError("落地曲线与 Prefab 不一致：" + path)
            result[prefab,path] = asset
        if sum(key[0]==prefab for key in result)!=len(leaves):
            raise ValueError("缺少落地特效节点：" + prefab)
    return result


def apply(skills=False, ground_only=None, system_name=None):
    tracks = {} if ground_only else source_tracks(skills)
    ground = {} if skills else ground_curves(ground_only)
    plans, _ = read_plans()
    used = set()
    required = set()
    required_ground = set()
    landed = set()
    for path in sorted(p for p in systems() if ("Special" in p if skills else "NS_Pyrios_Normal" in p)):
        if system_name and path.rsplit("/",1)[-1] != system_name:
            continue
        asset = ue.load_asset(path)
        ref = {"refPath":asset.get_path_name()}
        members = plans.get(asset.get_name(), {})
        required_ground.update((pf,spec["path"]) for pf,spec,_ in members.values() if (pf,spec["path"]) in ground)
        clocks = {}
        edits = []
        decals = []
        for emitter in sorted(emitters(asset)):
            member = members.get(emitter) or members.get(emitter.removesuffix("_UEFX"))
            if not member:
                continue
            prefab, spec, _ = member
            ground_key = prefab, spec["path"]
            if ground_key in ground:
                for stage, script in STAGES:
                    pin = "Particles.UEFX_SourceCustom1" if spec["renderer"]["kind"]=="projected_decal" else "Particles.DynamicMaterialParameter"
                    if not any(name==pin for name,_,_ in spec[stage]):
                        continue
                    decals.append((dict(system=ref,emitterName=emitter,scriptName=script),pin,ground[ground_key]))
                    landed.add(ground_key)
            if prefab not in tracks:
                continue
            clip, curves = tracks[prefab]
            for (node,prop), curve in curves.items():
                if (spec["path"]+"/").startswith(node+"/"):
                    required.add(curve.get_path_name())
            for stage, script in STAGES:
                pins = particle_inputs(spec,stage,clip)
                if not pins:
                    continue
                loc = dict(system=ref,emitterName=emitter,scriptName=script)
                edits.append((loc,pins))
                for (node,prop), curve in curves.items():
                    attr = attr_name(clip,prop)
                    if not any(attr in expr for expr in pins.values()):
                        continue
                    start = OPENINGS.get(prefab, spec.get("project_phase",{}).get("start_seconds",0.0))
                    if attr in clocks and clocks[attr]!=(curve,start):
                        raise ValueError("同系统重复调用的局部时钟不一致：" + attr)
                    clocks[attr]=(curve,start)
                    used.add(curve.get_path_name())
        if not clocks and not decals:
            continue
        changed = bind_clock(ref,clocks) if clocks else False
        for loc,pin,curve in decals:
            module, = inputs_in(loc)[pin]
            time = "0.0" if loc["scriptName"]=="ParticleSpawnScript" else "Particles.NormalizedAge"
            changed |= curve_input(dict(loc,moduleName=module),pin,curve,time)
        for loc,pins in edits:
            changed |= update_slash_inputs(tool,loc,pins)
        if changed:
            lib = ue.GGYGONiagaraCompileLibrary
            state = lib.compile_authoring_batch(asset)
            if not state.native_ready or not state.system_valid:
                raise RuntimeError(lib.read_system_compile_diagnostics(asset).export_text())
            if not LIB.save_loaded_asset(asset,False):
                raise RuntimeError("保存失败：" + path)
        ue.log(f"[ComboClip] {asset.get_name()} 外部动作曲线 {len(clocks)}，粒子阶段接线 {len(edits)}，落地材质阶段 {len(decals)}")
        del asset
        ue.SystemLibrary.collect_garbage()
    expected = {a.get_path_name() for _, curves in tracks.values() for a in curves.values()}
    if system_name:
        if (not required and not required_ground) or used != required or landed != required_ground:
            raise RuntimeError("该系统未完整消费所需曲线：" + str(required-used))
        ue.log(f"[ComboClip] 已核对 {system_name} 的 {len(used)} 份源曲线")
        return
    if used!=expected or landed!=ground.keys():
        raise RuntimeError("仍缺曲线：" + str(expected-used) + " / " + str(ground.keys()-landed))
    ue.log(f"[ComboClip] 完成 {len(tracks)} 个原 Prefab、{len(used)} 份动作曲线及 {len(landed)} 份落地曲线")


if __name__ == "__main__":
    name = os.environ.get("GGYGO_PYRIOS_MOTION_SYSTEM")
    if not name:
        selected = ue.EditorUtilityLibrary.get_selected_assets()
        if len(selected) != 1 or not isinstance(selected[0], ue.NiagaraSystem):
            raise ValueError("请选择要更新的一个生产 Niagara 系统，或传入 GGYGO_PYRIOS_MOTION_SYSTEM。")
        name = selected[0].get_name()
    apply(skills="Special" in name, system_name=name)
