"""将残虹两形态的地面连段、切形态技、终结技和逐击伤害接入 GAS。"""
import json
import struct
from pathlib import Path
import sys
import unreal as u

sys.path.insert(0,str(Path(__file__).parent))
from build_montages import read_source
from build_training import asset, derive, duplicate, finish, save, level, playable
from import_zankou import DEST, ROOT, SRC
DIR=DEST+"/Abilities"
MONTAGES=DEST+"/Animation/Montages/"
DATA=ROOT/"Blueprints/Abilities/Player/Ability_036_Zankou"
TRACK="GGYGO Action"


def tag(name):
    result=u.GameplayTag()
    result.import_text('(TagName="%s")'%name)
    return result


def defaults(file):
    objects=json.loads(file.read_bytes())
    return next(x["Properties"] for x in objects if x["Name"].startswith("Default__"))


MAPPED=Path(u.Paths.convert_relative_path_to_full(u.Paths.project_saved_dir()))/"Codex/Zankou/Mapping153/HT/Content"
DAMAGE_ROWS=json.loads((ROOT/"DataTable/Skill/DT_SkillDamageData.json").read_bytes())[0]["Rows"]


def mapped_defaults(relative):
    objects=json.loads((MAPPED/relative).read_bytes())["objects"]
    return next(x.get("Properties",{}) for x in objects if x and x["Name"].startswith("Default__"))


def damage_rules(ga):
    data=mapped_defaults("Blueprints/Abilities/Player/Ability_036_Zankou/GA_Zankou_"+ga+".json")
    rules={}
    for row in data.get("EffectContainerMap",[]):
        effects=row["Value"].get("TargetGameplayEffectClasses",[])
        direct=[e["ObjectPath"].split("/")[-1].split(".")[0] for e in effects if e and "/Damage/GE_Player_Zankou_" in e["ObjectPath"] and "_Dot" not in e["ObjectPath"]]
        if not direct:
            continue
        if len(direct)!=1:
            raise ValueError("直接伤害关系不唯一 "+str(direct))
        target=row["Value"]["TargetType"]["ObjectPath"].split(".")[0]
        bounds=mapped_defaults(target[6:]+".json")
        rules[row["Key"]["TagName"]]=(bounds,DAMAGE_ROWS[direct[0]]["AtkRateBaseArray"][0])
    return rules


def window_duration(start,end,limit):
    # 源导出的小数在资产尾部可能越过数个 float ULP。只裁到本 Montage 可表示的终点。
    if end>limit+.001:
        raise ValueError(f"原窗口超出 Montage：{end} > {limit}")
    rounded_start=struct.unpack("f",struct.pack("f",start))[0]
    length=struct.unpack("f",struct.pack("f",min(end,limit)-rounded_start))[0]
    if rounded_start+length>limit:
        bits=struct.unpack("I",struct.pack("f",length))[0]
        length=struct.unpack("f",struct.pack("I",bits-1))[0]
    if length<=0:
        raise ValueError("原窗口没有正时长")
    return length


def configure(name,ga,grant=None,remove=None,successor=None):
    montage=asset(MONTAGES+name)
    by_name={x["Name"]:x for x in read_source(SRC/"animation/skill"/(name+".json")) if x}
    src=by_name[name]["Properties"]
    lib=u.AnimationLibrary
    if TRACK in [str(s) for s in lib.get_animation_notify_track_names(montage)]:
        lib.remove_animation_notify_track(montage,TRACK)
    lib.add_animation_notify_track(montage,TRACK)
    rules=damage_rules(ga)
    impacts=0
    finished=0
    links=0
    for row in src["Notifies"]:
        ref=row.get("NotifyStateClass")
        if not ref: continue
        obj=by_name.get(ref["ObjectName"].rsplit(":",1)[-1].rstrip("'"))
        if not obj: continue
        props=obj.get("Properties",{})
        event=props.get("TriggerEventTag",{}).get("TagName")
        time=row["LinkValue"]
        end_time=time+row["duration"]
        kind=u.GGYGOAnimNotifyState_GameplayEventWindow
        if (grant or remove) and row["NotifyName"]=="BP_ZanKouChangeState_C":
            start,end="Event.Montage.StateChange.Begin","Event.Montage.StateChange.End"
        elif obj["Type"]=="BP_TriggerEndAbilityEffect_C":
            start,end="Event.Montage.ActionFinish.Begin","Event.Montage.ActionFinish.End"
            finished+=1
        elif successor and obj["Type"]=="BP_JumpSection_C" and successor in props.get("JumpSections",[]):
            buffer=lib.add_animation_notify_state_event(montage,TRACK,time,window_duration(time,end_time,montage.get_play_length()),kind)
            buffer.set_editor_property("begin_event_tag",tag("Event.Montage.ComboWindow"))
            buffer.set_editor_property("end_event_tag",tag("Event.Montage.ComboWindowEnd"))
            rate=src["CommonTargetFrameRate"]
            time=max(time,props["nFrame"]*rate.get("Denominator",1)/rate["Numerator"])
            start,end="Event.Montage.ComboWindowBegin","Event.Montage.ComboWindowEnd"
            links+=1
        elif event in rules:
            start,end="Event.Montage.HitWindowBegin","Event.Montage.HitWindowEnd"
            kind=u.GGYGOAnimNotifyState_ActionImpact
            impacts+=1
        else:
            continue
        state=lib.add_animation_notify_state_event(montage,TRACK,time,window_duration(time,end_time,montage.get_play_length()),kind)
        if not state: raise ValueError(f"{name} 无法绑定 {event}")
        state.set_editor_property("begin_event_tag",tag(start))
        state.set_editor_property("end_event_tag",tag(end))
        if kind==u.GGYGOAnimNotifyState_ActionImpact:
            bounds,rate=rules[event]
            for field,key in (("half_size","HalfSize"),("offset","OffsetFromActor")):
                xyz=bounds[key] if key=="HalfSize" else bounds.get(key,dict(X=0,Y=0,Z=0))
                state.set_editor_property(field,u.Vector(xyz["X"],xyz["Y"],xyz["Z"]))
            state.set_editor_property("multiplier",rate)
    if finished!=1 or (successor and links!=1): raise ValueError(f"{name} 收尾={finished} 接段={links}")
    save(montage)
    action=u.GGYGOAuthoredAction()
    parts=["Montage="+montage.get_path_name()]
    if grant: parts.append("AddStateEffect="+grant.get_path_name())
    if remove: parts.append("RemoveStateEffect="+remove.get_path_name())
    if impacts:
        effect=asset("/Game/GameplayEffects/Damage/GE_Damage_AttackPowerMultiplier").generated_class()
        parts.append("EffectOnTarget="+effect.get_path_name())
    action.import_text("("+",".join(parts)+")")
    u.log(f"残虹动作 {name} 接段={links} 直接命中窗={impacts}")
    return action


