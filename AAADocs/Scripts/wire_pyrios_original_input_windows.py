"""把原控制器已有生产输入的跨能力窗口写入角色 GA。由同一 UE 制作批次调用。"""
import unreal as ue
from wire_pyrios_original_attack_nodes import BASE, ATTACK, MOVE, ANIM, BP, require, tag


def row(montage,section,start=0,stop=None,step=-1,blend=.1):
    value = ue.GGYGOMontageInputTransition()
    end = -1. if stop is None else stop/60.
    require(value.import_text(f'(SourceMontage="{montage.get_path_name()}",SourceSection="{section}",'
                              f'StartSeconds={start/60.},EndSeconds={end},EntryStep={step},BlendSeconds={blend})')
            and value.get_editor_property("source_montage") == montage, "输入许可导入失败 " + montage.get_name())
    return value


def with_blends(source, main, movement, continuation=""):
    # EditDefaultsOnly 的成员不能在独立实例逐个 set_editor_property。只导入目标字段，保留段内其它配置。
    step = source.copy()
    for name in ("main_continuation","end_continuation","main_movement_exit","end_movement_exit"):
        require(source.get_editor_property(name+"_blend_seconds") == -1., "已有段混合配置 " + name)
    require(step.import_text(f'(MainContinuationBlendSeconds={main},EndContinuationBlendSeconds=0.1,'
                             f'MainMovementExitBlendSeconds={movement},EndMovementExitBlendSeconds=0.2{continuation})'),
            "动作段输入配置导入失败")
    return step


def manual_combo_windows(normal):
    return {m:frame/60. for m,frame in zip(normal,(18,20,70,35))}


def manual_special_window(special):
    return {special:40/60.}


def front_run_settings(front):
    return {"run_transition_blend_seconds": {front:.2}, "run_loop_entry_seconds": {front:5/60.}}


def input_routes(normal, special, front, back, switch_in):
    normal_routes=[row(switch_in,"Default",6,step=0)]
    skill_routes=[row(switch_in,"Default",6)]
    dodge_routes=[row(switch_in,"Default",6)]
    for m,end in ((front,24),(back,38)):
        normal_routes.extend((row(m,"Default",4,end,3),row(m,"Default",end,step=0)))
        skill_routes.append(row(m,"Default"))
    for m,frame in zip(normal,(18,20,70,35)):
        skill_routes.extend((row(m,"Main",frame),row(m,"End")))
        dodge_routes.extend((row(m,"Main"),row(m,"End")))
    normal_routes.extend((row(special,"Main",40,step=2),row(special,"End",step=0)))
    dodge_routes.extend((row(special,"Main"),row(special,"End")))
    return normal_routes,skill_routes,dodge_routes


def check_points(montage, expected):
    facts = ue.GGYGOLinearMontageAuthorLibrary.read_montage_timeline_facts(montage)
    require(facts.succeeded, str(facts.error))
    missing = []
    for name, frame in expected:
        points = [n for n in facts.notifies if str(n.stock_notify_name) == name]
        if not points:
            missing.append((name, frame))
        else:
            require(len(points) == 1 and not points[0].state_class and abs(points[0].time-frame/60.) < .000001,
                    "已有通知冲突 " + montage.get_name() + " " + name)
    return missing


