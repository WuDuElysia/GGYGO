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


def capture_rows(folder, tag, ticks):
    """UE 的完整列名在倒数第二行。最前四帧在切镜前，仍计入帧时间分布。"""
    filename = folder.parent / "Session/Saved/Profiling/CSV" / f"{folder.name}_{tag}.csv"
    with filename.open(encoding="utf-8-sig", newline="") as source:
        table = list(csv.reader(source))
    if len(table) < 4 or table[-1][:2] != ["[HasHeaderRowAtEnd]", "1"]:
        raise ValueError(f"UE 未写完帧表 {filename}")
    header = table[-2]
    if header[0] != "EVENTS" or header[:len(table[0])] != table[0] or len(table[1:-2]) != ticks + 4:
        raise ValueError(f"需完整的切镜采样和四帧预热 {filename}")

    return table


def column_values(table, name):
    col = table[-2].index(name)
    return [float(row[col] or 0) if col < len(row) else 0. for row in table[1:-2]]


def capture_stats(table):
    times = sorted(column_values(table, "FrameTime"))
    if not times or times[0] <= 0 or not all(map(math.isfinite, times)):
        raise ValueError("缺少有效帧时间")
    # 各线程和回收列取整段各自峰值，不能当作同一帧相加。
    peaks = ("GameThreadTime", "RenderThreadTime", "GPUTime", "Exclusive/GameThread/AsyncLoading",
             "Exclusive/GameThread/GarbageCollectionFull", "Exclusive/GameThread/GarbageCollection")
    return (len(times), median(times), times[math.ceil(len(times)*.95)-1], times[-1],
            sum(t > 50. for t in times), *(max(column_values(table, k)) if k in table[-2] else "-" for k in peaks))


def read_run(folder, marker):
    log = (folder / "editor.log").read_text(encoding="utf-8-sig", errors="replace")
    if marker not in log or ": Error:" in log or "Log file closed" not in log:
        raise ValueError(f"分区测试未通过或进程未正常退出 {folder}")
    if re.search(r"M_Eden_.*(?:needed to set usage flag|missing usage flag|Default Material will be used)"
                 r"|Failed to compile Material .*M_Eden_|Couldn't find ULevel object .*L_Eden_Garden", log, re.I):
        raise ValueError(f"庭园材质或关卡加载失败，不能作为有效对照 {folder}")
    return log


def metrics(folder):
    log = read_run(folder, "EDEN_RESIDENCY_OK")
    present, = re.findall(r"EDEN_PRESENT offscreen=(\w+)", log)
    gpu = []
    for row in (folder / "gpu_memory.log").read_text(encoding="utf-8-sig").splitlines():
        stamp, size = row.split()
        # Windows 的往返时间戳有七位小数，Python 只保留微秒。
        stamp = re.sub(r"(\.\d{6})\dZ$", r"\1Z", stamp)
        gpu.append((datetime.fromisoformat(stamp.replace("Z", "+00:00")), int(size)/2**20))
    lines = [f"{folder.name} offscreen={present} gpu_peak_MiB={max(m for _, m in gpu):.1f}",
             "tag instances meshes working_MiB private_MiB gpu_MiB ready_s foliage_lag_s n "
             "median_ms p95_ms max_ms over50 gt_max rt_max gpu_max async_max full_gc_max gc_max"]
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
        stats = capture_stats(capture_rows(folder, tag, int(visit["ticks"]))) if tag in STAGES else ()
        row = (tag, plants["instances"], plants["resident"], resident["workingMiB"], resident["privateMiB"],
               near, visit.get("ready", "-"), lag, *stats)
        lines.append(" ".join(f"{v:.2f}" if isinstance(v, float) else str(v) for v in row))
    return present, lines


