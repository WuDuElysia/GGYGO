"""保留原 Notify 对象与 Guid，按独立原门槛恢复普攻三段的攻击及移动点；以 Shift 的当前方向选前后闪。"""
import unreal as ue
from wire_pyrios_original_attack_nodes import BASE, ANIM, ATTACK, BP, CMC, MOVE, FunctionGraph, connect, pin, require


def locomotion_windows():
    require(not ue.EditorLevelLibrary.get_pie_worlds(True),"请在 PIE 退出后制作")
    pawn = ue.load_asset(BASE+"DA/DA_Pawn_Pyrios")
    movement = pawn.get_editor_property("movement_set")
    require(movement and movement.get_path_name()==BASE+"DA/DA_Movement_Pyrios.DA_Movement_Pyrios",
            "当前正式角色的 MovementSet 已变，请核对")
    require(movement.get_outermost() not in ue.EditorLoadingAndSavingUtils.get_dirty_content_packages(),
            "角色 MovementSet 有未保存工作")
    for field, value in (("start_stop_selection_seconds",12/60.),("exclude_start_stop_boundary",True),
                         ("walk_start_exit_seconds",64/60.),("walk_start_loop_entry_seconds",18/60.),("walk_loop_run_exit_seconds",38/60.),
                         ("walk_run_blend_interp_speed",5.),("turn_back_move_release_seconds",42/60.),
                         ("turn_back_repeat_seconds",48/60.),("turn_back_loop_exit_seconds",90/60.),
                         ("turn_back_run_loop_start_seconds",22/60.),("run_stop_reverse_before_seconds",9/60.)):
        movement.set_editor_property(field,value)
        require(abs(movement.get_editor_property(field)-value)<.00001,"走路起步设置读回失败 "+field)
    motion = ue.GGYGOLocomotionMotionType
    stops = {motion.START_STOP:260/60., motion.WALK_STOP:336/60., motion.RUN_STOP:306/60.}
    movement.set_editor_property("stop_exit_seconds", stops)
    actual = movement.get_editor_property("stop_exit_seconds")
    require(len(actual)==len(stops) and all(abs(actual[k]-v)<.000001 for k,v in stops.items()), "收步退出读回失败")
    require(ue.EditorAssetLibrary.save_loaded_asset(movement,False),"保存角色起步窗口失败")


def confirmed_run(bp):
    name = "ApplyConfirmedMovementTransition"
    graph = BP.find_graph(bp, name)
    if graph:
        editor = ue.BlueprintGraphEditor.get_graph_editor(graph)
        flow = editor.find_graph_entry_pin()
        call, = flow.list_connected_pins()
        request = call.get_owning_node()
        original, = pin(request, "self").list_connected_pins()
        require(str(request.get_node_title()).replace(" ", "") == "RequestRunOnNextMove"
                and original.is_same_native_pin(pin(flow.get_owning_node(), "Movement")),
                "已有权威接跑图与目标不符")
        return
    g = FunctionGraph(bp, name)
    node = require(g.editor.add_call_function_node(CMC+"RequestRunOnNextMove"), "生成所属端接跑节点失败")
    node.set_node_pos(ue.IntPoint(320, 0))
    connect(g.flow, pin(node, "execute"))
    connect(pin(g.entry, "Movement"), pin(node, "self"))
    if g.result:
        connect(pin(node, "then"), pin(g.result, "execute"))


