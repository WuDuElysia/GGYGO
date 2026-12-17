"""只切换 Combo 的 2、3、Rush 以及两个技能蓝图的 FX。保留 Rush 两个刀尖通知。"""
import json
from pathlib import Path
import sys
import runpy
import unreal as ue

sys.path.insert(0,str(Path(__file__).resolve().parents[2]))
import wire_pyrios_combo_fx as wf
import wire_pyrios_normal01_fx_window as window
from wire_pyrios_original_attack_nodes import check_rush_notifies, tag

TARGETS = {
    'Combo': [('Normal_01',None),('Normal_02','Rise'),('Normal_03','Crash'),('Rush_01','Rush')],
    'Special_01': [('Special_01','Special'),('ExSpecial_01','ExSpecial')],
    'ExSpecial_01': [('ExSpecial_01','ExSpecial')],
}
ROOT = runpy.run_path(str(Path(__file__).resolve().parents[1] / "asset_set.py"))["FX"] + "/"
ANIM = ue.AnimationLibrary
RUSH = wf.MONTAGE.replace('Normal_01','Rush_01')


def check(ok, why):
    if not ok:
        raise RuntimeError(why)


def disk(package, out):
    file = wf.disk_file(package)
    backup = out/'Backup'/file.name
    check(wf.digest(file)==wf.digest(backup),'已出现新修改，保留 '+package)


def snapshot(bp):
    rows=ue.get_default_object(bp.generated_class()).get_editor_property('combo_steps')
    return dict(steps=[v.export_text() for v in rows],graphs=wf.graph_snapshot(ue,bp))


def protected(m):
    return sorted(e.export_text() for name in ANIM.get_animation_notify_track_names(m)
                  if str(name)!=window.TRACK for e in ANIM.get_animation_notify_events_for_track(m,name))


def verify_rush(m):
    check_rush_notifies(m)
    events=ANIM.get_animation_notify_events_for_track(m,window.TRACK)
    check(len(events)==1,'冲刺的 FX 通知不唯一')
    e=events[0]
    st=e.notify_state_class
    check(isinstance(st,ue.GGYGOAnimNotifyState_GameplayEventWindow)
          and e.get_editor_property('montage_tick_type')==ue.MontageNotifyTickType.QUEUED
          and st.get_editor_property('begin_event_tag').export_text()==tag(wf.BEGIN).export_text()
          and st.get_editor_property('end_event_tag').export_text()==tag(wf.END).export_text()
          and int(st.get_editor_property('notify_state_behavior_flags')) & 1
          and abs(ANIM.get_anim_notify_event_trigger_time(e)-.0001)<.0005
          and abs(ANIM.get_anim_notify_event_duration(e)-.69)<.0005,'冲刺效果起止不符')


