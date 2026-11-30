"""@file build_training.py
@brief 在独立练习关装配残虹的 Pawn、输入与 Experience，不修改默认地图和编队。
"""
import json
from pathlib import Path
import sys
import unreal as u
sys.path.insert(0,str(Path(__file__).parent))
from import_zankou import DEST, ROOT, SRC, EDIT
sys.path.insert(0,str(Path(__file__).resolve().parents[2]))
from wire_pawn_input_resource_preparation import _pin, _connect

BP = u.BlueprintEditorLibrary
TOOLS = u.AssetToolsHelpers.get_asset_tools()
TRAIN = DEST + "/Training"


def asset(path):
    obj = u.load_asset(path) if path.startswith("/Engine/") else EDIT.load_asset(path)
    if not obj:
        raise ValueError("缺少 " + path)
    return obj


def save(obj):
    if not EDIT.save_loaded_asset(obj, False):
        raise RuntimeError("保存失败 " + obj.get_path_name())


def finish(bp):
    BP.compile_blueprint(bp)
    if bp.get_editor_property("status") != u.BlueprintStatus.BS_UP_TO_DATE:
        raise RuntimeError("蓝图编译失败 " + bp.get_name())
    save(bp)


def derive(path,parent):
    if EDIT.does_asset_exist(path):
        return asset(path)
    return BP.create_blueprint_asset_with_parent(path,parent)


def duplicate(src,dst):
    if EDIT.does_asset_exist(dst):
        return asset(dst)
    result=EDIT.duplicate_asset(src,dst)
    if not result:
        raise ValueError("复制失败 "+dst)
    save(result)
    return result


def animation(body):
    path = DEST + "/Animation/ABP_Zankou"
    if EDIT.does_asset_exist(path):
        return asset(path)
    f=u.AnimBlueprintFactory()
    f.set_editor_property("target_skeleton",body.skeleton)
    f.set_editor_property("parent_class",u.GGYGOMontageGuardAnimInstance.static_class())
    bp=TOOLS.create_asset("ABP_Zankou",DEST+"/Animation",u.AnimBlueprint,f)
    graph=BP.find_graph(bp,"AnimGraph")
    ed=u.BlueprintGraphEditor.get_graph_editor(graph)
    root=next(n for n in ed.list_all_nodes() if n.get_class().get_name()=="AnimGraphNode_Root")
    def node(kind,x,y):
        result=u.GGYGOAnimationGraphEditorLibrary.create_animation_node(
            bp,graph,u.load_class(None,"/Script/AnimGraph.AnimGraphNode_"+kind),u.Vector2D(x,y))
        if not result.succeeded:
            raise RuntimeError(result.error)
        return result.node
    def prop(n,k,v):
        data=n.get_editor_property("node")
        data.set_editor_property(k,v)
        n.set_editor_property("node",data)
    idle=node("SequencePlayer",-600,0)
    prop(idle,"sequence",asset(DEST+"/Animation/char_zankou_base_standbase_f"))
    slot=node("Slot",-260,0)
    prop(slot,"slot_name","DefaultSlot")
    def wire_pose(n,target,pin):
        outputs=[p for p in n.list_all_pins() if str(p.get_pin_direction()).endswith("OUTPUT: 1>")]
        if not outputs:
            outputs=[p for p in n.list_all_pins() if str(p.get_pin_name()) in ("Pose","AnimationPose","Result")]
        if len(outputs)!=1:
            raise RuntimeError("姿态输出不唯一 "+str([str(p.get_pin_name()) for p in n.list_all_pins()]))
        _connect(outputs[0],_pin(target,pin))
    wire_pose(idle,slot,"Source")
    wire_pose(slot,root,"Result")
    finish(bp)
    return bp


