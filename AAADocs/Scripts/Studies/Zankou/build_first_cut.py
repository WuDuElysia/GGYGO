"""仅制作常态首刀两次出刃的十层 Niagara，并替换首刀已有的通知模板。"""

from pathlib import Path
import os
import sys

sys.path.insert(0, str(Path(__file__).parent))
sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
from build_combat_fx import *
from first_cut_source import phase_script, particle_stage, interfaces, literal
from first_cut_materials import material, folder as material_folder
from refine_pyrios_blade import module, assign, target, ref, tool

eu, ps, pu = "EmitterUpdateScript", "ParticleSpawnScript", "ParticleUpdateScript"
header = (
    Path(u.Paths.convert_relative_path_to_full(u.Paths.engine_dir()))
    / "Source/Runtime/VectorVM/Public/VectorVM.h"
).read_text("utf8")


def di_action(name, phase, di, body, first, rows):
    return dict(
        kind="ParticleRead",
        emitterName=name,
        scriptName=phase,
        interfaceTemplate=ref(di),
        outputTargets=[target(first, "Bool"), *[target(n, t) for n, t in rows]],
        hlslBodyTemplate=body,
    )


def table_di(table):
    di = u.new_object(u.NiagaraDataInterfaceArrayFloat)
    di.set_editor_property("float_data", table)
    return di


def source_surface(objects, name):
    definition = next(x["Properties"] for x in objects if x["Type"] == "NiagaraDataInterfaceStaticMesh")
    rel = remaining_path(definition["DefaultMesh"])
    mesh = import_one((ROOT / rel).with_suffix(".uemodel"), FX + "/FirstCut/Sampling")
    if not mesh.get_editor_property("allow_cpu_access"):
        mesh.set_editor_property("allow_cpu_access", True)
        save(mesh)
    di = u.new_object(u.NiagaraDataInterfaceStaticMesh)
    tool(
        "EditorToolset.ObjectToolset.SetProperties",
        instance=ref(di),
        values=json.dumps(dict(SourceMode="DefaultMeshOnly", DefaultMesh=mesh.get_path_name())),
    )
    body = """
int face; {{DI}}.GetFilteredTriangleAt(Particles.CutTriangleIndex,face);
float root=sqrt(rand(1.0)); float edge=rand(1.0);
float3 bary=float3(1-root,root*(1-edge),root*edge);
float3 pos, vel, n, b, t;
{{DI}}.GetTriangleWSInterpolated(face,bary,1.0,pos,vel,n,b,t);
{{OUT:Particles.CutSurfacePosition}}=pos;
"""
    if name == "Mesh_Flower01":
        body += "\n{{DI}}.GetTriangle(face,bary,pos,vel,n,b,t);"
    body += """
{{OUT:Particles.CutSurfaceNormal}}=n;
{{OUT:Particles.CutSurfaceB}}=b;
{{OUT:Particles.CutSurfaceT}}=t;
{{OUT:Particles.CutSurfaceReady}}=face>=0;
float4 q=float4(sqrt(max(0.0,1+n.x-b.y-t.z))*sign(b.z-t.y),sqrt(max(0.0,1-n.x+b.y-t.z))*sign(t.x-n.z),sqrt(max(0.0,1-n.x-b.y+t.z))*sign(n.y-b.x),sqrt(max(0.0,1+n.x+b.y+t.z)))*0.5;
{{OUT:Particles.CutSurfaceRotation}}=q;
"""
    return di_action(
        name,
        ps,
        di,
        body,
        "CutSurfaceReady",
        [
            ("CutSurfacePosition", "Position"),
            ("CutSurfaceNormal", "Vector"),
            ("CutSurfaceB", "Vector"),
            ("CutSurfaceT", "Vector"),
            ("CutSurfaceRotation", "Quat"),
        ],
    )


def native_field(objects):
    props = next(x["Properties"] for x in objects if x["Type"] == "NiagaraDataInterfaceVectorField")
    di = u.new_object(u.load_class(None, "/Script/Niagara.NiagaraDataInterfaceVectorField"))
    fld = props["Field"]["ObjectPath"].split(".")[0]
    tool(
        "EditorToolset.ObjectToolset.SetProperties",
        instance=ref(di),
        values=json.dumps(
            dict(
                Field=fld + "." + fld.rsplit("/", 1)[-1],
                **{k: props[k] for k in ("bTileX", "bTileY", "bTileZ")},
            )
        ),
    )
    return di


