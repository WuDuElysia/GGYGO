"""@file eden_pond_contact.py
@brief 星庭原有步迹蓝图在有效玩家进入浅水时记录世界坐标。材质按游戏时间让波列自然消退。
"""

import unreal as ue

from eden_blueprints import AS, BP, Graph, ROOT, need

POOL = ROOT + "/Materials/MPC_EdenRipples"
POINTS = ("Impact", "Trail1", "Trail2", "Trail3", "Trail4")
RECORD = "RecordShallowWaterContact"
WATER_Z = -16.


def ripple_collection():
    """五个点由当前世界的 BP_EdenBreeze 独占写入，XY 为厘米位置，B 为产生秒数，A 为速度权重。"""
    if AS.does_asset_exist(POOL):
        obj = need(AS.load_asset(POOL), POOL)
        values = obj.get_editor_property("vector_parameters")
        need(tuple(str(v.get_editor_property("parameter_name")) for v in values) == POINTS, "波纹参数顺序不符")
        return obj
    obj = need(ue.AssetToolsHelpers.get_asset_tools().create_asset(
        "MPC_EdenRipples", ROOT + "/Materials", ue.MaterialParameterCollection,
        ue.MaterialParameterCollectionFactoryNew()), POOL)
    fields = []
    for key in POINTS:
        field = ue.CollectionVectorParameter()
        field.set_editor_properties(dict(parameter_name=key, default_value=ue.LinearColor(0., 0., -1., 0.)))
        fields.append(field)
    obj.set_editor_property("vector_parameters", fields)
    need(AS.save_loaded_asset(obj, False), "保存浅水参数失败")
    return obj


class ContactGraph(Graph):
    """只扩展关卡内已有的玩家采样链。原步迹写入完成后调用一次私有函数。"""

    def __init__(self, bp, graph):
        self.asset = bp
        self.graph = ue.BlueprintGraphEditor.get_graph_editor(graph)
        (self.event,) = [n for n in self.graph.list_all_nodes() if n.get_class().get_name() == "K2Node_FunctionEntry"]

    def build(self, mpc):
        # 三处水面在同一高度，庭园地表低于水位的区域均为池床。只在根组件实际浸入时读上次的波源。
        player = (self.event, "LocalPawn")
        root = self.call("Actor.K2_GetRootComponent", 250, 260, self=player)
        bounds = self.call("KismetSystemLibrary.GetComponentBounds", 520, 246, Component=(root, "ReturnValue"))
        center = self.call("KismetMathLibrary.BreakVector", 830, 182, InVec=(bounds, "Origin"))
        box = self.call("KismetMathLibrary.BreakVector", 830, 404, InVec=(bounds, "BoxExtent"))
        bottom = self.math("Subtract_DoubleDouble", 1080, 327, A=(center, "Z"), B=(box, "Z"))
        wet = self.math("Less_DoubleDouble", 1290, 239, A=bottom, B=WATER_Z - .8)
        immersed = self.branch(1510, 0, (self.event, "then"), wet)

        def read(name, flow, x):
            return self.call("KismetMaterialLibrary.GetVectorParameterValue", x, 0, execute=flow,
                             Collection=mpc, ParameterName=name)

        def write(name, flow, sample, x):
            return self.call("KismetMaterialLibrary.SetVectorParameterValue", x, 0, execute=flow,
                             Collection=mpc, ParameterName=name, ParameterValue=sample), "then"

        last = read(POINTS[0], (immersed, "then"), 1760)
        previous = (last, "ReturnValue")
        components = self.call("KismetMathLibrary.BreakColor", 2170, 202, InColor=previous)
        now = self.call("GameplayStatics.GetTimeSeconds", 2160, 441), "ReturnValue"
        elapsed = self.math("Subtract_DoubleDouble", 2470, 249, A=now, B=(components, "B"))
        wait = self.math("GreaterEqual_DoubleDouble", 2710, 243, A=elapsed, B=.18)
        origin = self.math("Conv_LinearColorToVector", 2130, 613, InLinearColor=previous)
        moved = self.math("Vector_Distance2D", 2440, 564, V1=(bounds, "Origin"), V2=origin)
        travel = self.math("GreaterEqual_DoubleDouble", 2710, 534, A=moved, B=46.)
        emit = self.math("BooleanAND", 2980, 275, A=wait, B=travel)
        append = self.branch(3220, 0, (last, "then"), emit)

        # 由旧到新搬移，已离开的水纹停在原地。五个位置至少覆盖 0.90 秒，材质在覆盖前退场。
        flow = (append, "then")
        x = 3500
        for index in range(len(POINTS)-1, 0, -1):
            sample = previous
            if index > 1:
                source = read(POINTS[index-1], flow, x)
                sample = (source, "ReturnValue")
                flow = (source, "then")
                x += 392
            flow = write(POINTS[index], flow, sample, x)
            x += 392
        velocity = self.call("Actor.GetVelocity", x-1460, 630, self=player)
        speed = self.math("VSizeXY", x-1160, 625, A=(velocity, "ReturnValue"))
        ratio = self.math("Divide_DoubleDouble", x-914, 630, A=speed, B=825.)
        power = self.math("FClamp", x-673, 615, Value=ratio, Min=.32, Max=1.)
        point = self.math("MakeColor", x-332, 340, R=(center, "X"), G=(center, "Y"), B=now, A=power)
        write(POINTS[0], flow, point, x)


