"""单项制作正式玩家输入。每次显式选一项；导入模块只定义入口。"""
from pathlib import Path
import sys

import unreal as ue

scripts = str(Path(__file__).resolve().parent)
if scripts not in sys.path:
    sys.path.insert(0, scripts)

from wire_pyrios_original_attack_nodes import BASE, BP, GA, RUSH, check_rush_notifies, pin, require, starting
from wire_pyrios_original_input_windows import front_run_settings, manual_combo_windows, manual_special_window
from wire_pyrios_original_move_nodes import add_dodge_selector, confirmed_run
from wire_pyrios_special_key import idle, writable
from wire_pyrios_sprint import ABILITY, MONTAGE, POINT, TRANSITION, add_run_decision

BACK = BASE + "Animation/Movement/AM_Pyrios_Evade_Back"
SPECIAL = BASE + "Abilities/GA_Pyrios_Attack_Special_01"
ACK = "ApplyConfirmedMovementTransition"
SELECT = "SelectMovementMontage"
INITIAL = "SelectInitialComboStep"


def asset(path):
    obj = require(ue.load_asset(path), "缺少正式资产 " + path)
    require(obj.get_outermost().get_name() == path, "目标路径已重定向 " + path)
    return obj


def cdo(bp):
    return ue.get_default_object(bp.generated_class())


def linked(source):
    links = list(source.list_connected_pins())
    require(len(links) == 1, "预期唯一连线 " + str(source.get_pin_name()))
    return links[0]


def next_node(flow, kind):
    target = linked(flow)
    node = target.get_owning_node()
    require(node.get_class().get_name() == kind and target.is_same_native_pin(pin(node, "execute")),
            "执行分支目标不符 " + kind)
    return node


def called(node, name):
    require(str(ue.GGYGOAnimationGraphEditorLibrary.get_called_function_name(node)) == name,
            "预期调用 " + name)


def source_call(node, field, name, movement=None):
    output = linked(pin(node, field))
    source = output.get_owning_node()
    called(source, name)
    require(output.is_same_native_pin(pin(source, "ReturnValue")), "条件返回引脚不符 " + name)
    if movement is not None:
        require(linked(pin(source, "self")).is_same_native_pin(movement), "移动组件来源不符 " + name)
    return source


def literal(node, field, expected):
    value = pin(node, field)
    require(not value.list_connected_pins() and str(value.get_pin_value()) == expected,
            "预期常量 " + field + " = " + expected)


def run_request(flow, movement):
    node = next_node(flow, "K2Node_CallFunction")
    called(node, "RequestRunOnNextMove")
    require(linked(pin(node, "self")).is_same_native_pin(movement), "接跑目标组件不符")
    return pin(node, "then")


def held_graph(flow, movement):
    branch = next_node(flow, "K2Node_IfThenElse")
    source_call(branch, "Condition", "HasMoveInput", movement)
    accepted = run_request(pin(branch, "then"), movement)
    literal(next_node(accepted, "K2Node_FunctionResult"), "ReturnValue", "true")
    literal(next_node(pin(branch, "else"), "K2Node_FunctionResult"), "ReturnValue", "false")


def ack_graph(flow, movement):
    tail = run_request(flow, movement)
    if tail.list_connected_pins():
        next_node(tail, "K2Node_FunctionResult")


def dodge_graph(flow, movement, front, back):
    branch = next_node(flow, "K2Node_IfThenElse")
    source_call(branch, "Condition", "HasMoveInput", movement)
    for edge, montage, notify in (("then", front, POINT), ("else", back, "EvadeBackMove")):
        result = next_node(pin(branch, edge), "K2Node_FunctionResult")
        literal(result, "ReturnValue", montage.get_path_name())
        literal(result, "OutTransitionNotifyName", notify)


