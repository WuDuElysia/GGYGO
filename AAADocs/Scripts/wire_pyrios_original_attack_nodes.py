"""把原普通攻击的起手与收招接到正式 GA；由独占的 UE 编辑器运行。"""
import unreal as ue

BASE = "/Game/Characters/Player/Pyrios/"
GA = BASE + "Abilities/GA_Pyrios_Attack_Combo"
RUSH = BASE + "Animation/Attack/AM_Pyrios_Attack_Rush_01"
MATH = "/Script/Engine.KismetMathLibrary."
CMC = "/Script/GGYGO.GGYGOCharacterMovementComponent."
ATTACK = "Event.Montage.CancelPoint"
MOVE = "Event.Montage.MoveCancelPoint"
BP = ue.BlueprintEditorLibrary
ANIM = ue.AnimationLibrary


def require(value, reason):
    if not value:
        raise RuntimeError(reason)
    return value


def pin(node, name):
    return next(p for p in node.list_all_pins() if str(p.get_pin_name()) == name)


def connect(a, b):
    require(a.try_create_connection(b), "蓝图连线失败 " + str(b.get_pin_name()))


def tag(name):
    value = ue.GameplayTag()
    require(value.import_text('(TagName="' + name + '")') and ue.GameplayTagLibrary.is_gameplay_tag_valid(value),
            "缺少 GameplayTag " + name)
    return value


class FunctionGraph:
    def __init__(self, bp, name):
        graph = BP.find_graph(bp, name)
        self.editor = ue.BlueprintGraphEditor.get_graph_editor(graph or require(BP.add_function_override(bp, name), name))
        require(all(n.get_class().get_name() in ("K2Node_FunctionEntry","K2Node_FunctionResult")
                    for n in self.editor.list_all_nodes()), "已有函数体，保留并停止 " + name)
        self.flow = self.editor.find_graph_entry_pin()
        self.entry = self.flow.get_owning_node()
        results = [n for n in self.editor.list_all_nodes() if n.get_class().get_name() == "K2Node_FunctionResult"]
        self.result = results[0] if results else None
        if self.flow.list_connected_pins():
            require(self.flow.break_pin_links(), "无法连接新函数入口")

    def call(graph, function, x, y, **args):
        node = require(graph.editor.add_call_function_node(function), function)
        node.set_node_pos(ue.IntPoint(x, y))
        for name, value in args.items():
            target = pin(node, name)
            if isinstance(value, str):
                require(target.set_pin_value(value), function + "." + name)
            else:
                connect(value, target)
        return pin(node, "ReturnValue")

    def branch(self, flow, condition, x, y):
        node = self.editor.add_branch_node()
        node.set_node_pos(ue.IntPoint(x,y))
        connect(flow, pin(node,"execute"))
        connect(condition,pin(node,"Condition"))
        return pin(node,"then"), pin(node,"else")

    def finish(self, flow, value, x,y):
        node = self.result or self.editor.add_return_node()
        self.result = None
        node.set_node_pos(ue.IntPoint(x,y))
        connect(flow,pin(node,"execute"))
        result = pin(node,"ReturnValue")
        if isinstance(value,str):
            require(result.set_pin_value(value),"返回值无效")
        else:
            connect(value,result)


def starting(bp):
    g = FunctionGraph(bp, "SelectInitialComboStep")
    movement = pin(g.entry, "Movement")
    phase = g.call(CMC+"GetTurnBackPhase",220,210,self=movement)
    turn = g.call(MATH+"NotEqual_ByteByte",490,180,A=phase,B=str(ue.GGYGOTurnBackPhase.NONE.value))
    yes, other = g.branch(g.flow,turn,760,0)
    g.finish(yes,"3",1010,-130)
    gait = g.call(CMC+"GetResolvedGait",230,450,self=movement)
    run = g.call(MATH+"EqualEqual_ByteByte",510,420,A=gait,B=str(ue.GGYGOGait.RUN.value))
    intent = g.call(CMC+"HasMoveInput",500,570,self=movement)
    moving_run = g.call(MATH+"BooleanAND",790,420,A=run,B=intent)
    yes, no = g.branch(other,moving_run,1060,200)
    g.finish(yes,"3",1320,130)
    g.finish(no,"0",1320,330)


