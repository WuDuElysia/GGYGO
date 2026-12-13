"""项目原创的两次掠过声、落剑声和随真实刀尖运动的双层光带。"""
import json
import math
from pathlib import Path
import random
import struct
import wave

import unreal as ue
from wire_pyrios_original_attack_nodes import BASE, require
from zzz_fx_material_ue import configure_native_custom
from zzz_fx_niagara_ue import DEFAULT_SYSTEM, EMPTY_EMITTER, NS, TYPES, NiagaraBuilder

EDITOR = ue.EditorAssetLibrary
FX = BASE + "FX/Movement"
AUDIO = BASE + "Audio/Action"
MARK = "GGYGO.Swing"
TOOL = ue.AssetToolsHelpers.get_asset_tools()


def current(folder, name):
    package = folder + "/" + name
    if not EDITOR.does_asset_exist(package):
        return None
    asset = require(ue.load_asset(package), package)
    require(EDITOR.get_metadata_tag(asset, MARK) == "1", "保留未识别的已有素材 " + package)
    return asset


def save(obj):
    EDITOR.set_metadata_tag(obj, MARK, "1")
    require(EDITOR.save_loaded_asset(obj, False), "保存失败 " + obj.get_name())
    return obj


def synth(index, target):
    # 消散的金属泛音与两组经过滤波的风噪。落地音另有低频下滑和错峰砂砾声。
    rng = random.Random(421 + index)
    rate = 48000
    duration = (.245, .29, .65)[index]
    samples = []
    slow = fast = 0.
    for i in range(round(rate * duration)):
        t = i / rate
        x = t/duration
        noise = rng.uniform(-1., 1.)
        slow += .041 * (noise - slow)
        fast += .37 * (noise - fast)
        if index == 2:
            strike = math.sin(math.tau * (64*t + 2.5*(1-math.exp(-t*51)))) * math.exp(-20*t)
            metal = sum(math.sin(math.tau*t*f) for f in (417, 1140, 2353, 2930)) * .078 * math.exp(-8*t)
            grit = sum(math.exp(-abs(t-p)*215) for p in (.002, .018, .046, .115, .164, .24, .3))
            signal = strike + metal + (fast - slow)*grit*.68 + slow*math.exp(-8*t)*1.65
        else:
            peak = .26 if index == 0 else .35
            wind = math.exp(-((x-peak)/(.17 if x<peak else .29))**2)
            whistle = math.sin(math.tau * ((650-index*137)*t - 724*t*t))
            signal = (slow*1.7 + (fast-slow)*.54 + .115*whistle) * wind
        samples.append(signal * min(t*1800, 1.) * min((1-x)*8, 1.))
    scale = (18500 if index==2 else 12200)/max(map(abs, samples))
    with wave.open(str(target), "wb") as dest:
        dest.setparams((1, 2, rate, 0, "NONE", "not compressed"))
        dest.writeframes(b"".join(struct.pack("<h", int(scale*s)) for s in samples))


def sound(index):
    name = ("SW_GGYGO_RushRise", "SW_GGYGO_RushSweep", "SW_GGYGO_GroundStrike")[index]
    saved = current(AUDIO, name)
    if saved:
        return saved
    folder = Path(ue.Paths.convert_relative_path_to_full(ue.Paths.project_saved_dir()))/"Codex/ActionFoley"
    folder.mkdir(exist_ok=True, parents=True)
    path = folder/(name+".wav")
    synth(index, path)
    task = ue.AssetImportTask()
    task.set_editor_properties(dict(filename=str(path), destination_path=AUDIO, destination_name=name,
                                    automated=True, replace_existing=False, save=False))
    TOOL.import_asset_tasks([task])
    asset = ue.load_asset(AUDIO+"/"+name)
    require(isinstance(asset, ue.SoundWave), "拟音未导入")
    return save(asset)


SHADER = """
float t = saturate(Particle.r);
float d = abs(2.0*UV.y - 1.0);
float core = exp2(-d*d*82.0);
float edge = exp2(-pow((d-.61)/.065,2.0));
float cloud = (1.0-smoothstep(.07,1.0,d)) * (.49+.21*cos(13*t+12*d));
float trail = pow(1.0-t,1.65);
Coverage = saturate((core+.65*edge+cloud)*trail);
return lerp(float3(.055,.26,2.35),float3(.27,1.2,3.5),1-t)
     + core*float3(3.85,4.0,4.21) + edge*float3(.61,1.24,1.9);
"""