def primary_graph(flow, movement):
    turn = next_node(flow, "K2Node_IfThenElse")
    phase = source_call(turn, "Condition", "NotEqual_ByteByte")
    source_call(phase, "A", "GetTurnBackPhase", movement)
    # 冷加载后 K2 会将 NotEqual_ByteByte 未连线的零字节默认值导出为空串。
    other = pin(phase, "B")
    expected = str(ue.GGYGOTurnBackPhase.NONE.value)
    require(not other.list_connected_pins() and
            (str(other.get_pin_value()) == expected or (expected == "0" and str(other.get_pin_value()) == "")),
            "转身判断必须直接比较 None")
    literal(next_node(pin(turn, "then"), "K2Node_FunctionResult"), "ReturnValue", "3")
    run = next_node(pin(turn, "else"), "K2Node_IfThenElse")
    intent = source_call(run, "Condition", "BooleanAND")
    gait = source_call(intent, "A", "EqualEqual_ByteByte")
    source_call(gait, "A", "GetResolvedGait", movement)
    literal(gait, "B", str(ue.GGYGOGait.RUN.value))
    source_call(intent, "B", "HasMoveInput", movement)
    for edge, step in (("then", "3"), ("else", "0")):
        literal(next_node(pin(run, edge), "K2Node_FunctionResult"), "ReturnValue", step)


def existing_graph(bp, name, verify):
    graph = BP.find_graph(bp, name)
    if graph is None:
        return False
    entry = ue.BlueprintGraphEditor.get_graph_editor(graph).find_graph_entry_pin()
    verify(entry, pin(entry.get_owning_node(), "Movement"))
    return True


def map_update(defaults, field, additions):
    current = dict(defaults.get_editor_property(field))
    for key, value in additions.items():
        require(key not in current or abs(current[key] - value) < .000001,
                "已有不同配置 " + field + " " + key.get_path_name())
    return {**current, **additions} if any(key not in current for key in additions) else None


def compile_target(bp):
    BP.compile_blueprint(bp)
    require(bp.get_editor_property("status") == ue.BlueprintStatus.BS_UP_TO_DATE,
            "编译失败，未保存 " + bp.get_path_name())


def apply_one(bp, graphs=(), settings=None):
    # 先读完这项的全部既有条件。已有不同接线时保留现场。
    writable(bp)
    todo = []
    for name, parent, verify, build in graphs:
        require(ue.find_object(parent.static_class(), name, ue.Function), "需加载含原生接口的新构建 " + name)
        if not existing_graph(bp, name, verify):
            todo.append(build)
    changes = {k:v for k,v in (settings or {}).items() if v is not None}
    if not todo and not changes:
        return "已有接线 " + bp.get_path_name()
    if todo:
        for build in todo:
            build(bp)
        compile_target(bp)
    if changes:
        # 图体变更可能重新生成类，必须在其当前 CDO 上写默认值。
        defaults = cdo(bp)
        for field, value in changes.items():
            defaults.set_editor_property(field, value)
        compile_target(bp)
    for name, _, verify, _ in graphs:
        require(existing_graph(bp, name, verify), "缺少函数图 " + name)
    for field, value in changes.items():
        actual = cdo(bp).get_editor_property(field)
        if isinstance(value, dict):
            actual = dict(actual)
            require(actual.keys() == value.keys() and all(abs(actual[k]-v) < .000001 for k,v in value.items()),
                    "配置读回不符 " + field)
        else:
            require(list(actual) == value, "数组读回不符 " + field)
    idle()
    require(ue.EditorAssetLibrary.save_loaded_asset(bp, False), "保存失败 " + bp.get_path_name())
    return "已保存 " + bp.get_path_name()


