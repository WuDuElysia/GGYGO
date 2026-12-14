"""@file compare_eden_streaming.py
@brief 比较两次独立游戏分区往返。核实布局和采样区间，分别统计准备时间、长帧及驻留。"""

import csv
import math
import re
from datetime import datetime
from pathlib import Path
from statistics import median
import sys

STAGES = ("Climb", "Reveal", "Reverse", "Leave", "Return", "Redisplay")


def capture(folder, tag, ticks):
    """UE 的完整列名在倒数第二行。最前四帧在切镜前，仍计入帧时间分布。"""
    filename = folder.parent / "Session/Saved/Profiling/CSV" / f"{folder.name}_{tag}.csv"
    with filename.open(encoding="utf-8-sig", newline="") as source:
        table = list(csv.reader(source))
    header = table[-2]
    if header[0] != "EVENTS" or header[:len(table[0])] != table[0] or len(table[1:-2]) != ticks + 4:
        raise ValueError(f"需完整的切镜采样和四帧预热 {filename}")

    def values(name):
        col = header.index(name)
        return [float(row[col] or 0) if col < len(row) else 0. for row in table[1:-2]]

    times = sorted(values("FrameTime"))
    if not times or times[0] <= 0:
        raise ValueError(f"缺少有效帧时间 {filename}")
    # 各线程和回收列取整段各自峰值，不能当作同一帧相加。
    peaks = ("GameThreadTime", "RenderThreadTime", "GPUTime", "Exclusive/GameThread/AsyncLoading",
             "Exclusive/GameThread/GarbageCollectionFull")
    return (len(times), median(times), times[math.ceil(len(times)*.95)-1], times[-1],
            sum(t > 50. for t in times), *(max(values(k)) if k in header else "-" for k in peaks))


def metrics(folder):
    log = (folder / "editor.log").read_text(encoding="utf-8-sig", errors="replace")
    if "EDEN_RESIDENCY_OK" not in log or ": Error:" in log or "Log file closed" not in log:
        raise ValueError(f"分区测试未通过或进程未正常退出 {folder}")
    present, = re.findall(r"EDEN_PRESENT offscreen=(\w+)", log)
    gpu = []
    for row in (folder / "gpu_memory.log").read_text(encoding="utf-8-sig").splitlines():
        stamp, size = row.split()
        # Windows 的往返时间戳有七位小数，Python 只保留微秒。
        stamp = re.sub(r"(\.\d{6})\dZ$", r"\1Z", stamp)
        gpu.append((datetime.fromisoformat(stamp.replace("Z", "+00:00")), int(size)/2**20))
    lines = [f"{folder.name} offscreen={present} gpu_peak_MiB={max(m for _, m in gpu):.1f}",
             "tag instances meshes working_MiB private_MiB gpu_MiB ready_s foliage_lag_s n "
             "median_ms p95_ms max_ms over50 gt_max rt_max gpu_max async_max full_gc_max"]
    for tag in ("Start", "Climb", "Reveal", "Garden", "Pond", "Reverse", "Leave", "Collected",
                "Return", "Redisplay", "Revisit"):
        def read(topic):
            line, = re.findall(fr"EDEN_{topic} {tag} (.*)", log)
            return dict(re.findall(r"(\w+)=(\S+)", line))

        resident, plants = read("RESIDENT"), read("ECOLOGY")
        utc = datetime.fromisoformat(resident["utc"])
        moment, dedicated = min(gpu, key=lambda pair: abs((pair[0]-utc).total_seconds()))
        near = dedicated if abs((moment-utc).total_seconds()) <= 2 else "-"
        visit = read("VISIT") if tag != "Collected" else {}
        lag = read("PLANTS_VISIBLE")["lag"] if tag in ("Reveal", "Redisplay") else "-"
        stats = capture(folder, tag, int(visit["ticks"])) if tag in STAGES else ()
        row = (tag, plants["instances"], plants["resident"], resident["workingMiB"], resident["privateMiB"],
               near, visit.get("ready", "-"), lag, *stats)
        lines.append(" ".join(f"{v:.2f}" if isinstance(v, float) else str(v) for v in row))
    return present, lines


def compare(before, after):
    prior = (before / "placements.csv").read_bytes()
    count = prior.count(b"\n") - 1
    if count <= 0 or prior != (after / "placements.csv").read_bytes():
        raise ValueError("物种或世界变换不同，请先核对布置")
    first, old = metrics(before)
    second, new = metrics(after)
    if first != second:
        raise ValueError("两次取景的交换链模式不一致")
    result = "\n".join([f"matched_placements={count}", *old, *new]) + "\n"
    (after / "streaming.log").write_text(result, encoding="utf-8")
    print(result, end="")


if __name__ == "__main__":
    previous, current = sys.argv[1:]
    compare(Path(previous), Path(current))