def wire_contacts(bp):
    """在现有 Wake 发布点挂接。已有函数不重建，不替换未知后继。由调用方保存蓝图。"""
    graph = ue.BlueprintGraphEditor.get_graph_editor(BP.find_event_graph(bp))

    def source(pin):
        (link,) = pin.list_connected_pins()
        return link.get_owning_node()

    valid = source(graph.find_event_node("ReceiveTick").find_output_pin("then"))
    test = source(valid.find_input_pin("Condition"))
    pawn = source(test.find_input_pin("Object"))
    previous = source(valid.find_output_pin("then"))
    current = source(previous.find_output_pin("then"))
    wake = source(current.find_output_pin("then"))
    for node, expected in ((previous, "Wake"), (current, "Footprint"), (wake, "Wake")):
        need(str(node.find_input_pin("ParameterName").get_pin_value()) == expected, "原步迹参数顺序不符")
    links = wake.find_output_pin("then").list_connected_pins()
    if BP.find_graph(bp, RECORD):
        need(len(links) == 1 and links[0].get_owning_node().find_input_pin("LocalPawn"),
             "已有浅水采样函数未接在步迹之后")
        return False
    need(not links, "步迹节点已有后继")
    surface = need(AS.load_asset(ROOT + "/Meshes/SM_Springs"), "三池网格未导入")
    need(abs(surface.get_bounds().origin.z - WATER_Z) < .01, "池面标高已改变")
    mpc = ripple_collection().get_path_name()
    function = need(BP.add_function_graph(bp, RECORD), RECORD)
    builder = ContactGraph(bp, function)
    builder.graph.set_function_is_private()
    kind = BP.get_object_reference_type(ue.Pawn.static_class())
    need(builder.graph.add_graph_input_parameter("LocalPawn", kind, ""), "缺本地玩家参数")
    builder.build(mpc)
    need(BP.compile_blueprint(bp), "浅水波源函数编译失败")
    call = need(graph.add_call_function_node(bp.generated_class().get_path_name() + "." + RECORD), RECORD)
    call.set_node_pos(ue.IntPoint(2350, 0))
    need(wake.find_output_pin("then").try_create_connection(call.find_input_pin("execute")), "无法接续步迹")
    need(pawn.find_output_pin("ReturnValue").try_create_connection(call.find_input_pin("LocalPawn")), "缺玩家引用")
    return True