def playable():
    mesh=asset(DEST+"/Mesh/player_036_zankou_skin")
    weapon=asset(DEST+"/Mesh/Weapon_player_zankou_skin")
    abp=animation(mesh)
    bp=derive(DEST+"/BP_Zankou",asset("/Game/BP/Character/BP_HeroCharacter").generated_class())
    cdo=u.get_default_object(bp.generated_class())
    body=cdo.mesh
    if not body.get_path_name().startswith(DEST):
        raise RuntimeError("角色 Mesh 模板不属于残虹")
    body.set_skeletal_mesh_asset(mesh)
    body.set_anim_instance_class(abp.generated_class())
    # 原骨架的前进方向是 +Y；GGYGO 的角色前向与 Combat 查询使用胶囊的 +X。
    body.set_relative_rotation(u.Rotator(pitch=0,yaw=-90,roll=0),False,False)
    appearance=json.loads((SRC/"MeshAsset_Player036.json").read_bytes())[0]["Properties"]
    cdo.capsule_component.set_capsule_size(appearance["CapsuleRadius"],appearance["CapsuleHalfHeight"])
    body.set_relative_location(u.Vector(**{k.lower():v for k,v in appearance["RelativeLocation"].items()}),False,False)
    source_weapon=next(x["Properties"] for x in json.loads(
        (ROOT/"Blueprints/Weapon/Player/Weapon_Player_Zankou.json").read_bytes()) if x["Name"].startswith("Default__"))
    socket=next(x["Value"] for x in source_weapon["ParentSocketMap"] if x["Key"]=="Weapon_Hand_R1")
    if not body.does_socket_exist(socket):
        raise ValueError("原武器骨骼缺失 "+socket)
    sub=u.get_engine_subsystem(u.SubobjectDataSubsystem)
    lib=u.SubobjectDataBlueprintFunctionLibrary
    handles=sub.k2_gather_subobject_data_for_blueprint(bp)
    blade=next((lib.get_object(lib.get_data(h)) for h in handles if str(lib.get_variable_name(lib.get_data(h)))=="Blade"),None)
    if blade is None:
        parent=next(h for h in handles if isinstance(lib.get_object(lib.get_data(h)),u.SkeletalMeshComponent))
        h,why=sub.add_new_subobject(u.AddNewSubobjectParams(parent_handle=parent,new_class=u.SkeletalMeshComponent.static_class(),blueprint_context=bp))
        if not lib.is_handle_valid(h):
            raise RuntimeError(str(why))
        sub.rename_subobject(h,u.Text("Blade"))
        blade=lib.get_object(lib.get_data(h))
        blade.set_skeletal_mesh_asset(weapon)
        blade.set_collision_enabled(u.CollisionEnabled.NO_COLLISION)
        # 具名的父骨骼属于输入资产，构造脚本让编辑器预览与运行实例采用同一个绑定。
        ed=u.BlueprintGraphEditor.get_graph_editor(BP.find_graph(bp,"UserConstructionScript"))
        entry=next(n for n in ed.list_all_nodes() if n.get_class().get_name()=="K2Node_FunctionEntry")
        attach=ed.add_call_function_node("/Script/Engine.SceneComponent.K2_AttachToComponent")
        blade_get=ed.add_get_member_variable_node("Blade","")
        body_get=ed.add_get_member_variable_node("Mesh","/Script/Engine.Character")
        _connect(_pin(entry,"then"),_pin(attach,"execute"))
        _connect(_pin(blade_get,"Blade"),_pin(attach,"self"))
        _connect(_pin(body_get,"Mesh"),_pin(attach,"Parent"))
        for k,v in (("SocketName",socket),("LocationRule","SnapToTarget"),("RotationRule","SnapToTarget"),("ScaleRule","SnapToTarget"),("bWeldSimulatedBodies","false")):
            if not _pin(attach,k).set_pin_value(v):
                raise ValueError("挂点配置失败 "+k)
    imc=duplicate("/Game/Input/Mappings/IMC_Default",TRAIN+"/IMC_Zankou")
    bindings=[("IA_ZankouSkill","E","InputTag.Attack.Special"),
              ("IA_ZankouUltimate","Q","InputTag.Ultimate")]
    mapping_data=imc.get_editor_property("default_key_mappings")
    rows=list(mapping_data.get_editor_property("mappings"))
    action_bindings=[]
    for name,key,game_tag in bindings:
        action=duplicate("/Game/Input/Actions/IA_Attack",TRAIN+"/"+name)
        rows=[row for row in rows if str(row.key.get_editor_property("key_name"))!=key]
        bind_key=u.Key()
        bind_key.set_editor_property("key_name",key)
        rows.append(u.EnhancedActionKeyMapping(action=action,key=bind_key))
        action_bindings.append((action,game_tag))
    mapping_data.set_editor_property("mappings",rows)
    imc.set_editor_property("default_key_mappings",mapping_data)
    save(imc)
    hero=cdo.get_component_by_class(u.GGYGOHeroComponent)
    if not hero or not hero.get_path_name().startswith(DEST):
        raise ValueError("角色没有自己的 HeroComponent 模板")
    hero.set_editor_property("default_input_mappings",[imc,asset("/Game/Input/Mappings/IMC_MouseLook")])
    finish(bp)
    template=asset("/Game/Characters/Player/Pyrios/DA/DA_Pawn_Pyrios")
    factory=u.DataAssetFactory()
    factory.set_editor_property("data_asset_class",u.GGYGOPawnData.static_class())
    package=DEST+"/DA_Pawn_Zankou"
    data=asset(package) if EDIT.does_asset_exist(package) else TOOLS.create_asset("DA_Pawn_Zankou",DEST,u.GGYGOPawnData,factory)
    for prop in ("ability_group_config","tag_relationship_mapping","default_camera_mode"):
        data.set_editor_property(prop,template.get_editor_property(prop))
    speeds=json.loads((ROOT/"Blueprints/Character/Player/player_036_zankou.json").read_bytes())
    setting=next(i["Properties"]["HtMovementSetting"] for i in speeds if i["Name"].startswith("Default__"))
    move=duplicate("/Game/Characters/Player/Pyrios/DA/DA_Movement_Pyrios",DEST+"/DA_Movement_Zankou")
    move.set_editor_property("use_curve_driven_speed",False)
    move.set_editor_property("walk_speed",setting["fWalkSpeed"])
    move.set_editor_property("run_speed",setting["fRunSpeed"])
    save(move)
    data.set_editor_property("movement_set",move)
    # 练习能力当前只播放 Montage，佩洛伊斯首刀的 Niagara 预热和 Cue 属于另一角色。
    data.set_editor_property("input_tags_requiring_render_resources",u.GameplayTagContainer())
    data.set_editor_property("cues_to_preload",u.GameplayTagContainer())
    inputs=duplicate("/Game/Characters/Player/Pyrios/DA/DA_InputConfig_Default",TRAIN+"/DA_Input_Zankou")
    actions=list(inputs.get_editor_property("ability_input_actions"))
    for action,game_tag in action_bindings:
        tag=u.GameplayTag()
        tag.import_text('(TagName="%s")'%game_tag)
        actions=[x for x in actions if x.get_editor_property("input_tag").export_text()!=tag.export_text()]
        entry=u.GGYGOInputAction()
        entry.import_text('(InputAction="%s",InputTag=(TagName="%s"))'%(action.get_path_name(),game_tag))
        actions.append(entry)
    inputs.set_editor_property("ability_input_actions",actions)
    save(inputs)
    data.set_editor_property("input_config",inputs)
    data.set_editor_property("pawn_class",bp.generated_class())
    # 角色专属能力仅来自残虹自己的 AbilitySet。
    abilities = asset(DEST+"/Abilities/DA_Abilities_Zankou") if EDIT.does_asset_exist(DEST+"/Abilities/DA_Abilities_Zankou") else None
    grants = [asset("/Game/Characters/Player/Pyrios/DA/DA_AbilitySet_Common")]
    if abilities:
        grants.append(abilities)
    data.set_editor_property("ability_sets",grants)
    save(data)
    exp=duplicate("/Game/System/Experiences/DA_Experience_Default",TRAIN+"/DA_Experience_Zankou")
    exp.set_editor_property("squad_members",[data])
    save(exp)
    mode=derive(TRAIN+"/BP_ZankouGameMode",asset("/Game/BP/GamePlay/BP_GameMode").generated_class())
    u.get_default_object(mode.generated_class()).set_editor_property("experience",exp)
    finish(mode)
    return mode


