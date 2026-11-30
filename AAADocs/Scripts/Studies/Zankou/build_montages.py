"""按残虹原 Montage 的区段、裁剪、播放倍率及可读的事件制作可编辑时间轴。"""
import json
from pathlib import Path
import sys
import unreal as u

sys.path.insert(0, str(Path(__file__).parent))
from import_zankou import DEST, EDIT, SRC
from build_training import BP, asset, derive, finish, save

INSPECTION = Path(u.Paths.convert_relative_path_to_full(u.Paths.project_saved_dir())) / "Codex/Zankou/Mapping153/HT/Content/Characters/Player/036_zankou/animation/skill"
TRACK = "NTE Events"


def read_source(file):
    partial = INSPECTION / file.name
    if partial.is_file():
        return json.loads(partial.read_bytes())["objects"]
    return json.loads(file.read_bytes())


def source_marker(name,parent):
    path=DEST+"/Animation/SourceEvents/"+name
    if EDIT.does_asset_exist(path):
        return asset(path).generated_class()
    bp=derive(path,parent.static_class())
    if not BP.add_member_variable(bp,"SourceEvent",BP.get_basic_type_by_name("name")):
        raise RuntimeError("无法添加原事件名 "+name)
    BP.set_blueprint_variable_instance_editable(bp,"SourceEvent",True)
    finish(bp)
    return bp.generated_class()


def build(file,point_marker,state_marker):
    objects = read_source(file)
    by_name = {x["Name"]: x for x in objects if x}
    src = next(x["Properties"] for x in objects if x and x["Type"] == "AnimMontage")
    tracks = src["SlotAnimTracks"]
    sections = src["CompositeSections"]
    if len(tracks) != 1 or not sections or sections[0]["LinkValue"] != 0:
        raise ValueError("源不是单区段 " + file.stem)
    segments = []
    for item in tracks[0]["AnimTrack"]["AnimSegments"]:
        clip = asset(DEST + "/Animation/" + item["AnimReference"]["ObjectPath"].rsplit(".",1)[0].rsplit("/",1)[1])
        seg = u.AnimSegment()
        fields=("StartPos","AnimStartTime","AnimEndTime","AnimPlayRate","LoopingCount")
        seg.import_text("("+",".join(k+"="+str(item[k]) for k in fields)+")")
        seg.set_editor_property("anim_reference",clip)
        seg.set_editor_property("cached_play_length",clip.get_play_length())
        segments.append(seg)
    directory = DEST + "/Animation/Montages"
    path = directory + "/" + file.stem
    if EDIT.does_asset_exist(path):
        montage = asset(path)
    else:
        factory = u.AnimMontageFactory()
        factory.set_editor_property("source_animation",segments[0].get_editor_property("anim_reference"))
        montage = u.AssetToolsHelpers.get_asset_tools().create_asset(file.stem,directory,u.AnimMontage,factory)
    montage.set_editor_property("slot_anim_tracks",[u.SlotAnimationTrack(slot_name=tracks[0]["SlotName"],anim_track=u.AnimTrack(anim_segments=segments))])
    layout=[u.UEFImportedSection(name=s["SectionName"],start_seconds=s["LinkValue"],next=s["NextSectionName"]) for s in sections]
    rate=src["CommonTargetFrameRate"]
    fps=u.FrameRate(numerator=rate["Numerator"],denominator=rate.get("Denominator",1))
    if not u.UEFImportedMontageLibrary.set_imported_sections(montage,layout,fps):
        raise ValueError("无效的区段链接 "+file.stem)
    if abs(montage.get_play_length()-src["SequenceLength"]) > 0.001:
        raise ValueError(f"{file.stem} 长度 {montage.get_play_length()} 与源 {src['SequenceLength']} 不符")
    for field, key in (("blend_in","BlendIn"),("blend_out","BlendOut")):
        if key in src:
            props=src[key]
            value=montage.get_editor_property(field)
            value.set_editor_property("blend_time",props["BlendTime"])
            option=props.get("BlendOption","EAlphaBlendOption::Linear").split("::")[-1]
            choices={v.replace("_","").lower():v for v in dir(u.AlphaBlendOption) if v.isupper()}
            value.set_editor_property("blend_option",getattr(u.AlphaBlendOption,choices[option.lower()]))
            montage.set_editor_property(field,value)
    lib = u.AnimationLibrary
    if TRACK in [str(n) for n in lib.get_animation_notify_track_names(montage)]:
        lib.remove_animation_notify_track(montage,TRACK)
    lib.add_animation_notify_track(montage,TRACK)
    count=0
    for notify in src.get("Notifies",[]):
        ref=notify.get("Notify") or notify.get("NotifyStateClass")
        if not ref:
            continue
        name=ref["ObjectName"].rsplit(":",1)[-1].rstrip("'")
        obj=by_name.get(name)
        if not obj:
            continue
        kind=obj["Type"]
        if kind == "BP_SendGamePlayEvent_C":
            label=obj.get("Properties",{}).get("TriggerEventTag",{}).get("TagName")
        elif "EndAbility" in kind:
            label=kind
        else:
            continue
        if not label:
            continue
        if notify.get("NotifyStateClass"):
            entry=lib.add_animation_notify_state_event(montage, TRACK, notify["LinkValue"], notify["duration"], state_marker)
        else:
            entry=lib.add_animation_notify_event(montage, TRACK, notify["LinkValue"], point_marker)
        if not entry:
            raise ValueError(f"{file.stem} 事件越界 {label} {notify['LinkValue']}")
        entry.set_editor_property("SourceEvent",label)
        count+=1
    save(montage)
    return count


def main():
    # 原资料轨只记录名称与位置，真实动作由能力窗口轨投递。
    point_marker=source_marker("AN_ZankouReference",u.AnimNotify)
    state_marker=source_marker("ANS_ZankouReference",u.AnimNotifyState)
    total=0
    files=sorted((SRC/"animation/skill").glob("Zankou_*.json"))
    for file in files:
        total+=build(file,point_marker,state_marker)
    u.log(f"ZANKOU_MONTAGES montages={len(files)} events={total}")


if __name__=="__main__":
    main()
