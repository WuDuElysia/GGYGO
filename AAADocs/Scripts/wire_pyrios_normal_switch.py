"""将一个已制作的普通轮换动作接到正式 Squad 事件和角色能力集。"""
import unreal as ue
from wire_pyrios_original_attack_nodes import BASE, BP, require, tag
from wire_pyrios_gameplay_branches import (
    asset, cdo, compile_target, existing_graph, held_graph, ack_graph, writable,
)
from wire_pyrios_original_move_nodes import confirmed_run
from wire_pyrios_sprint import add_run_decision


def run(direction):
    require(direction in ("In", "Out"), "普通轮换须指定 In 或 Out")
    entering = direction == "In"
    name = "Switch" + direction + "_Normal"
    path = BASE + "Animation/Movement/"
    montage = asset(path + "AM_Pyrios_" + name)
    sequence = asset(path + "AS_GGYGO_" + name)
    facts = ue.GGYGOLinearMontageAuthorLibrary.validate_montage(montage, "FullBody", [sequence], ["Default"])
    require(facts.succeeded, str(facts.error))
    require(ue.EditorAssetLibrary.get_metadata_tag(sequence, "GGYGO.License") == "CC0 - Mesh2Motion", "缺少动作来源标记")
    if entering:
        facts = ue.GGYGOLinearMontageAuthorLibrary.read_montage_timeline_facts(montage)
        points = [p.time for p in facts.notifies if str(p.stock_notify_name) == "SquadEnterMove"]
        require(len(points) == 1 and abs(points[0] - .1) < .00001, "普通进场缺少持方向判定点")
    grants = asset(BASE + "DA/DA_AbilitySet_Pyrios")
    writable(grants)
    abilities = list(grants.get_editor_property("granted_gameplay_abilities"))
    path = BASE + "Abilities/GA_Pyrios_" + name
    assets = ue.EditorAssetLibrary
    existing = assets.does_asset_exist(path)
    bp = asset(path) if existing else BP.create_blueprint_asset_with_parent(path, ue.GGYGOGroundMovementAbility.static_class())
    require(bp, "不能创建普通轮换能力")
    if existing:
        writable(bp)
    trigger = ue.AbilityTriggerData()
    trigger.set_editor_property("trigger_tag", tag("Event.Squad.Switch" + direction))
    trigger.set_editor_property("trigger_source", ue.GameplayAbilityTriggerSource.GAMEPLAY_EVENT)
    properties = dict(movement_montage=montage, motion_slot="FullBody", motion_section="Default",
                      transition_notify_name="SquadEnterMove" if entering else "None",
                      net_execution_policy=ue.GameplayAbilityNetExecutionPolicy.SERVER_INITIATED,
                      group_tag=tag("AbilityGroup.Team"), ability_triggers=[trigger], server_driven_movement=True)
    if entering:
        properties.update(movement_input_montages=[montage], evaluate_transition_at_movement_point=True,
                          bind_movement_input_at_window=True, keep_native_gravity=True,
                          run_loop_entry_seconds={montage:22/60.}, run_transition_blend_seconds={montage:.1},
                          movement_exit_blend_seconds={montage:.2})
        for fn, verify, build in [("TryTakeGroundMovementTransition", held_graph, add_run_decision),
                                  ("ApplyConfirmedMovementTransition", ack_graph, confirmed_run)]:
            if not existing_graph(bp, fn, verify):
                require(not existing, "已有能力缺少图，请核对用户改动 " + fn)
                build(bp)
        if not existing:
            compile_target(bp)
    defaults = cdo(bp)
    if not existing:
        for field, value in properties.items():
            defaults.set_editor_property(field, value)
        compile_target(bp)
    defaults = cdo(bp)
    updates = []
    for field, expected in properties.items():
        actual = defaults.get_editor_property(field)
        if field == "ability_triggers":
            match = len(actual) == 1 and actual[0].export_text() == trigger.export_text()
        elif field == "group_tag":
            match = actual.export_text() == expected.export_text()
        elif isinstance(expected, dict):
            match = set(actual.keys()) == set(expected) and all(abs(actual[k] - v) < .00001 for k, v in expected.items())
        elif isinstance(expected, list):
            match = list(actual) == expected
        elif isinstance(expected, str):
            match = str(actual) == expected
        else:
            match = actual == expected
        if existing and field in ("bind_movement_input_at_window", "server_driven_movement", "keep_native_gravity") and not actual:
            updates.append(field)
        else:
            require(match, "普通轮换默认值不同 " + field)
    if updates:
        for field in updates:
            defaults.set_editor_property(field, True)
        compile_target(bp)
        require(all(cdo(bp).get_editor_property(field) for field in updates), "控制权交接配置读回失败")
    if not existing or updates:
        require(assets.save_loaded_asset(bp, False), "保存普通轮换能力失败")
    matches = [a for a in abilities if a.get_editor_property("ability") == bp.generated_class()]
    require(len(matches) <= 1, "普通轮换重复授予")
    if not matches:
        row = ue.GGYGOAbilitySet_GameplayAbility()
        require(row.import_text('(Ability="' + bp.generated_class().get_path_name() + '",AbilityLevel=1)'), "建立授予行失败")
        grants.set_editor_property("granted_gameplay_abilities", abilities + [row])
        require(assets.save_loaded_asset(grants, False), "保存普通轮换授予失败")
    return bp.get_path_name()