def continuation(bp):
    g = FunctionGraph(bp, "SelectContinuationComboStep")
    source = pin(g.entry, "SourceStep")
    pos = pin(g.entry, "MontagePosition")
    default = pin(g.entry, "ConfiguredNextStep")
    end = g.call(MATH+"EqualEqual_NameName",220,150,A=pin(g.entry,"Section"),B="End")
    done, remaining = g.branch(g.flow,end,500,0)
    g.finish(done,"0",760,-100)
    for index, first, last in ((0,18,48),(1,20,50),(2,70,None),(3,35,None)):
        x = 760 + 940*index
        which = g.call(MATH+"EqualEqual_IntInt",x,300,A=source,B=str(index))
        selected, remaining = g.branch(remaining,which,x+220,140)
        before = g.call(MATH+"Less_DoubleDouble",x+150,500,A=pos,B=str(first / 60.0))
        early, valid = g.branch(selected,before,x+425,-90)
        g.finish(early,"-1",x+660,-260)
        if last is not None:
            in_window = g.call(MATH+"Less_DoubleDouble",x+480,430,A=pos,B=str(last / 60.0))
            follow, restart = g.branch(valid,in_window,x+660,10)
            g.finish(follow,default,x+900,-200)
            g.finish(restart,"0",x+900,-50)
        else:
            g.finish(valid,default,x+700,0)
    g.finish(remaining,default,4900,250)


def check_rush_notifies(montage, *, allow_missing=False):
    """先读全部已有通知。半对的标签或错位命中窗不能通过，也不能用新窗盖过去。"""
    existing = ANIM.get_animation_notify_events(montage)
    missing_points = []
    for name, frame in ((ATTACK, 35), (MOVE, 45)):
        same = [e for e in existing if e.notify and isinstance(e.notify,ue.AnimNotify_PlayMontageNotify)
                and str(e.notify.get_editor_property("notify_name")) == name]
        if same:
            require(len(same)==1 and abs(ANIM.get_anim_notify_event_trigger_time(same[0])-frame/60)<.001,name)
        else:
            require(allow_missing, "Rush 缺少通知 " + name)
            missing_points.append((name, frame))
    tags = tuple(tag("Event.Montage.HitWindow" + suffix).export_text() for suffix in ("Begin", "End"))
    found = []
    for event in existing:
        state = event.notify_state_class
        if not isinstance(state, ue.GGYGOAnimNotifyState_GameplayEventWindow):
            continue
        pair = tuple(state.get_editor_property(field).export_text() for field in ("begin_event_tag", "end_event_tag"))
        if not any(value in tags for value in pair):
            continue
        require(pair == tags, "Rush 命中 Begin/End 标签不配对")
        require(event.get_editor_property("montage_tick_type") == ue.MontageNotifyTickType.QUEUED
                and int(state.get_editor_property("notify_state_behavior_flags")) & 1,
                "Rush 命中窗需要 Queued 和 NoMergeOnConcurrentPlay")
        found.append((ANIM.get_anim_notify_event_trigger_time(event), ANIM.get_anim_notify_event_duration(event)))
    # 两次有效挥刃的项目配置，秒值直接对照，不能四舍五入到相邻帧。
    expected = [(5,6),(18,6)]
    if found:
        require(len(found) == len(expected) and all(
            abs(time-start/60) < .001 and abs(duration-length/60) < .001
            for (time, duration), (start, length) in zip(sorted(found), expected)), "Rush 已有不同的命中配置")
        return missing_points, []
    else:
        require(allow_missing, "Rush 缺少两个有效挥刃命中窗")
        return missing_points, expected


