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
FRAMES = 180
MODES = {"Base": tuple(SHOTS), "NoLumen": tuple(SHOTS), "Distance": ("Arena",), "Still": ("Arena",)}


def read_capture(path, position):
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
    for marker in ("EDEN_MEASURE_OK", "EDEN_WALK_OK"):
        if marker not in log:
            raise ValueError(f"本轮缺少 {marker}")
    root = folder.parent / "Session/Saved/Profiling/CSV"
    result = ["Shot FrameMedian_ms FrameP95_ms FrameMax_ms GameMedian_ms GPUMedian_ms ProcessPeak_MB"]
    for mode, names in MODES.items():
        for name in names:
            tag = mode + "_" + name
            with (folder / (tag + ".png")).open("rb") as png:
                png.seek(16)
                if struct.unpack(">II", png.read(8)) != (1920, 1080):
                    raise ValueError(f"{tag} 画幅异常")
            metrics = read_capture(root / (folder.name + "_" + tag + ".csv"), SHOTS[name][0])
            result.append(tag + " " + " ".join(f"{v:.2f}" for v in metrics))
    return "\n".join(result) + "\n"


if __name__ == "__main__":
    folder = Path(sys.argv[1]).resolve()
    report = summarize(folder)
    (folder / "performance.log").write_text(report, encoding="utf-8")
    print(report)
