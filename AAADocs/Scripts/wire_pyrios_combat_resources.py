"""UE 5.9 编辑器内定向接入角色战斗资源。只改两份攻击 GA、闪避入口及强化特殊技已有 Montage。"""
import unreal as ue
from wire_pyrios_original_attack_nodes import ANIM, ATTACK, BASE, BP, MOVE, FunctionGraph, require
from wire_pyrios_original_input_windows import row

ASSETS = ue.EditorAssetLibrary
PROPERTY = "montage_input_transitions"
VERSION = "GGYGO.ResourceChoice"
FUNCTIONS = ("SelectInitialComboStep", "SelectContinuationComboStep")


def attribute(name):
    return f"""(AttributeName="{name}",Attribute=/Script/GGYGO.GGYGOCombatSet:{name},AttributeOwner="/Script/CoreUObject.Class'/Script/GGYGO.GGYGOCombatSet'")"""


def get(obj, key):
    return obj.get_editor_property(key)


def default(bp):
    return ue.get_default_object(bp.generated_class())


def choices(bp):
    # 两个可见的角色函数分别处理起手和同一个 E 的再次按下。第 1 段是强化段。
    for name in FUNCTIONS:
        g = FunctionGraph(bp, name)
        payable = g.call("/Script/GGYGO.GGYGOPlayerComboAbility.CanPayComboStep", 200, 180, StepIndex="1")
        yes, no = g.branch(g.flow, payable, 480, 0)
        g.finish(yes, "1", 770, -90)
        g.finish(no, "0", 770, 120)


def configured(source, fields):
    value = source.copy()
    require(value.import_text("(" + fields + ")"), "段设置导入失败 " + fields)
    return value


def reward(step, name):
    check_resource(step)
    return configured(step, f"HitRewardAttribute={attribute(name)},HitReward=5.0")


def check_resource(step, reward_name=None, cost_name=None):
    for field, name, amount in (("hit_reward", reward_name, 5.), ("start_cost", cost_name, 40.)):
        attr = get(step, field+"_attribute").export_text()
        require(get(step, field) == (amount if name else 0.) and
                (attr == attribute(name) if name else 'AttributeName="",Attribute=,AttributeOwner=None' in attr),
                "已配置的资源属性或数量有冲突 " + field + " " + attr)


def montage_points(montage, write):
    for label, seconds in ((ATTACK, 80/60), (MOVE, 140/60)):
        events = [ev for ev in ANIM.get_animation_notify_events(montage)
                  if isinstance(ev.notify, ue.AnimNotify_PlayMontageNotify)
                  and str(get(ev.notify, "notify_name")) == label]
        if events:
            require(len(events) == 1 and abs(ANIM.get_anim_notify_event_trigger_time(events[0]) - seconds) < .0005,
                    "原有强化输入通知冲突 " + label)
        elif write:
            track = "ProjectStepAccess"
            if track not in map(str, ANIM.get_animation_notify_track_names(montage)):
                ANIM.add_animation_notify_track(montage, track)
            point = require(ANIM.add_animation_notify_event(montage, track, seconds, ue.AnimNotify_PlayMontageNotify), label)
            point.set_editor_property("notify_name", label)


def check_steps(combo, skill, template):
    light, special = [list(get(default(bp), "combo_steps")) for bp in (combo, skill)]
    require([get(s, "montage").get_name() for s in light] == ["AM_Pyrios_Attack_" + k for k in
            ("Normal_01", "Normal_02", "Normal_03", "Rush_01")], "普攻段顺序已改变")
    require(get(special[0], "montage").get_name() == "AM_Pyrios_Attack_Special_01" and
            get(template, "montage").get_name() == "AM_Pyrios_Attack_ExSpecial_01", "特殊技段身份不符")
    return light, special


