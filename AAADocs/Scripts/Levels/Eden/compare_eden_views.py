"""@file compare_eden_views.py
@brief 复核两轮星庭独立游戏原生窗口机位。合并每个机位的去程与回程原始帧。"""

import csv
import math
import re
import sys
from pathlib import Path
from statistics import median

from eden_capture import DETAIL_SHOTS, GAME_SHOTS, LEAF_SHOTS, summarize


def read_run(folder):
    """沿用单轮检查的位置、方向、独立游戏装配、交换链、CSV 和截图尺寸校验。"""
    log = (folder / "editor.log").read_text(encoding="utf-8-sig", errors="replace")
    if not folder.name.startswith("Game_") or "EDEN_PRESENT offscreen=False" not in log:
        raise ValueError(f"需要独立游戏原生窗口采样 {folder}")
    if re.search(r"M_Eden_.*(?:needed to set usage flag|missing usage flag|Default Material will be used)"
                 r"|Failed to compile Material .*M_Eden_|: Error:", log, re.I):
        raise ValueError(f"场景材质回退、临时修补或运行报错，不能作为对照 {folder}")
    summarize(folder)
    shots = LEAF_SHOTS if "-EdenLeafViews" in log else GAME_SHOTS
    if "-EdenDetailViews" in log:
        shots = DETAIL_SHOTS
    views = re.findall(r"EDEN_GAME_VIEW (\w+) fov=([\d.]+) ", log)
    expected = [(f"{mode}_{key}", float(shots[key][2]))
                for mode, keys in (("Level", shots), ("Revisit", reversed(shots))) for key in keys]
    if [(name, float(fov)) for name, fov in views] != expected:
        raise ValueError(f"镜位、顺序或视野角不一致 {folder}")
    samples = (folder / "gpu_memory.log").read_text(encoding="utf-8-sig").splitlines()
    return shots, max(int(line.split()[1]) for line in samples) / (1024 * 1024)


def measure(folder, name):
    """池需求与进程占用是不同统计口径，二者均不代表新增资产占用。"""
    root = folder.parent / "Session/Saved/Profiling/CSV"
    columns = ("FrameTime", "GPUTime", "PhysicalUsedMB", "TextureStreaming/StreamingPool",
               "TextureStreaming/PendingStreamInData", "TextureStreaming/DesiredDataLoadedPercent")
    series = [[] for _ in columns]
    for mode in ("Level", "Revisit"):
        with (root / f"{folder.name}_{mode}_{name}.csv").open(encoding="utf-8-sig", newline="") as file:
            rows = list(csv.reader(file))
        for column, values in zip(columns, series):
            index = rows[0].index(column)
            values.extend(float(row[index]) for row in rows[1:-2])
            if not all(map(math.isfinite, values)):
                raise ValueError(f"{name} 的 {column} 包含无效值")
    frame, gpu, process, pool, pending, loaded = series
    frame.sort()
    return (len(frame), median(frame), frame[math.ceil(len(frame) * 0.95) - 1], max(frame),
            sum(v > 50 for v in frame), median(gpu), max(process), max(pool), max(pending), min(loaded))


def compare(before, after):
    if before.resolve() == after.resolve():
        raise ValueError("请选择两次独立采样")
    views, old_peak = read_run(before)
    other, new_peak = read_run(after)
    if views != other:
        raise ValueError("独立游戏取景组不同")
    lines = [f"Before {before.name} DedicatedPeak_MiB {old_peak:.1f}",
             f"After  {after.name} DedicatedPeak_MiB {new_peak:.1f}",
             "View Run Frames FrameMed_ms P95_ms Max_ms Over50 GPUmed_ms ProcessPeak_MiB "
             "PoolStatPeak_MiB PendingPeak_MiB MinLoaded_pct"]
    for name in views:
        for label, folder in (("Before", before), ("After", after)):
            values = measure(folder, name)
            line = " ".join(str(v) if isinstance(v, int) else f"{v:.2f}" for v in values)
            lines.append(f"{name} {label} {line}")
    return "\n".join(lines)


if __name__ == "__main__":
    print(compare(*map(Path, sys.argv[1:])))
