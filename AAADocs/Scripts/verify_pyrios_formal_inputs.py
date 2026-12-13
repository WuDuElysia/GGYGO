"""离线复核正式玩家 InputKey、原能力实例、命中、换人及音画事件。只读 5.9 单机 PIE 结果。"""
import json
from pathlib import Path
import wave

from verify_pyrios_original_nodes_offline import ROOT, require

PLAY = ROOT / "Saved/Codex/GameplayNodes_20261213/play"
NORMAL = ["AM_Pyrios_Attack_Normal_0" + str(i) for i in (1, 2, 3)]
FIRST, SECOND, THIRD = NORMAL
RUSH = "AM_Pyrios_Attack_Rush_01"
SPECIAL = "AM_Pyrios_Attack_Special_01"
FRONT = "AM_Pyrios_Sprint"
BACK = "AM_Pyrios_Evade_Back"
SKILL = "GA_Pyrios_Attack_Special_01_C"
COMBO = "GA_Pyrios_Attack_Combo_C"
LIGHT = "LeftMouseButton"
SHIFT = "LeftShift"
SPECIAL_SOUND = "SW_Pyrios_Skill_Attack_Special_01_1"


def read(name):
    return json.loads((PLAY / name).read_text("utf-8-sig"))


def check_fx(data, count):
    fx = data["fx"]
    require(fx["read_success"] and not fx["evidence_incomplete"] and not fx["fx_diagnostic"]
            and fx["fx_view_released"] and fx["subscriptions_released"], "FX 观察不完整")
    source = fx["original_source"]
    live = {}
    published = 0
    for event in fx["records"]:
        if event["kind"] not in ("Published", "TerminalDispatched"):
            continue
        key = (event["occurrence"], event["generation"])
        require(event["has_record"] and event["mesh"] == source["mesh"] and event["avatar"] == source["pawn"],
                "FX 不属于原角色")
        if event["kind"] == "Published":
            require(key not in live and event["active_record"], "重复发布")
            live[key] = event["system"]
            published += 1
        else:
            require(event["has_terminal"] and not event["active_record"] and live.pop(key, None) == event["system"],
                    "终止与创建不符")
    require(not live and published == count, "FX 数量或释放不符")