def apply():
    from wire_pyrios_gameplay_branches import combo_montages, check_rush_notifies, front_config, movement_point, BACK
    from wire_pyrios_special_key import idle, writable
    idle()
    load=ue.load_asset
    combo=load(BASE+"Abilities/GA_Pyrios_Attack_Combo")
    skill=load(BASE+"Abilities/GA_Pyrios_Attack_Special_01")
    sprint=load(BASE+"Abilities/GA_Pyrios_Sprint")
    defaults=[ue.get_default_object(bp.generated_class()) for bp in (combo,skill,sprint)]
    normal=combo_montages(combo)
    check_rush_notifies(normal[3])
    skill_steps=defaults[1].get_editor_property("combo_steps")
    require(len(skill_steps) in (1, 2), "特殊技段数冲突")
    if len(skill_steps)==2:
        require(skill_steps[1].get_editor_property("montage")==load(BASE+"Animation/Attack/AM_Pyrios_Attack_ExSpecial_01"),
                "未知的特殊技第二段，保留原设置")
    special=skill_steps[0].get_editor_property("montage")
    require(special and special == load(BASE+"Animation/Attack/AM_Pyrios_Attack_Special_01"), "特殊技片段冲突")
    front, continuous = front_config(sprint)
    back = movement_point(sprint, BACK, "EvadeBackMove", 38/60.)
    require(continuous == [back], "先完成方向闪避配置")
    switch_in = require(load(BASE+"Animation/Movement/AM_Pyrios_SwitchIn_Normal"),"先制作普通切入")
    for obj in (combo,skill,sprint,special,front):
        writable(obj)
    additions = [(front,"OriginalMove",check_points(front,[("EvadeFrontMove",24)])),
                 (special,"OriginalAttack",check_points(special,[(ATTACK,40),(MOVE,50)]))]
    # 该入口只补缺失的整套跨动作许可。已经制作或有局部定制时不重写。
    sources=set(normal+[special,front,back,switch_in])
    wanted = input_routes(normal,special,front,back,switch_in)
    existing = [[r.export_text() for r in d.get_editor_property("montage_input_transitions")
                 if r.get_editor_property("source_montage") in sources] for d in defaults]
    if any(existing):
        require(existing == [[r.export_text() for r in group] for group in wanted]
                and not any(missing for _,_,missing in additions), "已有跨动作许可或通知冲突，保留现有接线")
        return "已有相同的跨动作许可和输入通知，未写包"
    require(len(skill_steps)==1, "保留已接入资源选择的多段特殊技，请核对缺失的原输入窗口")
    for d in defaults:
        require(not d.get_editor_property("locomotion_entry_blend_seconds"), "已有移动混合设置，保留原值")
    for field in ("later_movement_input_notifies","repeat_input_times","movement_exit_blend_seconds"):
        require(not defaults[2].get_editor_property(field), "已有闪避设置 " + field)
    for d, windows in zip(defaults,(manual_combo_windows(normal),manual_special_window(special))):
        current=dict(d.get_editor_property("manual_switch_start_seconds"))
        require(all(m in windows and abs(windows[m]-v)<.000001 for m,v in current.items()), "已有换人许可冲突")
    combo_rows = [with_blends(step, blend, .25 if step.get_editor_property("montage")==normal[3] else .2)
                  for step, blend in zip(defaults[0].get_editor_property("combo_steps"),(.05,.05,.1,.05))]
    original = defaults[1].get_editor_property("combo_steps")[0]
    require(original.get_editor_property("next_step_index") == -1 and all(
            original.get_editor_property(prop+"_mode")==ue.GGYGOActionInterruptionMode.DISABLED
            for prop in ("interruption","movement_interruption")), "已有特殊技接续设置")
    rows = [with_blends(original, .1, .2, ',NextStepIndex=0,InterruptionMode=AuthoredNotify,'
                        f'InterruptionNotifyName="{ATTACK}",MovementInterruptionMode=AuthoredNotify,'
                        f'MovementInterruptionNotifyName="{MOVE}"')]
    motion = ue.GGYGOLocomotionMotionType
    locomotion = {kind:.1 for kind in (motion.NONE,motion.WALK_START,motion.WALK_RUN,motion.START_STOP,motion.WALK_STOP,motion.RUN_STOP,motion.TURN_BACK)}
    for cdo in defaults:
        entries = dict(locomotion)
        if cdo == defaults[0]:
            entries[motion.NONE] = .01
        cdo.set_editor_property("locomotion_entry_blend_seconds", entries)
    switch_starts = (manual_combo_windows(normal), manual_special_window(special))
    for index, values in enumerate(switch_starts):
        defaults[index].set_editor_property("manual_switch_start_seconds", values)
    defaults[0].set_editor_property("combo_steps", combo_rows)
    defaults[2].set_editor_property("repeat_blend_seconds", .1)
    for field, setting in front_run_settings(front).items():
        defaults[2].set_editor_property(field, setting)
    defaults[2].set_editor_property("movement_exit_blend_seconds",{front:.1,back:.2})
    defaults[2].set_editor_property("group_tag",tag("AbilityGroup.Dodge"))
    defaults[2].set_editor_property("self_policy",ue.GGYGOAbilitySelfPolicy.COEXIST)
    defaults[2].set_editor_property("evaluate_transition_at_movement_point",False)
    defaults[2].set_editor_property("movement_input_montages",[back])
    defaults[2].set_editor_property("later_movement_input_notifies",{front:"EvadeFrontMove"})
    defaults[2].set_editor_property("repeat_input_times",{front:24/60.,back:28/60.})
    # 同一 E 的真实 Continue 在第 40 帧后重起普通特殊技；A 在上面的独立输入路由中接三刀。
    for montage, track, missing in additions:
        for name, frame in missing:
            if track not in map(str,ANIM.get_animation_notify_track_names(montage)):
                ANIM.add_animation_notify_track(montage,track)
            point=require(ANIM.add_animation_notify_event(montage,track,frame/60.,ue.AnimNotify_PlayMontageNotify),name)
            point.set_editor_property("notify_name",name)
        require(not check_points(montage, missing), "通知追加失败 " + montage.get_name())
    defaults[1].set_editor_property("combo_steps",rows)
    # 沿用各输入自身的 GAS 组；跨组的已许可窗口到达才归还原动作。
    defaults[1].set_editor_property("group_tag",tag("AbilityGroup.Skill"))
    defaults[1].set_editor_property("self_policy",ue.GGYGOAbilitySelfPolicy.COEXIST)
    blocked=defaults[1].get_editor_property("activation_blocked_tags")
    remaining=[t for t in blocked.get_editor_property("gameplay_tags") if t.export_text()!=tag("State.Attacking").export_text()]
    updated=ue.GameplayTagContainer()
    require(updated.import_text("(GameplayTags=("+",".join(t.export_text() for t in remaining)+"))"),
            "重建普通特殊技的其它阻断标签失败")
    defaults[1].set_editor_property("activation_blocked_tags",updated)
    for bp,cdo,routes in zip((combo,skill,sprint),defaults,wanted):
        retained=[r for r in cdo.get_editor_property("montage_input_transitions") if r.get_editor_property("source_montage") not in sources]
        routes = routes + retained
        cdo.set_editor_property("montage_input_transitions",routes)
        BP.compile_blueprint(bp)
        require(bp.get_editor_property("status")==ue.BlueprintStatus.BS_UP_TO_DATE,"动作窗口编译失败 "+bp.get_name())
        actual=ue.get_default_object(bp.generated_class()).get_editor_property("montage_input_transitions")
        require([r.export_text() for r in actual]==[r.export_text() for r in routes],"窗口读回不一致")
    for bp, expected, steps in zip((combo,skill),switch_starts,(combo_rows,rows)):
        saved_steps=ue.get_default_object(bp.generated_class()).get_editor_property("combo_steps")
        require([s.export_text() for s in saved_steps]==[s.export_text() for s in steps], "段配置读回不一致")
        actual = ue.get_default_object(bp.generated_class()).get_editor_property("manual_switch_start_seconds")
        require(len(actual) == len(expected) and all(m in actual and abs(actual[m]-v) < .000001
                for m,v in expected.items()), "换出门槛读回不符 " + bp.get_name())
    idle()
    for asset in [m for m,_,missing in additions if missing]+[combo,skill,sprint]:
        require(ue.EditorAssetLibrary.save_loaded_asset(asset,False),"保存失败 "+asset.get_name())
    return "已保存普攻、普通特殊技与闪避的跨动作许可"


