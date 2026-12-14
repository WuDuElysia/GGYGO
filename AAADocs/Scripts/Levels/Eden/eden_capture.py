"""@file eden_capture.py
@brief 星庭固定镜位与 UE CSV 读回。用工程外部 Python 可重算整轮指标。
"""

import csv
import math
import struct
import sys
from pathlib import Path
from statistics import median

# 近地、平地、树冠与池岸用同一组镜位和固定视角。沿用关卡厘米坐标。
SHOTS = {
    "Meadow": ((4300, 400, 145), (-26, 0), 51),
    "Arena": ((5680, -1, 255), (-7, 0), 77),
    "Bough": ((9850, -430, 460), (23, 6), 58),
    "Shore": ((5830, 4520, 145), (-4, 63), 75),
}
# 贴近根系观察木纹，再隔着草场看远山。两次经过完全沿用关卡参数。
DETAIL_SHOTS = {
    "Arena": SHOTS["Arena"],
    "Bough": SHOTS["Bough"],
    "Bark": ((11470, -450, 330), (21, 30), 66),
    "Ridge": ((6600, -800, 700), (7, -44), 48),
    "Shore": SHOTS["Shore"],
}
DETAIL_MODES = {"Level": tuple(DETAIL_SHOTS), "Revisit": tuple(reversed(DETAIL_SHOTS))}
# 湖岸与水下细节、倒映神树和远眺的同机位对照。保留场中镜位检查水渲染对主战区的影响。
POND_SHOTS = {
    "Arena": SHOTS["Arena"],
    "Shore": SHOTS["Shore"],
    "Shallows": ((6380, 5080, 144), (-42, 49), 72),
    "Mirror": ((5280, 7610, 76), (-4, -34), 71),
    "Lagoon": ((2430, -5540, 930), (-26, -35), 71),
}
POND_MODES = {"Level": tuple(POND_SHOTS), "Revisit": tuple(reversed(POND_SHOTS))}
DUEL_SHOT = ((6450, -1175, 205), (-5, 66), 63)
FRAMES = 180
BASELINE = {"Base": tuple(SHOTS), "NoLumen": tuple(SHOTS), "Distance": ("Arena",), "Still": ("Arena",)}
MODES = {
    "Level": tuple(SHOTS),
    "Revisit": tuple(reversed(SHOTS)),
    "FullWind": ("Arena",),
    "Still": ("Arena",),
}


# 只对树冠这一段记录线程时间线。前后两次使用相同机位、渲染与画质，保留采集自身的影响。
TIMING_MODES = {"Reference": ("Arena", "Bough"), "Threads": ("Bough",), "After": ("Bough", "Shore")}


# 独立 PIE 用来辨别无限制提交、减少 RHI 重叠与固定上限的影响，不写用户显示设置。
PACING_MODES = {
    "Open": ("Arena", "Bough", "Shore"),
    "RHI": ("Shore", "Bough", "Arena"),
    "Capped": ("Arena", "Bough", "Shore"),
    "Reopen": ("Shore", "Bough", "Arena"),
}


# 从角色正前方略偏侧取景，检查阴影变化是否破坏脸部和脚下的受光。
SHADOW_SHOTS = {**SHOTS, "Player": ((6840, -166, 134), (-6, 152), 60)}
SHADOW_MODES = {
    "Separate": ("Arena", "Bough", "Player"),
    "Shared": ("Player", "Bough", "Arena"),
    "Back": ("Arena", "Bough", "Player"),
}

# 诊断只改变本轮 PIE 的对象，不作为正式成本。首尾用同一套正式设置。
DIAGNOSTICS = {
    "Entry": ("Arena", "Bough"),
    "Trace": ("Arena", "Bough"),
    "Restored": ("Bough", "Arena", "Meadow"),
    "NoGrass": ("Meadow", "Arena"),
    "NoAO": ("Meadow",),
    "Unlit": ("Meadow",),
    "Exit": ("Meadow", "Arena"),
}


