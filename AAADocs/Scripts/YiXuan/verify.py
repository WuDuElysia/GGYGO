"""离线核对冷启动实测。读取实际按键、相位、附身、控制骨、接触及帧回读记录。"""

import json, math, re, sys
from pathlib import Path


def check(root):
    def read(path):
        return json.loads((root / path).read_text(encoding="utf8"))

    def take(name):
        r = read(name + "/result.json")
        assert not r["error"] and (root / name / "done").exists(), name
        # Python 元组的首项是 PC.InputKey 的 OutHandled。按下必须处理，放开 Shift 只观察消费结果。
        for _, key, down, result in r["keys"]:
            if key == "LeftShift" and not down:
                assert result in ("(True, '')", "(False, '')")
            else:
                assert result == "(True, '')", (name, key, down, result)
        assert r["images"] and all(
            ok and (root / name / (key + ".png")).is_file() for key, ok in r["images"].items()
        )
        assert r["info"]["render"] and r["info"]["parent"] == r["info"]["driver"]
        assert all(f["render"] for f in r["frames"] if f["pawn"] == "BP_PC_YiXuan_C")
        return r["frames"]

    cold = read("cold.json")
    assert cold["nodes"]["AnimGraphNode_SpringBone"] == 25 and cold["nodes"]["AnimGraphNode_ModifyBone"] == 2
    assert all("BS_UP_TO_DATE" in v for v in cold["status"])
    a = take("ColdActions")
    changes = [f["m"] for i, f in enumerate(a) if f["m"] and (not i or f["m"] != a[i - 1]["m"])]
    assert changes == [
        "AM_Pyrios_" + part
        for part in (
            "Attack_Normal_01",
            "Attack_Normal_02",
            "Attack_Normal_03",
            "Sprint",
            "Attack_Rush_01",
            "Attack_Special_01",
        )
    ], changes
    assert not a[0]["use"] and all(f["use"] for f in a if f["m"])
    b = take("ColdFinish")
    pawns = [f["pawn"] for i, f in enumerate(b) if f["pawn"] and (not i or f["pawn"] != b[i - 1]["pawn"])]
    assert pawns == ["BP_PC_YiXuan_C", "BP_PC_Pyrios_C", "BP_PC_YiXuan_C"]
    assert {f["pawn"] for f in b if f["m"] == "AM_Pyrios_Attack_Normal_01"} == set(pawns)
    assert not b[-1]["use"] and not b[-1]["m"]
    c = take("Gameplay")
    assert c[86]["loc"][0] > c[31]["loc"][0] + 50 and not c[-1]["use"]
    assert any(f["m"] == "AM_Pyrios_Attack_Special_01" for f in c)
    reel = take("Reel")
    pose = read("target.json")
    movement = {}
    for bone in reel[0]["flex"]:
        ref = pose[bone][1].split("Translation=")[1].split(")")[0]
        xyz = list(map(float, re.findall(r"[-\d.]+", ref)))
        movement[bone] = round(max(math.dist(f["flex"][bone], xyz) for f in reel), 3)
        assert movement[bone] > 0.1 and math.isfinite(movement[bone])
    press = take("ColdPress")
    mags = [[math.dist(v, [0] * 3) for v in f["contact"]] for f in press]
    assert max(l for l, r in mags) < 0.001
    assert mags[21][1] == 0 and 0 < mags[50][1] < mags[83][1] and mags[83][1] > 2.7
    assert mags[83][1] > mags[105][1] > mags[112][1] > mags[150][1] == 0
    assert math.dist(press[21]["flex"]["Skn_R_Calf_Shake"], press[83]["flex"]["Skn_R_Calf_Shake"]) > 2.5
    # 无外力对照为站立、直行与普通特殊技。第三段压身可能接触地面，单列方向与回复情况。
    for seq in (c, a, b):
        assert all(not any(any(v) for v in f.get("contact", [])) for f in seq)
    ground = [f for f in reel if any(any(v) for v in f["contact"])]
    for f in ground:
        left, right = f["contact"]
        assert (
            f["m"] == "AM_Pyrios_Attack_Normal_03"
            and not any(left)
            and not any(right[:2])
            and 0 < right[2] <= 2.8
        )
    if ground:
        assert ground[-1]["i"] < len(reel) - 1 and all(
            i["contact"][1][2] > j["contact"][1][2] for i, j in zip(ground, ground[1:])
        )
    stand = read("Standalone2/game.json")
    assert (root / "Standalone2/passed").exists() and stand["mode"] == "BP_YiXuanGameMode_C"
    return dict(
        montages=changes,
        switch=pawns,
        samples=[len(t) for t in (a, b, c, reel, press)],
        upward_samples=len(ground),
        unhandled_releases=[
            (k[0], k[1])
            for n in ["ColdActions", "Reel"]
            for k in read(n + "/result.json")["keys"]
            if k[3] == "(False, '')"
        ],
        peak_local_cm=movement,
        calf_offset_cm=[round(mags[i][1], 3) for i in [21, 50, 83, 105, 112, 150]],
    )


if __name__ == "__main__":
    print(json.dumps(check(Path(sys.argv[1])), indent=2))
