"""在角色现有移动更新回调读取 TurnBack 实际姿态时间，按越过的接地帧播放跑步声。"""
import struct

import unreal as ue
from wire_pyrios_turnback_audio import BP, CHARACTER, MARKER, connect, pin, require

ANIM = "/Script/GGYGO.GGYGOAnimInstanceBase"
VIEW = "/Script/GGYGO.GGYGOAnimationMotionPoseView"
MATH = "/Script/Engine.KismetMathLibrary"
SYSTEM = "/Script/Engine.KismetSystemLibrary"
TURN = "/Game/Characters/Player/Pyrios/Animation/Movement/Avatar_Male_Size03_Pyrois_Ani_TurnBack"
CUE = "/Game/Characters/Player/Pyrios/Audio/Run_Loop/SC_Pyrios_Footstep_Run"
CONTACTS = ((92, "L"), (104, "R"), (116, "L"), (128, "R"), (140, "L"))
PREVIOUS = "PreviousTurnBackFootstepPose"
OBSERVE = "UpdateTurnBackFootsteps"
EMIT = "PlayTurnBackFootstepIfCrossed"


def only(items, name):
    values = list(items)
    require(len(values) == 1, name + " 不唯一或缺失")
    return values[0]


def frame_seconds(frame):
    # 姿态端点为原生 float，避免双精度常量使恰好落在接地帧的事件延后。
    return struct.unpack("f", struct.pack("f", frame / 60.0))[0]


class Graph:
    def __init__(self, blueprint, graph):
        self.blueprint = blueprint
        self.editor = ue.BlueprintGraphEditor.get_graph_editor(graph)
        self.count = 0

    def place(self, node):
        require(node is not None, "蓝图节点创建失败")
        x, y = divmod(self.count, 5)
        node.set_node_pos(ue.IntPoint(y * 520, x * 520))
        self.count += 1
        return node

    def call(self, cls, member, *, target=None, **values):
        node = self.place(self.editor.add_call_function_node(cls + "." + member))
        if target is not None:
            connect(target, pin(node, "self"))
        for key, value in values.items():
            self.bind(node, key, value)
        return node

    def action(self, name):
        choices = (str(a) for a in self.editor.list_available_nodes([]))
        action = only((a for a in choices if a.rsplit("|", 1)[-1] == name), name)
        return self.place(self.editor.create_node_from_name(action, ue.Vector2D(0, 0), [], None))

    def branch(self, flow, condition):
        node = self.place(self.editor.add_branch_node())
        connect(flow, pin(node, "execute"))
        connect(condition, pin(node, "Condition"))
        return node

    def member(self, name, cls=""):
        return pin(self.place(self.editor.add_get_member_variable_node(name, cls)), name)

    def entry(self):
        return only((n for n in self.editor.list_all_nodes() if n.get_class().get_name() == "K2Node_FunctionEntry"), "函数入口")

    @staticmethod
    def bind(node, key, value):
        if isinstance(value, str):
            require(pin(node, key).set_pin_value(value), "设置常量失败 " + key)
        else:
            connect(value, pin(node, key))


def author_emit(g, cue):
    entry = g.entry()
    crossed = g.call(MATH, "InRange_FloatFloat", Value=pin(entry, "ContactSeconds"),
                     Min=pin(entry, "PreviousSeconds"), Max=pin(entry, "CurrentSeconds"),
                     InclusiveMin="false", InclusiveMax="true")
    active = g.branch(pin(entry, "then"), pin(crossed, "ReturnValue"))
    play = g.call("/Script/Engine.GameplayStatics", "SpawnSoundAttached", Sound=cue.get_path_name(),
                  AttachToComponent=g.member("Mesh", CHARACTER), AttachPointName=pin(entry, "Bone"),
                  bStopWhenAttachedToDestroyed="true", bAutoDestroy="true")
    connect(pin(active, "then"), pin(play, "execute"))


def author_observer(g, sequence):
    entry = g.entry()
    component = g.member("Mesh", CHARACTER)
    anim = g.call("/Script/Engine.SkeletalMeshComponent", "GetAnimInstance", target=component)
    cast = g.action("CastToGGYGOAnimInstanceBase")
    connect(pin(anim, "ReturnValue"), pin(cast, "Object"))
    instance = only((p for p in cast.list_all_pins() if str(p.get_pin_name()).startswith("As")), "动画实例")
    require(instance.get_pin_type().export_text() == ue.BlueprintEditorLibrary.get_object_reference_type(
        ue.load_class(None, ANIM)).export_text(), "Cast 的目标类型不符")
    has_instance = g.call(SYSTEM, "IsValid", Object=instance)
    flow = pin(entry, "then")
    if any(str(p.get_pin_name()) == "execute" for p in cast.list_all_pins()):
        connect(flow, pin(cast, "execute"))
        flow = pin(cast, "then")
    flow = pin(g.branch(flow, pin(has_instance, "ReturnValue")), "then")
    view = pin(g.call(ANIM, "QueryMotionPose", target=instance, MotionType="TurnBack"), "ReturnValue")
    previous = g.member(PREVIOUS)
    struct_name = VIEW.rsplit(".", 1)[-1]

    def read_view(value):
        node = g.action("Break" + struct_name)
        connect(value, pin(node, struct_name))
        return node

    current, old = read_view(view), read_view(previous)
    has_pose = g.branch(flow, pin(current, "bHasPose"))
    correct_clip = g.call(MATH, "EqualEqual_ObjectObject", A=pin(current, "Sequence"), B=sequence.get_path_name())
    matching = g.branch(pin(has_pose, "then"), pin(correct_clip, "ReturnValue"))
    same = g.call(ANIM, "AreMotionPoseSourcesEqual", A=view, B=previous)
    source = g.branch(pin(matching, "then"), pin(same, "ReturnValue"))
    prior, now = pin(old, "SequenceSeconds"), pin(current, "SequenceSeconds")
    # 相同、回跳或保留姿态不移动已处理的高水位，避免网络重复记录重播。
    advanced = g.call(MATH, "InRange_FloatFloat", Value=now, Min=prior,
                      Max=format(sequence.get_play_length(), ".9g"), InclusiveMin="false", InclusiveMax="true")
    flow = pin(g.branch(pin(source, "then"), pin(advanced, "ReturnValue")), "then")
    for frame, side in CONTACTS:
        emit = g.call(g.blueprint.generated_class().get_path_name(), EMIT,
                      PreviousSeconds=prior, CurrentSeconds=now,
                      ContactSeconds=str(frame_seconds(frame)), Bone="Bip001-" + side + "-Foot")
        connect(flow, pin(emit, "execute"))
        flow = pin(emit, "then")
    save = g.place(g.editor.add_set_member_variable_node(PREVIOUS, ""))
    connect(view, pin(save, PREVIOUS))
    acquire = g.branch(pin(source, "else"), pin(current, "bCanEnter"))
    connect(pin(acquire, "then"), pin(save, "execute"))
    connect(flow, pin(save, "execute"))


