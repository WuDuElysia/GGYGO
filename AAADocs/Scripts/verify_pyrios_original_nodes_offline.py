"""核对原控制器、离线制作分支和缓存的 Montage 时间轴。只使用 Python 标准库。"""
import ast
import json
import re
from pathlib import Path
from types import SimpleNamespace

ROOT = Path(__file__).resolve().parents[2]
SCRIPTS = ROOT / "AAADocs/Scripts"
RECEIPTS = ROOT / "Saved/Codex/PyriosOriginalNodes_20261208"


def read_handbook():
    html = (ROOT / "AAADocs/Assets/Pyrios/Pyrios_原动画节点.html").read_text("utf-8-sig")
    return json.loads(re.search(r'id="data"[^>]*>(.*?)</script>', html, re.S).group(1))


def load_source(data=None):
    if data is None:
        data = read_handbook()
    export = ROOT / "Saved/Codex/PyriosAllActionFX_20261208/controller_4238237749.json"
    machines = json.loads(export.read_text("utf-8-sig"))["machines"]
    raw = {s["fullName"]: s for m in machines for s in m["states"]}
    for state in data["states"]:
        edges = raw[state["path"]]["transitions"]
        assert len(edges) == len(state["edges"]), state["path"]
        for actual, original in zip(state["edges"], edges):
            assert actual["path"] == original["displayName"], (state["path"],actual["path"])
            fields = original["source"]
            for derived, field in (("frame","m_FrameCount"), ("offFrames","m_TransitionOffsetCount"),
                                   ("hasExit","m_HasExitTime"), ("blend","m_TransitionDuration"),
                                   ("byFrame","m_UseFrameCount"), ("end","m_TotalFramesSrc"),
                                   ("norm","m_ExitTime"), ("fixed","m_HasFixedDuration"),
                                   ("offset","m_TransitionOffset"), ("targetFrames","m_TotalFramesDest"),
                                   ("interruption","m_InterruptionSource"), ("ordered","m_OrderedInterruption"),
                                   ("autoOffset","m_AutoTransitionOffset"), ("autoValue","m_AutoTransitionOffsetValue"),
                                   ("autoRatio","m_AutoTransitionOffsetRatio"), ("self","m_CanTransitionToSelf")):
                assert actual[derived] == fields[field], (state["path"], field)
            expected = [[c["parameter"], c["mode"], c["threshold"]] for c in original["conditions"]]
            assert actual["cond"] == expected, state["path"]
    print("控制器转移顺序、条件、退出、混合及偏移", len(data["states"]), "个状态")
    return {s["key"]: s for s in data["states"]}


def require(value, message):
    if not value:
        raise RuntimeError(message)
    return value


def functions(filename, names, context):
    # 只载入制作入口里的纯计算和传入依赖的定义，不执行模块顶层 UE 操作。
    path = SCRIPTS / filename
    parsed = ast.parse(path.read_text("utf-8-sig"), str(path))
    parsed.body = [node for node in parsed.body if isinstance(node, ast.FunctionDef) and node.name in names]
    exec(compile(parsed, str(path), "exec"), context)
    return context


def check_windows(states):
    pins = []
    idle_ue = SimpleNamespace(EditorLevelLibrary=SimpleNamespace(get_pie_worlds=lambda *_: []))
    context = functions("wire_pyrios_original_move_nodes.py", {"movement_points"}, {
        "require": require, "ue": idle_ue, "movement_point": lambda *args: pins.append(args),
        "ATTACK": "Trigger_PressAttackA", "MOVE": "Bool_IsMoving"})
    assert not context["movement_points"]()
    assert [frame for _, _, frame in pins] == [18,26,20,30,70,80]
    for index, trigger, frame in pins:
        state = states[f"Attack_Normal_0{index}"]
        assert any(any(c[0] == trigger for c in edge["cond"]) and
                   ["FrameCount",9,frame] in edge["cond"] for edge in state["edges"]), (state["key"],trigger)
    cases = {"Attack_Normal_01":18,"Attack_Normal_02":20,"Attack_Normal_03":70,
             "Attack_Rush":35,"Attack_Special_01":40}
    source = (SCRIPTS / "wire_pyrios_original_input_windows.py").read_text("utf-8-sig")
    assert 'zip(normal,(18,20,70,35))' in source and '{special:40/60.}' in source
    for name, frame in cases.items():
        edges = [e for e in states[name]["edges"] if any(c[0] == "Trigger_Switch_Out" for c in e["cond"])]
        assert len(edges) == 1 and ["FrameCount",9,frame] in edges[0]["cond"], name
        threshold = next(c[2] for c in edges[0]["cond"] if c[0] == "FrameCount")
        assert [f >= threshold for f in (frame-1, frame, frame+1)] == [False, True, True]
    teams = (ROOT / "Source/GGYGO/Teams/GGYGOSquadComponent.cpp").read_text("utf-8-sig")
    admission = "Source == EGGYGOSwitchSource::PlayerRequest && !Ability->AllowsManualSquadSwitch"
    assert teams.index(admission) < teams.index("Ability->OnAvatarSwitchOut")
    combo = (ROOT / "Source/GGYGO/AbilitySystem/Abilities/GGYGOPlayerComboAbility.cpp").read_text("utf-8-sig")
    policy = combo.split("::AllowsManualSquadSwitch() const",1)[1].split("\n}",1)[0]
    assert "ManualSwitchStartSeconds.IsEmpty()) { return true;" in policy
    assert "ReadOriginalSnapshot" in policy or "TryGetOriginalSectionSnapshot" in policy
    assert "Snapshot.PositionSeconds >= *Start" in policy and "Snapshot.MontageInstanceId == Resource->MontageInstanceId" in policy
    print("普攻两个独立通知各三段，玩家换人五个窗口各查前一帧、当帧、后一帧")


