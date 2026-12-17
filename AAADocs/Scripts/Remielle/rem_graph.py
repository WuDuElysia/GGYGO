"""Remielle 可视动画图。主网格驱动玩法，外观按移动段与 Montage 切换姿态。"""

import unreal as u
from rem_assets import BP, DIR, IDLE, create, load, save
from wire_pawn_input_resource_preparation import _pin, _connect


def link(a, p, b, q):
    _connect(_pin(a, p), _pin(b, q))


def build_event(bp):
    ed = u.BlueprintGraphEditor.get_graph_editor(BP.find_graph(bp, "EventGraph"))
    events = [
        n
        for n in ed.list_all_nodes()
        if n.get_class().get_name() == "K2Node_Event"
        and "DeltaTimeX" in [str(p.get_pin_name()) for p in n.list_all_pins()]
    ]
    if len(events) != 1:
        raise ValueError("需要单一动画更新事件")
    ev = events[0]
    ed.remove_nodes([n for n in ed.list_all_nodes() if n != ev])
    var = "UseActionPose"
    if not ed.add_member_variable(var):
        probe = ed.add_get_member_variable_node(var, "")
        if not probe:
            raise ValueError(var)
        ed.remove_nodes([probe])

    def place(n, x, y):
        n.set_node_pos(u.IntPoint(x, y))
        return n

    def call(f, x, y):
        return place(ed.add_call_function_node("/Script/Engine." + f), x, y)

    place(ev, -1340, 0)
    owner = call("AnimInstance.TryGetPawnOwner", -1340, 250)
    cast_action = next(str(a) for a in ed.list_available_nodes([]) if str(a).endswith("|CastToCharacter"))
    cast = ed.create_node_from_name(cast_action, u.Vector2D(-1020, 0), [], None)
    actor = next(str(p.get_pin_name()) for p in cast.list_all_pins() if str(p.get_pin_name()).startswith("As"))
    mesh = place(ed.add_get_member_variable_node("Mesh", "/Script/Engine.Character"), -700, 210)
    anim = call("SkeletalMeshComponent.GetAnimInstance", -470, 210)
    active = call("AnimInstance.IsAnyMontagePlaying", -200, 210)

    link(ev, "then", cast, "execute")
    link(owner, "ReturnValue", cast, "Object")
    link(cast, actor, mesh, "self")
    link(mesh, "Mesh", anim, "self")
    link(anim, "ReturnValue", active, "self")
    # 输入、步态及当前移动段均从动作网格读取，外观不再自行计算速度阈值。
    name = next(str(a) for a in ed.list_available_nodes([]) if str(a).endswith("|CastToGGYGOAnimInstanceBase"))
    source = ed.create_node_from_name(name, u.Vector2D(-200, 0), [], None)
    link(cast, "then", source, "execute")
    link(anim, "ReturnValue", source, "Object")
    output = next(
        str(p.get_pin_name()) for p in source.list_all_pins() if str(p.get_pin_name()).startswith("As")
    )

    def query(name, y, kind=None):
        n = place(ed.add_call_function_node("/Script/GGYGO.GGYGOAnimInstanceBase." + name), 130, y)
        link(source, output, n, "self")
        if kind:
            _pin(n, "MotionType").set_pin_value(kind)
        return n

    steady = query("IsLocomotionMotion", 370, "WalkRun")
    idle = query("IsLocomotionMotion", 580, "None")
    run = query("IsAnimationRunGait", 800)
    simple = call("KismetMathLibrary.BooleanOR", 510, 420)
    special = call("KismetMathLibrary.Not_PreBool", 740, 420)
    use_action = call("KismetMathLibrary.BooleanOR", 960, 235)
    link(steady, "ReturnValue", simple, "A")
    link(idle, "ReturnValue", simple, "B")
    link(simple, "ReturnValue", special, "A")
    link(special, "ReturnValue", use_action, "A")
    link(active, "ReturnValue", use_action, "B")
    previous = source
    for i, (key, value) in enumerate([(var, use_action), ("UseGroundLoop", steady), ("UseRun", run)]):
        if i and not ed.add_member_variable(key):
            probe = ed.add_get_member_variable_node(key, "")
            if not probe:
                raise ValueError(key)
            ed.remove_nodes([probe])
        write = place(ed.add_set_member_variable_node(key, ""), 1230 + 260 * i, 0)
        link(previous, "then", write, "execute")
        link(value, "ReturnValue", write, key)
        previous = write
    # 只调整显示，握点差值供动作网格的剑材质读取。不改动画、轨迹和碰撞。
    post = ed.create_node_from_name(
        "AddEvent|EventBlueprintPostEvaluateAnimation", u.Vector2D(-1340, 950), [], None
    )
    own = call("AnimInstance.GetOwningComponent", -1320, 1210)
    caster = ed.create_node_from_name(cast_action, u.Vector2D(-1020, 950), [], None)
    link(post, "then", caster, "execute")
    link(owner, "ReturnValue", caster, "Object")
    parent = place(ed.add_get_member_variable_node("Mesh", "/Script/Engine.Character"), -1030, 1430)
    link(caster, actor, parent, "self")
    delta = call("KismetMathLibrary.Subtract_VectorVector", -360, 1430)
    for i, src in enumerate([own, parent]):
        grab = call("SceneComponent.GetSocketLocation", -730, 1390 + 230 * i)
        link(src, "Mesh" if i else "ReturnValue", grab, "self")
        _pin(grab, "InSocketName").set_pin_value("Bip001-R-Hand")
        link(grab, "ReturnValue", delta, "AB"[i])
    write_offset = call("PrimitiveComponent.SetCustomPrimitiveDataVector3", 80, 950)
    link(caster, "then", write_offset, "execute")
    link(parent, "Mesh", write_offset, "self")
    link(delta, "ReturnValue", write_offset, "Value")
    _pin(write_offset, "DataIndex").set_pin_value("12")
    return var