def active_renderers(objects, name):
    owner = name + "_0"
    version = next(
        x["Properties"]["VersionData"][0]
        for x in objects
        if x["Type"] == "NiagaraEmitter" and x["Name"] == owner
    )
    exports = {
        x["Name"]: x
        for x in objects
        if x["Type"].endswith("RendererProperties") and ":" + owner + "'" in str(x["Outer"])
    }
    for entry in version["RendererProperties"]:
        row = exports[entry["ObjectName"].rsplit(".", 1)[-1].rstrip("'")]
        if row["Properties"].get("bIsEnabled", True):
            yield row


def renderer(system, objects, name):
    for x in active_renderers(objects, name):
        v = x["Properties"]
        cls = u.load_class(None, "/Script/Niagara." + x["Type"])
        i = checked(native.authoring_add_renderer(system, name, cls)).renderer_index
        settings = {"SortOrderHint": v.get("SortOrderHint", 0)}
        if x["Type"] == "NiagaraMeshRendererProperties":
            rel = remaining_path(v["OverrideMaterials"][0]["ExplicitMat"])
            checked(native.authoring_set_renderer_data(system, name, i, '{"bOverrideMaterials":true}'))
            settings["OverrideMaterials"] = [
                {"ExplicitMat": asset(material_folder + "/" + Path(rel).name).get_path_name()}
            ]
            meshes = []
            for m in v["Meshes"]:
                src = remaining_path(m["Mesh"])
                mesh = import_one(
                    (ROOT / src).with_suffix(".uemodel"), FX + "/Source/" + Path(src).parent.as_posix()
                )
                meshes.append(
                    dict(
                        Mesh=mesh.get_path_name(),
                        **{k: m[k] for k in ("Rotation", "Scale", "PivotOffset") if k in m},
                    )
                )
            settings["Meshes"] = meshes
        else:
            rel = remaining_path(v["Material"])
            settings["Material"] = asset(material_folder + "/" + Path(rel).name).get_path_name()
            for k in ("SubImageSize", "bSubImageBlend", "PivotInUVSpace", "FacingMode", "Alignment"):
                if k in v:
                    settings[k] = v[k].split("::")[-1] if isinstance(v[k], str) else v[k]
        for k, b in v.items():
            if k.endswith("Binding") and isinstance(b, dict) and b.get("DataSetName") not in (None, "None"):
                settings[k] = NB.attribute_binding("Particles." + b["DataSetName"])
        checked(native.authoring_set_renderer_data(system, name, i, json.dumps(settings)))