def author_rush(montage):
    points, windows = check_rush_notifies(montage, allow_missing=True)
    if not points and not windows:
        return
    if "OriginalAttack" not in map(str, ANIM.get_animation_notify_track_names(montage)):
        ANIM.add_animation_notify_track(montage, "OriginalAttack")
    for name, frame in points:
        point = require(ANIM.add_animation_notify_event(montage, "OriginalAttack", frame/60, ue.AnimNotify_PlayMontageNotify), name)
        point.set_editor_property("notify_name", name)
    for start, length in windows:
        window = require(ANIM.add_animation_notify_state_event(montage, "OriginalAttack", start/60, length/60,
                         ue.GGYGOAnimNotifyState_GameplayEventWindow), "Rush 命中窗")
        window.set_editor_property("begin_event_tag", tag("Event.Montage.HitWindowBegin"))
        window.set_editor_property("end_event_tag", tag("Event.Montage.HitWindowEnd"))
        window.set_editor_property("notify_state_behavior_flags", 1)
    check_rush_notifies(montage)


def run():
    require(not ue.EditorLevelLibrary.get_pie_worlds(True),"请在 PIE 退出后制作")
    bp = require(ue.load_asset(GA),GA)
    montage = require(ue.load_asset(RUSH),RUSH)
    dirty = set(ue.EditorLoadingAndSavingUtils.get_dirty_content_packages())
    require(bp.get_outermost() not in dirty and montage.get_outermost() not in dirty,"目标有未保存工作")
    cdo = ue.get_default_object(bp.generated_class())
    rows = list(cdo.get_editor_property("combo_steps"))
    require([s.get_editor_property("montage").get_name() for s in rows[:3]] ==
            ["AM_Pyrios_Attack_Normal_0"+str(i) for i in range(1,4)],"普攻原三段发生变化")
    before = [s.export_text() for s in rows[:3]]
    if len(rows) == 4:
        require(rows[3].get_editor_property("montage")==montage and BP.find_graph(bp,"SelectInitialComboStep")
                and BP.find_graph(bp,"SelectContinuationComboStep"), "现有第 4 段须核对")
        check_rush_notifies(montage)
        return
    require(len(rows)==3,"已有其它连段")
    author_rush(montage)
    starting(bp)
    continuation(bp)
    BP.compile_blueprint(bp)
    require(bp.get_editor_property("status")==ue.BlueprintStatus.BS_UP_TO_DATE,"选段图编译失败")
    cdo = ue.get_default_object(bp.generated_class())
    rows = list(cdo.get_editor_property("combo_steps"))
    require([s.export_text() for s in rows]==before,"原连段在制作中发生变化")
    first = rows[0]
    rush = ue.GGYGOComboStep(montage=montage,main_section="Main",end_section="End",motion_slot_name="FullBody",
            motion_translation_scale=1.,start_facing_policy=ue.GGYGOComboStepFacingPolicy.QUALIFIED_INPUT,
            next_step_index=1,interruption_mode=ue.GGYGOActionInterruptionMode.AUTHORED_NOTIFY,interruption_notify_name=ATTACK,
            movement_interruption_mode=ue.GGYGOActionInterruptionMode.AUTHORED_NOTIFY,movement_interruption_notify_name=MOVE,
            play_rate=1.,damage_multiplier=first.get_editor_property("damage_multiplier"),poise_damage=first.get_editor_property("poise_damage"),
            trace_shape=first.get_editor_property("trace_shape"),fx=ue.GGYGOComboStepFX(mode=ue.GGYGOComboFXMode.DISABLED))
    cdo.set_editor_property("combo_steps",rows+[rush])
    BP.compile_blueprint(bp)
    result = ue.get_default_object(bp.generated_class()).get_editor_property("combo_steps")
    require(bp.get_editor_property("status")==ue.BlueprintStatus.BS_UP_TO_DATE and
            [s.export_text() for s in result[:3]]==before and result[3].get_editor_property("montage")==montage,
            "编译后未保留原三段与冲刺段")
    for obj in (montage,bp):
        require(ue.EditorAssetLibrary.save_loaded_asset(obj,False),"保存失败 "+obj.get_name())
