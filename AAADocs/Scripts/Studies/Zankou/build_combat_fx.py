"""以 NTE Montage 的原系统、时间和骨骼装配特效。UE 发射器用源网格、纹理和颜色曲线重建。"""
import json
import sys
from pathlib import Path
from functools import lru_cache
import unreal as u

sys.path.insert(0,str(Path(__file__).parent))
sys.path.insert(0,str(Path(__file__).resolve().parents[2]))
from build_abilities import MAPPED, MONTAGES
from build_training import asset, save, TOOLS, EDIT
from import_zankou import ROOT, SRC, DEST, import_one
from build_pyrios_ghost_fx import NativeToolsets
from zzz_fx_niagara_ue import NiagaraBuilder as NB, TYPES, EMPTY_EMITTER, NS, COMPILE

FX=DEST+"/FX"
TRACK="NTE Niagara"
MEL=u.MaterialEditingLibrary
native=u.GGYGONiagaraCompileLibrary
tools=NativeToolsets(u)
systems={}
mask_keys=("KLTex","Main","BaseTex","Base_Tex","ColorTex","ColorTexture","Color_Tex","Tex","OpacityTex","EmissiveMask","Tex_EmissiveColor","Mask","MaskTex","T_B2","Twitch_Tex2d","Decal_Tex","Decal","Mask_Tex","NoiseTex")
vec_keys=("Color_Tex_Color","Main Color","BaseColor","Base_Color","EmissiveColor","Color","Tint")

def remaining_path(ref):
    return (ref or {}).get("ObjectPath","").split(".")[0].removeprefix("/Game/")

@lru_cache(None)
def records(rel):
    file=(MAPPED/rel).with_suffix(".json")
    if file.exists(): return [x for x in json.loads(file.read_bytes())["objects"] if x]
    return []

def checked(result):
    if not result.succeeded: raise ValueError(str(result))
    return result

@lru_cache(None)
def material_master():
    name="M_ZankouParticle"
    path=FX+"/Materials/"+name
    if EDIT.does_asset_exist(path):
        existing=asset(path)
        if not existing.get_editor_property("used_with_niagara_ribbons"):
            existing.set_editor_property("used_with_niagara_ribbons",True)
            MEL.recompile_material(existing)
            save(existing)
        return existing
    mat=TOOLS.create_asset(name,FX+"/Materials",u.Material,u.MaterialFactoryNew())
    mat.set_editor_property("blend_mode",u.BlendMode.BLEND_TRANSLUCENT)
    mat.set_editor_property("shading_model",u.MaterialShadingModel.MSM_UNLIT)
    mat.set_editor_property("two_sided",True)
    for prop in ("used_with_niagara_mesh_particles","used_with_niagara_sprites","used_with_niagara_ribbons"):
        mat.set_editor_property(prop,True)
    def node(cls,x,y): return MEL.create_material_expression(mat,cls,x,y)
    def link(a,p,b,k):
        if not MEL.connect_material_expressions(a,p,b,k):raise ValueError((p,k))
    tex=node(u.MaterialExpressionTextureSampleParameter2D,-700,100)
    tex.set_editor_property("parameter_name","Shape")
    tex.set_editor_property("texture",asset("/Engine/EngineResources/WhiteSquareTexture"))
    age=node(u.MaterialExpressionParticleRelativeTime,-700,350)
    colors=[]
    for i,key in enumerate(("StartTint","EndTint")):
        n=node(u.MaterialExpressionVectorParameter,-700,-340+i*140)
        n.set_editor_property("parameter_name",key)
        n.set_editor_property("default_value",u.LinearColor(1,1,1,1))
        colors.append(n)
    tint=node(u.MaterialExpressionLinearInterpolate,-350,-160)
    link(colors[0],"",tint,"A")
    link(colors[1],"",tint,"B")
    link(age,"",tint,"Alpha")
    brightness=node(u.MaterialExpressionMultiply,-100,-150)
    link(tex,"RGB",brightness,"A")
    link(tint,"",brightness,"B")
    fade=node(u.MaterialExpressionOneMinus,-350,350)
    link(age,"",fade,"Input")
    alpha=node(u.MaterialExpressionMultiply,-100,200)
    link(tex,"R",alpha,"A")
    link(fade,"",alpha,"B")
    MEL.connect_material_property(brightness,"",u.MaterialProperty.MP_EMISSIVE_COLOR)
    MEL.connect_material_property(alpha,"",u.MaterialProperty.MP_OPACITY)
    MEL.recompile_material(mat)
    save(mat)
    return mat