def check_action(data, key, sequence, health, count):
    name = data["case"]
    require(not data["error"] and not data.get("cleanup_error"), name + " 场次未完成")
    require(set(data["specs"]) == {SKILL, COMBO, "GA_Pyrios_Sprint_C"}, "正式授予不符")
    presses = [event for event in data["keys"] if event[2] == key and event[3]]
    rows = data["rows"]
    require(presses and presses[0][0] < rows[0]["frame"], name + " 缺起手输入")
    actual = []
    for row in rows:
        if row["m"] and (not actual or actual[-1] != row["m"]):
            actual.append(row["m"])
    require(actual == sequence == data["played"], name + " 动作顺序不符")
    require(not any(rows[-1][k] for k in ("motion", "m", "active", "fx")), name + " 动作未归还")
    require(data["health_before"] == (1000 if health is not None else None), name + " 靶初值不符")
    value = data["health_before"]
    for frame, old, new, owner in data["hits"]:
        require(owner == data["fx"]["original_source"]["issuer"].rsplit(".", 1)[0]
                and frame >= presses[0][0] and value == old and 0 <= new < old, name + " 生命变化来源或次序错误")
        value = new
    require(value == data["health_after"] and [hit[2] for hit in data["hits"]] == (health or []),
            name + " 实扣血不符")
    attacks = [m for m in sequence if m not in (FRONT, BACK)]
    require(len(data["observations"]) == len(attacks), name + " 缺原能力观察")
    for montage, obs in zip(attacks, data["observations"]):
        src = obs["original_source"]
        expected_class = SKILL if montage == SPECIAL else COMBO
        step = 0 if montage == SPECIAL else (NORMAL + [RUSH]).index(montage)
        require(src["original_native_source_authenticated"] and src["montage"].endswith("." + montage)
                and src["ability_class"].endswith("." + expected_class) and src["step_index"] == step
                and src["asc"] == data["fx"]["original_source"]["issuer"] and obs["read_success"]
                and not obs["evidence_incomplete"] and obs["original_ga_full_exit_completed"]
                and obs["subscriptions_released"], name + " 原步骤或释放不符")
    check_fx(data, count)
    if SPECIAL in sequence:
        require(any(SPECIAL_SOUND in r["audio"].values() for r in rows), "缺普通技音源")
    if name in ("special", "special_ground", "rebind2", "run", "stand", "combo", "stand_return", "run_return"):
        require(any(r["section"] == "End" and r["m"] == sequence[-1] for r in rows)
                and data["observations"][-1]["natural_completion_history_complete"], name + " 缺收招")
    if name in ("stand_return", "run_return", "special_move", "run_move", "front_late2", "back_late2"):
        require(rows[-1]["gait"] in ("WALK", "RUN"), name + " 未返回步态")
    if name == "rebind2":
        require('MappingName="AttackSpecial"' in data["menu"] and data["selector"] and data["old_key_inert"]
                and any(e[2] == "E" and e[3] and e[0] < presses[0][0] for e in data["keys"]), "设置页改键不符")
    if name.startswith("special_break"):
        first = next(r for r in rows if r["m"] == BACK)
        terminal = [int(e["native_event_frame"]) for e in data["fx"]["records"] if e["kind"] == "TerminalDispatched"]
        require(data["observations"][0]["original_exit_cancelled"] and not first["fx"]
                and terminal == [first["frame"]] * 2 and not rows[-1]["audio"], "特殊技打断清理不符")
    if name in ("special_repeat","back_repeat","back_refuse","front_refuse"):
        restarts = [a for a,b in zip(rows,rows[1:]) if a["m"] == b["m"] and a["pos"] > b["pos"]]
        require(len(presses) == 2 and len(restarts) == int(name.endswith("repeat")), name + " 重按不符")
    if name == "front_held2":
        require(rows[-1]["gait"] == "RUN", "前闪未接跑")
    if name.startswith("turn"):
        require(presses[0][5] != "NONE", "未走转身入口")
    if name == "runstart2":
        require(presses[0][4] == "RUN" and data["first_run_alpha"] < 1, "未覆盖跑步起步")
    if name in ("walk_fixed", "runstart"):
        require(presses[0][4] == "WALK", "未覆盖步行")


def check_switches(scenes):
    gates = dict(zip(NORMAL + [RUSH, SPECIAL], (18,20,70,35,40)))
    require(scenes.keys() == gates.keys(), "换人场次不全")
    for name, frame in gates.items():
        scene = scenes[name]
        presses = [r for r in scene["keys"] if r[1:3] == ["C",True]]
        require(not scene["error"] and len(presses) == 2 and presses[0][3] == presses[1][3] == name
                and presses[0][4] < frame/60 <= presses[1][4], name + " 换人测试键不在窗口两侧")
        early, late = (e[0] for e in presses)
        held = [r for r in scene["rows"] if early < r[0] <= late]
        require(held and all(r[2] == 0 and r[3][0] == name and r[5] for r in held), name + " 窗前丢控制")
        after = next(r for r in scene["rows"] if r[0] > late)
        require(after[2] == 1 and after[3][0] == "AM_Pyrios_SwitchOut_Normal"
                and after[4][0] == "AM_Pyrios_SwitchIn_Normal" and not after[7],
                name + " 缺地面切入及原动作清理")
        last = scene["rows"][-1]
        require(last[1] == ["BENCHED","ACTIVE"] and last[2] == 1 and not last[3][2] and not last[4][2],
                name + " 换人未收尾")