def check_end_sections(states):
    cached = json.loads((RECEIPTS / "inspect_nodes.json").read_text("utf-8-sig"))
    pairs = [("Normal_01",100,198),("Normal_02",80,300),("Normal_03",83,391),
             ("Rush_01",67,215),("Special_01",120,220),("ExSpecial_01",140,150)]
    total = 0
    for suffix, main, end in pairs:
        state = "Attack_Rush" if suffix == "Rush_01" else "Attack_"+suffix
        for name, target, boundary in ((state,state+"_End",main),(state+"_End","Exit",end)):
            assert any(e["to"].endswith(target) and e["hasExit"] and not e["cond"] and e["frame"] == boundary
                       for e in states[name]["edges"]), name
        assert [round(s[2]*60) for s in cached[suffix]["segments"]] == [main+1,end+1]
        for position, event in cached[suffix]["events"]:
            assert set(re.findall(r"LinkMethod=(\w+)",event)) == {"Absolute"}
            duration = float(re.search(r"Duration=([-\d.]+)",event).group(1))
            assert position+duration <= (main+end)/60
            total += 1
    print("六组 Main 与 End 原退出帧，缓存覆盖", total, "条作者通知")


def check_pose_chains(states):
    context = functions("wire_pyrios_source_state_chains.py", {"build_chain"}, {"require":require})
    tree = ast.parse((SCRIPTS / "wire_pyrios_source_state_chains.py").read_text("utf-8-sig"))
    paths = next(ast.literal_eval(n.value) for n in ast.walk(tree) if isinstance(n,ast.Assign) and
                 isinstance(n.targets[0],ast.Name) and n.targets[0].id == "paths")
    count = 0
    for first, last in paths:
        chain, edges = context["build_chain"](states, first, last)
        for state in chain:
            folder = ROOT / "Content/Characters/Player/Pyrios/Animation"
            if state["key"] == "Run_Loop":
                folder = folder / "Movement"
            assert (folder / (state["clips"][0]+".uasset")).is_file(), state["key"]
        for index, edge in enumerate(edges):
            assert edge["to"] == chain[index+1]["path"]
            assert edge["frame"] >= (edges[index-1]["offFrames"] if index else 0)
            count += 1
    print("无外部生产入口的原姿态链", len(paths), "条，确定转移", count, "条")