def movement_point(index, name, frame):
    lib = ue.GGYGOLinearMontageAuthorLibrary
    montage = require(ue.load_asset(BASE+"Animation/Attack/AM_Pyrios_Attack_Normal_0"+str(index)), str(index))
    require(montage.get_outermost() not in ue.EditorLoadingAndSavingUtils.get_dirty_content_packages(),
            "原 Montage 有未保存工作 " + montage.get_name())
    facts = lib.read_montage_timeline_facts(montage)
    require(facts.succeeded, str(facts.error))
    matching = [row for row in facts.notifies if str(row.stock_notify_name) == name]
    require(len(matching) == 1, montage.get_name()+" 缺少唯一点 "+name)
    original = matching[0]
    target = frame / 60.
    if abs(original.time-target) < .000001:
        return
    notify = ue.load_object(None, original.notify_object)
    result = lib.retime_montage_point_notify_by_guid(montage, original.guid, notify, original.time, target)
    require(result.succeeded, str(result.error))
    after = lib.read_montage_timeline_facts(montage)
    before_others = {r.guid:r.export_text() for r in facts.notifies if r.guid != original.guid}
    after_others = {r.guid:r.export_text() for r in after.notifies if r.guid != original.guid}
    require(after.succeeded and before_others == after_others and len(after.notifies) == len(facts.notifies), "其它原通知发生变化")
    require(ue.EditorAssetLibrary.save_loaded_asset(montage, False), "保存原攻击点失败 " + montage.get_name())


def movement_points():
    require(not ue.EditorLevelLibrary.get_pie_worlds(True), "请在 PIE 退出后制作")
    failures = []
    for index, attack, move in ((1,18,26),(2,20,30),(3,70,80)):
        try:
            movement_point(index, ATTACK, attack)
            movement_point(index, MOVE, move)
        except RuntimeError as error:
            failures.append("普攻 "+str(index)+" "+str(error))
    return failures