def ability(name,primary,variant,condition,followups=(),variant_followups=()):
    bp=derive(DIR+"/"+name,u.GGYGOAuthoredActionAbility.static_class())
    cdo=u.get_default_object(bp.generated_class())
    for k,v in (("action",primary),("variant",variant),("variant_condition",condition),
                ("target_class",u.GGYGOBossCharacter.static_class()),
                ("state_change_window",tag("Event.Montage.StateChange.Begin")),
                ("impact_window",tag("Event.Montage.HitWindowBegin")),("finish_window",tag("Event.Montage.ActionFinish.Begin"))):
        cdo.set_editor_property(k,v)
    cdo.set_editor_property("followups",list(followups))
    cdo.set_editor_property("variant_followups",list(variant_followups))
    finish(bp)
    return bp.generated_class()


def main(refresh_training=True):
    bp=derive(DIR+"/GE_Zankou_MagicDuration",u.GameplayEffect.static_class())
    ge=u.get_default_object(bp.generated_class())
    duration=defaults(DATA/"Buff/Buff_Zankou_MagicDur.json")["DurationMagnitude"]["ScalableFloatMagnitude"]["Value"]
    ge.set_editor_property("duration_policy",u.GameplayEffectDurationType.HAS_DURATION)
    magnitude=u.GameplayEffectModifierMagnitude()
    magnitude.import_text("(MagnitudeCalculationType=ScalableFloat,ScalableFloatMagnitude=(Value=%s))"%duration)
    ge.set_editor_property("duration_magnitude",magnitude)
    finish(bp)
    form=bp.generated_class()
    def chain(prefix,ga,count):
        return [configure(f"Zankou_{prefix}_{i:03d}",ga,successor=prefix+str(i+1) if i<count else None) for i in range(1,count+1)]
    normal=chain("Melee","Melee",5)
    magic=chain("MagicMelee","MeleeMagic",4)
    melee=ability("GA_Zankou_Melee",normal[0],magic[0],form,normal[1:],magic[1:])
    skill=ability("GA_Zankou_Skill",configure("Zankou_Skill1","Skill",grant=form),configure("Zankou_Skill2","Skill",remove=form),form)
    ultimate=ability("GA_Zankou_Ultimate",configure("Zankou_UltraSkill","UltraSkill"),configure("Zankou_UltraSkill_Magic","UltraSkillMagic"),form)
    data=duplicate("/Game/Characters/Player/Pyrios/DA/DA_AbilitySet_Common",DIR+"/DA_Abilities_Zankou")
    rows=[]
    for cls,key in ((melee,"InputTag.Attack.Light"),(skill,"InputTag.Attack.Special"),(ultimate,"InputTag.Ultimate")):
        row=u.GGYGOAbilitySet_GameplayAbility()
        row.import_text('(Ability=%s,AbilityLevel=1,InputTag=(TagName="%s"))'%(cls.get_path_name(),key))
        rows.append(row)
    data.set_editor_property("granted_gameplay_abilities",rows)
    attack=json.loads((ROOT/"DataTable/PackData/DT_PlayerPackData.json").read_bytes())[0]["Rows"]["zankou_base"]["AtkBase"]
    base=derive(DIR+"/GE_Zankou_BaseAttack",u.GameplayEffect.static_class())
    base_cdo=u.get_default_object(base.generated_class())
    example=u.get_default_object(asset("/Game/GameplayEffects/GE_Diagnostic_AttackPlus10").generated_class())
    mod=u.GameplayModifierInfo()
    attr=example.get_editor_property("modifiers")[0].get_editor_property("attribute").export_text()
    if "BaseDamage" not in attr:
        raise ValueError("基础攻击的属性路径无效 "+attr)
    mod.import_text("(Attribute=%s,ModifierOp=Override,ModifierMagnitude=(MagnitudeCalculationType=ScalableFloat,ScalableFloatMagnitude=(Value=%s)))"%(attr,attack))
    base_cdo.set_editor_property("duration_policy",u.GameplayEffectDurationType.INFINITE)
    base_cdo.set_editor_property("modifiers",[mod])
    finish(base)
    grant=u.GGYGOAbilitySet_GameplayEffect()
    grant.import_text('(GameplayEffect="'+base.generated_class().get_path_name()+'",EffectLevel=1.0)')
    data.set_editor_property("granted_gameplay_effects",[grant])
    data.set_editor_property("granted_attributes",[])
    save(data)
    if refresh_training:
        level(playable())
    u.log(f"ZANKOU_ACTIONS melee={melee.get_name()} skill={skill.get_name()} duration={duration}")


if __name__=="__main__":
    main()