def build(key):
    rel = "FX/Nia/Player/FX_Player_Zankou/NS_Player_Zankou_skill_01" + key
    objects = records(rel)
    name = Path(rel).name + "_Layered"
    folder = FX + "/FirstCut"
    exists = EDIT.does_asset_exist(folder + "/" + name)
    if exists and not os.environ.get("ZANKOU_REAUTHOR_FIRST_CUT"):
        return asset(folder + "/" + name)
    if not exists:
        tools.tool(NS + "CreateNiagaraSystem", assetName=name, assetPath=folder, templateSystem=None)
    system = asset(folder + "/" + name)
    config = next(x["Properties"] for x in objects if x["Type"] == "NiagaraSystem")
    handles = [x["Name"] for x in config["EmitterHandles"] if x.get("bIsEnabled")]
    if len(handles) != 10:
        raise RuntimeError((name, handles))
    if exists:
        for emitter in handles:
            tool(NS + "RemoveEmitter", emitterRef=dict(system=ref(system), emitterName=emitter))
    update = next(x["Properties"] for x in objects if x["Name"] == "SystemUpdateScript")
    byname = {
        x["CompileName"]: x["ResolvedDataInterface"]["ObjectName"].split(".")[-1].rstrip("'")
        for x in update["ResolvedDataInterfaces"]
    }
    for emitter in handles:
        geom = emitter in ("Sprite_Sport01", "Mesh_Flower01")
        owner = emitter + "_0"
        original = next(
            x["Properties"]["VersionData"][0]
            for x in objects
            if x["Type"] == "NiagaraEmitter" and x["Name"] == owner
        )
        checked(native.authoring_add_emitter(system, u.load_asset(EMPTY_EMITTER), emitter))
        checked(
            native.authoring_set_emitter_data(
                system,
                emitter,
                json.dumps({"bLocalSpace": original["bLocalSpace"], "CalculateBoundsMode": "Dynamic"}),
            )
        )
        duration = {
            "Mesh_Flower01": 0.15,
            "Sprite_Sport01": 0.2,
            "Mesh_Spline_01": 0.2,
            "Mesh_Spline_02": 1,
        }.get(emitter, 0.1)
        work = [
            module(
                eu,
                "/Niagara/Modules/Emitter/EmitterState",
                emitter=emitter,
                **{
                    "Life Cycle Mode": NB.enum(
                        "/Niagara/Enums/ENiagaraEmitterLifeCycleMode.ENiagaraEmitterLifeCycleMode",
                        "NewEnumerator1",
                        "Self",
                    ),
                    "Loop Behavior": NB.enum(
                        "/Niagara/Enums/ENiagara_EmitterStateOptions.ENiagara_EmitterStateOptions",
                        "NewEnumerator1",
                        "Once",
                    ),
                    "Loop Duration": NB.num("Float", duration),
                },
            )
        ]
        if geom:
            # SpawnRate 使用原系统曲线及各自的时间域。
            key2 = next(k for k in byname if k.startswith(emitter + "."))
            lut = next(
                x["Properties"]
                for x in objects
                if x["Name"] == byname[key2] and x["Outer"]["ObjectName"].endswith("SystemUpdateScript'")
            )
            samples = lut["ShaderLUT"]
            rate = 150 if emitter == "Mesh_Flower01" else 500
            from build_source_ribbons import lut_expression

            t = f"saturate((Emitter.NormalizedLoopAge-{literal(lut.get('LUTMinTime',0))})*{literal(lut.get('LUTInvTimeRange',1))})"
            rate_expression = lut_expression(samples).replace("Particles.PathPhase", t)
            work.append(
                module(
                    eu,
                    "/Niagara/Modules/Emitter/SpawnRate",
                    emitter=emitter,
                    SpawnRate=NB.hlsl(f"({rate_expression})*{rate}.0"),
                )
            )

        else:
            work.append(
                module(
                    eu,
                    "/Niagara/Modules/Emitter/SpawnBurst_Instantaneous",
                    emitter=emitter,
                    **{"Spawn Count": NB.num("Int32", 1)},
                )
            )
        for phase, stack in (("SpawnScript", ps), ("UpdateScript", pu)):
            if stack == pu:
                work.append(module(pu, "/Niagara/Modules/Update/Lifetime/ParticleState", emitter=emitter))
            if geom:
                if stack == ps:
                    table, body, rows = particle_stage(objects, owner, phase, header, "surface")
                    work.append(di_action(emitter, stack, table_di(table), body, "SourceCurveReady", rows))
                    work.append(source_surface(objects, emitter))
                _, body, rows = particle_stage(objects, owner, phase, header, "field")
                work.append(di_action(emitter, stack, native_field(objects), body, "CutFieldReady", rows))
            table, body, rows = particle_stage(objects, owner, phase, header)
            work.append(di_action(emitter, stack, table_di(table), body, "SourceCurveReady", rows))
        batch = tools.tool(COMPILE + "ApplyAuthoringStackBatch", system=ref(system), workItems=work)[
            "returnValue"
        ]
        if not batch.get("bApplied"):
            raise RuntimeError(emitter + " " + str(batch.get("error")))
        renderer(system, objects, emitter)
        u.log("FIRSTCUT_LAYER " + name + " " + emitter)
    result = native.compile_authoring_batch(system)
    if not result.native_ready or not result.system_valid:
        raise ValueError(str(result))
    save(system)
    return system


