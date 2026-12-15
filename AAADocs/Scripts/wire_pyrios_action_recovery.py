"""独立编辑器专用。补齐全身接管时的待机出口，保留其余手调状态边。"""
import unreal as ue
from wire_pyrios_locomotion_pose import ABP, BASE, MATH_LIBRARY, function_node, one, pin, require

LIB = ue.GGYGOAnimationGraphEditorLibrary
QUERY = 'IsLocomotionMotion'
EXITS = (('Moving', 'NotMoving'), ('EnterMove', 'NotMoving'))
ENTRY = {('Conduit', 'EnterMove'): 'WalkStart', ('Conduit', 'Moving'): ('WalkRun', 'TurnBack')}


def read_edges(bp, machine):
    read = LIB.read_state_machine_transitions(bp, machine, True)
    require(read.succeeded, str(read.error))
    edges = {}
    for edge in read.transitions:
        key = edge.previous_state_graph.get_name(), edge.next_state_graph.get_name()
        require(key not in edges, '保留重名边 ' + str(key))
        edges[key] = edge
    return edges


def rule(edge):
    require(edge.rule_graph_owned and not (edge.bound_graph_shared or edge.shared_rules or edge.shared_crossfade
            or edge.disabled or edge.automatic_rule or edge.bidirectional or edge.has_custom_transition_graph)
            and int(edge.logic_type) == 0, '保留自定义过渡 ' + edge.rule_graph.get_path_name())
    editor = ue.BlueprintGraphEditor.get_graph_editor(edge.rule_graph)
    nodes = list(editor.list_all_nodes())
    result = one([n for n in nodes if n.get_class().get_name() == 'AnimGraphNode_TransitionResult'], '过渡结果')
    nodes.remove(result)
    return editor, pin(result, 'bCanEnterTransition'), nodes


def expression(output, nodes):
    """只识别已核实的原接线及本脚本写出的接线，拒绝旁支。"""
    rest = list(nodes)

    def visit(plug):
        link = one(list(plug.list_connected_pins()), '单一过渡条件')
        node = link.get_owning_node()
        require(node in rest and str(link.get_pin_name()) == 'ReturnValue', '保留共用条件')
        rest.remove(node)
        call = str(LIB.get_called_function_name(node))
        inputs = sorted(str(p.get_pin_name()) for p in node.list_all_pins()
                        if p.get_pin_direction() == ue.EdGraphPinDirection.EGPD_INPUT and str(p.get_pin_name()) != 'self')
        known = {QUERY: ['MotionType'], 'BooleanOR': ['A', 'B'], 'Not_PreBool': ['A'], 'IsAnimationRunGait': []}
        require(inputs == known.get(call), '保留额外条件 ' + node.get_path_name())
        if call == QUERY:
            source = pin(node, 'MotionType')
            require(not source.list_connected_pins(), '保留外接移动类型')
            return str(source.get_pin_value()).split('::')[-1]
        if call == 'BooleanOR':
            return visit(pin(node, 'A')), visit(pin(node, 'B'))
        if call == 'Not_PreBool':
            return 'Not', visit(pin(node, 'A'))
        return call

    value = visit(output)
    require(not rest, '保留规则中的其它手调节点')
    return value


def assign(edge, value, new=False):
    editor, output, old = rule(edge)

    def source(name, y):
        node = function_node(editor, BASE, QUERY)
        node.set_node_pos(ue.IntPoint(-620, y))
        require(pin(node, 'MotionType').set_pin_value(name), '设置移动类型失败 ' + name)
        return pin(node, 'ReturnValue')

    if new:
        require(not old and not output.list_connected_pins(), '新增边已有规则')
        edge.transition.set_editor_property('crossfade_duration', .1)
    if isinstance(value, tuple):
        join = function_node(editor, MATH_LIBRARY, 'BooleanOR')
        join.set_node_pos(ue.IntPoint(-260, 0))
        for port, y, motion in zip(('A', 'B'), (-70, 70), value):
            require(source(motion, y).try_create_connection(pin(join, port)), '移动条件连接失败')
        condition = pin(join, 'ReturnValue')
    else:
        condition = source(value, 0)
    if old:
        require(output.break_pin_links(), '原条件断开失败')
    require(condition.try_create_connection(output), '状态边写入失败')
    if old:
        editor.remove_nodes(old)


def run(*, inspect_only=True, save_asset=False):
    require(not ue.EditorLevelLibrary.get_pie_worlds(True), '请先退出 PIE')
    bp = ue.load_asset(ABP)
    require(bp and bp.get_outermost().get_name() == ABP and bp.get_outermost() not in
            ue.EditorLoadingAndSavingUtils.get_dirty_content_packages(), 'ABP 路径变化或有未保存工作')
    start = one([g for g in ue.BlueprintEditorLibrary.list_graphs(bp) if g.get_name() == 'EnterMove'], '起步图')
    machine = start.get_outer().get_outer()
    edges = read_edges(bp, machine)
    states = {e.previous_state_graph.get_name(): e.previous_state_graph for e in edges.values()}
    require(all(name in states for name in ('EnterMove','Moving','NotMoving','Conduit','Stop')), '状态缺失')
    previous = {('Conduit', 'EnterMove'): ('Not', 'IsAnimationRunGait'), ('Conduit', 'Moving'): 'IsAnimationRunGait'}
    pending = []
    for key, target in ENTRY.items():
        value = expression(*rule(edges[key])[1:])
        require(value in (target, previous[key]), '保留已修改的入口 ' + str(key))
        if value != target:
            pending.append(key)
    for key in EXITS:
        if key in edges:
            require(expression(*rule(edges[key])[1:]) == 'None', '保留已修改的出口 ' + str(key))
        else:
            pending.append(key)
    if inspect_only or not pending:
        return {'pending': pending, 'total': len(edges), 'saved': False}
    for key in pending:
        if key in ENTRY:
            assign(edges[key], ENTRY[key])
        else:
            added = LIB.create_state_transition(bp, states[key[0]], states[key[1]])
            require(added.succeeded, str(added.error))
            edge = read_edges(bp, machine)[key]
            require(edge.transition == added.node, '新建边身份不符')
            assign(edge, 'None', new=True)
    ue.BlueprintEditorLibrary.compile_blueprint(bp)
    require(bp.get_editor_property('status') == ue.BlueprintStatus.BS_UP_TO_DATE, 'ABP 编译未通过')
    after = read_edges(bp, machine)
    require(set(after) == set(edges).union(EXITS) and all(after[k].transition == e.transition for k,e in edges.items()),
            '其它状态边发生变化')
    for key, target in {**ENTRY, **dict.fromkeys(EXITS, 'None')}.items():
        require(expression(*rule(after[key])[1:]) == target, '编译后读回失败 ' + str(key))
    if save_asset:
        require(ue.EditorAssetLibrary.save_loaded_asset(bp, False), 'ABP 单包保存失败')
    return {'changed': pending, 'total': len(after), 'saved': save_asset}