def read_capture(path, shot):
    """UE 会在采样中追加统计列，尾部完整列头须保留起始列序。"""
    with path.open(encoding="utf-8-sig", newline="") as source:
        lines = list(csv.reader(source))
    if (
        len(lines) != FRAMES + 3
        or lines[-2][: len(lines[0])] != lines[0]
        or lines[-1][:2] != ["[HasHeaderRowAtEnd]", "1"]
    ):
        raise ValueError(f"{path.name} 缺失帧或结束信息")
    rows = lines[1:-2]

    def values(key):
        index = lines[0].index(key)
        result = [float(row[index]) for row in rows]
        if not all(map(math.isfinite, result)):
            raise ValueError(f"{path.name} 的 {key} 含无效值")
        return result

    position, angles, _ = shot
    pitch, yaw = map(math.radians, angles)
    direction = (math.cos(pitch) * math.cos(yaw), math.cos(pitch) * math.sin(yaw), math.sin(pitch))
    for axis, expected in zip("XYZ", direction):
        if any(abs(v - expected) >= 0.001 for v in values("View/Forward" + axis)):
            raise ValueError(f"{path.name} 取景朝向发生变化")
    for axis, expected in zip("XYZ", position):
        if any(abs(v - expected) >= 1 for v in values("View/Pos" + axis)):
            raise ValueError(f"{path.name} 取景位置发生变化")
    frame = sorted(values("FrameTime"))
    gpu = values("GPUTime")
    if frame[0] <= 0 or min(gpu) <= 0:
        raise ValueError(f"{path.name} 缺有效帧时间或 GPU 计时")
    # 使用最近秩，保留首次进入视角时的长帧。
    return (
        median(frame),
        frame[math.ceil(0.95 * FRAMES) - 1],
        frame[-1],
        median(values("GameThreadTime")),
        median(gpu),
        max(values("PhysicalUsedMB")),
    )


def summarize(folder):
    log = (folder / "editor.log").read_text(encoding="utf-8-sig", errors="replace")
    duel = folder.name.startswith(("Duel_", "DuelStill_"))
    for marker in ("EDEN_GAME_MODE ", "EDEN_DUEL_OK") if duel else ("EDEN_MEASURE_OK", "EDEN_WALK_OK"):
        if marker not in log:
            raise ValueError(f"本轮缺少 {marker}")
    root = folder.parent / "Session/Saved/Profiling/CSV"
    result = ["Shot FrameMedian_ms FrameP95_ms FrameMax_ms GameMedian_ms GPUMedian_ms ProcessPeak_MB"]
    modes = MODES if "EDEN_MOON " in log else BASELINE
    views = SHADOW_SHOTS
    if folder.name.startswith("Pond_"):
        modes, views = POND_MODES, POND_SHOTS
    if folder.name.startswith("Detail_"):
        modes = DETAIL_MODES
        views = DETAIL_SHOTS
    if folder.name.startswith("Diagnose_"):
        modes = DIAGNOSTICS
    if folder.name.startswith("Shadows_"):
        modes = SHADOW_MODES
    if folder.name.startswith("Pacing_"):
        modes = PACING_MODES
    if folder.name.startswith("Timing_"):
        modes = TIMING_MODES
        if not (folder / "Bough.utrace").stat().st_size:
            raise ValueError("缺少树冠线程记录")
    if duel:
        if "LogUtils: Error:" in log or "LogPython: Error:" in log:
            raise ValueError("实战检查发生错误，请核对游戏和编辑器世界")
        modes = {key: ("Cross",) for key in ("Ready", "Fight")}
        if "EDEN_IMPACT " not in log:
            raise ValueError("未取得命中时刻")
    for mode, names in modes.items():
        for name in names:
            tag = mode + "_" + name
            with (folder / (tag + ".png")).open("rb") as png:
                png.seek(16)
                if struct.unpack(">II", png.read(8)) != (1920, 1080):
                    raise ValueError(f"{tag} 画幅异常")
            metrics = read_capture(
                root / (folder.name + "_" + tag + ".csv"), DUEL_SHOT if duel else views[name]
            )
            result.append(tag + " " + " ".join(f"{v:.2f}" for v in metrics))
    return "\n".join(result) + "\n"


if __name__ == "__main__":
    folder = Path(sys.argv[1]).resolve()
    report = summarize(folder)
    (folder / "performance.log").write_text(report, encoding="utf-8")
    print(report)
