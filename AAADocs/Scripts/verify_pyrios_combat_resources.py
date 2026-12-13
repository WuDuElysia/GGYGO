"""检查项目正式 E、命中资源、动作声音、刀尖轨迹与双端实测。只读本机运行证据。"""
import json
import wave
from pathlib import Path

from verify_pyrios_formal_inputs import BACK, COMBO, LIGHT, NORMAL, RUSH, SKILL, SPECIAL, check_fx, require

ROOT = Path(__file__).resolve().parents[2]
OUT = ROOT / "Saved/Codex/ActionCoverage_20261213"
EX = "AM_Pyrios_Attack_ExSpecial_01"
FIRST = NORMAL[0]


def read(file):
    return json.loads(file.read_text("utf-8-sig"))


def changes(rows, field):
    values = []
    for row in rows:
        value = row[field]
        if not values or values[-1] != value:
            values.append(value)
    return values


def player(case, actions, energy, charge, count):
    data = read(OUT / "play" / case / "result.json")
    require(not data["error"] and not data.get("cleanup_error") and data["peak"] > 0, case+" 实测未完成")
    require(set(data["specs"]) == {SKILL, COMBO, "GA_Pyrios_Sprint_C"}, case+" 出现额外授予")
    rows = data["rows"]
    require([x for x in changes(rows, "m") if x] == actions == data["played"], case+" 播放序列")
    require(changes(rows, "energy") == energy and changes(rows, "charge") == charge, case+" 资源变化")
    require(not any(rows[-1][k] for k in ("m","active","motion","fx","audio")), case+" 未收招")
    require(len(data["observations"]) == len([a for a in actions if a != BACK]), case+" 缺能力观察")
    for obs in data["observations"]:
        source = obs["original_source"]
        name = source["montage"].split(".")[-1]
        skill = name in (EX, SPECIAL)
        step = int(name == EX) if skill else (NORMAL + [RUSH]).index(name)
        require(source["original_native_source_authenticated"] and source["step_index"] == step and
                source["ability_class"].endswith("." + (SKILL if skill else COMBO)) and
                obs["read_success"] and not obs["evidence_incomplete"] and obs["original_ga_full_exit_completed"]
                and obs["subscriptions_released"], case+" 能力身份或退出")
    check_fx(data, count)
    hits = {}
    for frame, old, new, instigator in data["hits"]:
        require(old > new and instigator, case+" 无效扣血")
        hits[frame] = hits.get(frame, 0) + 1
    before = {"energy": 0, "charge": 0, "m": ""}
    for r in rows:
        gain = hits.pop(r["frame"], 0)*5
        cost = 40 if r["m"] == EX and before["m"] != EX else 0
        require(r["energy"] == before["energy"] - cost + (gain if r["m"] in NORMAL else 0) and
                r["charge"] == before["charge"] + (gain if r["m"] == SPECIAL else 0), case+" 扣血与产消不符")
        before = r
    require(not hits, case+" 命中记录缺采样")
    return data


def check_actions():
    two = [0,5,10,15]
    earned = list(range(0,41,5))
    for case in ("combo", "combo_miss"):
        record = player(case, NORMAL, two if case == "combo" else [0], [0], 9)
        require(record["photos"].get("contact")=="COMPLETE", case+" 缺落地画面")
    rush = player("run", [RUSH], [0], [0], 0)
    require(len(rush["hits"])==2 and all(rush["photos"].get(k)=="COMPLETE" for k in ("wake1","wake2")), "Rush 实测不完整")
    wakes = [[k for k,v in r["fx"].items() if v == "NS_GGYGO_RushWake"] for r in rush["rows"]]
    visible = [i for i,v in enumerate(wakes) if v]
    require(len({k for v in wakes for k in v})==2 and all(len(v)<=1 for v in wakes)
            and any(not wakes[i] for i in range(min(visible),max(visible))), "Rush 两个独立轨迹实例缺失")
    player("special_miss",[SPECIAL],[0],[0],2)
    player("below",[FIRST,SPECIAL],earned[:-1],list(range(0,31,5)),11)
    for case in ("earn","ex_break","ex_early","ex_repeat"):
        extra = {"ex_break":[BACK],"ex_repeat":[SPECIAL]}.get(case,[])
        data = player(case,[FIRST,EX]+extra,earned+[0],two if case=="ex_repeat" else [0],18 if case=="ex_repeat" else 16)
        require(any(k[2]=="E" and k[3] for k in data["keys"]) and
                any("SW_Pyrios_Skill_Attack_ExSpecial_01_1" in r["audio"].values() for r in data["rows"] if r["m"]==EX),
                case+" 缺 E 或强化音源")
        if not extra:
            require(any(r["section"]=="End" and r["m"]==EX for r in data["rows"]),case+" 缺自然收招")
        if case.startswith("ex_") and case!="ex_repeat":
            shift, = [k[0] for k in data["keys"] if k[2]=="LeftShift" and k[3]]
            event, = [r for r in data["rows"] if r["frame"]==shift]
            require(event["m"]==EX and (event["pos"]<69/60)==(case=="ex_early"),"强化打断测试不在目标窗口")
    broken = player("special_break",[SPECIAL,BACK],[0],[0,5],2)
    back = next(r for r in broken["rows"] if r["m"]==BACK)
    end = max(r["t"] for r in broken["rows"] if "SW_Pyrios_Skill_Attack_Special_01_1" in r["audio"].values())
    require(not back["fx"] and 0 <= end-back["t"] < .1 and all(h[0]<back["frame"] for h in broken["hits"]),
            "未观察到打断时原音源或后闪后原动作未清理")