def main():
    for key in "ab":
        objects = records("FX/Nia/Player/FX_Player_Zankou/NS_Player_Zankou_skill_01" + key)
        config = next(x["Properties"] for x in objects if x["Type"] == "NiagaraSystem")
        for handle in config["EmitterHandles"]:
            if not handle.get("bIsEnabled"):
                continue
            for row in active_renderers(objects, handle["Name"]):
                pr = row["Properties"]
                rel = remaining_path(pr.get("Material") or pr["OverrideMaterials"][0]["ExplicitMat"])
                if not EDIT.does_asset_exist(material_folder + "/" + Path(rel).name):
                    material(rel)
    systems = [build(k) for k in "ab"]
    montage = asset(MONTAGES + "Zankou_Melee_001")
    lib = u.AnimationLibrary
    tracks = list(map(str, lib.get_animation_notify_track_names(montage)))
    prior = lib.get_animation_notify_events_for_track(montage, TRACK) if TRACK in tracks else []
    expected = {ns.get_name().removesuffix("_Layered"): ns for ns in systems}
    source = records("Characters/Player/036_zankou/animation/skill/Zankou_Melee_001")
    table = next(x["Properties"]["Notifies"] for x in source if x["Type"] == "AnimMontage")
    definitions = {
        x["Name"]: x["Properties"] for x in source if x["Type"] == "AnimNotify_PlayParticleEffectEx"
    }
    events = []
    for row in table:
        if row.get("NotifyName") != "PlayParticleEffectEx":
            continue
        data = definitions[row["Notify"]["ObjectName"].split(":")[-1].rstrip("'")]
        key = data["PSCookTemplatePath"]["AssetPathName"].split(".")[-1]
        events.append((row["LinkValue"], key, data))
    valid = {key for _, key, _ in events} | {a.get_name() for a in systems}
    if any(
        not isinstance(e.notify, u.AnimNotify_PlayNiagaraEffect) or e.notify.template.get_name() not in valid
        for e in prior
    ):
        raise RuntimeError("首刀特效轨含额外作者内容")
    # 同轨旧数据在 0.100 s 曾反复登记。只重建本轨的五个源事件。
    existing = lib.get_animation_notify_events(montage)
    owned = [
        e
        for e in existing
        if isinstance(e.notify, u.AnimNotify_PlayNiagaraEffect)
        and e.notify.template
        and e.notify.template.get_name() in valid
    ]
    wanted = sorted((round(t, 4), expected[k].get_name() if k in expected else k) for t, k, _ in events)
    if (
        sorted(
            (round(lib.get_anim_notify_event_trigger_time(e), 4), e.notify.template.get_name()) for e in owned
        )
        == wanted
    ):
        u.log("FIRSTCUT_READY 首刀五个原事件已装配")
        return
    names = {str(e.notify_name) for e in owned}
    if owned and (
        names != {"PlayNiagaraEffect"} or sum(str(e.notify_name) in names for e in existing) != len(owned)
    ):
        raise RuntimeError("同名通知中含其它作者内容")
    templates = {}
    for _, key, data in events:
        if key in templates:
            continue
        rel = data["PSCookTemplatePath"]["AssetPathName"].split(".")[0].removeprefix("/Game/")
        templates[key] = expected.get(key) or create_system(rel)
        if not templates[key]:
            raise RuntimeError("未能创建原通知引用 " + rel)
    removed = lib.remove_animation_notify_events_by_name(montage, "PlayNiagaraEffect") if owned else 0
    if removed != len(owned):
        raise RuntimeError("既有通知移除计数不符")
    if TRACK not in tracks:
        lib.add_animation_notify_track(montage, TRACK)
    hit_track = TRACK + " Hit"
    if hit_track not in map(str, lib.get_animation_notify_track_names(montage)):
        lib.add_animation_notify_track(montage, hit_track)
    for time, key, data in events:
        notify = u.new_object(u.AnimNotify_PlayNiagaraEffect, outer=montage)
        notify.set_editor_property("template", templates[key])
        notify.set_editor_property("socket_name", data.get("SocketName", "None"))
        notify.set_editor_property("attached", data.get("Attached", True))
        for src, dst in (("LocationOffset", "location_offset"), ("Scale", "scale")):
            if src in data:
                notify.set_editor_property(dst, u.Vector(*(data[src][axis] for axis in "XYZ")))
        if "RotationOffset" in data:
            r = data["RotationOffset"]
            notify.set_editor_property(
                "rotation_offset", u.Rotator(pitch=r["Pitch"], yaw=r["Yaw"], roll=r["Roll"])
            )
        lib.add_animation_notify_event_object(
            montage, time, notify, hit_track if key.endswith("_hit") else TRACK
        )
    result = [
        e
        for e in lib.get_animation_notify_events(montage)
        if isinstance(e.notify, u.AnimNotify_PlayNiagaraEffect)
        and e.notify.template
        and e.notify.template.get_name() in valid
    ]
    actual = sorted(
        (round(lib.get_anim_notify_event_trigger_time(e), 4), e.notify.template.get_name()) for e in result
    )
    if actual != wanted:
        raise RuntimeError(str(actual))
    u.log(f"FIRSTCUT_EVENTS previous={len(prior)} restored={actual}")
    save(montage)
    u.log("FIRSTCUT_READY 2 systems 20 emitters")


if __name__ == "__main__":
    main()
