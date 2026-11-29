"""在 UE Editor 中制作 Kuhara 分层学习资产。颜色与尺寸来自绑定 LUT，时间与尺寸基准用于独立预览。"""
import json
from pathlib import Path
import sys

import unreal as ue

HERE = Path(__file__).resolve().parent
sys.path[:0] = [str(HERE), str(HERE.parents[1])]
from kuhara_source import PREFIX, SYSTEMS, sprite_texture, system
from kuhara_material import EDIT, ROOT, instance, save
from zzz_fx_niagara_ue import DEFAULT_SYSTEM, EMPTY_EMITTER, NS, TYPES, NiagaraBuilder

LIB = ue.GGYGONiagaraCompileLibrary
EU, PS, PU = "EmitterUpdateScript", "ParticleSpawnScript", "ParticleUpdateScript"


def call(group, name, **args):
    result = ue.ToolsetRegistry.execute_tool(group, name, json.dumps(args))
    if not result.is_complete or result.error:
        raise RuntimeError(name + " " + str(result.error))
    return json.loads(result.value)["returnValue"]


def check(result):
    if not result.succeeded:
        raise RuntimeError(result.error)
    return result


def curve(layer, needle, channels, fallback):
    for name, (kind, values) in layer["curves"].items():
        if needle not in name or {"NiagaraDataInterfaceColorCurve":4, "NiagaraDataInterfaceVector2DCurve":2,
                                "NiagaraDataInterfaceCurve":1}.get(kind) != channels:
            continue
        count = len(values) // channels
        if count < 2:
            continue
        # 按真实样本位置取九个点，保留 HDR 和非单调变化。
        ids = sorted({round(i*(count-1)/8) for i in range(9)})
        def literal(seq):
            vals = [format(v, ".6f") for v in seq]
            return vals[0] if channels == 1 else "float" + str(channels) + "(" + ",".join(vals) + ")"
        samples = [values[i*channels:(i+1)*channels] for i in ids]
        terms = [literal(samples[0])]
        for i in range(1, len(ids)):
            delta = [b-a for a,b in zip(samples[i-1], samples[i])]
            if any(abs(x) > 1e-6 for x in delta):
                t = ids[i-1] / (count-1)
                speed = (count-1) / (ids[i]-ids[i-1])
                terms.append(literal(delta) + f"*saturate((Particles.NormalizedAge-{t:.6f})*{speed:.6f})")
        return "(" + "+".join(terms) + ")"
    return fallback


def module(em, script, path, **inputs):
    return dict(kind="Module", emitterName=em, scriptName=script,
                moduleAsset={"refPath":path + "." + path.rsplit("/",1)[-1]},
                inputs=[dict(namePath=[k],inputData=v) for k,v in inputs.items()])


def assign(em, script, **values):
    return dict(kind="Assignments", emitterName=em, scriptName=script,
                assignments=[dict(name="Particles."+k, type={"classStructOrEnum":{"refPath":TYPES[t]}},
                                  hlslExpression=v) for k,(t,v) in values.items()])