def dodge():
    require(not ue.EditorLevelLibrary.get_pie_worlds(True), "请在 PIE 退出后制作")
    folder=BASE+"Animation/Movement"
    back_path=folder+"/AM_Pyrios_Evade_Back"
    clip=ue.load_asset(BASE+"Animation/Avatar_Male_Size03_Pyrois_Ani_Evade_Back_01")
    bp=ue.load_asset(BASE+"Abilities/GA_Pyrios_Sprint")
    front=ue.load_asset(folder+"/AM_Pyrios_Sprint")
    dirty=set(ue.EditorLoadingAndSavingUtils.get_dirty_content_packages())
    require(bp.get_outermost() not in dirty,"闪避蓝图有未保存工作")
    back=ue.load_asset(back_path) if ue.EditorAssetLibrary.does_asset_exist(back_path) else None
    if not back:
        factory=ue.AnimMontageFactory()
        factory.set_editor_property("source_animation",clip)
        back=ue.AssetToolsHelpers.get_asset_tools().create_asset("AM_Pyrios_Evade_Back",folder,ue.AnimMontage,factory)
        result=ue.GGYGOLinearMontageAuthorLibrary.author_new_montage(back,"FullBody",[clip],["Default"])
        require(result.succeeded,str(result.error))
        for field,seconds in (("blend_in",.1),("blend_out",.1)):
            blend=back.get_editor_property(field)
            blend.set_editor_property("blend_time",seconds)
            back.set_editor_property(field,blend)
        back.set_editor_property("blend_out_trigger_time",1/60.)
        ANIM.add_animation_notify_track(back,"OriginalMove")
        point = ANIM.add_animation_notify_event(back,"OriginalMove",38/60.,ue.AnimNotify_PlayMontageNotify)
        point.set_editor_property("notify_name","EvadeBackMove")
        require(ue.EditorAssetLibrary.save_loaded_asset(back,False),"后闪 Montage 保存失败")
    require(clip and front and back, "前后闪原片或 Montage 缺失")
    require(front.get_outermost() not in dirty, "前闪 Montage 有未保存工作")
    lib = ue.GGYGOLinearMontageAuthorLibrary
    front_facts = lib.read_montage_timeline_facts(front)
    require(front_facts.succeeded, str(front_facts.error))
    later = [n for n in front_facts.notifies if str(n.stock_notify_name) == "EvadeFrontMove"]
    if not later:
        if "OriginalMove" not in map(str, ANIM.get_animation_notify_track_names(front)):
            ANIM.add_animation_notify_track(front, "OriginalMove")
        point = require(ANIM.add_animation_notify_event(front, "OriginalMove", 24/60., ue.AnimNotify_PlayMontageNotify), "前闪移动点")
        point.set_editor_property("notify_name", "EvadeFrontMove")
        later = [n for n in lib.read_montage_timeline_facts(front).notifies if str(n.stock_notify_name) == "EvadeFrontMove"]
        require(len(later) == 1 and abs(later[0].time-24/60.) < .000001, "前闪第 24 帧移动点读回失败")
        require(ue.EditorAssetLibrary.save_loaded_asset(front, False), "保存前闪移动点失败")
    else:
        require(len(later) == 1 and abs(later[0].time-24/60.) < .000001, "前闪已有其它持续移动点")
    confirmed_run(bp)
    front_clip = require(ue.load_asset(BASE+"Animation/Avatar_Male_Size03_Pyrois_Ani_Evade_Front_01"), "前闪原片")
    for montage, source, end in ((front,front_clip,370),(back,clip,302)):
        require(montage.get_outermost() not in ue.EditorLoadingAndSavingUtils.get_dirty_content_packages(), "闪避 Montage 有未保存工作")
        fact = lib.align_montage_section_to_frame(montage, "FullBody", [source], ["Default"], end, -1, .1)
        require(fact.succeeded and abs(fact.duration_seconds-end/60.)<.000001, str(fact.error))
        if montage.get_outermost() in ue.EditorLoadingAndSavingUtils.get_dirty_content_packages():
            require(ue.EditorAssetLibrary.save_loaded_asset(montage,False),"保存闪避自然退出失败")
    timeline=ue.GGYGOLinearMontageAuthorLibrary.read_montage_timeline_facts(back)
    back_points=[n.time for n in timeline.notifies if str(n.stock_notify_name)=="EvadeBackMove"]
    require(len(back_points)==1 and abs(back_points[0]-38/60.)<.00001,"后闪原移动点不符")
    if BP.find_graph(bp,"SelectMovementMontage"):
        editor = ue.BlueprintGraphEditor.get_graph_editor(BP.find_graph(bp,"SelectMovementMontage"))
        values = {(pin(n,"ReturnValue").get_pin_value(),pin(n,"OutTransitionNotifyName").get_pin_value())
                  for n in editor.list_all_nodes() if n.get_class().get_name()=="K2Node_FunctionResult"}
        require(all(any(m.get_path_name() in str(v) and str(name)==expected for v,name in values)
                    for m,expected in ((front,"Event.Montage.EvadeToRun"),(back,"EvadeBackMove"))),
                "已有闪避选片与作者配置不一致")
        BP.compile_blueprint(bp)
        require(bp.get_editor_property("status")==ue.BlueprintStatus.BS_UP_TO_DATE and
                ue.EditorAssetLibrary.save_loaded_asset(bp,True),"保存闪避回执图失败")
        return
    add_dodge_selector(bp, front, back)
    BP.compile_blueprint(bp)
    require(bp.get_editor_property("status")==ue.BlueprintStatus.BS_UP_TO_DATE,"前后闪蓝图编译失败")
    require(ue.EditorAssetLibrary.save_loaded_asset(bp,False),"闪避蓝图保存失败")


def add_dodge_selector(bp, front, back):
    g=FunctionGraph(bp,"SelectMovementMontage")
    intent=g.call(CMC+"HasMoveInput",220,160,self=pin(g.entry,"Movement"))
    yes,no=g.branch(g.flow,intent,480,0)
    for flow,obj,notify,y in ((yes,front,"Event.Montage.EvadeToRun",-100),(no,back,"EvadeBackMove",180)):
        node=g.result or g.editor.add_return_node()
        g.result=None
        node.set_node_pos(ue.IntPoint(760,y))
        connect(flow,pin(node,"execute"))
        require(pin(node,"ReturnValue").set_pin_value(obj.get_path_name()),"选择 Montage 失败")
        require(pin(node,"OutTransitionNotifyName").set_pin_value(notify),"设置单点失败")