def practice_vitals():
    """练习靶用自己的初始血量，足够在一次交手中承受双形态全套伤害。"""
    stock = "/Game/AI/Boss/Test/DA_AbilitySet_Diagnostic_TargetVitals"
    effect = duplicate("/Game/GameplayEffects/GE_Diagnostic_TargetVitals", TRAIN+"/GE_ZankouPracticeVitals")
    defaults = u.get_default_object(effect.generated_class())
    modifiers = list(defaults.get_editor_property("modifiers"))
    found = set()
    for modifier in modifiers:
        attr = modifier.get_editor_property("attribute").export_text()
        for name in ("MaxHealth", "Health"):
            if 'AttributeName="'+name+'"' not in attr and ("."+name+"'") not in attr and (":"+name+"'") not in attr:
                continue
            operator = modifier.get_editor_property("modifier_op").name
            modifier.import_text('(Attribute=%s,ModifierOp=%s,ModifierMagnitude=(MagnitudeCalculationType=ScalableFloat,ScalableFloatMagnitude=(Value=10000.0)))' % (attr, operator.title()))
            found.add(name)
    if found != {"Health", "MaxHealth"}:
        raise ValueError("练习靶初始生命属性不完整 "+str([x.get_editor_property("attribute").export_text() for x in modifiers]))
    defaults.set_editor_property("modifiers", modifiers)
    finish(effect)
    grants = duplicate(stock, TRAIN+"/DA_ZankouPracticeVitals")
    entries = list(grants.get_editor_property("granted_gameplay_effects"))
    if len(entries) != 1:
        raise ValueError("诊断靶的初始属性授予配置已变化")
    entries[0].import_text('(GameplayEffect="'+effect.generated_class().get_path_name()+'",EffectLevel=1.0)')
    grants.set_editor_property("granted_gameplay_effects", entries)
    save(grants)
    return grants