def wire():
    require(not ue.get_editor_subsystem(ue.UnrealEditorSubsystem).get_game_world(), "运行中不可改资产")
    combo, skill, sprint, old = [require(ue.load_asset(BASE + "Abilities/GA_Pyrios_" + name), name)
                                for name in ("Attack_Combo", "Attack_Special_01", "Sprint", "Attack_ExSpecial_01")]
    template, = list(get(default(old), "combo_steps"))
    ex = get(template, "montage")
    targets = (combo, skill, sprint)
    dirty = set(ue.EditorLoadingAndSavingUtils.get_dirty_content_packages())
    require(not any(o.get_outermost() in dirty for o in (*targets, old, ex)), "存在未保存修改")
    for key in ("damage_effect", "use_shared_damage_effect_when_unset"):
        require(get(default(old), key) == get(default(skill), key), "伤害依赖不同 " + key)
    light, special = check_steps(combo, skill, template)
    montage_points(ex, False)
    upgraded = ASSETS.get_metadata_tag(skill, VERSION) == "1"
    require(len(special) == (2 if upgraded else 1) and
            all(bool(BP.find_graph(skill, name)) == upgraded for name in FUNCTIONS), "保留现有特殊技图或段")
    if upgraded:
        require(get(special[1], "montage") == ex, "原强化段引用改变")
        check_resource(special[0], reward_name="Charge")
        check_resource(special[1], cost_name="Energy")
    else:
        check_resource(template)
        require(get(special[0], "next_step_index") == 0 and get(template, "next_step_index") == -1,
                "原接续关系改变")
        special = [reward(special[0], "Charge"), configured(template,
            f'StartCostAttribute={attribute("Energy")},StartCost=40.0,NextStepIndex=0,'
            f'InterruptionMode=AuthoredNotify,InterruptionNotifyName="{ATTACK}",'
            f'MovementInterruptionMode=AuthoredNotify,MovementInterruptionNotifyName="{MOVE}",'
            'MainContinuationBlendSeconds=0.05,EndContinuationBlendSeconds=0.1,EndMovementExitBlendSeconds=0.2')]
    if not ASSETS.get_metadata_tag(combo, VERSION):
        light = [reward(s, "Energy") for s in light[:3]] + light[3:]
    for step in light[:3]:
        check_resource(step, reward_name="Energy")
    check_resource(light[3])
    routes = {}
    for owner, extra in ((combo, [row(ex, "Main", 80, step=2, blend=.05), row(ex, "End", step=0)]),
                         (sprint, [row(ex, "Main", 69), row(ex, "End")])):
        before = list(get(default(owner), PROPERTY))
        existing = [r for r in before if get(r, "source_montage") == ex]
        require(before and (not existing or [r.export_text() for r in existing] == [r.export_text() for r in extra]),
                "强化技对外窗口冲突 " + owner.get_name())
        routes[owner] = before if existing else before + extra
    windows = dict(get(default(skill), "manual_switch_start_seconds"))
    require(not upgraded or ex in windows, "已制作的强化切换配置缺失")
    require(abs(windows[get(special[0], "montage")] - 40/60) < .0001 and
            abs(windows.get(ex, 79/60) - 79/60) < .0001, "手动切换配置冲突")
    windows[ex] = 79/60
    expected = {bp: [s.export_text() for s in rows] for bp, rows in ((combo, light), (skill, special))}
    montage_points(ex, True)
    if not upgraded:
        choices(skill)
        default(skill).set_editor_property("combo_steps", special)
        default(skill).set_editor_property("manual_switch_start_seconds", windows)
        ASSETS.set_metadata_tag(skill, VERSION, "1")
    if not ASSETS.get_metadata_tag(combo, VERSION):
        default(combo).set_editor_property("combo_steps", light)
        ASSETS.set_metadata_tag(combo, VERSION, "1")
    for bp, rows in routes.items():
        if len(get(default(bp), PROPERTY)) != len(rows):
            default(bp).set_editor_property(PROPERTY, rows)
    def changed(o):
        return o.get_outermost() in ue.EditorLoadingAndSavingUtils.get_dirty_content_packages()
    for bp in targets:
        if changed(bp):
            BP.compile_blueprint(bp)
        require(get(bp, "status") == ue.BlueprintStatus.BS_UP_TO_DATE, "编译未通过 " + bp.get_name())
        if bp in expected:
            require(expected[bp] == [s.export_text() for s in get(default(bp), "combo_steps")], "编译后段被改变")
        if bp in routes:
            require([r.export_text() for r in get(default(bp), PROPERTY)] == [r.export_text() for r in routes[bp]],
                    "编译后窗口被改变")
    saved = []
    for obj in (ex, sprint, combo, skill):
        if changed(obj):
            require(ASSETS.save_loaded_asset(obj, False), "保存失败 " + obj.get_name())
            saved.append(obj.get_name())
    return saved
