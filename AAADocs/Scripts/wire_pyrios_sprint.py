"""从前闪原曲线的首次前向极值制作冲刺段，并将步态交回当前 CMC。"""
import unreal as ue

BASE = "/Game/Characters/Player/Pyrios/"
SOURCE = BASE + "Animation/Avatar_Male_Size03_Pyrois_Ani_Evade_Front_01"
MONTAGE = BASE + "Animation/Movement/AM_Pyrios_Sprint"
ABILITY = BASE + "Abilities/GA_Pyrios_Sprint"
PAWN_DATA = BASE + "DA/DA_Pawn_Pyrios"
SLOT = "FullBody"
SECTION = "Default"
TAG = "InputTag.Sprint"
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
    # 原源的累计前向位移曲线，时间来自真实关键帧。
    times, values = ue.AnimationLibrary.get_float_keys(clip, "RootMotion_PosX")
    require(len(values) > 1 and len(times) == len(values) and max(values) > values[0], "前闪缺有效前向位移曲线")
    peak = max(range(len(values)), key=values.__getitem__)
    end = times[peak]
    rate = clip.get_editor_property("data_model_interface").get_frame_rate()
    frame = round(end * rate.numerator / rate.denominator)
    require(0 < end < clip.get_play_length(), "源前冲终点无效")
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
    for name, seconds in [("blend_in", .06), ("blend_out", .07)]:
        blend = montage.get_editor_property(name)
        blend.set_editor_property("blend_time", seconds)
        montage.set_editor_property(name, blend)
    montage.set_editor_property("blend_out_trigger_time", rate.denominator / rate.numerator)
    require(abs(montage.get_play_length() - end) < .001, "Montage 未保留配置的帧区间")
    save(montage)
    return montage, {"frame": frame, "end_s": end, "forward_cm": values[peak] - values[0],
                     "source_length": clip.get_play_length(), "frame_rate": str(rate)}


def wire_completion(bp):
    editor = ue.BlueprintGraphEditor.get_graph_editor(BP.find_event_graph(bp))
    event = editor.find_event_node("OnGroundMovementCompleted")
    if not event:
        event = BP.add_event_override(bp, "OnGroundMovementCompleted", ue.IntPoint(0, 0))
    require(event, "缺少动作正常完成事件")
    flow = pin(event, "then")
    movement = pin(event, "Movement")
    links = flow.list_connected_pins()
    if links:
        branch = links[0].get_owning_node()
        require(len(links) == 1 and branch.get_class().get_name() == "K2Node_IfThenElse", "完成事件已有其它执行接线")
        condition, = pin(branch, "Condition").list_connected_pins()
        target, = pin(branch, "then").list_connected_pins()
        intent, request = condition.get_owning_node(), target.get_owning_node()
        require(str(intent.get_node_title()).replace(" ", "") == "HasMoveInput"
                and str(request.get_node_title()).replace(" ", "") == "RequestRunOnNextMove"
                and not pin(branch, "else").list_connected_pins(), "已有完成接线与预期不符")
        for node in (intent, request):
            source, = pin(node, "self").list_connected_pins()
            require(source.get_owning_node() == event and str(source.get_pin_name()) == "Movement", "完成事件的移动组件来源不符")
    else:
        owner = "/Script/GGYGO.GGYGOCharacterMovementComponent."
        intent = editor.add_call_function_node(owner + "HasMoveInput")
        request = editor.add_call_function_node(owner + "RequestRunOnNextMove")
        branch = editor.add_branch_node()
        # 静止 CMC 可以跳过步态求值，仅在收尾确有输入时留下接跑请求。
        for output, input_pin in [(movement, pin(intent, "self")), (movement, pin(request, "self")),
                                  (pin(intent, "ReturnValue"), pin(branch, "Condition")),
                                  (flow, pin(branch, "execute")), (pin(branch, "then"), pin(request, "execute"))]:
            require(output.try_create_connection(input_pin), "冲刺完成接线失败")
    for node, x, y in [(event, 0, 0), (intent, 300, 175), (branch, 610, 0), (request, 900, 0)]:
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
    wire_completion(bp)
    compile_bp(bp)
    defaults = ue.get_default_object(bp.generated_class())
    for field, value in [("movement_montage", montage), ("motion_slot", SLOT), ("motion_section", SECTION)]:
        defaults.set_editor_property(field, value)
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
