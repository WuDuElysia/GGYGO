"""定向补强正式 Montage 的动作声、落地音和两段独立刀尖轨迹。"""
import unreal as ue
from wire_pyrios_original_attack_nodes import ANIM, BASE, check_rush_notifies, require
from pyrios_project_swing import sound, trail

EDITOR = ue.EditorAssetLibrary
TIP = "Pyrios_BladeTip_B"
AUDIO = "ProjectAudio"
WAKE = "ProjectRushWake"
FOLEY = "ProjectSurface"
SLAM = .82
SWINGS = ((.068, .142), (.28, .145))


def track(montage, name):
    return list(ANIM.get_animation_notify_events_for_track(montage, name)) if name in map(
        str, ANIM.get_animation_notify_track_names(montage)) else []


def untouched(montage, excluded):
    return [ev.export_text() for name in ANIM.get_animation_notify_track_names(montage)
            if str(name) not in excluded for ev in track(montage, name)]


def point(montage, name, sounds, times):
    if name not in map(str, ANIM.get_animation_notify_track_names(montage)):
        ANIM.add_animation_notify_track(montage, name)
        for asset, pos in zip(sounds, times):
            notify = require(ANIM.add_animation_notify_event(montage, name, pos, ue.AnimNotify_PlaySound), name)
            notify.set_editor_property("sound", asset)
            notify.set_editor_property("follow", False)
    rows = track(montage, name)
    require(len(rows) == len(times) == len(sounds), "已有动作音轨冲突 " + montage.get_name())
    for ev, asset, pos in zip(rows, sounds, times):
        require(isinstance(ev.notify, ue.AnimNotify_PlaySound) and ev.notify.get_editor_property("sound") == asset and
                abs(ANIM.get_anim_notify_event_trigger_time(ev)-pos) < .0005, "已有动作声音或位置有差异")


def rush_wake(montage, fx):
    if WAKE not in map(str, ANIM.get_animation_notify_track_names(montage)):
        ANIM.add_animation_notify_track(montage, WAKE)
        for start, duration in SWINGS:
            window = require(ANIM.add_animation_notify_state_event(montage, WAKE, start, duration,
                             ue.AnimNotifyState_TimedNiagaraEffect), "缺少轨迹窗口")
            window.set_editor_properties(dict(template=fx, socket_name=TIP, destroy_at_end=True))
    events = track(montage, WAKE)
    require(len(events) == len(SWINGS), "原轨迹窗口数量有冲突")
    for ev, (start, duration) in zip(events, SWINGS):
        state = ev.notify_state_class
        require(isinstance(state, ue.AnimNotifyState_TimedNiagaraEffect) and state.template == fx and
                str(state.socket_name) == TIP and state.destroy_at_end and
                abs(ANIM.get_anim_notify_event_duration(ev)-duration) < .0005 and
                abs(ANIM.get_anim_notify_event_trigger_time(ev)-start) < .0005, "轨迹挂点或时间冲突")


def fade(montage, suffix):
    ev, = track(montage, AUDIO)
    expected = "SW_Pyrios_Skill_Attack_" + suffix + "_1"
    start = ANIM.get_anim_notify_event_trigger_time(ev)
    require(abs(start-.0001) < .0002, "动作音原起点有冲突")
    if ev.notify:
        obj = ev.notify
        require(isinstance(obj, ue.AnimNotify_PlaySound) and obj.get_editor_property("follow") and
                obj.get_editor_property("sound").get_name() == expected, "已有声音修改 " + suffix)
        params = {k: obj.get_editor_property(k) for k in ("sound", "volume_multiplier", "pitch_multiplier")}
        params.update(socket_name=obj.get_editor_property("attach_name"), fade_out_seconds=.055)
        duration = params["sound"].duration / params["pitch_multiplier"]
        require(0 < duration < montage.get_play_length(), "音源长度不匹配")
        require(ANIM.remove_animation_notify_events_by_track(montage, AUDIO) == 1, "替换原动作音失败")
        state = require(ANIM.add_animation_notify_state_event(montage, AUDIO, 0., duration,
                        ue.GGYGOAnimNotifyState_ActionSound), "动作声窗口创建失败")
        state.set_editor_properties(params)
    result, = track(montage, AUDIO)
    state = result.notify_state_class
    require(isinstance(state, ue.GGYGOAnimNotifyState_ActionSound) and
            state.get_editor_property("sound").get_name() == expected and
            abs(state.get_editor_property("fade_out_seconds")-.055) < .0001, "动作声窗口冲突")


def wire():
    require(not ue.get_editor_subsystem(ue.UnrealEditorSubsystem).get_game_world(), "禁止 PIE 中制作")
    names = ("Normal_03", "Rush_01", "Special_01", "ExSpecial_01")
    packages = [require(ue.load_asset(BASE+"Animation/Attack/AM_Pyrios_Attack_"+k), k) for k in names]
    third, rush, special, enhanced = packages
    def dirty(obj):
        return obj.get_outermost() in ue.EditorLoadingAndSavingUtils.get_dirty_content_packages()
    require(not any(map(dirty, packages)), "动作存在未保存修改")
    check_rush_notifies(rush)
    protected = ((third, {FOLEY}), (rush, {FOLEY, WAKE}), (special, {AUDIO}), (enhanced, {AUDIO}))
    before = [untouched(m, tracks) for m, tracks in protected]
    point(third, FOLEY, [sound(2)], [SLAM])
    point(rush, FOLEY, [sound(0), sound(1)], [start for start, _ in SWINGS])
    rush_wake(rush, trail())
    for m, suffix in zip(packages[2:], names[2:]):
        fade(m, suffix)
    require(before == [untouched(m, tracks) for m, tracks in protected], "非目标通知有变化，停止保存")
    check_rush_notifies(rush)
    saved = []
    for m in packages:
        if dirty(m):
            require(EDITOR.save_loaded_asset(m, False), "保存失败 " + m.get_name())
            saved.append(m.get_name())
    return saved
