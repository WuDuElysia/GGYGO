"""以原定位粒子的曲线和旋转参数复建技能条带；每个渲染器沿自己的原定位源取样。"""
import json
import unreal as u
from refine_pyrios_blade import module, assign, ref
from zzz_fx_niagara_ue import NiagaraBuilder as Builder, EMPTY_EMITTER


def position_curves(objects, parent):
    script=next(x["Properties"] for x in objects if x["Name"]=="UpdateScript" and ":"+parent+"'" in x["Outer"]["ObjectName"])
    curves=[]
    for fn in script["CachedScriptVM"]["CalledVMExternalFunctions"]:
        if fn["Name"]!="SampleCurve":continue
        source=next(v["ResolvedDataInterface"] for v in script["ResolvedDataInterfaces"] if v["CompileName"]==fn["OwnerName"])
        full=source["ObjectName"].split(":")[-1].rstrip("'")
        owner,name=full.rsplit(".",1)
        record=next(x["Properties"] for x in objects if x["Name"]==name and ":"+owner+"'" in x.get("Outer",{}).get("ObjectName",""))
        curves.append(record["ShaderLUT"])
    return curves


def lut_expression(samples):
    """将原线性 LUT 写进 Spawn 图。只合并同一直线上的连续区间。"""
    count=len(samples)-1
    slope=(samples[1]-samples[0])*count
    parts=[f"{samples[0]:.9f}",f"({slope:.9f})*Particles.PathPhase"]
    for index in range(1,count):
        new=(samples[index+1]-samples[index])*count
        delta=new-slope
        if abs(delta)>1e-7:
            parts.append(f"({delta:.9f})*max(Particles.PathPhase-{index/count:.9f},0.0)")
        slope=new
    return "("+"+".join(parts)+")"