def main():
    cold = read("cold.json")
    require(not cold["dirty_after"] and cold["rush"] == "OK", "冷读失败")
    original = read("../author/config.json")
    current = read("config.json")
    saved = read("../author/written.json")
    for group in ("actions", "available", "inputs"):
        require(current[group] == saved[group], "冷读变化 " + group)
    for group, target in (("available", SKILL), ("inputs", "IA_Attack_Special")):
        require(current[group][:-1] == original[group] and target in current[group][-1]
                and "InputTag.Attack.Special" in current[group][-1], "授权与按键不匹配 " + group)
    for ability in (COMBO[:-2], SKILL[:-2]):
        old = original["actions"][ability]["steps"]
        new = current["actions"][ability]["steps"]
        require(len(old) == len(new), "已有步骤数量变化")
        for a,b in zip(old,new):
            require(a[:a.index("NextStepIndex=")] == b[:b.index("NextStepIndex=")]
                    and a[a.index("PlayRate="):] == b[b.index("PlayRate="):], "修改了步骤的非输入设置")
    require([cold["actions"][k]["routes"] for k in (COMBO[:-2], SKILL[:-2], "GA_Pyrios_Sprint")] == [7,11,11],
            "跨动作许可条数不符")
    before, after = read("before_walk.json"), read("after_walk.json")
    require(current["inputs"] == before["ability_input_actions"]
            and before["native_input_actions"] == after["native_input_actions"]
            and [r for r in before["ability_input_actions"] if "InputTag.ForceWalk" not in r]
            == after["ability_input_actions"] and any("IA_ForceWalk" in r for r in after["native_input_actions"]),
            "慢走修订影响其它输入")
    check_switches(read("switches_ground.json"))
    checked = 0
    for names, key, sequence, health, count in (
        ("stand stand_return walk_fixed runstart",LIGHT,[FIRST],[990],1),
        ("combo",LIGHT,NORMAL,[990,970,940],9),
        ("run run_return runstart2 run_move",LIGHT,[RUSH],[990,980],0),
        ("turn",LIGHT,[RUSH],[],0), ("turn2",LIGHT,[RUSH],[990],0), ("run_miss",LIGHT,[RUSH],None,0),
        ("run_second",LIGHT,[RUSH,SECOND],[990,980,960],1),
        ("special","E",[SPECIAL],[990,980,970],2),
        ("special_ground rebind2","J",[SPECIAL],[990,980,970],2),
        ("special_miss","E",[SPECIAL],None,2), ("special_early","E",[SPECIAL],[990,980],2),
        ("special_move","J",[SPECIAL],[990,980],2), ("special_repeat","J",[SPECIAL],[990,980,970],4),
        ("special_break2","E",[SPECIAL,BACK],[990],2), ("special_break_ground","J",[SPECIAL,BACK],[990],2),
        ("special_third","E",[SPECIAL,THIRD],[990,960],9), ("stand_special",LIGHT,[FIRST,SPECIAL],[990,980,970,960],3),
        ("front_held2 front_late2 front_refuse",SHIFT,[FRONT],[],0),
        ("back_late2 back_refuse back_repeat",SHIFT,[BACK],[],0), ("front_repeat",SHIFT,[FRONT,BACK],[],0),
        ("front_rush2",SHIFT,[FRONT,RUSH],[990,980],0), ("back_rush2",SHIFT,[BACK,RUSH],[990,980],0),
        ("front_normal",SHIFT,[FRONT,FIRST],[990],1), ("back_normal",SHIFT,[BACK,FIRST],[990],1),
    ):
        for name in names.split():
            data = read(name+"/result.json")
            require(data["case"] == name and data["peak"] > 0, name + " 母线无有效记录")
            with wave.open(str(PLAY/name/"master.wav"),"rb") as wav:
                require(wav.getnframes() and any(wav.readframes(wav.getnframes())), name + " 录音全零")
            check_action(data,key,sequence,health,count)
            checked += 1
    print("已核实",checked,"场正式输入及 5 项地面换人，母线非零不代表单个命中音已分离。")


if __name__ == "__main__":
    main()