def apply_additional_windows():
    require(not ue.EditorLevelLibrary.get_pie_worlds(True),"请在 PIE 退出后制作")
    skill=require(ue.load_asset(BASE+"Abilities/GA_Pyrios_Attack_Special_01"), "缺正式技能")
    require(len(ue.get_default_object(skill.generated_class()).get_editor_property("combo_steps")) == 1,
            "正式 E 已是多段，旧制作不能替换其跨动作许可。请使用 combat_resources")
    from wire_pyrios_enhanced_combo import point
    from wire_pyrios_source_attack_poses import read_original_states
    assets=ue.EditorAssetLibrary
    states={s["key"]:s for s in read_original_states().values()}
    ex_bp=require(ue.load_asset(BASE+"Abilities/GA_Pyrios_Attack_ExSpecial_01"),"缺少已有强化特殊技")
    ex=ue.get_default_object(ex_bp.generated_class())
    ex_rows=list(ex.get_editor_property("combo_steps"))
    require(len(ex_rows)==1,"强化特殊技原段配置有冲突")
    ex_montage=ex_rows[0].get_editor_property("montage")
    dirty=ue.EditorLoadingAndSavingUtils.get_dirty_content_packages()
    require(all(x.get_outermost() not in dirty for x in (ex_montage,ex_bp)), "特殊／强化包有未保存修改")
    point(ex_montage,MOVE,140,True)  # Main 的移动门槛 200 晚于退出 140；End 的移动边无条件。
    ex_rows[0].set_editor_property("movement_interruption_mode",ue.GGYGOActionInterruptionMode.AUTHORED_NOTIFY)
    ex_rows[0].set_editor_property("movement_interruption_notify_name",MOVE)
    ex_rows[0].set_editor_property("end_movement_exit_blend_seconds",.2)
    ex.set_editor_property("combo_steps",ex_rows)
    if ex_montage.get_outermost() in ue.EditorLoadingAndSavingUtils.get_dirty_content_packages():
        require(assets.save_loaded_asset(ex_montage,False),"保存强化特殊技原收招点失败")
    ex.set_editor_property("manual_switch_start_seconds",{ex_montage:79/60.})
    BP.compile_blueprint(ex_bp)
    require(ex_bp.get_editor_property("status")==ue.BlueprintStatus.BS_UP_TO_DATE,"强化特殊技定义编译失败")
    require(assets.save_loaded_asset(ex_bp,False),"保存强化特殊技定义失败")
    extra_sources = [(states["Attack_ExSpecial_01"],ex_montage,140)]
    enhanced_bp=assets.load_asset(BASE+"Abilities/GA_Pyrios_Attack_Normal_Enhance")
    if enhanced_bp:
        erows=ue.get_default_object(enhanced_bp.generated_class()).get_editor_property("combo_steps")
        require(len(erows)==4,"强化普攻段数有冲突")
        extra_sources.extend((states["Attack_Normal_Enhance_0"+str(i+1)],v.get_editor_property("montage"),bound)
                             for i,(v,bound) in enumerate(zip(erows,(75,72,100,100))))
    normal_routes,skill_routes,dodge_routes=[],[],[]
    for state,montage,bound in extra_sources:
        for section,src in (("Main",state),("End",states[state["key"]+"_End"])):
            for trigger,destination in (("Trigger_PressEvade",dodge_routes),("Trigger_PressAttackB",skill_routes),("Trigger_PressAttackA",normal_routes)):
                for edge in src["edges"]:
                    conditions=edge["cond"]
                    if not any(c[0]==trigger for c in conditions) or edge["hasExit"]: continue
                    if any(c[0] not in (trigger,"FrameCount") for c in conditions): continue
                    lower=max((int(c[2]) for c in conditions if c[0]=="FrameCount" and c[1]==9),default=0)
                    upper=next((int(c[2]) for c in conditions if c[0]=="FrameCount" and c[1]==4),None)
                    if trigger=="Trigger_PressAttackA" and "Attack_Normal_Enhance_" in src["key"]:
                        if (section=="Main" and src["key"]!="Attack_Normal_Enhance_04") or not edge["to"].endswith("Exit"): continue
                        if section=="End" and src["key"]=="Attack_Normal_Enhance_03_End": lower=30
                    if not edge["to"].endswith("Exit") and not edge["to"].endswith("Attack_Normal_03"): continue
                    step=(2 if edge["to"].endswith("Attack_Normal_03") else 0) if trigger=="Trigger_PressAttackA" else -1
                    offset=bound if section=="End" else 0
                    destination.append(row(montage,section,offset+lower,None if upper is None else offset+upper,step,edge["blend"]))
                    break
    for suffix,added in zip(("Attack_Combo","Attack_Special_01","Sprint"),(normal_routes,skill_routes,dodge_routes)):
        bp=require(assets.load_asset(BASE+"Abilities/GA_Pyrios_"+suffix),suffix)
        require(bp.get_outermost() not in ue.EditorLoadingAndSavingUtils.get_dirty_content_packages(),"目标 GA 有未保存修改 "+suffix)
        defaults=ue.get_default_object(bp.generated_class())
        current=list(defaults.get_editor_property("montage_input_transitions"))
        require(current,"先制作正式输入窗口")
        sources={m for state,m,bound in extra_sources}
        targets=[v for v in current if v.get_editor_property("source_montage") not in sources]+added
        if [v.export_text() for v in current]==[v.export_text() for v in targets]: continue
        defaults.set_editor_property("montage_input_transitions",targets)
        BP.compile_blueprint(bp)
        result=ue.get_default_object(bp.generated_class()).get_editor_property("montage_input_transitions")
        require(bp.get_editor_property("status")==ue.BlueprintStatus.BS_UP_TO_DATE and
                [v.export_text() for v in result]==[v.export_text() for v in targets],"附加输入窗口读回失败 "+suffix)
        require(assets.save_loaded_asset(bp,False),"保存输入窗口失败 "+suffix)
