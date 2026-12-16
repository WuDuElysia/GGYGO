"""仪玄可视动画图。正式主网格拥有玩法，外观在原待机与动作重定向间切换。"""

import unreal as u
from pose import BP, DIR, create
from source_assets import IDLE, load, save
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
    vel = call("Actor.GetVelocity", -700, 470)
    size = call("KismetMathLibrary.VSize", -450, 470)
    moving = call("KismetMathLibrary.Greater_DoubleDouble", -180, 470)
    gate = call("KismetMathLibrary.BooleanOR", 120, 300)
    write = place(ed.add_set_member_variable_node(var, ""), 410, 0)
    link(ev, "then", cast, "execute")
    link(owner, "ReturnValue", cast, "Object")
    link(cast, "then", write, "execute")
    link(cast, actor, mesh, "self")
    link(mesh, "Mesh", anim, "self")
    link(anim, "ReturnValue", active, "self")
    link(cast, actor, vel, "self")
    link(vel, "ReturnValue", size, "A")
    link(size, "ReturnValue", moving, "A")
    _pin(moving, "B").set_pin_value("0.5")
    link(moving, "ReturnValue", gate, "B")
    link(active, "ReturnValue", gate, "A")
    link(gate, "ReturnValue", write, var)
    # 以下查询只用于表现。取原小腿骨的测区，避免形变位移反馈到下帧的测区。
    previous = write
    skin = call("AnimInstance.GetOwningComponent", 630, 770)
    for index, side in enumerate("LR"):
        member = "CalfContact" + side
        if not ed.add_member_variable(member, BP.get_struct_type(u.Vector.static_struct())):
            probe = ed.add_get_member_variable_node(member, "")
            if not probe:
                raise ValueError(member)
            ed.remove_nodes([probe])
        x = 990 + 3650 * index
        bone = call("SceneComponent.GetSocketTransform", x, 400)
        link(skin, "ReturnValue", bone, "self")
        _pin(bone, "InSocketName").set_pin_value("Bip001-" + side + "-Calf")
        point = call("KismetMathLibrary.TransformLocation", x + 315, 400)
        link(bone, "ReturnValue", point, "T")
        _pin(point, "Location").set_pin_value("13,0,0")
        trace = call("KismetSystemLibrary.SphereTraceSingle", x + 660, 0)
        link(previous, "then", trace, "execute")
        for pin in ("Start", "End"):
            link(point, "ReturnValue", trace, pin)
        _pin(trace, "Radius").set_pin_value("6.4")
        _pin(trace, "bIgnoreSelf").set_pin_value("true")
        hit = call("GameplayStatics.BreakHitResult", x + 1030, 440)
        link(trace, "OutHit", hit, "Hit")
        # 仅使用碰撞面与测点之间的距离。无命中时安全回落到无碰撞的显示组件。
        select = ed.create_node_from_name(
            next(k for k in ed.list_available_nodes([]) if str(k).endswith("|Select")),
            u.Vector2D(x + 1350, 1010),
            [],
            None,
        )
        link(hit, "HitComponent", select, "Option 1")
        link(skin, "ReturnValue", select, "Option 0")
        link(trace, "ReturnValue", select, "Index")
        closest = call("PrimitiveComponent.GetClosestPointOnCollision", x + 1640, 1030)
        link(select, "ReturnValue", closest, "self")
        link(point, "ReturnValue", closest, "Point")
        link(hit, "HitBoneName", closest, "BoneName")
        depth = call("KismetMathLibrary.MapRangeClamped", x + 2040, 950)
        link(closest, "ReturnValue", depth, "Value")
        for pin, val in [("InRangeA", "6.4"), ("InRangeB", "4.7"), ("OutRangeA", "0"), ("OutRangeB", "2.8")]:
            _pin(depth, pin).set_pin_value(val)
        pressure = call("KismetMathLibrary.Multiply_VectorVector", x + 1440, 490)
        link(hit, "Normal", pressure, "A")
        _pin(pressure, "B").set_pin_value("2.8,2.8,2.8")
        local = call("KismetMathLibrary.InverseTransformDirection", x + 1770, 495)
        world = call("SceneComponent.K2_GetComponentToWorld", x + 1400, 850)
        link(skin, "ReturnValue", world, "self")
        link(world, "ReturnValue", local, "T")
        link(pressure, "ReturnValue", local, "Direction")
        pick = call("KismetMathLibrary.SelectVector", x + 2120, 420)
        link(trace, "ReturnValue", pick, "bPickA")
        limit = call("KismetMathLibrary.Vector_ClampSizeMax", x + 2350, 820)
        link(local, "ReturnValue", limit, "A")
        link(depth, "ReturnValue", limit, "Max")
        link(limit, "ReturnValue", pick, "A")
        ease = call("KismetMathLibrary.VInterpTo", x + 2530, 400)
        old = place(ed.add_get_member_variable_node(member, ""), x + 2080, 760)
        link(old, member, ease, "Current")
        link(pick, "ReturnValue", ease, "Target")
        link(ev, "DeltaTimeX", ease, "DeltaTime")
        _pin(ease, "InterpSpeed").set_pin_value("21")
        previous = place(ed.add_set_member_variable_node(member, ""), x + 3010, 0)
        link(trace, "then", previous, "execute")
        link(ease, "ReturnValue", previous, member)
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
    # 厘米。限位与阻尼是项目调节值，均可在 AnimGraph 中修改。
    for side in "LR":
        for tag in ("Thigh_Shake", "RouTui"):
            yield "Skn_" + side + "_" + tag, 165.0, 15.0, 2.35, 0.84
        yield "Skn_" + side + "_Calf_Shake", 310.0, 25.0, 1.1, 0.65
        yield "Skn_" + side + "_Chest", 245.0, 20.0, 1.35, 0.73
        for n in range(1, 5):
            yield "Skn_" + side + "_Pelvis_0" + str(n), 205.0, 18.0, 1.55, 0.62
    for name in ("B_HairA", "B_HairB"):
        for n in (3, 5):
            yield "Ctr_" + name + "_0" + str(n), 148.0, 15.0, 3.1, 0.72
    for tag in ("L_JacA", "R_JacA", "L_JacB", "R_JacB", "M_Jac"):
        yield "Ctr_" + tag + "_02", 158.0, 16.0, 2.8, 0.70