def apply(out):
    check(not ue.get_editor_subsystem(ue.UnrealEditorSubsystem).get_game_world(),'PIE 运行中')
    check(wf.dirty(ue)==dict(content=[],maps=[]),'有未保存的工作')
    before=json.loads((out/'before.json').read_text(encoding='utf8'))
    bps={k:ue.load_asset(wf.GA.replace('_Combo','_'+k)) for k in TARGETS}
    m=ue.load_asset(RUSH)
    check_rush_notifies(m)
    original=protected(m)
    check(window.TRACK not in [str(v) for v in ANIM.get_animation_notify_track_names(m)],'Rush 已存在 FX 轨')
    disk(RUSH,out)
    first=ue.get_default_object(bps['Combo'].generated_class()).get_editor_property('combo_steps')[0].fx
    check(first.system.get_path_name()==ROOT+'NS_BlueArc.NS_BlueArc','首刀已更改')
    todo={}
    expected={}
    for key,bindings in TARGETS.items():
        bp=bps[key]
        disk(bp.get_outermost().get_name(),out)
        check(snapshot(bp)==before[key],key+' 的图表或动作已变动')
        rows=list(ue.get_default_object(bp.generated_class()).get_editor_property('combo_steps'))
        check(len(rows)==len(bindings),key+' 段数改变')
        texts=list(before[key]['steps'])
        for i,(name,system) in enumerate(bindings):
            check(rows[i].montage.get_name()=='AM_Pyrios_Attack_'+name,'动作顺序发生改变')
            if not system:
                continue
            obj=ue.load_asset(ROOT+'Set/NS_BlueArc_'+system)
            state=ue.GGYGONiagaraCompileLibrary.read_system_compile_diagnostics(obj)
            check(obj and state.succeeded and 'AggregateStatus=UpToDate' in state.export_text(),'未通过编译 '+system)
            oldfx=rows[i].fx.export_text()
            # 原二刀旧网格有 64 cm 原点补偿，新曲面已在角色 Mesh 空间，不重复下移。
            if name=='Normal_02':
                check('Z=-64.000000' in oldfx,'二刀原偏移已经变化')
                oldfx=oldfx.replace('Z=-64.000000','Z=0.000000')
            if name!='Rush_01':
                check(oldfx.split('BeginEventTag=')[-1]==first.export_text().split('BeginEventTag=')[-1],
                      '挂点、窗口或清理设置已改变 '+name)
            newfx=first.export_text().replace(first.system.get_path_name(),obj.get_path_name())
            texts[i]=wf.replace_step0_fx(texts[i],newfx)
            row=ue.GGYGOComboStep()
            check(row.import_text(texts[i]) and row.export_text()==texts[i] and row.fx.system==obj,'段配置无法往返 '+name)
            check(wf.protect_step0(texts[i])==wf.protect_step0(before[key]['steps'][i]),'FX 外字段变化 '+name)
            rows[i]=row
        todo[key]=rows
        expected[key]=dict(steps=texts,graphs=before[key]['graphs'])
    check(wf.dirty(ue)==dict(content=[],maps=[]),'只读准备阶段出现脏包')
    # 冲刺原来只发刀尖拖尾。使用与普攻一致的 MontageWindow 包住两挥，通知开始时只创建一次系统。
    window._append_window(ue,m,.0001,.6901,(tag(wf.BEGIN),tag(wf.END)),create_track=True)
    verify_rush(m)
    check(protected(m)==original,'冲刺非目标通知有变化')
    for key,bp in bps.items():
        cdo=ue.get_default_object(bp.generated_class())
        bp.modify()
        cdo.modify()
        cdo.set_editor_property('combo_steps',todo[key])
        check(ue.BlueprintEditorLibrary.compile_blueprint(bp) and 'UP_TO_DATE' in str(bp.get_editor_property('status')),
              key+' 编译失败')
    for key,bp in bps.items():
        check(snapshot(bp)==expected[key],key+' 图或非目标字段变化')
    assets=[m,*bps.values()]
    packages=sorted(x.get_outermost().get_name() for x in assets)
    check(wf.dirty(ue)==dict(content=packages,maps=[]),'保存范围异常 '+str(wf.dirty(ue)))
    for package in packages:
        disk(package,out)
    for obj in assets:
        check(ue.EditorAssetLibrary.save_loaded_asset(obj,False),'保存失败 '+obj.get_path_name())
    check(wf.dirty(ue)==dict(content=[],maps=[]),'残留未保存包')
    (out/'after.json').write_text(json.dumps(dict(targets=expected,protected=original),ensure_ascii=False),encoding='utf8')
    return verify(out)


def verify(out):
    data=json.loads((out/'after.json').read_text(encoding='utf8'))
    m=ue.load_asset(RUSH)
    verify_rush(m)
    check(protected(m)==data['protected'],'冲刺非目标通知发生变化')
    for key in TARGETS:
        bp=ue.load_asset(wf.GA.replace('_Combo','_'+key))
        check(snapshot(bp)==data['targets'][key] and 'UP_TO_DATE' in str(bp.get_editor_property('status')),
              key+' 落盘复验失败')
    return list(TARGETS)