def movement_point(bp, path, notify, expected_seconds):
    montage = asset(path)
    require(isinstance(montage, ue.AnimMontage), "需要已有 Montage " + path)
    writable(montage)
    facts = ue.GGYGOLinearMontageAuthorLibrary.read_montage_timeline_facts(montage)
    require(facts.succeeded, str(facts.error))
    defaults = cdo(bp)
    section = str(defaults.get_editor_property("motion_section"))
    slot = str(defaults.get_editor_property("motion_slot"))
    sections = sorted(facts.sections, key=lambda s: s.time)
    indexes = [i for i, s in enumerate(sections) if str(s.section_name) == section]
    require(len(indexes) == 1, "Montage 缺少能力指定段 " + section + " " + path)
    index = indexes[0]
    end = sections[index + 1].time if index + 1 < len(sections) else facts.play_length
    points = [n for n in facts.notifies if str(n.stock_notify_name) == notify]
    require(len(points) == 1 and not points[0].state_class, "Montage 需要唯一单点 " + notify + " " + path)
    time = points[0].time
    require(abs(time - expected_seconds) < .001, "Montage 判定点时刻不符 " + notify + " " + str(time))
    require(sections[index].time <= time < end and
            any(str(s.slot_name) == slot and s.start_pos <= time < s.end_pos for s in facts.segments),
            "通知不在能力播放的段和 Slot 内 " + notify + " " + path)
    return montage


def front_config(bp):
    front = movement_point(bp, MONTAGE, POINT, 18 / 60)
    defaults = cdo(bp)
    require(defaults.get_editor_property("movement_montage") == front
            and str(defaults.get_editor_property("transition_notify_name")) == POINT,
            "已有前闪默认片或判定点不符")
    continuous = list(defaults.get_editor_property("movement_input_montages"))
    require(front not in continuous, "前闪已被配置为持续监听方向")
    return front, continuous


def held_run():
    bp = asset(ABILITY)
    front, _ = front_config(bp)
    parent = ue.GGYGOGroundMovementAbility
    settings = {field:map_update(cdo(bp), field, values) for field, values in front_run_settings(front).items()}
    return apply_one(bp, [(TRANSITION, parent, held_graph, add_run_decision),
                          (ACK, parent, ack_graph, confirmed_run)], settings)


def directional_dodge():
    bp = asset(ABILITY)
    back = movement_point(bp, BACK, "EvadeBackMove", 38 / 60)
    front, continuous = front_config(bp)
    require(not cdo(bp).get_editor_property("evaluate_transition_at_movement_point"),
            "现有后闪会在持续移动点调用接跑判定，需核对")
    verify = lambda flow, movement: dodge_graph(flow, movement, front, back)
    build = lambda target: add_dodge_selector(target, front, back)
    settings = {"movement_input_montages": None if back in continuous else continuous + [back]}
    return apply_one(bp, [(SELECT, ue.GGYGOGroundMovementAbility, verify, build)], settings)


def combo_montages(bp):
    paths = [BASE + "Animation/Attack/AM_Pyrios_Attack_Normal_0" + str(i) for i in range(1, 4)] + [RUSH]
    rows = [s.get_editor_property("montage") for s in cdo(bp).get_editor_property("combo_steps")]
    require(rows == [asset(path) for path in paths], "正式普攻三段及第四段 Rush 的引用或顺序不符")
    return rows


def primary_attack():
    bp = asset(GA)
    check_rush_notifies(combo_montages(bp)[3])
    return apply_one(bp, [(INITIAL, ue.GGYGOPlayerComboAbility, primary_graph, starting)])


def short_walk_stop():
    """只配置正式角色短收步的选择门槛，保留已有步态图、姿态源及其它收步参数。"""
    pawn = asset(BASE + "DA/DA_Pawn_Pyrios")
    movement = asset(BASE + "DA/DA_Movement_Pyrios")
    require(pawn.get_editor_property("movement_set") == movement, "正式 PawnData 已改用另一套步态配置")
    writable(movement)
    time_field = "start_stop_selection_seconds"
    boundary_field = "exclude_start_stop_boundary"
    seconds = 0.2
    if abs(movement.get_editor_property(time_field) - seconds) < .000001 and movement.get_editor_property(boundary_field):
        return "已有短收步门槛 " + movement.get_path_name()
    movement.set_editor_property(time_field, seconds)
    movement.set_editor_property(boundary_field, True)
    require(abs(movement.get_editor_property(time_field) - seconds) < .000001
            and movement.get_editor_property(boundary_field), "短收步门槛读回不符")
    idle()
    require(ue.EditorAssetLibrary.save_loaded_asset(movement, False), "短收步配置保存失败")
    return "已保存短收步门槛 " + movement.get_path_name()


