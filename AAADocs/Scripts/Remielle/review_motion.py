"""离线复核独立游戏、按键、骨骼量级与惯性。python review_motion.py [实测目录]。"""

import json
import math
import sys
from pathlib import Path


def read(file):
    return json.loads(file.read_bytes())


def require(ok, why):
    if not ok:
        raise ValueError(why)


def verify_play(out):
    path = out / "result.json"
    result = read(path)
    frames = result["frames"]
    require(
        not result["error"] and frames and (out / "done").is_file(), f"{out.name} 未完整退出 {result['error']}"
    )
    require(
        result["keys"] and result["images"] and all(result["images"].values()), f"{out.name} 缺少按键或画面"
    )
    require(
        all((out / (f + ".png")).stat().st_size > 1024 for f in result["images"]), f"{out.name} 缺少视口文件"
    )
    info = result["info"]
    require(info["surface"] == "SK_Remielle_V4" and info["driver"] == info["parent"], "外观或驱动网格不符")
    owned = [f for f in frames if f["pawn"] == "BP_PC_Remielle_C"]
    require(owned and all(f["render"] for f in owned), "角色渲染未激活")
    for f in owned:
        require(not f["m"] or f["use"], f"{out.name} 动作未接管 {f['i']}")
        values = [x for v in f["bones"].values() for x in v]
        require(all(math.isfinite(x) and abs(x) < 400 for x in values), f"{out.name} 骨骼偏离角色 {f['i']}")
    neutral = [f for f in owned if not f["use"] and not f["loop"]]
    require(
        neutral and abs(neutral[0]["bones"]["Pelvis"][2]) < 20 and neutral[0]["bones"]["Head"][2] > 30,
        f"{out.name} 待机网格比例异常",
    )
    return frames


def verify(root):
    sources = read(root / "cold_paths.json")["sources"]
    require(len(sources) == 6 and all(sources.values()), "新导入位置不齐")
    game = read(root / "Game" / "game.json")
    require(
        (root / "Game" / "passed").is_file()
        and game["mode"] == "BP_RemielleGameMode_C"
        and game["pawn"] == "BP_PC_Remielle_C"
        and game["anim"] == "ABP_Remielle_C"
        and game["image"]
        and game["render"]
        and game["mesh"] == "SK_Remielle_V4",
        "独立入口未通过",
    )
    tests = {name: verify_play(root / name) for name in ("Units", "Walk", "Combo", "Squad", "Cold")}
    combo = tests["Combo"]
    names = {f["m"].removeprefix("AM_Pyrios_") for f in combo}
    expected = {
        "Attack_Normal_01",
        "Attack_Normal_02",
        "Attack_Normal_03",
        "Sprint",
        "Attack_Rush_01",
        "Attack_Special_01",
    }
    require(expected <= names, "缺招式 " + str(expected - names))
    squad = tests["Squad"]
    require(
        squad[0]["pawn"] == squad[-1]["pawn"] == "BP_PC_Remielle_C"
        and any(f["pawn"] == "BP_PC_Pyrios_C" for f in squad)
        and any(f["pawn"] == "BP_PC_Remielle_C" and f["m"] == "AM_Pyrios_SwitchIn_Normal" for f in squad)
        and squad[-1]["m"] == "AM_Pyrios_Attack_Normal_01",
        "换人返回或回场后攻击未覆盖",
    )
    walk = tests["Walk"]
    require({f["run"] for f in walk if f["loop"] and not f["use"]} == {False, True}, "走跑未覆盖")
    for k in walk[0]["flex"]:
        v = [f["flex"][k] for f in walk]
        require(
            all(math.isfinite(x) for point in v for x in point) and max(math.dist(p, v[0]) for p in v) > 0.1,
            "局部惯性缺少位移 " + k,
        )
    print(
        "完成核验",
        sum(map(len, tests.values())),
        "帧",
        len(expected),
        "种动作",
        len(walk[0]["flex"]),
        "个采样骨",
    )


if __name__ == "__main__":
    verify(
        Path(sys.argv[1])
        if len(sys.argv) > 1
        else Path(__file__).resolve().parents[3] / "Saved/Codex/Remielle_V4"
    )
