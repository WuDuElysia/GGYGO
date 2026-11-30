"""用 CMC 的水平速度和步态混合值驱动残虹自己的站立、走和跑。"""
from pathlib import Path
import sys
import unreal as u
sys.path.insert(0,str(Path(__file__).parent))
from build_training import asset, finish, BP, _pin, _connect, DEST


def main():
    bp=asset(DEST+"/Animation/ABP_Zankou")
    BP.reparent_blueprint(bp,u.GGYGOAnimInstanceBase.static_class())
    graph=BP.find_graph(bp,"AnimGraph")
    ed=u.BlueprintGraphEditor.get_graph_editor(graph)
    existing=ed.list_all_nodes()
    slot=next(n for n in existing if n.get_class().get_name()=="AnimGraphNode_Slot")
    if any(n.get_class().get_name()=="AnimGraphNode_TwoWayBlend" for n in existing):
        return
    idle=next(n for n in existing if n.get_class().get_name()=="AnimGraphNode_SequencePlayer")
    def place(kind,x,y):
        r=u.GGYGOAnimationGraphEditorLibrary.create_animation_node(bp,graph,u.load_class(None,"/Script/AnimGraph.AnimGraphNode_"+kind),u.Vector2D(x,y))
        if not r.succeeded: raise ValueError(r.error)
        return r.node
    def source(name,x,y):
        n=place("SequencePlayer",x,y)
        v=n.get_editor_property("node")
        v.set_editor_property("sequence",asset(DEST+"/Animation/char_zankou_base_"+name))
        n.set_editor_property("node",v)
        return n
    def wire(a,p,b,q):
        _connect(_pin(a,p),_pin(b,q))
    walk=source("walk",-1500,300)
    run=source("run",-1500,530)
    gait=place("TwoWayBlend",-1050,300)
    ground=place("BlendListByBool",-550,0)
    var=ed.add_get_member_variable_node("AnimationState","/Script/GGYGO.GGYGOAnimInstanceBase")
    var.set_node_pos(u.IntPoint(-1600,820))
    action=next(str(n) for n in ed.list_available_nodes([]) if str(n).rsplit("|",1)[-1]=="BreakGGYGOAnimationStateFrame")
    state=ed.create_node_from_name(action,u.Vector2D(-1320,820),[],None)
    wire(var,"AnimationState",state,"GGYGOAnimationStateFrame")
    # AnimGraph 姿态端口和原生 struct 输出可通过编辑器脚本按 UE 原名关联。
    def out(n):
        return next(p for p in n.list_all_pins() if str(p.get_pin_name()) in ("Pose","AnimationPose","Result") and "OUTPUT" in str(p.get_pin_direction()))
    _connect(out(walk),_pin(gait,"A"))
    _connect(out(run),_pin(gait,"B"))
    wire(state,"WalkRunBlendAlpha",gait,"Alpha")
    is_moving=ed.add_call_function_node("/Script/Engine.KismetMathLibrary.Greater_DoubleDouble")
    is_moving.set_node_pos(u.IntPoint(-830,700))
    wire(state,"HorizontalSpeed",is_moving,"A")
    _pin(is_moving,"B").set_pin_value("0.01")
    wire(is_moving,"ReturnValue",ground,"bActiveValue")
    _connect(out(gait),_pin(ground,"BlendPose_0"))
    _connect(out(idle),_pin(ground,"BlendPose_1"))
    linked=_pin(slot,"Source").list_connected_pins()
    for pin in linked:
        _pin(slot,"Source").break_single_pin_link(pin)
    _connect(out(ground),_pin(slot,"Source"))
    finish(bp)
    u.log("ZANKOU_GROUND Native speed and gait -> walk/run/idle -> DefaultSlot")


if __name__=="__main__":
    main()
