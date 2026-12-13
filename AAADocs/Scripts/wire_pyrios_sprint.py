"""按原控制器 Evade_Front → Run_Loop 的第 18 帧决策，保留前闪完整收势。"""
import unreal as ue

BASE = "/Game/Characters/Player/Pyrios/"
SOURCE = BASE + "Animation/Avatar_Male_Size03_Pyrois_Ani_Evade_Front_01"
MONTAGE = BASE + "Animation/Movement/AM_Pyrios_Sprint"
ABILITY = BASE + "Abilities/GA_Pyrios_Sprint"
PAWN_DATA = BASE + "DA/DA_Pawn_Pyrios"
SLOT = "FullBody"
SECTION = "Default"
TAG = "InputTag.Sprint"
# 原 AnimatorController 的 Base Layer.Sub_Move.Evade_Front → Run_Loop。
DECISION_FRAME = 18
TRANSITION_DURATION = 0.20
POINT = "Event.Montage.EvadeToRun"
TRACK = "ActionSignal"
TRANSITION = "TryTakeGroundMovementTransition"
E = ue.EditorAssetLibrary
BP = ue.BlueprintEditorLibrary


def require(test, reason):
    if not test:
        raise RuntimeError(reason)


def save(asset):
    require(E.save_loaded_asset(asset, False), "保存失败 " + asset.get_path_name())


def compile_bp(bp):
    BP.compile_blueprint(bp)
    require(bp.get_editor_property("status") == ue.BlueprintStatus.BS_UP_TO_DATE, "能力蓝图编译失败")


def pin(node, name):
    return next(p for p in node.list_all_pins() if str(p.get_pin_name()) == name)


def make_montage(clip):
    end = clip.get_play_length()
    rate = clip.get_editor_property("data_model_interface").get_frame_rate()
    require(rate.numerator == 60 and rate.denominator == 1, "前闪源的采样率已改变")
    frame = round(end * rate.numerator / rate.denominator)
    point_seconds = DECISION_FRAME * rate.denominator / rate.numerator
    require(0 < point_seconds < end, "接跑分支不在前闪内")
    if E.does_asset_exist(MONTAGE):
        montage = E.load_asset(MONTAGE)
    else:
        factory = ue.AnimMontageFactory()
        factory.set_editor_property("source_animation", clip)
        directory, name = MONTAGE.rsplit("/", 1)
        montage = ue.AssetToolsHelpers.get_asset_tools().create_asset(name, directory, ue.AnimMontage, factory)
    track = montage.get_editor_property("slot_anim_tracks")[0]
    anim_track = track.get_editor_property("anim_track")
    seg = anim_track.get_editor_property("anim_segments")[0]
    require(seg.get_editor_property("anim_reference") == clip, "已有 Montage 来源不符")
    seg.set_editor_property("anim_end_time", end)
    anim_track.set_editor_property("anim_segments", [seg])
    track.set_editor_property("anim_track", anim_track)
    track.set_editor_property("slot_name", SLOT)
    montage.set_editor_property("slot_anim_tracks", [track])
    require(montage.get_num_sections() == 1 and str(montage.get_section_name(0)) == SECTION,
            "预期使用 Montage 工厂创建的 Default 区段")
    controller = montage.get_editor_property("Controller")
    controller.set_frame_rate(rate, False)
    controller.set_number_of_frames(ue.FrameNumber(frame), False)
    for name, seconds in [("blend_in", .06), ("blend_out", TRANSITION_DURATION)]:
        blend = montage.get_editor_property(name)
        blend.set_editor_property("blend_time", seconds)
        montage.set_editor_property(name, blend)
    montage.set_editor_property("blend_out_trigger_time", rate.denominator / rate.numerator)
    require(abs(montage.get_play_length() - end) < .001, "Montage 未保留配置的帧区间")
    library = ue.AnimationLibrary
    matches = [e for e in library.get_animation_notify_events(montage) if e.notify
               and isinstance(e.notify, ue.AnimNotify_PlayMontageNotify)
               and str(e.notify.get_editor_property("notify_name")) == POINT]
    if matches:
        require(len(matches) == 1 and abs(library.get_anim_notify_event_trigger_time(matches[0]) - point_seconds) < .001,
                "已有冲刺通知位置与原控制器不一致")
    else:
        if TRACK not in map(str, library.get_animation_notify_track_names(montage)):
            library.add_animation_notify_track(montage, TRACK)
        notify = library.add_animation_notify_event(montage, TRACK, point_seconds, ue.AnimNotify_PlayMontageNotify)
        require(notify and notify.get_outer() == montage, "原 Montage 分支点创建失败")
        notify.set_editor_property("notify_name", POINT)
    save(montage)
    return montage, {"decision_frame": DECISION_FRAME, "decision_s": point_seconds, "source_length": end}


def wire_transition(bp):
    main = ue.BlueprintGraphEditor.get_graph_editor(BP.find_event_graph(bp))
    old = main.find_event_node("OnGroundMovementCompleted")
    if old:
        # 只迁移上一版的接跑链，保留蓝图中其余事件。
        link, = pin(old, "then").list_connected_pins()
        branch = link.get_owning_node()
        require(branch.get_class().get_name() == "K2Node_IfThenElse", "原完成事件已有其它逻辑")
        predicate, = pin(branch, "Condition").list_connected_pins()
        action, = pin(branch, "then").list_connected_pins()
        intent, request = predicate.get_owning_node(), action.get_owning_node()
        require(str(intent.get_node_title()).replace(" ", "") == "HasMoveInput"
                and str(request.get_node_title()).replace(" ", "") == "RequestRunOnNextMove"
                and not pin(branch, "else").list_connected_pins(), "原接跑逻辑发生变化")
        main.remove_nodes([old, branch, intent, request])
    add_run_decision(bp)