def material_instance(rel,nsname,owner,curve):
    parents=[]
    visited=set()
    while rel and rel not in visited:
        visited.add(rel)
        data=next((x.get("Properties",{}) for x in records(rel) if x["Type"]=="MaterialInstanceConstant"),None)
        if data is None:break
        parents.append(data)
        rel=remaining_path(data.get("Parent"))
    textures={}
    values={}
    for data in reversed(parents):
        textures.update({x["ParameterInfo"]["Name"]:remaining_path(x["ParameterValue"]) for x in data.get("TextureParameterValues",[])})
        values.update({x["ParameterInfo"]["Name"]:x["ParameterValue"] for x in data.get("VectorParameterValues",[])})
    key=next((textures[k] for k in mask_keys if textures.get(k) and (ROOT/textures[k]).with_suffix(".png").is_file()),None)
    if not key:return None
    name="MI_"+nsname+"_"+owner
    folder=FX+"/Materials/"+nsname
    if EDIT.does_asset_exist(folder+"/"+name):return asset(folder+"/"+name)
    tint=next((values[k] for k in vec_keys if k in values),dict(R=1,G=1,B=1,A=1))
    rgb=[tint[k] for k in "RGB"]
    start=end=rgb
    if len(curve)>=4:
        # 采样原颜色 LUT 的首段和衰减段。透明度按粒子实际年龄衰减。
        def sample(frac):
            offset=int((len(curve)//4-1)*frac)*4
            return [v*curve[offset+i] for i,v in enumerate(rgb)]
        start,end=sample(.12),sample(.72)
    mask=import_one((ROOT/key).with_suffix(".png"),FX+"/Source/"+str(Path(key).parent).replace(chr(92),"/"))
    mi=TOOLS.create_asset(name,folder,u.MaterialInstanceConstant,u.MaterialInstanceConstantFactoryNew())
    MEL.set_material_instance_parent(mi,material_master())
    MEL.set_material_instance_texture_parameter_value(mi,"Shape",mask)
    MEL.set_material_instance_vector_parameter_value(mi,"StartTint",u.LinearColor(*start,1))
    MEL.set_material_instance_vector_parameter_value(mi,"EndTint",u.LinearColor(*end,1))
    MEL.update_material_instance(mi)
    save(mi)
    return mi

def layer_data(rel):
    src=records(rel)
    ns=next(x["Properties"] for x in src if x["Type"]=="NiagaraSystem")
    enabled={x["VersionedInstance"]["Emitter"]["ObjectName"].rsplit(":",1)[-1].rstrip("'") for x in ns["EmitterHandles"] if x.get("bIsEnabled") and x.get("VersionedInstance",{}).get("Emitter")}
    curves={}
    for x in src:
        if x["Type"]=="NiagaraDataInterfaceColorCurve":
            outer=x.get("Outer",{}).get("ObjectName","").rsplit(":",1)[-1].split(".")[0]
            curves.setdefault(outer,x.get("Properties",{}).get("ShaderLUT",[]))
    update=next((x for x in src if x["Name"]=="SystemUpdateScript"),{})
    attribs={v["Name"] for v in update.get("Properties",{}).get("CachedScriptVM",{}).get("Attributes",[])}
    rows=[]
    for i,x in enumerate(src):
        owner=x.get("Outer",{}).get("ObjectName","").rsplit(":",1)[-1].rstrip("'")
        if owner not in enabled:continue
        v=x.get("Properties",{})
        if not v.get("bIsEnabled",True):continue
        if x["Type"]=="NiagaraMeshRendererProperties":
            mats=[remaining_path(y.get("ExplicitMat")) for y in v.get("OverrideMaterials",[])]
            for k,m in enumerate(v.get("Meshes",[])):
                relmesh=remaining_path(m.get("Mesh"))
                if not mats or not relmesh or not (ROOT/relmesh).with_suffix(".uemodel").is_file():continue
                mi=material_instance(mats[0],Path(rel).name,owner+"_"+str(i),curves.get(owner,[]))
                if not mi:continue
                mesh=import_one((ROOT/relmesh).with_suffix(".uemodel"),FX+"/Source/"+Path(relmesh).parent.as_posix())
                if not isinstance(mesh,u.StaticMesh):raise ValueError(relmesh)
                settings=dict(Mesh=mesh.get_path_name(),**{a:m[a] for a in ("Scale","Rotation","PivotOffset") if a in m})
                rows.append(("mesh",dict(Meshes=[settings],bOverrideMaterials=True,OverrideMaterials=[{"ExplicitMat":mi.get_path_name()}],SortOrderHint=v.get("SortOrderHint",0))))
        elif x["Type"]=="NiagaraSpriteRendererProperties":
            mat=remaining_path(v.get("Material"))
            if not mat:continue
            mi=material_instance(mat,Path(rel).name,owner+"_"+str(i),curves.get(owner,[]))
            if mi:rows.append(("sprite",dict(Material=mi.get_path_name(),SortOrderHint=v.get("SortOrderHint",0))))
        elif x["Type"]=="NiagaraRibbonRendererProperties":
            # 仅复建已确认沿挂点位移采样的拖尾。光束和从其它粒子读位置的条带依赖另一种输入。
            emitter=owner.rsplit("_",1)[0]
            if not any(k.startswith(emitter+".SpawnPerUnit.") for k in attribs):continue
            mat=remaining_path(v.get("Material"))
            if not mat:continue
            mi=material_instance(mat,Path(rel).name,owner+"_"+str(i),curves.get(owner,[]))
            if mi:
                uv=dict(v.get("UV0Settings",{}))
                for key,value in list(uv.items()):
                    if isinstance(value,str):uv[key]=value.split("::")[-1]
                rows.append(("trail",dict(Material=mi.get_path_name(),SortOrderHint=v.get("SortOrderHint",0),UV0Settings=uv)))
    return rows

def create_system(rel):
    name=Path(rel).name
    dest=FX+"/Systems/"+name
    if EDIT.does_asset_exist(dest): return asset(dest)
    if name in ("NS_Player_Zankou_Ultraskill_Magic_beam","NS_Player_Zankou_skill_03c","NS_Player_Zankou_skill02_01"):
        from build_ultimate_beams import build_beams
        from build_source_ribbons import build_ribbons
        tools.tool(NS+"CreateNiagaraSystem",assetName=name,assetPath=FX+"/Systems",templateSystem=None)
        system=asset(dest)
        author = build_beams if name.endswith("Magic_beam") else build_ribbons
        author(rel,system,records,material_instance,tools,checked)
        save(system)
        return system
    layers=layer_data(rel)
    if not layers:return None
    result=tools.tool(NS+"CreateNiagaraSystem",assetName=name,assetPath=FX+"/Systems",templateSystem=None)
    system=asset(dest)
    trail=all(kind=="trail" for kind,settings in layers)
    if not trail: layers=[row for row in layers if row[0]!="trail"]
    emitter="MotionTrail" if trail else "SourceRenderers"
    checked(native.authoring_add_emitter(system,u.load_asset(EMPTY_EMITTER),emitter))
    checked(native.authoring_set_emitter_data(system,emitter,json.dumps({"bLocalSpace":not trail})))
    builder=NB.__new__(NB)
    builder._stack_work=[]
    def module(phase,path,inputs=()):
        stack=builder.add_module(emitter,phase,path+"."+path.rsplit("/",1)[-1])
        for key,val in inputs: builder.set_input(emitter,phase,stack,key,val)
    module("EmitterUpdateScript","/Niagara/Modules/Emitter/EmitterState",[
        ("Life Cycle Mode",NB.enum("/Niagara/Enums/ENiagaraEmitterLifeCycleMode.ENiagaraEmitterLifeCycleMode","NewEnumerator1","Self")),
        ("Loop Behavior",NB.enum("/Niagara/Enums/ENiagara_EmitterStateOptions.ENiagara_EmitterStateOptions","NewEnumerator1","Once")),
        ("Loop Duration",NB.num("Float",.42))])
    if trail:
        module("EmitterUpdateScript","/Niagara/Modules/Emitter/SpawnPerUnit",[("Spawn Spacing",NB.num("Float",5.0))])
    else:
        module("EmitterUpdateScript","/Niagara/Modules/Emitter/SpawnBurst_Instantaneous",[("Spawn Count",NB.num("Int32",1))])
    # 已烹饪 VM 的运算图暂未移植；各重建层在通知位置使用有限的一次发射。
    spawn=[
        ("Particles.Lifetime","Float","0.42"),("Particles.Scale","Vector","float3(1,1,1)"),
        ("Particles.SpriteSize","Vector2","float2(72,72)"),("Particles.MeshOrientation","Quat","float4(0,0,0,1)")]
    if trail:
        spawn.extend([("Particles.Position","Position","Engine.Owner.Position"),("Particles.RibbonWidth","Float","12.0")])
    builder._apply_assignment_batch(emitter,"ParticleSpawnScript",spawn)
    module("ParticleUpdateScript","/Niagara/Modules/Update/Lifetime/ParticleState")
    batch=tools.tool(COMPILE+"ApplyAuthoringStackBatch",system={"refPath":system.get_path_name()},workItems=builder._stack_work)["returnValue"]
    if not batch.get("bApplied"):raise ValueError(str(batch)[:1500])
    for kind,settings in layers:
        cls=u.load_class(None,"/Script/Niagara."+{"mesh":"NiagaraMeshRendererProperties","sprite":"NiagaraSpriteRendererProperties","trail":"NiagaraRibbonRendererProperties"}[kind])
        renderer=checked(native.authoring_add_renderer(system,emitter,cls))
        if settings.pop("bOverrideMaterials",False):
            checked(native.authoring_set_renderer_data(system,emitter,renderer.renderer_index,'{"bOverrideMaterials":true}'))
        checked(native.authoring_set_renderer_data(system,emitter,renderer.renderer_index,json.dumps(settings)))
    result=native.compile_authoring_batch(system)
    if not result.system_valid or not result.native_ready:raise ValueError(name+" 运行编译失败 "+str(result))
    save(system)
    u.log(f"ZANKOU_SYSTEM {name} renderers={len(layers)}")
    return system

def main():
    lib=u.AnimationLibrary
    directory=MAPPED/"Characters/Player/036_zankou/animation/skill"
    sk=json.loads((SRC/"player_036_zankou_skin_Skeleton.json").read_bytes())
    sockets={x["Properties"]["SocketName"]:x["Properties"] for x in sk if x["Type"]=="SkeletalMeshSocket"}
    count=0
    missing=set()
    for file in sorted(directory.glob("*.json")):

        if file.stem=="Zankou_Melee_001":
            from build_first_cut import main as build_first_cut
            build_first_cut()
            continue
        montage=asset(MONTAGES+file.stem)
        objs=[x for x in json.loads(file.read_bytes())["objects"] if x]
        by={x["Name"]:x for x in objs}
        timeline=by[file.stem]["Properties"]["Notifies"]
        if TRACK in map(str,lib.get_animation_notify_track_names(montage)):lib.remove_animation_notify_track(montage,TRACK)
        lib.add_animation_notify_track(montage,TRACK)
        for row in timeline:
            if "PlayParticleEffectEx" not in row.get("NotifyName",""):continue
            obj=by[row["Notify"]["ObjectName"].rsplit(":",1)[-1].rstrip("'")]["Properties"]
            soft=obj.get("PSCookTemplatePath",{}).get("AssetPathName","")
            if not soft:continue
            rel=soft.split(".")[0][6:]
            if rel not in systems:systems[rel]=create_system(rel)
            system=systems[rel]
            if not system:
                missing.add(rel)
                continue
            notify=lib.add_animation_notify_event(montage,TRACK,row["LinkValue"],u.AnimNotify_PlayNiagaraEffect)
            notify.set_editor_property("template",system)
            socket=obj.get("SocketName","None")
            if socket in sockets and set(sockets[socket])=={"SocketName","BoneName"}:socket=sockets[socket]["BoneName"]
            notify.set_editor_property("socket_name",socket)
            notify.set_editor_property("attached",obj.get("Attached",True))
            for k,field in (("LocationOffset","location_offset"),("Scale","scale")):
                if k in obj:notify.set_editor_property(field,u.Vector(*(obj[k][a] for a in "XYZ")))
            if "RotationOffset" in obj:
                r=obj["RotationOffset"]
                notify.set_editor_property("rotation_offset",u.Rotator(pitch=r["Pitch"],yaw=r["Yaw"],roll=r["Roll"]))
            count+=1
        save(montage)
        u.log("ZANKOU_FX_TRACK "+file.stem)
    u.log(f"ZANKOU_FX_BOUND events={count} systems={sum(bool(v) for v in systems.values())} unavailable={sorted(missing)}")

if __name__=="__main__":main()
