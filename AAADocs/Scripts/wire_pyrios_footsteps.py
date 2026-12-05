"""将佩洛伊斯走、跑原声绑定到移动动画的左右脚接地帧。在编辑器中显式调用 wire()。"""
import unreal as ue

ROOT = "/Game/Characters/Player/Pyrios"
TRACK = "Footsteps"
# 各步态只选原 Wwise 角色分支在所有已导出地表中共有的四个声音。
GAITS = {
    "Walk": (359619433, 621831139, 895005038, 1005353639),
    "Run": (112612985, 942853404, 960746429, 975836861),
}

# 60 Hz 源动作中踝与趾回落并进入支撑的帧。站立移重时脚尖未离地，保持安静。
CONTACTS = {
    "Walk_Loop": (("L", 1), ("R", 19)),
    "Run_Loop": (("R", 10), ("L", 23)),
    "Walk_Start": (("L", 8), ("R", 34), ("L", 47), ("R", 68)),
    "Walk_End": (("L", 21), ("R", 65)),
    "Walk_Start_End": (("R", 40),),
    "Run_End": (("L", 2),),
}


def footstep_cue(gait, media):
    directory = f"{ROOT}/Audio/{gait}_Loop"
    name = f"SC_Pyrios_Footstep_{gait}"
    path = f"{directory}/{name}"
    waves = [ue.load_asset(f"{directory}/SW_Pyrios_Pyrois_Footstep_{gait}_{value}") for value in media]
    if not all(isinstance(wave, ue.SoundWave) and not wave.get_editor_property("looping") for wave in waves):
        raise RuntimeError(f"{gait} 的单次脚步素材缺失或循环")
    if ue.EditorAssetLibrary.does_asset_exist(path):
        cue = ue.load_asset(path)
    else:
        factory = ue.SoundCueFactoryNew()
        factory.set_editor_property("InitialSoundWaves", waves)
        cue = ue.AssetToolsHelpers.get_asset_tools().create_asset(name, directory, ue.SoundCue, factory)
    if not cue:
        raise RuntimeError(f"脚步 SoundCue 创建失败 {path}")
    children = cue.get_editor_property("FirstNode")
    if not isinstance(children, ue.SoundNodeRandom):
        raise RuntimeError(f"脚步 SoundCue 缺少随机节点 {path}")
    sources = children.get_editor_property("ChildNodes")
    if sorted(s.get_editor_property("SoundWaveAssetPtr").get_path_name() for s in sources) != sorted(w.get_path_name() for w in waves):
        raise RuntimeError(f"脚步 SoundCue 的声音与原分支不符 {path}")
    if not ue.EditorAssetLibrary.save_loaded_asset(cue):
        raise RuntimeError(f"脚步 SoundCue 保存失败 {path}")
    return cue


def wire():
    library = ue.AnimationLibrary
    cues = {gait: footstep_cue(gait, media) for gait, media in GAITS.items()}
    for clip, landings in CONTACTS.items():
        sequence = ue.load_asset(f"{ROOT}/Animation/Movement/Avatar_Male_Size03_Pyrois_Ani_{clip}")
        if not isinstance(sequence, ue.AnimSequence):
            raise RuntimeError(f"缺少移动动画 {clip}")
        cue = cues[clip.split("_", 1)[0]]
        contacts = [(f"Bip001-{side}-Foot", frame) for side, frame in landings]
        if TRACK in map(str, library.get_animation_notify_track_names(sequence)):
            actual = []
            for event in library.get_animation_notify_events_for_track(sequence, TRACK):
                notify = event.notify
                if not isinstance(notify, ue.AnimNotify_PlaySound) or notify.sound != cue or not notify.get_editor_property("bFollow"):
                    raise RuntimeError(f"{clip} 已有不同脚步配置")
                frame = round(library.get_anim_notify_event_trigger_time(event) * 60)
                actual.append((str(notify.get_editor_property("AttachName")), frame))
            if sorted(actual) != sorted(contacts):
                raise RuntimeError(f"{clip} 已有不同落脚时点")
            continue
        library.add_animation_notify_track(sequence, TRACK)
        for bone, frame in contacts:
            notify = library.add_animation_notify_event(sequence, TRACK, frame / 60.0, ue.AnimNotify_PlaySound)
            notify.set_editor_properties({"Sound": cue, "bFollow": True, "AttachName": bone})
        if not ue.EditorAssetLibrary.save_loaded_asset(sequence):
            raise RuntimeError(f"脚步动画保存失败 {clip}")
