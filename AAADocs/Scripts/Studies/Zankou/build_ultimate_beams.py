"""重建残虹第二形态终结技连到三处骨骼的独立光束。"""
import struct
import json
import unreal as u

from refine_pyrios_blade import module, assign, ref, target, tool
from zzz_fx_niagara_ue import NiagaraBuilder as Builder, EMPTY_EMITTER


def build_beams(rel, system, records, material_instance, tools, checked):
    native = u.GGYGONiagaraCompileLibrary
    source = records(rel)
    config = next(x["Properties"] for x in source if x["Type"]=="NiagaraSystem")
    store = config["ExposedParameters"]
    offset = next(x["Offset"] for x in store["SortedParameterOffsets"] if x["Name"]=="User.FX_Position_Z")
    height = struct.unpack_from("<f",bytes(store["ParameterData"]),offset)[0]
    # 原 SystemUpdate 的 BeamStart 由无缩放的局部坐标转换，BeamEnd 为本帧骨骼位置。
    # 三个起点 XY、50 个采样点、3 秒寿命及 5 cm 宽度来自原 CPU 脚本的输出表达式。
    anchors={"Beam_01":(600,0),"Beam_Calf_L":(-400,500),"Beam_Calf_R":(-800,-500)}
    update=next(x["Properties"] for x in source if x["Name"]=="SystemUpdateScript")
    interfaces=update["ScriptExecutionParamStore"]["DataInterfaces"]
    offsets=update["ScriptExecutionParamStore"]["SortedParameterOffsets"]
    by_name={x["Name"]:x.get("Properties",{}) for x in source if x["Type"]=="NiagaraDataInterfaceSkeletalMesh"}
    render_class=u.load_class(None,"/Script/Niagara.NiagaraRibbonRendererProperties")
    mat_curve=next((x.get("Properties",{}).get("ShaderLUT",[]) for x in source if x["Type"]=="NiagaraDataInterfaceColorCurve"),[])
    for name,(px,py) in anchors.items():
        di_offset=next(x["Offset"] for x in offsets if x["Name"].startswith("__INTERNAL__."+name+".") and "Skeletal Mesh" in x["Name"])
        diname=interfaces[di_offset]["ObjectName"].rsplit(":",1)[-1].rsplit(".",1)[-1].rstrip("'")
        bone=by_name[diname]["FilteredBones"]
        if len(bone)!=1:raise ValueError(f"{name} 的原骨骼接口无效")
        renderer=next(x["Properties"] for x in source if x["Type"]=="NiagaraRibbonRendererProperties" and ":"+name+"_0'" in x["Outer"]["ObjectName"])
        matrel=renderer["Material"]["ObjectPath"].split(".")[0][6:]
        mat=material_instance(matrel,system.get_name(),name,mat_curve)
        if not mat: raise ValueError("终结技光束材质缺少原纹理 "+matrel)
        checked(native.authoring_add_emitter(system,u.load_asset(EMPTY_EMITTER),name))
        checked(native.authoring_set_emitter_data(system,name,json.dumps({"bLocalSpace":False,"CalculateBoundsMode":"Dynamic","AttributesToPreserve":["Particles.UniqueID"]})))
        di=u.new_object(u.load_class(None,"/Script/Niagara.NiagaraDataInterfaceSkeletalMesh"))
        tool("EditorToolset.ObjectToolset.SetProperties",instance=ref(di),values=json.dumps(dict(SourceMode="AttachParent",bRequireCurrentFrameData=True,FilteredBones=bone)))
        hlsl="""
int Count; int Bone; {{DI}}.GetFilteredBoneCount(Count); {{DI}}.GetFilteredBone(0,Bone);
float3 End; float4 Rotation; float3 Scale; float3 Velocity;
{{DI}}.GetSkinnedBoneDataWS(Bone,End,Rotation,Scale,Velocity);
float3 Start = mul(float4(ANCHOR,1),Engine.Owner.SystemLocalToWorldNoScale).xyz;
{{OUT:Particles.BoneReady}} = Count==1 && Bone>=0;
{{OUT:Particles.Position}} = lerp(Start,End,Particles.RibbonLinkOrder);
{{OUT:Particles.RibbonWidth}} = (Count==1 && Bone>=0) ? 5.0 : 0.0;
""".replace("ANCHOR",f"{px}.0,{py}.0,{height:.3f}")
        eu,ps,pu="EmitterUpdateScript","ParticleSpawnScript","ParticleUpdateScript"
        work=[module(eu,"/Niagara/Modules/Emitter/EmitterState",emitter=name,**{
            "Life Cycle Mode":Builder.enum("/Niagara/Enums/ENiagaraEmitterLifeCycleMode.ENiagaraEmitterLifeCycleMode","NewEnumerator1","Self"),
            "Loop Behavior":Builder.enum("/Niagara/Enums/ENiagara_EmitterStateOptions.ENiagara_EmitterStateOptions","NewEnumerator1","Once"),
            "Loop Duration":Builder.num("Float",3.0)}),
            module(eu,"/Niagara/Modules/Emitter/SpawnBurst_Instantaneous",emitter=name,**{"Spawn Count":Builder.num("Int32",50)}),
            assign(ps,emitter=name,Lifetime=("Float","3.0"),RibbonLinkOrder=("Float","float(Particles.UniqueID)/49.0")),
            module(pu,"/Niagara/Modules/Update/Lifetime/ParticleState",emitter=name)]
        for script in (ps,pu):
            work.append(dict(kind="ParticleRead",emitterName=name,scriptName=script,interfaceTemplate=ref(di),outputTargets=[target("BoneReady","Bool"),target("Position","Position"),target("RibbonWidth","Float")],hlslBodyTemplate=hlsl))
        result=tools.tool("GGYGOEditor.GGYGONiagaraCompileLibrary.ApplyAuthoringStackBatch",system=ref(system),workItems=work)["returnValue"]
        if not result.get("bApplied"):raise ValueError(result.get("error") or str(result)[:500])
        rid=checked(native.authoring_add_renderer(system,name,render_class)).renderer_index
        uv=dict(renderer.get("UV0Settings",{}))
        for key,v in list(uv.items()):
            if isinstance(v,str):uv[key]=v.split("::")[-1]
        checked(native.authoring_set_renderer_data(system,name,rid,json.dumps({"Material":mat.get_path_name(),"UV0Settings":uv})))
    ready=native.compile_authoring_batch(system)
    if not ready.native_ready or not ready.system_valid:raise RuntimeError("骨骼光束编译失败 "+str(ready))