def boundary_report(folder):
    """用 CSV 实际镜位验证穿越次数。把末次回到起点后的释放等待也计入长帧。"""
    from eden_capture import verify_presentation

    log = read_run(folder, "EDEN_BOUNDARY_OK")
    if "EDEN_PRESENT offscreen=False" not in log:
        raise ValueError(f"折返测试须使用原生窗口并正常退出 {folder}")
    verify_presentation(log, True)
    (interval, period, cycles), = re.findall(
        r"EDEN_BOUNDARY_BEGIN interval=([\d.]+) period=([\d.]+) cycles=(\d+)", log
    )
    result, = re.findall(
        r"EDEN_BOUNDARY_OK ticks=(\d+) visits=(\d+) changes=(\d+)", log
    )
    ticks, visits, changes = map(int, result)
    updates = re.findall(r"EDEN_BOUNDARY_CHANGE t=([\d.]+) x=[-\d.]+ loaded=(True|False)", log)
    if (visits != int(cycles) or not changes or len(updates) != changes
            or [flag for _, flag in updates] != ["True", "False"] * (changes // 2)):
        raise ValueError(f"预载或释放未成对 {folder}")
    times = [float(moment) for moment, _ in updates]
    if any(b <= a for a, b in zip(times, times[1:])):
        raise ValueError(f"流送时序异常 {folder}")
    # 这里读到的是完成卸载的时刻，不能用相邻时间差反推请求的精确间隔。
    rows = capture_rows(folder, "Boundary", ticks)
    stats = capture_stats(rows)
    header = rows[-2]
    frames = rows[1:-2]
    inside = False
    crossings = 0
    for x in column_values(rows, "View/PosX"):
        if not math.isfinite(x) or abs(x + 19500.) > 571.:
            raise ValueError(f"镜位超出折返区 {folder}")
        if not inside and x > -18950.:
            inside = True
            crossings += 1
        elif inside and x < -20050.:
            inside = False
    frame_col = header.index("FrameTime")
    total = sum(float(row[frame_col]) for row in frames) * .001
    if inside or crossings != visits or total < visits * float(period) + 12.:
        raise ValueError(f"实际折返路线或离场覆盖不足 {folder}")
    peak = max(column_values(rows, "PhysicalUsedMB"))
    # 完整回收和普通回收是两列。销毁拆到后续帧时，即便没有完整回收列，也要保留实际工作量。
    def collection_total(name):
        key = "Exclusive/GameThread/" + name
        return f"{sum(column_values(rows, key)):.2f}" if key in header else "-"

    full_ms = collection_total("GarbageCollectionFull")
    gc_ms = collection_total("GarbageCollection")
    unloads = ",".join(f"{v:.2f}" for v in times[1::2])
    samples = " ".join(f"{v:.2f}" if isinstance(v, float) else str(v) for v in stats)
    study = re.search(r"-EdenCollection=(\w+)", log)
    mode = study.group(1) if study else "Project"
    return (period, cycles), [
        f"{folder.name} gc={mode} cooldown_s={interval} duration_s={total:.2f} visits={visits} "
        f"loads={changes//2} unload_at_s={unloads} process_peak_MiB={peak:.2f} "
        f"full_gc_total_ms={full_ms} gc_total_ms={gc_ms}",
        "n median_ms p95_ms max_ms over50 gt_max rt_max gpu_max async_max full_gc_max gc_max", samples,
    ]


def compare(before, after, meadow_bake=None):
    if before.resolve() == after.resolve():
        raise ValueError("请提供两轮不同的分区实测")
    if "-EdenBoundaryTurns" in (before / "editor.log").read_text(encoding="utf-8-sig", errors="replace"):
        first, old = boundary_report(before)
        second, new = boundary_report(after)
        if first != second:
            raise ValueError("两次折返周期或次数不同")
        result = "\n".join([*old, *new]) + "\n"
        (after / "boundary.log").write_text(result, encoding="utf-8")
        print(result, end="")
        return
    prior = (before / "placements.csv").read_bytes()
    count = prior.count(b"\n") - 1
    current = (after / "placements.csv").read_bytes()
    if count <= 0 or current.count(b"\n") < 2:
        raise ValueError("缺少布置实测")
    match = f"matched_placements={count}"
    if meadow_bake:
        # 草花位置有意改变，两轮实机分别逐株对齐已验证烘焙的前后布局。
        bake = (meadow_bake / "editor.log").read_text(encoding="utf-8-sig", errors="replace")
        if "EDEN_MEADOW_POSITIONS " not in bake or "EDEN_BAKE_OK " not in bake:
            raise ValueError("草花制作缺少位置核验或保存结果")
        if prior != (meadow_bake / "before.csv").read_bytes() or current != (meadow_bake / "placements.csv").read_bytes():
            raise ValueError("实机布置与对应版本的草花烘焙结果不同")
        match = f"matched_before={count} matched_after={len(current.splitlines())-1} bake={meadow_bake.name}"
    elif prior != current:
        raise ValueError("物种或世界变换不同，请先核对布置")
    first, old = metrics(before)
    second, new = metrics(after)
    if first != second:
        raise ValueError("两次取景的交换链模式不一致")
    result = "\n".join([match, *old, *new]) + "\n"
    (after / "streaming.log").write_text(result, encoding="utf-8")
    print(result, end="")


if __name__ == "__main__":
    import argparse
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("before", type=Path)
    parser.add_argument("after", type=Path)
    parser.add_argument("--meadow-bake", type=Path, help="正式草花重排的 UE 制作记录")
    args = parser.parse_args()
    compare(args.before, args.after, args.meadow_bake)