def make(path):
    layers = system(path)
    selected = [(l, [r for r in l["renderers"] if r["kind"] == "Light" or
                     (r["kind"] in ("Sprite","Ribbon","Decal") and sprite_texture(r["material"]))]) for l in layers if l["enabled"]]
    selected = [(l,rs) for l,rs in selected if rs]
    if not selected:
        return
    name = "NS_055_" + path.stem[len(PREFIX):]
    folder = ROOT + "/Systems"
    target = folder + "/" + name
    if EDIT.does_asset_exist(target):
        obj = ue.load_asset(target)
        ours = EDIT.get_metadata_tag(obj, "NTE.Source") == path.stem
        if ours and EDIT.get_metadata_tag(obj, "NTE.StudyRevision") == "2":
            for pkg in {r["material"] for _,rs in selected for r in rs if r["kind"] != "Light"}:
                instance(pkg)
            return
        if not ours and EDIT.get_metadata_tag(obj, "NTE.InProgress") != path.stem:
            raise RuntimeError("目标位置已有其它系统 " + target)
    else:
        obj = None
    mats = {r["material"]:instance(r["material"]) for _,rs in selected for r in rs if r["kind"]!="Light"}
    if obj is None:
        call(NS.rstrip("."), "CreateNiagaraSystem", assetName=name, assetPath=folder, templateSystem={"refPath":DEFAULT_SYSTEM})
        obj = ue.load_asset(target)
    EDIT.set_metadata_tag(obj, "NTE.InProgress", path.stem)
    ref = {"refPath":obj.get_path_name()}
    for old in call(NS.rstrip("."), "GetSystemSummary", system=ref)["emitters"]:
        call(NS.rstrip("."), "RemoveEmitter", emitterRef={"system":ref, "emitterName":old["emitterName"], "rendererIndex":-1})
    num, enum = NiagaraBuilder.num, NiagaraBuilder.enum
    for layer, passes in selected:
        em = layer["name"]
        check(LIB.authoring_add_emitter(obj, ue.load_asset(EMPTY_EMITTER), em))
        check(LIB.authoring_set_emitter_data(obj, em, json.dumps({"bLocalSpace":layer["local"]})))
        color = curve(layer, "Color", 4, "float4(1.,1.,1.,1.-Particles.NormalizedAge)")
        size = curve(layer, "ScaleSpriteSize.", 2, "") or curve(layer, "ScaleSpriteSize.", 1, "(1.-.6*Particles.NormalizedAge)")
        kinds = {r["kind"] for r in passes}
        pos = "float3(0.,0.,0.)" if layer["local"] else "Engine.Owner.Position"
        work = [module(em, EU, "/Niagara/Modules/Emitter/EmitterState", **{
                    "Life Cycle Mode":enum("/Niagara/Enums/ENiagaraEmitterLifeCycleMode.ENiagaraEmitterLifeCycleMode","NewEnumerator1","Self"),
                    "Loop Behavior":enum("/Niagara/Enums/ENiagara_EmitterStateOptions.ENiagara_EmitterStateOptions","NewEnumerator0","Infinite"),
                    "Loop Duration":num("Float",1.6)}),
                module(em, EU, "/Niagara/Modules/Emitter/SpawnBurst_Instantaneous", **{"Spawn Count":num("Int32",1),"Spawn Time":num("Float",0)}),
                assign(em, PS, Lifetime=("Float","0.8"), Position=("Position",pos),
                       Velocity=("Vector","float3(0.,80.,10.)"), Color=("LinearColor","float4(1.,1.,1.,1.)"),
                       SpriteSize=("Vector2","float2(75.,75.)"),SpriteRotation=("Float","0.")),
                module(em, PU, "/Niagara/Modules/Update/Lifetime/ParticleState"),
                assign(em, PU, Color=("LinearColor",color), SpriteSize=("Vector2","float2(75.,75.)*"+size))]
        if "Ribbon" in kinds:
            work[1] = module(em, EU, "/Niagara/Modules/Emitter/SpawnRate", SpawnRate=num("Float", 60))
            work.insert(3, assign(em, PS, RibbonWidth=("Float","10."), RibbonTwist=("Float","0.")))
        if "Decal" in kinds:
            work.insert(3, assign(em, PS, DecalSize=("Vector","float3(36.,65.,65.)"),DecalOrientation=("Quat","float4(0.,.707107,0.,.707107)")))
        result = call("GGYGOEditor.GGYGONiagaraCompileLibrary", "ApplyAuthoringStackBatch", system=ref, workItems=work)
        if not result["bApplied"]:
            raise RuntimeError(name + " " + em + ": " + result.get("error",""))
        for r in passes:
            cls = ue.load_class(None, "/Script/Niagara.Niagara" + r["kind"] + "RendererProperties")
            new = check(LIB.authoring_add_renderer(obj, em, cls))
            src = r["properties"]
            data = {k:src[k] for k in ("SortOrderHint","PivotInUVSpace","SubImageSize","bSubImageBlend","RadiusScale") if k in src}
            if r["kind"] != "Light":
                data["Material"] = mats[r["material"]].get_path_name()
                if r["kind"] == "Decal" and "DecalScreenSizeFade" in src:
                    data["DecalScreenSizeFade"] = src["DecalScreenSizeFade"]
                if r["kind"] == "Ribbon" and "WidthSegmentationCount" in src:
                    data["WidthSegmentationCount"] = src["WidthSegmentationCount"]
                if r["kind"] == "Sprite" and src.get("Alignment","").endswith("VelocityAligned"):
                    data["Alignment"] = "VelocityAligned"
            check(LIB.authoring_set_renderer_data(obj,em,new.renderer_index,json.dumps(data)))
    compiled = LIB.force_compile(obj)
    if not compiled.native_ready or not compiled.system_valid:
        raise RuntimeError(name + " " + LIB.read_system_compile_diagnostics(obj).export_text())
    EDIT.set_metadata_tag(obj, "NTE.Source", path.stem)
    EDIT.set_metadata_tag(obj, "NTE.Preview", "独立分层学习。预览寿命 0.8 秒、基础尺寸 75 厘米。")
    EDIT.remove_metadata_tag(obj, "NTE.InProgress")
    EDIT.set_metadata_tag(obj, "NTE.StudyRevision", "2")
    save(obj)
    ue.log(f"KUHARA_SYSTEM {name} layers={len(selected)} passes={sum(len(r) for _,r in selected)}")


if __name__ == "__main__":
    paths = sorted(SYSTEMS.glob(PREFIX + "*.json"), key=lambda p:(p.stem != PREFIX+"Muzzle_Flash_01",p.stem))
    for path in paths:
        make(path)