def build(target, rt):
    f = u.AnimBlueprintFactory()
    f.set_editor_property("target_skeleton", target.skeleton)
    f.set_editor_property("parent_class", u.AnimInstance.static_class())
    bp = create("ABP_YiXuan", u.AnimBlueprint, f)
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

    idle = node(u.AnimGraphNode_SequencePlayer, -9270, 280)
    configure(idle, sequence=load(DIR + "/" + IDLE))
    ret = node(u.AnimGraphNode_RetargetPoseFromMesh, -9300, 0)
    configure(ret, ik_retargeter_asset=rt, retarget_from=u.RetargetSourceMode.PARENT_SKELETAL_MESH_COMPONENT)
    gate = node(u.AnimGraphNode_BlendListByBool, -8760, 0)
    read = ed.add_get_member_variable_node(var, "")
    read.set_node_pos(u.IntPoint(-9170, 540))
    link(read, var, gate, "bActiveValue")
    link(ret, "Pose", gate, "BlendPose_0")
    link(idle, "Pose", gate, "BlendPose_1")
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
    for i, side in enumerate("LR"):
        n = node(u.AnimGraphNode_ModifyBone, -460 + 380 * i, 0)
        state = n.get_editor_property("node")
        text = f'(BoneToModify=(BoneName="Skn_{side}_Calf_Shake"),TranslationMode=BMM_Additive,TranslationSpace=BCS_ComponentSpace)'
        if not state.import_text(text):
            raise RuntimeError(text)
        n.set_editor_property("node", state)
        member = "CalfContact" + side
        read = ed.add_get_member_variable_node(member, "")
        read.set_node_pos(u.IntPoint(-520 + 380 * i, 390))
        link(read, member, n, "Translation")
        link(last, prev, n, "ComponentPose")
        last = n
        prev = "Pose"
    out = node(u.AnimGraphNode_ComponentToLocalSpace, 350, 0)
    root.set_node_pos(u.IntPoint(760, 0))
    link(last, "Pose", out, "ComponentPose")
    link(out, "Pose", root, "Result")
    BP.compile_blueprint(bp)
    if bp.get_editor_property("status") != u.BlueprintStatus.BS_UP_TO_DATE:
        raise RuntimeError("动画蓝图 " + str(bp.get_editor_property("status")))
    save(bp)
    return bp