def springs():
    # 刚度、阻尼、最大位移（厘米）、表现权重
    for side in ("L", "R"):
        for part, k, d, limit, a in [
            ("Upper", 250, 14, 3.05, 0.92),
            ("Hip", 189, 13, 3.3, 0.91),
            ("Thigh", 210, 14, 2.75, 0.88),
            ("Calf", 307, 21, 1.6, 0.78),
            ("Hair", 155, 15, 3.7, 0.82),
        ]:
            yield "Flex_" + part + "_" + side, k, d, limit, a
    yield "Flex_Core", 247, 19, 1.25, 0.72


def build(target, rt):
    f = u.AnimBlueprintFactory()
    f.set_editor_property("target_skeleton", target.skeleton)
    f.set_editor_property("parent_class", u.AnimInstance.static_class())
    bp = create("ABP_Remielle", u.AnimBlueprint, f)
    g = BP.find_graph(bp, "AnimGraph")
    ed = u.BlueprintGraphEditor.get_graph_editor(g)
    root = next(n for n in ed.list_all_nodes() if n.get_class().get_name() == "AnimGraphNode_Root")
    ed.remove_nodes([n for n in ed.list_all_nodes() if n != root])
    var = build_event(bp)

    def node(cls, x, y):
        r = u.GGYGOAnimationGraphEditorLibrary.create_animation_node(bp, g, cls, u.Vector2D(x, y))
        if not r.succeeded:
            raise RuntimeError(r.error)
        return r.node

    def configure(n, **values):
        v = n.get_editor_property("node")
        for k, w in values.items():
            v.set_editor_property(k, w)
        n.set_editor_property("node", v)

    idle = node(u.AnimGraphNode_SequencePlayer, -9860, 710)
    configure(idle, sequence=load(DIR + "/" + IDLE))
    ret = node(u.AnimGraphNode_RetargetPoseFromMesh, -9300, 0)
    configure(ret, ik_retargeter_asset=rt, retarget_from=u.RetargetSourceMode.PARENT_SKELETAL_MESH_COMPONENT)
    gate = node(u.AnimGraphNode_BlendListByBool, -8760, 0)
    read = ed.add_get_member_variable_node(var, "")
    read.set_node_pos(u.IntPoint(-9110, 710))
    link(read, var, gate, "bActiveValue")
    link(ret, "Pose", gate, "BlendPose_0")
    walk = node(u.AnimGraphNode_SequencePlayer, -10400, 300)
    run = node(u.AnimGraphNode_SequencePlayer, -10400, 110)
    configure(walk, sequence=load(DIR + "/AS_Remielle_Walk"))
    configure(run, sequence=load(DIR + "/AS_Remielle_Run"))

    def blend(key, left, right, x, y):
        n = node(u.AnimGraphNode_BlendListByBool, x, y)
        read = ed.add_get_member_variable_node(key, "")
        read.set_node_pos(u.IntPoint(x - 310, y + 390))
        link(read, key, n, "bActiveValue")
        link(left, "Pose", n, "BlendPose_0")
        link(right, "Pose", n, "BlendPose_1")
        return n

    ground = blend("UseRun", run, walk, -9970, 230)
    loop = blend("UseGroundLoop", ground, idle, -9400, 300)
    link(loop, "Pose", gate, "BlendPose_1")
    _pin(gate, "BlendTime_0").set_pin_value("0.055")
    _pin(gate, "BlendTime_1").set_pin_value("0.16")
    last = node(u.AnimGraphNode_LocalToComponentSpace, -8390, 0)
    link(gate, "Pose", last, "LocalPose")
    prev = "ComponentPose"
    for i, (bone, stiff, damp, limit, alpha) in enumerate(springs()):
        n = node(u.AnimGraphNode_SpringBone, -8050 + 300 * i, 0)
        state = n.get_editor_property("node")
        text = f'(SpringBone=(BoneName="{bone}"),MaxDisplacement={limit},SpringStiffness={stiff},SpringDamping={damp},ErrorResetThresh=45,bLimitDisplacement=True,Alpha={alpha})'
        if not state.import_text(text):
            raise RuntimeError(bone)
        n.set_editor_property("node", state)
        _pin(n, "Alpha").set_pin_value(str(alpha))
        link(last, prev, n, "ComponentPose")
        last = n
        prev = "Pose"
    out = node(u.AnimGraphNode_ComponentToLocalSpace, -4500, 0)
    root.set_node_pos(u.IntPoint(-4100, 0))
    link(last, "Pose", out, "ComponentPose")
    link(out, "Pose", root, "Result")
    BP.compile_blueprint(bp)
    if bp.get_editor_property("status") != u.BlueprintStatus.BS_UP_TO_DATE:
        raise RuntimeError("动画蓝图 " + str(bp.get_editor_property("status")))
    save(bp)
    return bp