def practice_target():
    bp=derive(TRAIN+"/BP_ZankouPracticeTarget",u.GGYGOBossCharacter.static_class())
    sub=u.get_engine_subsystem(u.SubobjectDataSubsystem)
    lib=u.SubobjectDataBlueprintFunctionLibrary
    handles=sub.k2_gather_subobject_data_for_blueprint(bp)
    parts={str(lib.get_variable_name(lib.get_data(h))):lib.get_object(lib.get_data(h)) for h in handles}
    parent=next(h for h in handles if isinstance(lib.get_object(lib.get_data(h)),u.CapsuleComponent))
    for name,shape,scale,height in (("TargetBody","Cylinder",(.62,.62,1.08),-14),("TargetHead","Sphere",(.47,.47,.47),59)):
        part=parts.get(name)
        if not part:
            h,reason=sub.add_new_subobject(u.AddNewSubobjectParams(parent_handle=parent,new_class=u.StaticMeshComponent.static_class(),blueprint_context=bp))
            if not lib.is_handle_valid(h):
                raise RuntimeError(str(reason))
            sub.rename_subobject(h,u.Text(name))
            part=lib.get_object(lib.get_data(h))
        part.set_static_mesh(asset("/Engine/BasicShapes/"+shape))
        part.set_relative_scale3d(u.Vector(*scale))
        part.set_relative_location(u.Vector(0,0,height),False,False)
        part.set_collision_enabled(u.CollisionEnabled.NO_COLLISION)
    finish(bp)
    pawn=duplicate("/Game/AI/Boss/Test/DA_Pawn_Diagnostic_TargetVitals",TRAIN+"/DA_ZankouPracticeTargetPawn")
    pawn.set_editor_property("pawn_class",bp.generated_class())
    pawn.set_editor_property("ability_sets",[practice_vitals()])
    save(pawn)
    definition=duplicate("/Game/AI/Boss/Test/DA_Boss_Diagnostic_TargetVitals",TRAIN+"/DA_ZankouPracticeTarget")
    forms=list(definition.get_editor_property("forms"))
    if len(forms)!=1:
        raise ValueError("练习目标应当只有一种形态")
    form=forms[0]
    before=form.get_editor_property("avatar_pawn_data")
    form.import_text(form.export_text().replace(before.get_path_name(),pawn.get_path_name()))
    if form.get_editor_property("avatar_pawn_data")!=pawn:
        raise ValueError("目标形态未关联新靶体")
    definition.set_editor_property("forms",[form])
    save(definition)
    return definition


