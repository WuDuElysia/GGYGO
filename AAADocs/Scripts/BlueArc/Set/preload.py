"""按实际攻击引用更新玩家已有的输入资源列表。保留非攻击资源顺序和角色图。"""
import json
import re
from pathlib import Path
import runpy
import unreal as ue

wire=runpy.run_path(str(Path(__file__).with_name('wire.py')))
wf=wire['wf']
check=wire['check']
PAWN='/Game/BP/Character/Player/BP_PC_Pyrios'
PROP='AbilityInputRenderSystems'


def player():
    bp=ue.load_asset(PAWN)
    return bp,ue.get_default_object(bp.generated_class())


def paths(cdo):
    return [v.get_path_name() for v in cdo.get_editor_property(PROP)]


def systems():
    resources=[]
    for suffix in wire['TARGETS']:
        bp=ue.load_asset(wf.GA.replace('_Combo','_'+suffix))
        for step in ue.get_default_object(bp.generated_class()).get_editor_property('combo_steps'):
            ns=step.fx.system
            check(ns and ns.get_path_name().startswith(wire['ROOT']) and not step.fx.system_units,'蓝火段配置未生效')
            if ns not in resources:
                resources.append(ns)
    check(len(resources)==6,'六招特效缺失')
    rush=ue.load_asset(wire['RUSH'])
    for e in ue.AnimationLibrary.get_animation_notify_events(rush):
        if isinstance(e.notify_state_class,ue.AnimNotifyState_TimedNiagaraEffect):
            wake=e.notify_state_class.template
            check(wake and wake.get_name()=='NS_GGYGO_RushWake','冲刺拖尾改变')
            if wake not in resources:
                resources.append(wake)
    check(len(resources)==7,'缺少原冲刺刀尖拖尾')
    return resources


def verify(out):
    report=json.loads((out/'preload.json').read_text(encoding='utf8'))
    bp,cdo=player()
    check(paths(cdo)==report['after'] and 'UP_TO_DATE' in str(bp.get_editor_property('status')),'预加载列表读回不符')
    check(all(s.get_path_name() in report['after'] for s in systems()),'正式引用未完整预加载')
    check(wf.graph_snapshot(ue,bp)==report['graphs'],'角色图发生变化')
    return [s.get_name() for s in systems()]


def apply(out):
    wire['verify'](out)
    check(not ue.get_editor_subsystem(ue.UnrealEditorSubsystem).get_game_world(),'PIE 运行中')
    wire['disk'](PAWN,out)
    bp,cdo=player()
    before=paths(cdo)
    graphs=wf.graph_snapshot(ue,bp)
    old=json.loads((out/'before.json').read_text(encoding='utf8'))
    replaced=set()
    for ga in old.values():
        for row in ga['steps']:
            replaced.update(re.findall(r"NiagaraSystem'(/Game/Characters/Player/Pyrios/FX/Skill/NS_[^']+)'",row))
    # 第一刀在上次已切换，旧列表仍登记了当时的效果。
    from_name='NS_Pyrios_Normal01_MainComposition_2a7c90937cab'
    replaced.add('/Game/Characters/Player/Pyrios/FX/Skill/'+from_name+'.'+from_name)
    expected=[s for s in cdo.get_editor_property(PROP) if s.get_path_name() not in replaced]
    for ns in systems():
        if ns not in expected:
            expected.append(ns)
    after=[s.get_path_name() for s in expected]
    check(wf.dirty(ue)==dict(content=[],maps=[]),'有未保存的工作')
    if before!=after:
        bp.modify()
        cdo.modify()
        cdo.set_editor_property(PROP,expected)
        check(ue.BlueprintEditorLibrary.compile_blueprint(bp),'角色蓝图编译失败')
        check(paths(player()[1])==after and wf.graph_snapshot(ue,bp)==graphs,'资源列表或角色图变化异常')
        check('UP_TO_DATE' in str(bp.get_editor_property('status')) and wf.dirty(ue)==dict(content=[PAWN],maps=[]),'编译或脏包范围异常')
        wire['disk'](PAWN,out)
        check(ue.EditorAssetLibrary.save_loaded_asset(bp,False),'角色蓝图保存失败')
    (out/'preload.json').write_text(json.dumps(dict(before=before,after=after,graphs=graphs),ensure_ascii=False),encoding='utf8')
    return verify(out)
