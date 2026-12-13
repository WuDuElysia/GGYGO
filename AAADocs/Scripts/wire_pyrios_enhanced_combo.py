"""制作未授予的强化普攻 GA。只把原片内已知的输入与收招接入正式 Combo 机制。"""
import unreal as ue
from wire_pyrios_original_attack_nodes import ANIM, ATTACK, BASE, BP, MATH, MOVE, FunctionGraph, pin, require


def continuation_graph(bp):
    graph = FunctionGraph(bp, "SelectContinuationComboStep")
    section = pin(graph.entry, "Section")
    position = pin(graph.entry, "MontagePosition")
    source = pin(graph.entry, "SourceStep")
    successor = pin(graph.entry, "ConfiguredNextStep")
    main = graph.call(MATH+"EqualEqual_NameName", 160, 190, A=section, B="Main")
    main_flow, end_flow = graph.branch(graph.flow, main, 420, 0)
    graph.finish(main_flow, successor, 710, -80)
    third = graph.call(MATH+"EqualEqual_IntInt", 460, 340, A=source, B="2")
    early = graph.call(MATH+"Less_DoubleDouble", 460, 500, A=position, B=str(130/60.))
    eligible = graph.call(MATH+"BooleanAND", 740, 390, A=third, B=early)
    advance, reject = graph.branch(end_flow, eligible, 990, 140)
    graph.finish(advance, successor, 1230, 60)
    graph.finish(reject, "-1", 1230, 250)


def point(montage, name, frame, create):
    lib = ue.GGYGOLinearMontageAuthorLibrary
    facts = lib.read_montage_timeline_facts(montage)
    require(facts.succeeded, str(facts.error))
    found = [e for e in facts.notifies if str(e.stock_notify_name) == name]
    if not found and create:
        track = "OriginalAttack"
        if track not in map(str, ANIM.get_animation_notify_track_names(montage)):
            ANIM.add_animation_notify_track(montage, track)
        obj = require(ANIM.add_animation_notify_event(montage, track, frame/60., ue.AnimNotify_PlayMontageNotify), name)
        obj.set_editor_property("notify_name", name)
        return point(montage, name, frame, False)
    require(len(found) == 1 and abs(found[0].time - frame/60.) < .000001, montage.get_path_name() + " " + name)


def run():
    from wire_pyrios_combat_resources import configured, attribute
    assets = ue.EditorAssetLibrary
    require(not ue.EditorLevelLibrary.get_pie_worlds(True), "请在 PIE 退出后制作")
    # 未开放动作不能先创建空 GA，或因后续段缺失而只改前几段通知。
    montages = []
    for index in range(4):
        path = BASE+"Animation/Attack/AM_Pyrios_Attack_Normal_Enhance_0"+str(index+1)
        require(assets.does_asset_exist(path), "缺专属强化普攻 Montage，保持关闭 " + path)
        montage = require(assets.load_asset(path), path)
        require(montage.get_outermost() not in ue.EditorLoadingAndSavingUtils.get_dirty_content_packages(),
                "强化 Montage 有未保存工作")
        montages.append(montage)
    package = BASE + "Abilities/GA_Pyrios_Attack_Normal_Enhance"
    create = not assets.does_asset_exist(package)
    require(not create or not ue.find_object(None, package+"."+package.rsplit("/", 1)[1]), "有尚未保存的同名强化能力")
    bp = assets.load_asset(package) if not create else BP.create_blueprint_asset_with_parent(package, ue.GGYGOPlayerComboAbility.static_class())
    require(bp and (create or bp.get_outermost() not in ue.EditorLoadingAndSavingUtils.get_dirty_content_packages()), package)
    baseline = assets.load_asset(BASE+"Abilities/GA_Pyrios_Attack_Combo")
    template = ue.get_default_object(baseline.generated_class()).get_editor_property("combo_steps")[0]
    rows = []
    for index, (attack_frame, move_frame) in enumerate(((32,42),(40,50),(80,85),(None,60))):
        montage = montages[index]
        if attack_frame is not None:
            point(montage, ATTACK, attack_frame, create)
        point(montage, MOVE, move_frame, create)
        if montage.get_outermost() in ue.EditorLoadingAndSavingUtils.get_dirty_content_packages():
            require(assets.save_loaded_asset(montage, False), "保存原片接续点失败")
        rows.append(ue.GGYGOComboStep(montage=montage, main_section="Main", end_section="End", motion_slot_name="FullBody",
                    motion_translation_scale=1., start_facing_policy=ue.GGYGOComboStepFacingPolicy.CURRENT_FACING,
                    main_movement_exit_blend_seconds=.2, end_movement_exit_blend_seconds=.2,
                    main_continuation_blend_seconds=.05 if attack_frame else -1.,
                    end_continuation_blend_seconds=.05 if index==2 else -1.,
                    next_step_index=index+1 if attack_frame else -1, continue_while_held=bool(attack_frame),
                    interruption_mode=ue.GGYGOActionInterruptionMode.AUTHORED_NOTIFY if attack_frame else ue.GGYGOActionInterruptionMode.DISABLED,
                    interruption_notify_name=ATTACK if attack_frame else "None",
                    movement_interruption_mode=ue.GGYGOActionInterruptionMode.AUTHORED_NOTIFY, movement_interruption_notify_name=MOVE,
                    play_rate=1., trace_shape=template.get_editor_property("trace_shape"), damage=0., damage_multiplier=0., poise_damage=0.,
                    fx=ue.GGYGOComboStepFX(mode=ue.GGYGOComboFXMode.DISABLED)))
    # 首段起手才扣费，后续三个接续段不重复扣费。此工具不授予、不接正式输入。
    rows[0] = configured(rows[0], f'StartCostAttribute={attribute("Charge")},StartCost=30.0')
    if create:
        continuation_graph(bp)
        BP.compile_blueprint(bp)
        defaults = ue.get_default_object(bp.generated_class())
        defaults.set_editor_property("combo_steps", rows)
        defaults.set_editor_property("use_shared_damage_effect_when_unset", False)
        BP.compile_blueprint(bp)
    defaults = ue.get_default_object(bp.generated_class())
    require(BP.find_graph(bp, "SelectContinuationComboStep") and bp.get_editor_property("status") == ue.BlueprintStatus.BS_UP_TO_DATE
            and not defaults.get_editor_property("use_shared_damage_effect_when_unset") and not defaults.get_editor_property("damage_effect")
            and [r.export_text() for r in defaults.get_editor_property("combo_steps")] == [r.export_text() for r in rows],
            "强化能力读回有差异 " + package)
    if create:
        require(assets.save_loaded_asset(bp, False), "保存强化能力失败")