def level(mode):
    path=TRAIN+"/L_ZankouTraining"
    levels=u.get_editor_subsystem(u.LevelEditorSubsystem)
    if EDIT.does_asset_exist(path):
        if not levels.load_level(path):
            raise RuntimeError("无法打开练习关")
    elif not levels.new_level(path):
        raise RuntimeError("无法创建练习关")
    editor=u.get_editor_subsystem(u.UnrealEditorSubsystem)
    world=editor.get_editor_world()
    world.get_world_settings().set_editor_property("default_game_mode",mode.generated_class())
    actors=u.get_editor_subsystem(u.EditorActorSubsystem)
    existing={a.get_actor_label():a for a in actors.get_all_level_actors()}
    def place(cls,name,pos,rot=u.Rotator()):
        a=existing.get(name)
        if not a:
            a=actors.spawn_actor_from_class(cls,pos,rot)
            a.set_actor_label(name)
        return a
    base=place(u.StaticMeshActor,"ArenaFloor",u.Vector(0,0,-25))
    base.static_mesh_component.set_static_mesh(asset("/Engine/BasicShapes/Cube"))
    base.set_actor_scale3d(u.Vector(50,50,.5))
    place(u.SkyAtmosphere,"PracticeSky",u.Vector(0,0,0))
    place(u.PlayerStart,"ZankouStart",u.Vector(0,0,100))
    sun=place(u.DirectionalLight,"Key",u.Vector(0,0,450),u.Rotator(0,-45,-65))
    sun.light_component.set_mobility(u.ComponentMobility.MOVABLE)
    sun.light_component.set_intensity(4)
    sun.light_component.set_editor_property("atmosphere_sun_light",True)
    sky=place(u.SkyLight,"Fill",u.Vector(0,0,350))
    sky.light_component.set_mobility(u.ComponentMobility.MOVABLE)
    sky.light_component.set_editor_property("source_type",u.SkyLightSourceType.SLS_SPECIFIED_CUBEMAP)
    cubemap=u.load_asset("/Engine/MapTemplates/Sky/DaylightAmbientCubemap.DaylightAmbientCubemap")
    if cubemap:
        sky.light_component.set_cubemap(cubemap)
    else:
        sky.light_component.set_editor_property("source_type",u.SkyLightSourceType.SLS_CAPTURED_SCENE)
    old=existing.get("TrainingTarget")
    if old and old.get_class().get_name()=="BP_Kevin_DemonBattle_C":
        actors.destroy_actor(old)
    encounter=place(u.GGYGOBossEncounter,"TrainingEncounter",u.Vector(340,0,110))
    encounter.set_editor_property("boss_definition",practice_target())
    encounter.set_editor_property("spawn_on_begin_play",True)
    sky.light_component.set_intensity(1.4)
    if not levels.save_current_level():
        raise RuntimeError("练习关保存失败")
    u.log("ZANKOU_LEVEL "+world.get_path_name())


if __name__=="__main__":
    level(playable())