def check_pair(doc, closed=False):
    require(not doc.get("error") and not doc.get("cleanup_error") and doc["config"]["PlayNetMode"]=="PIE_ListenServer",
            "双端场次不完整")
    require(doc["player"][1]!=doc["player"][2] and doc["host_distance"]>1000 and
            all(r["host_health"] == doc["host_before"] for r in doc["rows"]), "网络单靶对照混入另一目标")
    presses=[k[1] for k in doc["keys"] if k[2]]
    require(presses == (["E","E",LIGHT] if closed else [LIGHT]*8 + ["E","E"]), "双端正式输入")
    require([k[1] for k in doc["keys"] if not k[2]] == presses, "双端缺按键释放")
    hits = {h[0]: h for h in doc["hits"]}
    require(len(hits)==len(doc["hits"]), "单靶重复命中")
    energy = charge = 0
    previous = ""
    health = doc["rows"][0]["health"]
    for row in doc["rows"]:
        s = row["server"]
        if s["m"] == EX and previous != EX:
            energy -= 40
        if row["frame"] in hits:
            _, old, new, owner = hits.pop(row["frame"])
            require(old == health and new < old and owner, "扣血或发起者异常")
            health = new
            energy += 5 if s["m"] == FIRST else 0
            charge += 5 if s["m"] == SPECIAL else 0
        require(row["health"] == health and (s["energy"],s["charge"]) == (energy,charge), "权威扣血与资源不符")
        previous = s["m"]
    require(not hits, "遗漏命中帧")
    for side in ("server","client"):
        seq=[row[side] for row in doc["rows"]]
        require(not any(seq[-1][k] for k in ("active","motion","fx","sounds","m")),side+" 遗留动作资源或活动能力")
        if closed:
            require(changes(seq,"energy")==[0,5] and changes(seq,"charge")==list(range(0,31,5))
                    and [x for x in changes(seq,"m") if x]==[SPECIAL,SPECIAL,FIRST],side+" 未开放分支扣费或误出招")
            press, = [r[side] for r in doc["rows"] if r["frame"]==doc["keys"][-2][0]]
            first = next(r for r in seq if r["m"]==FIRST)
            require(press["active"] == {SKILL:0} and not press["m"] and first["active"] == {COMBO:0},
                    side+" 未在原技能混出按主攻或旧能力未及时释放")
            continue
        require(changes(seq,"energy")==list(range(0,41,5))+[0] and changes(seq,"charge")==[0,5,10,15],
                side+" 资源复制或消费有误")
        require([x for x in changes(seq,"m") if x]==[FIRST,EX,SPECIAL] and
                all(any(r["m"]==m and r["section"]=="End" for r in seq) for m in (EX,SPECIAL)), side+" 动作或收招")
        enhanced = [r for r in seq if r["m"]==EX and r["active"].get(SKILL)==1]
        require(len({f for r in enhanced for f in r["fx"] if "ExSpecial" in f})==8
                and any("SW_Pyrios_Skill_Attack_ExSpecial_01_1" in r["sounds"] for r in enhanced)
                and any(r["m"]==SPECIAL and r["active"].get(SKILL)==0 and
                        "SW_Pyrios_Skill_Attack_Special_01_1" in r["sounds"] for r in seq),side+" 双段能力或音画")


def wave_match():
    import numpy as np
    from scipy.signal import correlate

    def load(path):
        with wave.open(str(path)) as src:
            require(src.getframerate()==48000 and src.getsampwidth()==2,"录音格式改变")
            return np.frombuffer(src.readframes(src.getnframes()),dtype=np.int16).reshape(-1,src.getnchannels()).mean(axis=1)

    for scene in ("run","combo","combo_miss","special_miss"):
        mix = load(OUT/"play"/scene/"master.wav")
        points = []
        for key in ("RushRise","RushSweep","GroundStrike"):
            source = load(OUT/"author/User/Saved/Codex/ActionFoley"/("SW_GGYGO_"+key+".wav"))
            signal = correlate(mix,source,"valid",method="fft")
            pos = int(np.argmax(signal))
            score = signal[pos]/(np.linalg.norm(source)*np.linalg.norm(mix[pos:pos+len(source)]))
            expected = scene=="run" if key.startswith("Rush") else scene.startswith("combo")
            require(score>.85 if expected else abs(score)<.5,scene+" 无法区分 "+key)
            if expected:
                points.append(pos)
                print(scene,key,round(float(score),3))
        require(points==sorted(points),"挥击顺序错误")


if __name__ == "__main__":
    check_actions()
    check_pair(read(OUT/"blend/net5.json"))
    check_pair(read(OUT/"blend/closed.json"), closed=True)
    log = (OUT/"blend/Editor.log").read_text("utf-8-sig")
    require("Log file closed" in log and "bounded natural completion timed out" not in log and
            not any("Error:" in line and "UEDPIE_" in line for line in log.splitlines()),"PIE 错误或日志不完整")
    wave_match()
    print("10 场单机、2 场单靶双端、三份原创声音与对照场匹配通过")