def material():
    name = "M_GGYGO_RushWake"
    saved = current(FX, name)
    if saved:
        return saved
    mat = TOOL.create_asset(name, FX, ue.Material, ue.MaterialFactoryNew())
    mat.set_editor_properties(dict(shading_model=ue.MaterialShadingModel.MSM_UNLIT, two_sided=True,
                                   blend_mode=ue.BlendMode.BLEND_TRANSLUCENT, used_with_niagara_ribbons=True))
    edit = ue.MaterialEditingLibrary
    uv = edit.create_material_expression(mat, ue.MaterialExpressionTextureCoordinate, -750, -60)
    color = edit.create_material_expression(mat, ue.MaterialExpressionParticleColor, -750, 210)
    shader = edit.create_material_expression(mat, ue.MaterialExpressionCustom, -390, 50)
    configure_native_custom(ue, shader, ["UV", "Particle"], SHADER, "CMOT_Float3", "刀尖辉光与尾迹",
                            native_sync=lambda _, call: call(), additional_outputs=[("Coverage", "CMOT_Float1")])
    require(edit.connect_material_expressions(uv, "", shader, "UV") and
            edit.connect_material_expressions(color, "RGBA", shader, "Particle") and
            edit.connect_material_property(shader, "", ue.MaterialProperty.MP_EMISSIVE_COLOR) and
            edit.connect_material_property(shader, "Coverage", ue.MaterialProperty.MP_OPACITY), "材质输出连接失败")
    errors = edit.recompile_material(mat)
    require(not errors, "刀光材质编译失败 " + str(errors)[:600])
    return save(mat)


def tool(group, name, **args):
    result = ue.ToolsetRegistry.execute_tool(group, name, json.dumps(args))
    require(result.is_complete and not result.error, name+" "+str(result.error))
    return json.loads(result.value or "{}").get("returnValue")


def trail():
    name = "NS_GGYGO_RushWake"
    saved = current(FX, name)
    if saved:
        return saved
    mat = material()
    lib = ue.GGYGONiagaraCompileLibrary
    group = NS.rstrip(".")
    tool(group, "CreateNiagaraSystem", assetName=name, assetPath=FX, templateSystem={"refPath": DEFAULT_SYSTEM})
    system = require(ue.load_asset(FX+"/"+name), name)
    ref = {"refPath": system.get_path_name()}
    for old in tool(group, "GetSystemSummary", system=ref)["emitters"]:
        tool(group, "RemoveEmitter", emitterRef=dict(system=ref, emitterName=old["emitterName"], rendererIndex=-1))
    emitter = "TipWake"

    def checked(result):
        require(result.succeeded, result.error)
        return result

    def module(script, path, **inputs):
        return dict(kind="Module", emitterName=emitter, scriptName=script, moduleAsset={"refPath": path+"."+path.rsplit("/",1)[1]},
                    inputs=[dict(namePath=[k], inputData=v) for k, v in inputs.items()])

    def assign(script, **values):
        return dict(kind="Assignments", emitterName=emitter, scriptName=script,
                    assignments=[dict(name="Particles."+k, type={"classStructOrEnum":{"refPath":TYPES[typ]}},
                                      hlslExpression=value) for k, (typ, value) in values.items()])

    checked(lib.authoring_add_emitter(system, ue.load_asset(EMPTY_EMITTER), emitter))
    checked(lib.authoring_set_emitter_data(system, emitter, json.dumps(dict(bLocalSpace=False, CalculateBoundsMode="Dynamic"))))
    enum, num, bind = NiagaraBuilder.enum, NiagaraBuilder.num, NiagaraBuilder.attribute_binding
    eu, ps, pu = "EmitterUpdateScript", "ParticleSpawnScript", "ParticleUpdateScript"
    work = [module(eu, "/Niagara/Modules/Emitter/EmitterState", **{
        "Life Cycle Mode":enum("/Niagara/Enums/ENiagaraEmitterLifeCycleMode.ENiagaraEmitterLifeCycleMode","NewEnumerator1","Self"),
        "Loop Behavior":enum("/Niagara/Enums/ENiagara_EmitterStateOptions.ENiagara_EmitterStateOptions","NewEnumerator1","Once"),
        "Loop Duration":num("Float", .24)}),
        module(eu, "/Niagara/Modules/Emitter/SpawnPerFrame", **{"Spawn Count":num("Int32", 1)}),
        assign(ps, Position=("Position", "Engine.Owner.Position"), Lifetime=("Float", ".115"),
               RibbonWidth=("Float", "23.0"), Color=("LinearColor", "float4(0,0,0,1)")),
        module(pu, "/Niagara/Modules/Update/Lifetime/ParticleState"),
        assign(pu, RibbonWidth=("Float","23.0*(1.0-Particles.NormalizedAge*.83)"),
               Color=("LinearColor","float4(Particles.NormalizedAge,0,0,1)"))]
    status = tool("GGYGOEditor.GGYGONiagaraCompileLibrary", "ApplyAuthoringStackBatch", system=ref, workItems=work)
    require(status.get("bApplied"), status.get("error", "轨迹模块写入失败"))
    renderer = checked(lib.authoring_add_renderer(system, emitter, ue.load_class(None, "/Script/Niagara.NiagaraRibbonRendererProperties")))
    props = dict(Material=mat.get_path_name(), Shape="Plane", FacingMode="Screen", TessellationMode="Automatic",
                 MaxNumRibbons=1, bUseGPUInit=False, PositionBinding=bind("Particles.Position"),
                 RibbonWidthBinding=bind("Particles.RibbonWidth"), ColorBinding=bind("Particles.Color"))
    checked(lib.authoring_set_renderer_data(system, emitter, renderer.renderer_index, json.dumps(props)))
    status = lib.force_compile(system)
    require(status.native_ready and status.system_valid, "原创新轨迹编译失败")
    return save(system)