def native_walk():
    """慢走由 Hero 原生回调交给 CMC。仅移除重复投递给无对应 Spec 的能力行。"""
    pawn = asset(BASE+"DA/DA_Pawn_Pyrios")
    config = asset(BASE+"DA/DA_InputConfig_Default")
    require(pawn.get_editor_property("input_config") == config, "角色已改用其它输入配置")
    writable(config)
    action = asset("/Game/Input/Actions/IA_ForceWalk")
    tag = '(TagName="InputTag.ForceWalk")'

    def is_walk(row):
        return row.get_editor_property("input_tag").export_text() == tag

    native = [r for r in config.get_editor_property("native_input_actions") if is_walk(r)]
    require(len(native) == 1 and native[0].get_editor_property("input_action") == action, "缺少唯一慢走原生绑定")
    sets = pawn.get_editor_property("ability_sets")
    require(sets and not any(is_walk(r) for a in sets for r in a.get_editor_property("granted_gameplay_abilities")),
            "角色能力授予变更，请核查慢走入口")
    field = "ability_input_actions"
    rows = list(config.get_editor_property(field))
    duplicates = [r for r in rows if is_walk(r)]
    if not duplicates:
        return "慢走仅绑定原生入口"
    require(len(duplicates) == 1 and duplicates[0].get_editor_property("input_action") == action,
            "能力输入行与慢走原生入口不一致")
    retained = [r for r in rows if not is_walk(r)]
    expected = [r.export_text() for r in retained]
    config.set_editor_property(field, retained)
    require([r.export_text() for r in config.get_editor_property(field)] == expected, "保留输入行不一致")
    idle()
    require(ue.EditorAssetLibrary.save_loaded_asset(config, False), "保存角色输入配置失败")
    return "已移除慢走重复能力行，保留 Hero 原生绑定"


def manual_switch_combo():
    bp = asset(GA)
    settings = manual_combo_windows(combo_montages(bp))
    return apply_one(bp, settings={"manual_switch_start_seconds":map_update(cdo(bp), "manual_switch_start_seconds", settings)})


def manual_switch_special():
    bp = asset(SPECIAL)
    montage = asset(BASE + "Animation/Attack/AM_Pyrios_Attack_Special_01")
    rows = cdo(bp).get_editor_property("combo_steps")
    require(len(rows) in (1, 2) and rows[0].get_editor_property("montage") == montage, "普通特殊技动作配置不符")
    settings = manual_special_window(montage)
    if len(rows) == 2:
        enhanced = asset(BASE + "Animation/Attack/AM_Pyrios_Attack_ExSpecial_01")
        require(rows[1].get_editor_property("montage") == enhanced, "已有第二段不是强化特殊技")
        settings[enhanced] = 79/60.
    return apply_one(bp, settings={"manual_switch_start_seconds":map_update(cdo(bp), "manual_switch_start_seconds", settings)})


def resources():
    from wire_pyrios_combat_resources import wire
    return wire()


def audio_fx():
    from wire_pyrios_combat_audio_fx import wire
    return wire()


def run(action):
    from wire_pyrios_original_input_windows import apply as input_windows
    from wire_pyrios_special_key import run as special_key
    from wire_pyrios_normal_switch import run as normal_switch
    actions = {"normal_switch_in": lambda: normal_switch("In"),
               "normal_switch_out": lambda: normal_switch("Out"),
               "held_run": held_run, "directional_dodge": directional_dodge, "short_walk_stop": short_walk_stop,
               "primary_attack": primary_attack, "combat_resources": resources, "combat_audio_fx": audio_fx,
               "native_walk": native_walk,
               "input_windows": input_windows,
               "manual_switch_combo": manual_switch_combo, "manual_switch_special": manual_switch_special,
               "special_key": special_key}
    require(action in actions, "请指定单项 " + ", ".join(actions))
    idle()
    result = actions[action]()
    return result if result is not None else "已核实可改键特殊技输入配置"


if __name__ == "__main__":
    require(len(sys.argv) == 2, "请传入一个制作项名称")
    ue.log(str(run(sys.argv[1])))