def add_run_decision(bp):
    graph = BP.find_graph(bp, TRANSITION)
    if graph:
        return
    graph = BP.add_function_override(bp, TRANSITION)
    require(graph, "无法创建作者点判定图")
    editor = ue.BlueprintGraphEditor.get_graph_editor(graph)
    flow = editor.find_graph_entry_pin()
    entry = flow.get_owning_node()
    results = [n for n in editor.list_all_nodes() if n.get_class().get_name() == "K2Node_FunctionResult"]
    accepted = results[0] if results else editor.add_return_node()
    declined = editor.add_return_node()
    require(flow.break_pin_links(), "无法接管新建函数的默认执行线")
    owner = "/Script/GGYGO.GGYGOCharacterMovementComponent."
    intent = editor.add_call_function_node(owner + "HasMoveInput")
    request = editor.add_call_function_node(owner + "RequestRunOnNextMove")
    branch = editor.add_branch_node()
    movement = pin(entry, "Movement")
    for output, target in [(flow, pin(branch, "execute")), (movement, pin(intent, "self")),
                           (movement, pin(request, "self")), (pin(intent, "ReturnValue"), pin(branch, "Condition")),
                           (pin(branch, "then"), pin(request, "execute")), (pin(request, "then"), pin(accepted, "execute")),
                           (pin(branch, "else"), pin(declined, "execute"))]:
        require(output.try_create_connection(target), "接跑判定蓝图连线失败")
    require(pin(accepted, "ReturnValue").set_pin_value("true") and pin(declined, "ReturnValue").set_pin_value("false"),
            "接跑／收势返回值无效")
    for node, x, y in [(entry, 0, 0), (intent, 320, 180), (branch, 650, 0), (request, 940, -50),
                       (accepted, 1260, -50), (declined, 940, 180)]:
        node.set_node_pos(ue.IntPoint(x, y))


def author():
    pawn = E.load_asset(PAWN_DATA)
    pawn_class = pawn.get_editor_property("pawn_class")
    mesh = ue.get_default_object(pawn_class).get_editor_property("mesh")
    anim = mesh.get_editor_property("anim_class")
    require(anim.get_name() == "ABP_Pyrios_C", "正式玩家 AnimClass 已改变")
    config = pawn.get_editor_property("input_config")
    bindings = [(a.get_editor_property("input_action").get_name(), a.get_editor_property("input_tag").export_text())
                for a in config.get_editor_property("ability_input_actions")]
    require(any(name == "IA_Sprint" and TAG in tag for name, tag in bindings), "正式输入配置缺少 Sprint GAS 绑定")
    clip = E.load_asset(SOURCE)
    montage, report = make_montage(clip)
    parent = ue.GGYGOGroundMovementAbility.static_class()
    bp = E.load_asset(ABILITY) if E.does_asset_exist(ABILITY) else BP.create_blueprint_asset_with_parent(ABILITY, parent)
    require(bp and isinstance(ue.get_default_object(bp.generated_class()), ue.GGYGOGroundMovementAbility), "无法配置独立冲刺能力")
    wire_transition(bp)
    compile_bp(bp)
    defaults = ue.get_default_object(bp.generated_class())
    for field, value in [("movement_montage", montage), ("motion_slot", SLOT), ("motion_section", SECTION),
                         ("transition_notify_name", POINT)]:
        defaults.set_editor_property(field, value)
    # 更新 GeneratedClass 初始化列表，使新授予的能力实例复制本次编辑的默认值。
    compile_bp(bp)
    require(str(ue.get_default_object(bp.generated_class()).get_editor_property("transition_notify_name")) == POINT,
            "编译后的能力默认值缺少接跑点")
    save(bp)
    sets = pawn.get_editor_property("ability_sets")
    ability_set = next(s for s in sets if s.get_name() == "DA_AbilitySet_Pyrios")
    rows = list(ability_set.get_editor_property("granted_gameplay_abilities"))
    existing = [r for r in rows if TAG in r.get_editor_property("input_tag").export_text()]
    if existing:
        require(len(existing) == 1 and existing[0].get_editor_property("ability") == bp.generated_class(), "其它能力已占用冲刺输入")
    else:
        row = ue.GGYGOAbilitySet_GameplayAbility()
        grant = '(Ability="' + bp.generated_class().get_path_name() + '",AbilityLevel=1,InputTag=(TagName="InputTag.Sprint"))'
        require(row.import_text(grant), "无法构造冲刺授予行")
        ability_set.set_editor_property("granted_gameplay_abilities", rows + [row])
        save(ability_set)
    report.update(pawn=pawn_class.get_path_name(), anim=anim.get_path_name(), inputs=bindings,
                  ability=bp.generated_class().get_path_name(), grants=len(ability_set.get_editor_property("granted_gameplay_abilities")))
    return report
