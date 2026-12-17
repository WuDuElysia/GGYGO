"""只切换第一步 Niagara 和配套场设置。蓝火不向旧的扭曲场输出。"""
import json
import sys
from pathlib import Path
import runpy
import unreal as ue

sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
import wire_pyrios_combo_fx as wf

SYSTEM = runpy.run_path(str(Path(__file__).resolve().parent / "asset_set.py"))["FX"] + "/NS_BlueArc"
PRIOR='/Game/Characters/Player/Pyrios/FX/Skill/NS_Pyrios_Normal01_MainComposition_2a7c90937cab'


def wire(out):
    def check(value,reason):
        if not value:
            raise RuntimeError(reason)

    def snapshot():
        cdo=ue.get_default_object(bp.generated_class())
        steps=list(cdo.get_editor_property('combo_steps'))
        return dict(steps=[s.export_text() for s in steps],graphs=wf.graph_snapshot(ue,bp))

    def clean():
        return wf.dirty(ue)==dict(content=[],maps=[])

    bp=ue.load_asset(wf.GA)
    system=ue.load_asset(SYSTEM)
    check(system and clean() and not ue.get_editor_subsystem(ue.UnrealEditorSubsystem).get_game_world(),'需要空闲且无未保存工作的编辑器')
    status=ue.GGYGONiagaraCompileLibrary.read_system_compile_diagnostics(system)
    check(status.succeeded and 'AggregateStatus=UpToDate' in status.export_text()
          and 'bHasErrors=False' in status.export_text(),'蓝火编译状态不符')
    cdo=ue.get_default_object(bp.generated_class())
    steps=list(cdo.get_editor_property('combo_steps'))
    check(len(steps)==4 and steps[0].montage==ue.load_asset(wf.MONTAGE),'当前首刀不符')
    if steps[0].fx.system==system:
        check(steps[0].fx.field_settings.export_text()==ue.GGYGOComboStepFX().field_settings.export_text(),'蓝火不应保留旧场')
        return '已接入'
    before=snapshot()
    check(steps[0].fx.system==ue.load_asset(PRIOR),'首刀来源已变')
    digest=wf.digest(wf.disk_file(wf.GA))
    check(wf.digest(out/'Backup/GA_Pyrios_Attack_Combo.uasset')==digest,'磁盘包与备份不一致')
    check(before['steps']==json.loads((out/'before.json').read_text(encoding='utf8')),'首刀基线变化')
    old=steps[0].fx
    edited=old.export_text().replace(old.system.get_path_name(),system.get_path_name()).replace(
        old.field_settings.export_text(),ue.GGYGOComboStepFX().field_settings.export_text())
    target=ue.GGYGOComboStepFX()
    check(target.import_text(edited) and target.export_text()==edited and target.system==system,'首刀 FX 序列化不一致')
    expected=list(before['steps'])
    expected[0]=wf.replace_step0_fx(expected[0],target.export_text())
    check(wf.protect_step0(expected[0])==wf.protect_step0(before['steps'][0]),'存在首刀 FX 之外的差异')
    new=ue.GGYGOComboStep()
    check(new.import_text(expected[0]) and new.export_text()==expected[0],'预写校验不通过')
    steps[0]=new
    bp.modify()
    cdo.modify()
    cdo.set_editor_property('combo_steps',steps)
    check(ue.BlueprintEditorLibrary.compile_blueprint(bp) and 'UP_TO_DATE' in str(bp.get_editor_property('status')),'GA 编译失败')
    check(snapshot()==dict(steps=expected,graphs=before['graphs']),'GA 其它配置或图表有变化')
    check(wf.dirty(ue)==dict(content=[wf.GA],maps=[]),'脏包范围异常')
    check(wf.digest(wf.disk_file(wf.GA))==digest,'保存前外部修改')
    check(ue.EditorAssetLibrary.save_loaded_asset(bp,False),'首刀蓝图保存失败')
    check(clean() and snapshot()==dict(steps=expected,graphs=before['graphs']),'保存后复验失败')
    (out/'after.json').write_text(json.dumps(expected,ensure_ascii=False),encoding='utf8')
    (out/'verification.json').write_text(json.dumps(dict(before=digest,after=wf.digest(wf.disk_file(wf.GA)),
        compile=status.export_text(),graph_count=len(before['graphs']),unchanged_steps=[1,2,3]),indent=2),encoding='utf8')
    return target.system.get_path_name()