def build_ribbons(rel,system,records,material_instance,tools,checked):
    native=u.GGYGONiagaraCompileLibrary
    objs=records(rel)
    spiral=rel.endswith("skill_03c")
    if spiral:
        # 原 LocationEvent 源绕 Z 轴每秒五圈，半径和中心高度各用原数据接口曲线。
        lifetimes={"Ribbon_01":(.2,35),"Ribbon_01001":(1.0,150)}
        parents={name:"Sprite_source_Ribbon_0" for name in lifetimes}
    else:
        lifetimes={"ButterFly_Trail_01":(.22,300),"ButterFly_Trail_01001":(.22,300),"Ribbon_line_01002":(.25,120),
                   "Ribbon_line_01005":(.25,200),"Ribbon_line_01006":(.25,100),"Ribbon_line_01007":(.25,100)}
        update=next(x["Properties"] for x in objs if x["Name"]=="SystemUpdateScript")
        parents={}
        for entry in update["ResolvedDataInterfaces"]:
            key=entry["Name"].split(".")[0]
            if key not in lifetimes or "ParticleRead" not in entry.get("ResolvedDataInterface",{}).get("ObjectName",""):continue
            name=entry["ResolvedDataInterface"]["ObjectName"].split(".")[-1].rstrip("'")
            obj=next(x for x in objs if x["Name"]==name and x["Type"]=="NiagaraDataInterfaceParticleRead")
            parents[key]=obj["Properties"]["EmitterBinding"]["EmitterName"]+"_0"
    rc=u.load_class(None,"/Script/Niagara.NiagaraRibbonRendererProperties")
    for name,(life,width) in lifetimes.items():
        owner=next(x["Name"] for x in objs if x["Type"]=="NiagaraEmitter" and x["Name"].rsplit("_",1)[0]==name)
        source=[x for x in objs if x["Type"]=="NiagaraRibbonRendererProperties" and ":"+owner+"'" in x["Outer"]["ObjectName"] and x.get("Properties",{}).get("bIsEnabled",True)]
        if not source:continue
        original_curve=next((x.get("Properties",{}).get("ShaderLUT",[]) for x in objs if x["Type"]=="NiagaraDataInterfaceColorCurve" and ":"+owner+"." in x.get("Outer",{}).get("ObjectName","")),[])
        materials=[]
        for i,row in enumerate(source):
            props=row["Properties"]
            matrel=props["Material"]["ObjectPath"].split(".")[0][6:]
            mat=material_instance(matrel,system.get_name(),name+"_"+str(i),original_curve)
            if mat:materials.append((props,mat))
        if not materials:raise RuntimeError("定位条带缺少能解析的原材质 "+owner)
        curves=position_curves(objs,parents[name])
        duration=1.5 if spiral else .18
        if spiral:
            arrays=(curves[0],[v*400 for v in curves[1]],[0,0])
        else:
            scale=(-300 if parents[name]=="2_0" else 300,1150,350)
            arrays=tuple([v*k for v in curve] for k,curve in zip(scale,curves))
        if len(arrays)!=3:raise ValueError("定位粒子缺少原坐标曲线")
        path="float3("+",".join(lut_expression(values) for values in arrays)+")"
        checked(native.authoring_add_emitter(system,u.load_asset(EMPTY_EMITTER),name))
        checked(native.authoring_set_emitter_data(system,name,json.dumps({"bLocalSpace":not spiral,"CalculateBoundsMode":"Dynamic"})))
        eu,ps,pu="EmitterUpdateScript","ParticleSpawnScript","ParticleUpdateScript"
        point="Particles.SourceCurve"
        if spiral:
            point="mul(float4(cos(Emitter.Age*31.4159265)*Particles.SourceCurve.y,sin(Emitter.Age*31.4159265)*Particles.SourceCurve.y,Particles.SourceCurve.x,1.0),Engine.Owner.SystemLocalToWorldNoScale).xyz"
        work=[module(eu,"/Niagara/Modules/Emitter/EmitterState",emitter=name,**{
                  "Life Cycle Mode":Builder.enum("/Niagara/Enums/ENiagaraEmitterLifeCycleMode.ENiagaraEmitterLifeCycleMode","NewEnumerator1","Self"),
                  "Loop Behavior":Builder.enum("/Niagara/Enums/ENiagara_EmitterStateOptions.ENiagara_EmitterStateOptions","NewEnumerator1","Once"),
                  "Loop Duration":Builder.num("Float",duration)}),
              module(eu,"/Niagara/Modules/Emitter/SpawnRate",emitter=name,**{"SpawnRate":Builder.num("Float",120)}),
              assign(ps,emitter=name,Lifetime=("Float",str(life)),RibbonWidth=("Float",f"{width}.0")),
              assign(ps,emitter=name,PathPhase=("Float",f"saturate(Emitter.Age/{duration:.5f})")),
              assign(ps,emitter=name,SourceCurve=("Vector",path)),
              assign(ps,emitter=name,Position=("Position",point)),
              module(pu,"/Niagara/Modules/Update/Lifetime/ParticleState",emitter=name)]
        result=tools.tool("GGYGOEditor.GGYGONiagaraCompileLibrary.ApplyAuthoringStackBatch",system=ref(system),workItems=work)["returnValue"]
        if not result.get("bApplied"):raise ValueError(result.get("error") or str(result)[:650])
        for props,mat in materials:
            idx=checked(native.authoring_add_renderer(system,name,rc)).renderer_index
            uv={k:(v.split("::")[-1] if isinstance(v,str) else v) for k,v in props.get("UV0Settings",{}).items()}
            checked(native.authoring_set_renderer_data(system,name,idx,json.dumps(dict(Material=mat.get_path_name(),UV0Settings=uv,SortOrderHint=props.get("SortOrderHint",0)))))
    ready=native.compile_authoring_batch(system)
    if not ready.native_ready or not ready.system_valid:raise RuntimeError("定位粒子条带编译失败 "+str(ready))