def apply():
    """显式调用时制作并编译 BP_PC_Pyrios。须在统筹已排期的独立编辑器中执行。"""
    library = ue.BlueprintEditorLibrary
    blueprint, sequence, cue = map(ue.load_asset, (BP, TURN, CUE))
    require(isinstance(blueprint, ue.Blueprint) and isinstance(sequence, ue.AnimSequence)
            and isinstance(cue, ue.SoundCue), "缺少角色、TurnBack 或跑步声音")
    require(not ue.EditorLevelLibrary.get_pie_worlds(True), "PIE 中不能制作角色蓝图")
    dirty = ue.EditorLoadingAndSavingUtils.get_dirty_content_packages()
    require(blueprint.get_outermost() not in dirty, "角色已包含未保存改动")
    require(all(abs(ue.AnimationLibrary.get_time_at_frame(sequence, frame) - frame_seconds(frame)) < 0.00001
                for frame, _ in CONTACTS) and frame_seconds(CONTACTS[-1][0]) < sequence.get_play_length(),
            "TurnBack 帧率或长度有变化，须复核落脚")
    events = ue.AnimationLibrary.get_animation_notify_events(sequence)
    require(not any(isinstance(e.notify, ue.AnimNotify_PlaySound) for e in events), "TurnBack 已有声音通知，须复核播放归属")
    event = library.find_event_graph(blueprint)
    event_editor = ue.BlueprintGraphEditor.get_graph_editor(event)
    expected = MARKER + ": 原生移动完成后只读观察转身相位"
    nodes = []
    for node in event_editor.list_all_nodes():
        comment = ue.GGYGOAnimationGraphEditorLibrary.read_blueprint_node_comment(blueprint, node)
        require(comment.succeeded, "读取原入场衣甲声节点失败")
        if str(comment.comment) == expected:
            nodes.append(node)
    delegate = only(nodes, "原 MovementUpdated 回调")
    then = pin(delegate, "then")
    existing = only(then.list_connected_pins(), "原衣甲声后继")
    original = existing.get_owning_node()
    comment = ue.GGYGOAnimationGraphEditorLibrary.read_blueprint_node_comment(blueprint, original)
    require(comment.succeeded and str(comment.comment) == MARKER + ": Turning 入场播放", "原衣甲声连接有变化")
    for name in (OBSERVE, EMIT):
        require(library.find_graph(blueprint, name) is None, "同名图已存在 " + name)
    view = ue.load_object(None, VIEW)
    require(view is not None, "缺正式姿态结构")
    require(event_editor.add_member_variable(PREVIOUS, library.get_struct_type(view), ""), "不能创建上一姿态")
    graphs = {}
    for name in (EMIT, OBSERVE):
        graph = library.add_function_graph(blueprint, name)
        author = Graph(blueprint, graph)
        author.editor.set_function_is_private()
        graphs[name] = graph
        if name == EMIT:
            for parameter, kind in (("PreviousSeconds", "real"), ("CurrentSeconds", "real"),
                                    ("ContactSeconds", "real"), ("Bone", "name")):
                p = author.editor.add_graph_input_parameter(parameter, library.get_basic_type_by_name(kind), "")
                require(str(p.get_pin_name()) == parameter, "签名创建失败 " + parameter)
    require(library.compile_blueprint(blueprint), "脚步函数签名编译失败")
    author_emit(Graph(blueprint, graphs[EMIT]), cue)
    author_observer(Graph(blueprint, graphs[OBSERVE]), sequence)
    # 编译签名后重新取得原引脚，避免重建节点后使用旧引用。
    then, existing = pin(delegate, "then"), pin(original, "execute")
    links = list(then.list_connected_pins())
    require(len(links) == 1 and links[0].is_same_native_pin(existing), "原衣甲声执行链有变化")
    call = event_editor.add_call_function_node(blueprint.generated_class().get_path_name() + "." + OBSERVE)
    require(call is not None, "角色无法调用落脚函数")
    pos = delegate.get_node_pos()
    call.set_node_pos(ue.IntPoint(pos.x + 240, pos.y - 240))
    then.break_single_pin_link(existing)
    connect(then, pin(call, "execute"))
    connect(pin(call, "then"), existing)
    require(library.compile_blueprint(blueprint), "角色脚步图编译失败")
    require(ue.EditorAssetLibrary.save_loaded_asset(blueprint, False), "角色脚步图保存失败")