def check_playback(name, report):
    """只验指定历史场次中的真实事件、角色挂点及自然释放。不会据此认证正式 E 或打断。"""
    require(report["name"] == name and report["error"] is None, name + " 场次错误")
    events = report["events"]
    observation = report["action_observation"]
    source = observation["original_source"]
    ability = "GA_Pyrios_Attack_" + ("Combo" if name == "Combo" else name + "_01")
    require(source["ability_class"].endswith("/" + ability + "." + ability + "_C"), name + " 能力不符")
    grants = [event for event in events if "test_grant" in event]
    if name == "Combo":
        require(not grants, "三连证据中混入了临时授予")
    else:
        require(len(grants) == 1 and grants[0]["test_grant"] == source["ability_class"]
                and grants[0]["saved"] is False and grants[0]["input_tag_preserved"] is True
                and any(e.get("test_grant_configuration_restored") is True for e in events),
                name + " 须保留临时授予及归还证据")
    presses = [e["frame"] for e in events if e.get("key") is True and e["result"] == "(True, '')"]
    require(presses, name + " 缺少按键")
    expected = {"Combo": [0, 1, 2], "Special": [0, 0, 0], "ExSpecial": [0] * 5}[name]
    require([hit["step"] for hit in report["hits"]] == expected, name + " 命中段不符")
    health = report["health_before"]
    for hit in report["hits"]:
        require(hit["instigator"] == source["asc"].rsplit(".", 1)[0] and hit["frame"] >= presses[0]
                and hit["old"] == health and 0 <= hit["new"] < health, name + " 原命中或扣血不连续")
        health = hit["new"]
    require(observation["read_success"] and not observation["evidence_incomplete"]
            and observation["original_ga_full_exit_completed"] and not observation["original_exit_cancelled"]
            and observation["natural_completion_history_complete"] and observation["subscriptions_released"],
            name + " 缺自然收招证据")
    fx = report["fx_observation"]
    require(fx["read_success"] and not fx["evidence_incomplete"] and not fx["fx_diagnostic"]
            and fx["fx_view_released"] and fx["subscriptions_released"] and report["remaining_fx"] == [],
            name + " 特效结束证据不完整")
    systems = list(report["niagara"].values())
    live = {}
    published = []
    for event in fx["records"]:
        if event["kind"] not in ("Published", "TerminalDispatched"):
            continue
        key = (event["occurrence"], event["generation"])
        require(event["has_record"] and event["mesh"] == source["mesh"] and event["avatar"] == source["pawn"],
                name + " 特效动作归属不符")
        if event["kind"] == "Published":
            require(key not in live and event["active_record"], name + " 重复创建特效")
            live[key] = event["system"]
            published.append(event["system"])
        else:
            require(event["has_terminal"] and not event["active_record"]
                    and live.pop(key, None) == event["system"], name + " 终止事件未对应原特效")
    require(not live and sorted(published) == sorted(r["asset"] for r in systems), name + " 创建与终止不完整")
    sockets = sorted(r["attach_socket"] for r in systems)
    expected_sockets = {"Combo": ["None"] * 9, "Special": ["None"] * 2,
                        "ExSpecial": ["Ctr_Weapon_A_01"] + ["None"] * 7}
    require(sockets == expected_sockets[name] and all(r["attach_parent"] == source["mesh"] and r["playing"]
            and r["asset"] and r["first_seen"] <= r["last_seen"] for r in systems), name + " 实例或挂点不符")
    sounds = [r["asset"].rsplit(".", 1)[-1] for r in report["audio"].values()
              if r["playing"] and r["attach_parent"] == source["mesh"]]
    expected_sounds = (["SW_Pyrios_Normal01_Skill", "SW_Pyrios_Skill_Attack_Normal_02_1", "SW_Pyrios_Skill_Attack_Normal_03_1"]
                       if name == "Combo" else ["SW_Pyrios_Skill_Attack_" + name + "_01_1"])
    require(sorted(sounds) == sorted(expected_sounds), name + " 动作音源不符")
    return health


def check_playback_receipts():
    directory = ROOT / "Saved/Codex/PyriosAllActionFX_20261208/SkillPlayback"
    for name in ("Combo", "Special", "ExSpecial"):
        report = json.loads((directory / name / "observations.json").read_text("utf-8-sig"))
        health = check_playback(name, report)
        print(name, "末次生命", health, "角色 Niagara", len(report["niagara"]), "动作音源", len(report["audio"]),
              "正式轻攻" if name == "Combo" else "临时替换轻攻授予")


def check_resource_references(rules):
    def actions(state, config, frame):
        matches = [r["rule"] for r in rules[state] if r["config"] == config
                   and r["rule"].get("AnimatorStateName") == state and r["rule"].get("Frame") == frame]
        require(len(matches) == 1, state + " 缺唯一对应的资源规则")
        return matches[0]["ActionList"]

    switch = actions("SwitchIn_Attack_Ex_03", "Pyrois_UniqueSkill", 0)
    special = actions("Attack_ExSpecial_01", "Pyrois_CardS3_Base_03", 41)
    for rows, amount in ((switch, "%AS_ExQTE01_Recover"), (special, "%AS_AddedPersonalResource")):
        require(any(r["$type"] == "ModifyProperty" and r.get("CustomPropertyType") == "Pyrois_CurChargePoint"
                    and r.get("PropertyModifyFunction") == "Add" and r.get("Amount") == amount for r in rows),
                "角色资源引用错配 " + amount)
    gains = [r for r in special if r["$type"] in ("RecoverSPAction", "ModifyProperty")]
    require(len(gains) == 2 and all(r.get("Predicates") == [
        {"$type": "ByHasModifier", "ModifierNameList": ["GP_Reward_Modifier"]}] for r in gains)
        and any(r["$type"] == "RecoverSPAction" and r.get("Amount") == "%AS_AddedEnergy" for r in gains),
        "强化特殊技的两笔资源奖励或资格不符")
    print("手册资源引用：一个切入回充与两笔有条件奖励，金额均为引用，未认证工程产消")


if __name__ == "__main__":
    handbook = read_handbook()
    source = load_source(handbook)
    check_windows(source)
    check_end_sections(source)
    check_pose_chains(source)
    check_playback_receipts()
    check_resource_references(handbook["rules"])
