"""@file eden_capture.py
@brief 星庭固定镜位与 UE CSV 读回。用工程外部 Python 可重算整轮指标。
"""

import csv
import math
import re
import struct
import sys
from pathlib import Path
from statistics import median

# 近地、平地、树冠与池岸用同一组镜位和固定视角。沿用关卡厘米坐标。
WADE_SHOT = ((6040, 5630, 268), (-24., 0.), 86.)
SHOTS = {
    "Meadow": ((4300, 400, 145), (-26, 0), 51),
    "Arena": ((5680, -1, 255), (-7, 0), 77),
    "Bough": ((9850, -430, 460), (23, 6), 58),
    "Shore": ((5830, 4520, 145), (-4, 63), 75),
}
FIR_RANGES = {f"{k}{m:03}": m for k in ("BlueSpruce","SilverFir")
              for m in (6, 10, 14, 18, 22, 26, 32, 39, 47, 58, 72, 89, 110, 140)}
REED_RANGES = {f"Reed{m:02}": m for m in (2, 4, 6, 8, 11, 15, 19, 24, 31, 42, 58, 76)}
LILY_RANGES = {f"{key}{m:02}": m for key in ("WaterLily", "LilyPad") for m in (2, 4, 5, 6, 8, 11, 14, 17, 20, 24, 30, 40)}
FIELD_SHOTS = dict(Arena=SHOTS["Arena"], Shore=SHOTS["Shore"], High=((6200, 0, 1540), (-27, 0), 77))

# 从同一丛百合的花心向后拉远，覆盖草地和花朵的两次换档，复访时倒序。
BOTANY_SHOTS = {
    f"Flowers{cm:04}": ((4311 - cm*.906308, 448, 34 + cm*.422618), (-25, 0), 58)
    for cm in (88, 280, 600, 1000, 1500, 2500)
}
BOTANY_MODES = {"Level": tuple(BOTANY_SHOTS), "Revisit": tuple(reversed(BOTANY_SHOTS))}
# 贴近根系观察木纹，再隔着草场看远山。两次经过完全沿用关卡参数。
DETAIL_SHOTS = {
    "Arena": SHOTS["Arena"],
    "Bough": SHOTS["Bough"],
    "Bark": ((11470, -450, 330), (21, 30), 66),
    "Ridge": ((6600, -800, 700), (7, -44), 48),
    "Shore": SHOTS["Shore"],
}
DETAIL_MODES = {"Level": tuple(DETAIL_SHOTS), "Revisit": tuple(reversed(DETAIL_SHOTS))}
# 北池外沿两株实际 PCG 候选点，近看枝条，隔水看轮廓，战斗区和山口保留原机位。
FOREST_SHOTS = {
    "Arena": SHOTS["Arena"],
    "Ridge": DETAIL_SHOTS["Ridge"],
    "Shore": SHOTS["Shore"],
    "Bank": ((6460, 7950, 198), (9, 90), 68),
    "Fir": ((6450, 9620, 235), (19, 90), 66),
    "Spray": ((4250, 9545, 185), (13, 52), 61),
    "Spur": ((4600, 530, 686), (1, 147), 55),
}
FOREST_MODES = {"Level": tuple(FOREST_SHOTS), "Revisit": tuple(reversed(FOREST_SHOTS))}
# 湖岸与水下细节、倒映神树和远眺的同机位对照。保留场中镜位检查水渲染对主战区的影响。
POND_SHOTS = {
    "Arena": SHOTS["Arena"],
    "Shore": SHOTS["Shore"],
    "Shallows": ((6380, 5080, 144), (-42, 49), 72),
    "Mirror": ((5280, 7610, 76), (-4, -34), 71),
    "Lagoon": ((2430, -5540, 930), (-26, -35), 71),
}
GAME_SHOTS = {**POND_SHOTS, "Bough": SHOTS["Bough"]}
# 树下原位变焦、仰看内冠、林缘透光及草场轮廓。对照只使用关卡内的成品树。
LEAF_SHOTS = {
    "Arena": SHOTS["Arena"],
    "Bough": SHOTS["Bough"],
    "Veins": ((9850, -430, 460), (31, -16), 20),
    "Underside": ((9220, -1680, 510), (57, 16), 39),
    "Fringe": ((5680, -1, 255), (4, -24), 32),
    "Silhouette": ((1160, 2100, 235), (20, -10), 95),
}
LEAF_MODES = {"Level": tuple(LEAF_SHOTS), "Revisit": tuple(reversed(LEAF_SHOTS))}
# 南岸局部检查和录像共用坐标，不计入六镜以及池塘往返帧时间统计。
BANK_SHOTS = {
    "West": ((-1510, -7440, 133), (-36, -174), 67),
    "Confluence": ((8800, -6470, 135), (-41, -39), 70),
    "East": ((11340, -7260, 110), (-33, -132), 69),
}
# 从水面回看草根，独立游戏和连续取景共用相机参数。只在取景时启用。
FORESHORE_SHOTS = {
    "Sedge": ((6415, 5186, 36), (-19, -99), 68),
    "Shoal": ((5960, 5310, 158), (-27, -38), 72),
    "Silt": ((3210, -4910, 84), (-24, 99), 68),
    "Inlet": ((11620, -7265, 89), (-21, -103), 72),
}
FORESHORE_PANS = {"Shoal": 194., "Silt": -125., "Sedge": 111.}
FORESHORE_FRAMES = 64
# 睡莲使用同一朵花的三个距离。独立游戏的六个镜位不变。
POND_SHOTS.update(
    Lily=((6160, 5395, 116), (-29, -47), 68),
    Petals=((6251, 5297, 46), (-29, -47), 62),
    Raft=((5853, 5724, 349), (-29, -47), 61),
)
POND_MODES = {"Level": tuple(POND_SHOTS), "Revisit": tuple(reversed(POND_SHOTS))}
GAME_MODES = {"Level": tuple(GAME_SHOTS), "Revisit": tuple(reversed(GAME_SHOTS))}
# 从角色实际位置跨过两个断面时开始和停止。避开转身、传送及截屏，不按机器快慢裁取固定帧数。
ROUTE_SECTIONS = {
    "Ascent": ("X", -19800, -17950),
    "Climb": ("X", -18300, -15500),
    "Entrance": ("X", 1000, 5500),
    "ToShore": ("Y", 700, 4200),
}
DUEL_SHOT = ((6450, -1175, 205), (-5, 66), 63)
# 只改变常驻于庭园子图的旧野草可见性，保留 PCG 草花、泥滩与压草表现。
GRASS_SHOTS = dict(Cross=DUEL_SHOT, Arena=SHOTS["Arena"], Meadow=SHOTS["Meadow"],
                   Silt=FORESHORE_SHOTS["Silt"], Shore=SHOTS["Shore"], High=FIELD_SHOTS["High"])
GRASS_MODES = {"Level": tuple(GRASS_SHOTS), "Hidden": tuple(reversed(GRASS_SHOTS)), "Restored": tuple(GRASS_SHOTS)}
ENVIRONMENT_SHOTS = dict(Cross=DUEL_SHOT, Arena=SHOTS["Arena"], Bough=SHOTS["Bough"])
ENVIRONMENT_MODES = {
    mode: tuple(ENVIRONMENT_SHOTS) for mode in (
        "Original", "NoGrassWPO", "NoCrownWPO", "NoLeaves", "NoVolume", "NoSpotShadows", "Restored"
    )
}
CROWN_SHOTS = dict(**ENVIRONMENT_SHOTS, Roots=((10200, 420, 190), (-12, 4), 63))
CANOPY_PANS = {"Arena": 216., "Roots": -154., "Bough": 126.}
# 每镜四秒，至少跨过一次 3.2 秒的焦散循环。沿世界 Y 轴横移，取景视角不变。
SHORE_PANS = {"Shallows": 176., "Confluence": -130., "Mirror": 285.}
CROWN_MODES = {
    mode: tuple(CROWN_SHOTS) for mode in ("Live", "Inner", "Both", "Vines", "Repeat")
}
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


# 隔离变量。仅在当前测量进程改渲染队列，每轮恢复其余原值。第二趟逆序复查。
QUEUE_TESTS = {
    "Stock": {},
    "Queries": {"r.NumBufferedOcclusionQueries": 2},
    "Sync": {"r.GTSyncType": 1},
    "Finish": {"r.FinishCurrentFrame": 1},
    "Lockstep": {"r.OneFrameThreadLag": 0},
}
QUEUE_MODES = {
    label + suffix: ("Shore", "Bough") if not suffix else ("Bough", "Shore")
    for suffix, labels in (("", QUEUE_TESTS), ("Back", reversed(QUEUE_TESTS)))
    for label in labels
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


# 只统计每一帧都有的通道。关闭相关效果时 UE 可能根本不写该列。
ENVIRONMENT_STATS = {
    "RenderCSV_ms": "RenderThreadTime",
    "VisBuffer_ms": "GPU/NaniteVisBuffer",
    "ShadowDepths_ms": "GPU/ShadowDepths",
    "Volume_ms": "GPU/VolumetricFog",
    "Velocities_ms": "GPU/RenderVelocities",
    "DrawCalls": "RHI/DrawCalls",
    "Primitives": "RHI/PrimitivesDrawn",
}


def read_capture(path, shot=None, *, section=None, environment=False, tails=None):
    """UE 会在采样中追加统计列，尾部完整列头须保留起始列序。"""
    with path.open(encoding="utf-8-sig", newline="") as source:
        lines = list(csv.reader(source))
    if (
        (len(lines) < 5 if section else len(lines) != FRAMES + 3)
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

    if section:
        axis, start, end = ROUTE_SECTIONS[section]
        positions = values("View/Pos" + axis)
        distance = positions[-1] - positions[0]
        # 跟随相机有平滑与偏移，仍须覆盖目标路段，不能原地采样或误用传送跨度。
        if abs(distance - (end - start)) > 0.15 * (end - start):
            raise ValueError(f"{section} 镜头位移与目标路段不符，实测 {distance:.1f} cm")
        if section == "Climb":
            height = values("View/PosZ")
            if not 850 < height[-1] - height[0] < 1300:
                raise ValueError("阶梯镜头未正常爬升")
    else:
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
    if tails is not None:
        # 每次只收集本次机位已经核对过的帧。移动段和定点段分别汇总。
        columns = ("FrameTime", "GameThreadTime", "RenderThreadTime", "GPUTime", "PhysicalUsedMB",
                   "GPUMem/LocalUsedMB", "TextureStreaming/StreamingPool")
        optional = {"RenderThreadTime", "GPUMem/LocalUsedMB", "TextureStreaming/StreamingPool"}
        series = [([None] * len(rows) if k in optional and k not in lines[0] else values(k)) for k in columns]
        tails.extend(zip(*series))
    # 使用最近秩，保留首次进入视角时的长帧。
    metrics = (
        median(frame),
        frame[math.ceil(0.95 * len(frame)) - 1],
        frame[-1],
        median(values("GameThreadTime")),
        median(gpu),
        max(values("PhysicalUsedMB")),
        len(frame),
        sum(value > 50 for value in frame),
    )
    if not environment:
        return metrics
    extra = []
    for key in ENVIRONMENT_STATS.values():
        readings = values(key) if key in lines[0] else []
        value = median(readings) if readings else 0
        # 离屏渲染线程字段有小于 0.005 ms 的原始值，保留采样精度，不能据此估算线程成本。
        if key == "RenderThreadTime" and value > 0:
            extra.append(f"{value:.4f}")
        else:
            extra.append(value if value > 0 else "N/A")
    return metrics + tuple(extra)


def tail_metrics(tag, samples):
    ft, gt, rt, gpu, ram, vram, pool = zip(*samples)

    def nearest(data, fraction):
        return sorted(data)[math.ceil(len(data) * fraction) - 1]

    rt_p95 = "N/A" if None in rt else f"{nearest(rt, .95):.4f}"
    local_peak = "N/A" if None in vram else f"{max(vram):.1f}"
    pool_peak = "N/A" if None in pool else f"{max(pool):.1f}"
    return (f"{tag} {len(ft)} {median(ft):.2f} {nearest(ft, .95):.2f} {nearest(ft, .99):.2f} "
            f"{max(ft):.2f} {sum(x > 50 for x in ft)} {nearest(gt, .95):.2f} "
            f"{rt_p95} {nearest(gpu, .95):.2f} {max(ram):.1f} {local_peak} {pool_peak}")


def format_metrics(tag, metrics):
    return tag + " " + " ".join(f"{v:.2f}" if isinstance(v, float) else str(v) for v in metrics)


def plant_coverage(folder, ranges, marker, box, label, *, proxy=False):
    """固定同一株的中心取样框，随透视缩小。只比较色标占比，不以像素数反推实例数。"""
    from PIL import Image

    log = (folder / "editor.log").read_text(encoding="utf-8-sig", errors="replace")
    if not all(entry in log for entry in (marker, "EDEN_FIELD_VIEW_OK", "EDEN_WALK_OK")):
        raise ValueError(label+" 缺少定位、标色或试走结果")
    report = [label+" 斜距_m 近档红 中档绿 远档品红 "+("投影蓝 " if proxy else "")+"优势色档"]
    observed = []
    for name, distance in ranges.items():
        with Image.open(folder / f"Field_{name}.png") as frame:
            if frame.size != (1920, 1080):
                raise ValueError(label+" 画面尺寸与标定不符")
            dx, dy = (round(side/distance) for side in box)
            sample = frame.crop((960-dx, 540-dy, 960+dx, 540+dy)).convert("RGB")
        counts = [0] * (4 if proxy else 3)
        for r, g, b in sample.getdata():
            if r > 150 and r-g > 60 and r-b > 55:
                counts[0] += 1
            elif g > 150 and g-r > 50 and g-b > 40:
                counts[1] += 1
            elif r > 150 and r-g > 60 and b-g > 40:
                counts[2] += 1
            elif proxy and b>170 and b-r>95 and b-g>62:
                counts[3] += 1
        dominant = counts.index(max(counts)) if max(counts) >= max(10, .90*sum(counts)) else None
        if dominant is not None and (not observed or observed[-1] != dominant):
            observed.append(dominant)
        pixels = " ".join(map(str, counts))
        report.append(f"{distance} {pixels} {dominant if dominant is not None else '不确定'}")
    if observed != ([0,1,2,3] if proxy else [0,1,2]):
        raise ValueError("未按距离观察到全部独立色标\n" + "\n".join(report))
    return "\n".join(report) + "\n"


def field_coverage(folder):
    """按相机射线与场地平面的交点估算品红覆盖。叶高、遮挡和泛光会改变比例，不能当作实例数。"""
    from PIL import Image

    log = (folder / "editor.log").read_text(encoding="utf-8-sig", errors="replace")
    if not all(marker in log for marker in ("EDEN_FIELD_VIEW_OK", "EDEN_WALK_OK")):
        raise ValueError("缺少植被标色或试走结果")
    report = ["镜位 斜距起点_m 斜距终点_m 取样像素 品红占比_%"]
    for name in ("Arena", "High"):
        position, angles, fov = FIELD_SHOTS[name]
        with Image.open(folder / f"Field_{name}.png") as frame:
            if frame.size != (1920, 1080):
                raise ValueError("画面尺寸与标定不符")
            pixels = frame.convert("RGB")
        w, h = pixels.size
        slope = 2 * math.tan(math.radians(fov / 2)) / w
        pitch = math.radians(-angles[0])
        bands = [[0, 0] for _ in range(11)]
        for y in range(h):
            v = (y + .5 - h / 2) * slope
            down = math.sin(pitch) + math.cos(pitch) * v
            if down <= 0:
                continue
            for x in range(0, w, 3):
                u = (x + .5 - w / 2) * slope
                distance = .01 * position[2] * math.sqrt(1 + u*u + v*v) / down
                band = int(distance / 5)
                if band < len(bands):
                    r, g, b = pixels.getpixel((x, y))
                    bands[band][0] += 1
                    bands[band][1] += int(r > 155 and r-g > 61 and b-g > 38)
        for i, (total, count) in enumerate(bands):
            if total:
                report.append(f"{name} {5*i} {5*i+5} {total} {100*count/total:.1f}")
    return "\n".join(report) + "\n"


def collection_report(path, log):
    """连续取景覆盖切镜和自然回收。列名按 CSV 尾部完整表头读，缺测的 GC 列不补零。"""
    _, start, tail = log.partition("EDEN_COLLECTION_START ")
    window, end, _ = tail.partition("EDEN_COLLECTION_END")
    if not start or not end or "EDEN_GAME_VIEWS_OK" not in log:
        raise ValueError("引用检查取景未走完")
    labels = [f"{mode}_{name}" for mode, names in GAME_MODES.items() for name in names]
    sampled = [line.split("EDEN_COLLECTION_VIEW ")[1].split()[0] for line in window.splitlines()
               if "EDEN_COLLECTION_VIEW " in line]
    if sampled != labels:
        raise ValueError("镜位顺序不符")
    cycles = window.count("GC Reachability Analysis total time:")
    if cycles < 2 or window.count("GC purged ") < 2:
        raise ValueError("连续取景未覆盖两轮完整回收")
    if ("incremental=1" in window.splitlines()[0]) != ("GC Reachability iteration time:" in window):
        raise ValueError("回收方式与实际遍历记录不符")
    with path.open(encoding="utf-8-sig", newline="") as source:
        lines = list(csv.reader(source))
    if (len(lines) < 5 or lines[-2][:len(lines[0])] != lines[0]
            or lines[-1][:2] != ["[HasHeaderRowAtEnd]", "1"]):
        raise ValueError("连续 CSV 未写完")
    keys = lines[-2]
    rows = lines[1:-2]

    def samples(key):
        column = keys.index(key)
        values = [float(row[column]) for row in rows if column < len(row)]
        if len(values) != len(rows) or not all(map(math.isfinite, values)):
            raise ValueError(f"连续帧字段不完整 {key}")
        return values

    frame = samples("FrameTime")
    gpu = samples("GPUTime")
    gt = samples("GameThreadTime")
    rt = samples("RenderThreadTime")
    memory = samples("PhysicalUsedMB")
    if min(frame) <= 0 or min(gpu) <= 0 or sum(frame) < 119000:
        raise ValueError("连续计时不完整")
    positions = list(zip(*(samples("View/Pos" + axis) for axis in "XYZ")))
    forwards = list(zip(*(samples("View/Forward" + axis) for axis in "XYZ")))
    # 树冠是折返点。往返两次位置相同，在序列内合并为同一段。
    cuts = []
    for i, (position, direction) in enumerate(zip(positions, forwards)):
        name = next((k for k, shot in GAME_SHOTS.items() if math.dist(position, shot[0]) < 1), None)
        if not name:
            raise ValueError(f"第 {i+1} 帧未知镜位 {position}")
        pitch, yaw = map(math.radians, GAME_SHOTS[name][1])
        expected = (math.cos(pitch) * math.cos(yaw), math.cos(pitch) * math.sin(yaw), math.sin(pitch))
        if math.dist(direction, expected) > .001:
            raise ValueError(f"第 {i+1} 帧朝向不符")
        if not cuts or cuts[-1][0] != name:
            cuts.append((name, i))
    order = list(GAME_SHOTS)
    if [name for name, _ in cuts] != order + order[-2::-1]:
        raise ValueError(f"实际路线不符 {cuts}")

    gc = keys.index("Exclusive/GameThread/GarbageCollection")
    report = [window.splitlines()[0] + f" cycles={cycles} elapsed_s={sum(frame)/1000:.3f}",
              "View Frames Median_ms P95_ms Max_ms GTMax_ms RTMedian_ms GPUMedian_ms Over50ms Peak_MB GCMax_ms"]
    spans = [("All", 0, len(rows))]
    for index, (name, begin) in enumerate(cuts):
        stop = cuts[index+1][1] if index+1 < len(cuts) else len(rows)
        phase = "Turn" if name == order[-1] else "Level" if index < len(order) else "Revisit"
        spans.append((f"{phase}_{name}", begin, stop))
    for name, i, j in spans:
        data = sorted(frame[i:j])
        costs = [float(row[gc]) for row in rows[i:j] if gc < len(row)]
        report.append(format_metrics(name, (
            len(data), median(data), data[math.ceil(.95*len(data))-1], data[-1], max(gt[i:j]),
            median(rt[i:j]), median(gpu[i:j]), sum(t > 50 for t in data), max(memory[i:j]),
            max(costs) if costs else "N/A")))
    return "\n".join(report) + "\n"


def verify_botany_pan(folder, log):
    samples = re.findall(r"EDEN_BOTANY_FRAME (\w+) ([\d.]+) x=([-\d.]+) z=([-\d.]+)", log)
    if len(samples) != 120 or "EDEN_BOTANY_MOTION_OK" not in log:
        raise ValueError("草甸拉远实拍不完整")
    last = 0.
    for i, (tag, elapsed, x, z) in enumerate(samples):
        t = i / 119.
        span = 88.+2412.*t*t*(3.-2.*t)
        if tag != f"Botany_Flowers0088_{i:03d}" or float(elapsed) <= last:
            raise ValueError(f"{tag} 实拍顺序或时间不符")
        if abs(float(x) - (4311.-.906308*span)) >= 1 or abs(float(z) - (34.+.422618*span)) >= 1:
            raise ValueError(f"{tag} 拉远轨迹偏离")
        with (folder / (tag + ".png")).open("rb") as png:
            png.seek(16)
            if struct.unpack(">II", png.read(8)) != (1920, 1080):
                raise ValueError(f"{tag} 拉远画幅异常")
        last = float(elapsed)


def verify_pans(folder, log, label, pans, shots, count):
    """逐帧核对实际相机轨迹、时序和画幅。标记与镜位表来自同一种取景模式。"""
    samples = re.findall(rf"EDEN_{label.upper()}_FRAME (\w+) ([\d.]+) y=([-\d.]+)", log)
    if len(samples) != count * len(pans) or f"EDEN_{label.upper()}_MOTION_OK" not in log:
        raise ValueError(f"{label} 横移实拍不完整")
    frames = iter(samples)
    for name, span in pans.items():
        last = 0.
        for i in range(count):
            tag, elapsed, y = next(frames)
            fraction = i / (count - 1)
            expected = shots[name][0][1] + span * fraction**2 * (3. - 2. * fraction)
            if tag != f"{label}_{name}_{i:03d}" or float(elapsed) <= last or abs(float(y) - expected) >= 1:
                raise ValueError(f"{name} 第 {i} 帧的时间或取景不符")
            with (folder / (tag + ".png")).open("rb") as png:
                png.seek(16)
                if struct.unpack(">II", png.read(8)) != (1920, 1080):
                    raise ValueError(f"{tag} 横移画幅异常")
            last = float(elapsed)


def verify_wading(folder, log):
    """旧版只有涉水动线。带录像的接入版还须验证波源记录与每一帧实际尺寸。"""
    if "EDEN_WADE_OK " not in log or "EDEN_FORD_IN " not in log or "EDEN_FORD_OUT " not in log:
        raise ValueError("涉水或上岸记录缺失")
    if "-EdenWadeMotion" not in log and "EDEN_WADE_OK film=True" not in log:
        return
    if "EDEN_RIPPLE_OK " not in log or "EDEN_WADE_OK film=True" not in log:
        raise ValueError("涉水波源未经过往返验证")
    samples = re.findall(r"EDEN_WADE_FRAME (\w+) ([\d.]+)", log)
    if len(samples) != 168:
        raise ValueError("涉水录制帧数不符")
    previous = 0.
    for i, (tag, elapsed) in enumerate(samples):
        if tag != f"Wade_{i:03d}" or float(elapsed) <= previous:
            raise ValueError(f"涉水第 {i} 帧次序或时刻不符")
        with (folder / (tag + ".png")).open("rb") as frame:
            frame.seek(16)
            if struct.unpack(">II", frame.read(8)) != (1920, 1080):
                raise ValueError(f"涉水第 {i} 帧尺寸不符")
        previous = float(elapsed)


def verify_presentation(log, game):
    """独立游戏有游戏窗口，浮窗 PIE 另有编辑器窗口。仅核对开始取景前的 D3D12 事件。"""
    end = "EDEN_GAME_VIEW " if game else "EDEN_ROUTE Ascent "
    warmup = log.partition("EDEN_PRESENT ")[2].partition(end)[0]
    events, enabled, remaining = warmup.partition('D3D12.LogViewportEvents = "1"')
    samples, disabled, _ = remaining.partition('D3D12.LogViewportEvents = "0"')
    if not (enabled and disabled):
        raise ValueError("D3D12 预热未完成提交跟踪")
    views = set(re.findall(r"RHIEndDrawingViewport \(Viewport (0x[\da-fA-F]+): BackBuffer 0x[\da-fA-F]+", samples))
    if events.startswith("offscreen=True"):
        if views:
            raise ValueError("离屏测试出现了交换链提交")
    elif not events.startswith("offscreen=False") or len(views) < (1 if game else 2):
        raise ValueError("原生窗口预热没有观测到预期的 D3D12 提交")


def verify_duel_inputs(log):
    """独立窗口只走两段 W 和一次 E。记录键、实际扣血和收势，禁止用镜位代替角色到场。"""
    keys = re.findall(r"EDEN_VIEWPORT_KEY (\w+) down=(True|False) pid=(\d+)", log)
    expected = [(key, state) for key in "WWE" for state in ("True", "False")]
    if [(k, v) for k, v, _ in keys] != expected or len({p for _, _, p in keys}) != 1:
        raise ValueError("窗口按键来源或按下释放次数异常")
    initial, = re.findall(r"EDEN_DUEL_BEGIN .* hp=\([\d.]+, ([\d.]+)\)", log)
    after, = re.findall(r"EDEN_IMPACT t=[\d.]+ player=AM_Pyrios_Attack_Special_01 boss=\S+ hp=([\d.]+)", log)
    if not 0 <= float(after) < float(initial) or "EDEN_GAME_RECOVERED player=-" not in log:
        raise ValueError("普通 E 没有实中或收势未结束")
    if "-EdenAsyncEncounter" in log:
        names = ("EDEN_BOSS_LOAD_BEGIN", "EDEN_BOSS_REQUEST", "EDEN_BOSS_CALLBACK", "EDEN_BOSS_LOADED",
                 "EDEN_DUEL_SPAWN", "EDEN_IMPACT", "EDEN_BOSS_RELEASE requested")
        if any(log.count(x) != 1 for x in names) or sorted(names, key=log.index) != list(names):
            raise ValueError("缺少按需请求、完成回调、生成或交还")
    elif "EDEN_BOSS_REQUEST" in log or "EDEN_BOSS_RELEASE" in log:
        raise ValueError("同步对照出现了异步请求")


def verify_preload(log):
    """核对星庭预载与原生材质请求，保证玩家入口没被推迟、取消的请求没再推进。"""
    markers = re.findall(r"\[Rendering/NiagaraPreparation\] Request=(\S+) Owner=(\S+) State=(\w+) "
                         r"StartFrame=(\d+) EndFrame=(\d+)", log)
    pawn, = [state for _, owner, state, _, _ in markers if owner.endswith(".PawnExtensionComponent")]
    if pawn != "Ready" or log.index(".PawnExtensionComponent State=Ready ") > log.index("EDEN_APPROACH_BEGIN"):
        raise ValueError("玩家材质未完成准备")
    world = "/Game/Map/Eden/L_Eden.L_Eden"
    preloads = [(name, state, int(start), int(end)) for name, owner, state, start, end in markers if owner == world]
    cancelled = "-EdenCancelPreload" in log
    if [state for _, state, _, _ in preloads] != (["Cancelled", "Ready"] if cancelled else ["Ready"]):
        raise ValueError("剑焰预载终态缺失或重复")
    start_frame, = re.findall(r"EDEN_FLAME_START elapsed_ms=[\d.]+ frame=(\d+)", log)
    ready_frame, = re.findall(r"EDEN_FLAME_READY elapsed_ms=[\d.]+ frame=(\d+)", log)
    if not (int(start_frame) == preloads[-1][2] <= preloads[-1][3] <= int(ready_frame)):
        raise ValueError("剑焰启动或就绪帧与实际请求不符")
    deferred = re.findall(r"\[Rendering/NiagaraPreparation\] Defer=(\S+) Frame=(\d+)", log)
    bounds = {name: (start, end) for name, _, start, end in preloads}
    if len(deferred) != len(set(deferred)):
        raise ValueError("同一请求在同一帧重复挂起")
    for name, frame in deferred:
        if name not in bounds or not bounds[name][0] <= int(frame) <= bounds[name][1]:
            raise ValueError(f"非预载或已结束的请求延后提交 {name}")
    if cancelled:
        (old, _, start, stop), (new, _, resumed, _) = preloads
        if (start != stop or resumed <= stop or old == new or (old, str(start)) not in deferred
                or f"EDEN_PRELOAD_CANCELLED request={old}" not in log
                or f"EDEN_PRELOAD_REPLACEMENT request={new}" not in log):
            raise ValueError("未在分帧提交期间取消并用新请求接替")


def approach_report(folder, log, path):
    """从白光落点到首次交手连续统计。用引擎帧号对齐，空场、资源准备和所有长帧都留在总样本。"""
    active = not folder.name.startswith("DuelStill_")
    if f"EDEN_ENV grass={active} leaves={active} " not in log:
        raise ValueError("战斗草地与落叶状态不匹配")
    if "-EdenShortSlice" in log and not (
        log.index("EDEN_LOAD_SLICE ms=2.00") < log.index("EDEN_BOSS_LOAD_BEGIN")
        < log.index("EDEN_BOSS_LOADED") < log.index("EDEN_SLICE_RESTORED ms=")
        < log.index("EDEN_FLAME_SUBMIT")
    ):
        raise ValueError("未核实独立测试的加载时间片及恢复")
    with path.open(encoding="utf-8-sig", newline="") as source:
        table = list(csv.reader(source))
    header, rows = table[0], table[1:-2]
    if table[-2][:len(header)] != header or table[-1][:2] != ["[HasHeaderRowAtEnd]", "1"]:
        raise ValueError("进场帧表缺少完整列头或结束标志")

    def frame(name):
        number, = re.findall(r"EDEN_"+name+r"[^\n]*?frame=(\d+)", log)
        return int(number)

    begin = frame("APPROACH_BEGIN")
    arrived, spawn, hit, end = [frame(name)-begin for name in ("APPROACH_ARRIVED", "DUEL_SPAWN", "IMPACT", "APPROACH_END")]
    if not (0 < arrived < spawn < hit < end == len(rows) and end-hit >= FRAMES):
        raise ValueError(f"进场计时缺帧或实战未覆盖 {arrived} {spawn} {hit} {end} {len(rows)}")
    if not (log.index("EDEN_GAME_ASCENT ") < log.index("EDEN_GAME_GATE ") < log.index("EDEN_APPROACH_BEGIN")
            < log.index("EDEN_GAME_ARENA ") < log.index("EDEN_DUEL_SPAWN") < log.index("EDEN_DUEL_PRESS")
            < log.index("EDEN_IMPACT ") < log.index("EDEN_APPROACH_END") < log.index("EDEN_DUEL_POST_CAPTURE ")):
        raise ValueError("进场顺序不全")
    load = frame("BOSS_LOAD_BEGIN") - begin
    ready = None
    if "-EdenAsyncEncounter" in log:
        ready = frame("APPROACH_READY") - begin
        if "EDEN_MATERIAL_BUDGET " in log or "-EdenCancelPreload" in log:
            verify_preload(log)
        if not (0 <= load < ready < arrived and log.index("EDEN_BOSS_CALLBACK") < log.index("EDEN_FLAME_START")
                < log.index("EDEN_FLAME_READY") < log.index("EDEN_APPROACH_READY")):
            raise ValueError("进场结束前定义或材质尚未就绪")
    elif not arrived <= load < spawn or "EDEN_FLAME_SUBMIT" in log:
        raise ValueError("同步对照必须到场才读取")
    with (folder / "Opening_Cross.png").open("rb") as png:
        png.seek(16)
        if struct.unpack(">II", png.read(8)) != (1920, 1080):
            raise ValueError("首战画幅错误")

    def values(key):
        i = header.index(key)
        result = [float(r[i]) for r in rows]
        if not all(map(math.isfinite, result)):
            raise ValueError(key)
        return result

    xs = values("View/PosX")
    if min(xs[:arrived]) > 500 or max(xs[:arrived]) < 4800:
        raise ValueError("未经过光门至战区的移动段")
    for axis, target in zip("XYZ", DUEL_SHOT[0]):
        if any(abs(x-target) >= 1 for x in values("View/Pos"+axis)[spawn:]):
            raise ValueError("首战镜位改变")
    pitch, yaw = map(math.radians, DUEL_SHOT[1])
    forward = math.cos(pitch)*math.cos(yaw), math.cos(pitch)*math.sin(yaw), math.sin(pitch)
    for axis, target in zip("XYZ", forward):
        if any(abs(x-target) >= .001 for x in values("View/Forward"+axis)[spawn:]):
            raise ValueError("首战镜头朝向改变")
    ft, gt, rt, gpu = (values(k) for k in ("FrameTime", "GameThreadTime", "RenderThreadTime", "GPUTime"))
    if min(ft) <= 0 or min(gpu) <= 0:
        raise ValueError("帧表缺少帧时间或 GPU 计时")
    lead = f"{sum(ft[ready:arrived])*.001:.3f}" if ready is not None else "-"
    out = [f"load={load} arrival={arrived} spawn={spawn} hit={hit} end={end} lead_s={lead} "
           f"process_peak_MiB={max(values('PhysicalUsedMB')):.2f}",
           "Phase n sum_ms median_ms p95_ms max_ms over33 over50 gt_max rt_max gpu_median"]
    for tag, i, j in (("Approach", 0, arrived), ("AtArena", arrived, spawn),
                      ("Fight", spawn, end), ("Total", 0, end)):
        times = sorted(ft[i:j])
        out.append(f"{tag} {len(times)} {sum(times):.2f} {median(times):.2f} "
                   f"{times[math.ceil(len(times)*.95)-1]:.2f} {times[-1]:.2f} "
                   f"{sum(t>1000/30 for t in times)} {sum(t>50 for t in times)} "
                   f"{max(gt[i:j]):.2f} {max(rt[i:j]):.2f} {median(gpu[i:j]):.2f}")
    return "\n".join(out)+"\n"


def summarize(folder):
    log = (folder / "editor.log").read_text(encoding="utf-8-sig", errors="replace")
    duel = folder.name.startswith(("Duel_", "DuelStill_"))
    game = folder.name.startswith("Game_")
    game_duel = duel and "-EdenGameDuel" in log
    markers = ("EDEN_GAME_MODE ", "EDEN_DUEL_OK") if duel else ("EDEN_MEASURE_OK", "EDEN_WALK_OK")
    if "EDEN_PRESENT " in log:
        verify_presentation(log, game or game_duel)
    if game_duel:
        verify_duel_inputs(log)
        markers = ("EDEN_GAME_MODE ", "EDEN_GAME_READY ", "EDEN_PRESENT offscreen=False", "EDEN_GAME_DUEL_OK")
        if ": Error:" in log or "Log file closed" not in log:
            raise ValueError("独立游戏首战发生错误或未正常退出")
    if game:
        markers = ("EDEN_GAME_MODE ", "EDEN_GAME_READY ", "EDEN_GAME_VIEWS_OK")
        if ": Error:" in log.partition("EDEN_GAME_VIEWS_OK")[0]:
            raise ValueError("独立游戏采样前或采样中报错")
    for marker in markers:
        if marker not in log:
            raise ValueError(f"本轮缺少 {marker}")
    root = folder.parent / "Session/Saved/Profiling/CSV"
    if game_duel and "-EdenDuelApproach" in log:
        return approach_report(folder, log, root / (folder.name + "_Approach.csv"))
    if game and "EDEN_COLLECTION_START " in log:
        return collection_report(root / (folder.name + "_Continuous.csv"), log)
    result = ["Shot FrameMedian_ms FrameP95_ms FrameMax_ms GameMedian_ms GPUMedian_ms ProcessPeak_MB Frames Over50ms"]
    modes = MODES if "EDEN_MOON " in log else BASELINE
    views = SHADOW_SHOTS
    if folder.name.startswith("Wade_"):
        verify_wading(folder, log)
        metrics = read_capture(root / (folder.name + "_Enter_Ford.csv"), WADE_SHOT)
        result.append(format_metrics("Enter_Ford", metrics))
        return "\n".join(result) + "\n"
    if game or folder.name.startswith("Route_"):
        modes, views = GAME_MODES, GAME_SHOTS
    if folder.name.startswith("Pond_"):
        modes, views = POND_MODES, POND_SHOTS
        if "-EdenShorePan" in log or "EDEN_SHORE_FRAME " in log:
            verify_pans(folder, log, "Shore", SHORE_PANS, {**POND_SHOTS, **BANK_SHOTS}, 96)
        if "-EdenForeshorePan" in log or "EDEN_FORESHORE_FRAME " in log:
            verify_pans(folder, log, "Foreshore", FORESHORE_PANS, FORESHORE_SHOTS, FORESHORE_FRAMES)
    if folder.name.startswith("Forest_"):
        modes, views = FOREST_MODES, FOREST_SHOTS
    if folder.name.startswith("Botany_"):
        modes, views = BOTANY_MODES, BOTANY_SHOTS
        if "-EdenBotanyMotion" in log or "EDEN_BOTANY_FRAME " in log:
            verify_botany_pan(folder, log)
    if folder.name.startswith("Detail_") or (game and "-EdenDetailViews" in log):
        modes = DETAIL_MODES
        views = DETAIL_SHOTS
    if folder.name.startswith("Diagnose_"):
        modes = DIAGNOSTICS
    grass = game and "-EdenGrassCost" in log
    leaves = game and "-EdenLeafViews" in log
    environment = folder.name.startswith(("Environment_", "CrownCost_")) or duel or grass or leaves
    if environment:
        result[0] += " " + " ".join(ENVIRONMENT_STATS)
    if leaves:
        views, modes = LEAF_SHOTS, LEAF_MODES
        for mode, names in modes.items():
            for name in names:
                if log.count(f"EDEN_GAME_VIEW {mode}_{name} ") != 1:
                    raise ValueError(f"叶片机位读回缺失 {mode}_{name}")
    elif grass:
        views, modes = GRASS_SHOTS, GRASS_MODES
        for mode, names in modes.items():
            for name in names:
                if log.count(f"EDEN_WILD_GRASS {mode}_{name} visible={mode != 'Hidden'} ") != 1:
                    raise ValueError(f"野草开关读回缺失 {mode}_{name}")
    elif environment and not duel:
        views, modes = ENVIRONMENT_SHOTS, ENVIRONMENT_MODES
        if folder.name.startswith("CrownCost_"):
            views, modes = CROWN_SHOTS, CROWN_MODES
        for mode in modes:
            if log.count(f"EDEN_ENVIRONMENT {mode} ") < 2:
                raise ValueError(f"场景开销测量未核验 {mode}")
    if folder.name.startswith("Shadows_"):
        modes = SHADOW_MODES
    if folder.name.startswith("Queue_"):
        modes = QUEUE_MODES
    if folder.name.startswith("Pacing_"):
        modes = PACING_MODES
    if folder.name.startswith("Timing_"):
        modes = TIMING_MODES
        if not (folder / "Bough.utrace").stat().st_size:
            raise ValueError("缺少树冠线程记录")
    if duel:
        if "LogUtils: Error:" in log or "LogPython: Error:" in log:
            raise ValueError("实战检查发生错误，请核对游戏和编辑器世界")
        if "-EdenTraceOpening" in log and not (folder / "Opening.utrace").stat().st_size:
            raise ValueError("缺少首次交战的线程记录")
        opening = "-EdenDuelOpening" in log
        if opening:
            # 首场不能误取空场的记录，命中必须在第二段计时内，截图不能污染首击样本。
            begin = log.rfind("LogCsvProfiler: Display: Capture Starting")
            end = log.rfind("LogCsvProfiler: Display: Capture Stop requested")
            if not (log.index("_Ready_Cross.csv") < begin < log.index("EDEN_DUEL_SPAWN")
                    < log.index("EDEN_DUEL_BEGIN ") < log.index("EDEN_DUEL_PRESS ")
                    < log.index("EDEN_IMPACT ") < end < log.index("EDEN_DUEL_POST_CAPTURE ")):
                raise ValueError("首轮采样没有完整覆盖生成、按键和命中")
        modes = {}
        start = "LogCsvProfiler: Display: Capture Starting"
        stop = "LogCsvProfiler: Display: Capture Stop requested"
        lead = log
        if game_duel:
            if not (opening and log.index("EDEN_GAME_ASCENT ") < log.index("EDEN_GAME_GATE ")
                    < log.index("EDEN_GAME_ARENA ") < log.index(start) < log.index("EDEN_BOSS_LOAD_BEGIN")
                    < log.index("EDEN_BOSS_LOADED ") < log.index(stop) < log.index("_Load_Cross.csv")
                    < log.index("_Ready_Cross.csv")):
                raise ValueError("独立游戏未按正式路线到场或计时未覆盖定义加载")
            modes["Load"] = ("Cross",)
            lead = log.partition("_Load_Cross.csv")[2]
        if "-EdenPrepareOpening" in log:
            if not (lead.index(start) < lead.index("EDEN_FLAME_SUBMIT")
                    < lead.index("EDEN_FLAME_START") < lead.index("EDEN_FLAME_READY")
                    < lead.index(stop) < lead.index("_Prepare_Cross.csv") < lead.index("_Ready_Cross.csv")):
                raise ValueError("准备记录未覆盖剑焰材质就绪")
            modes["Prepare"] = ("Cross",)
        elif "-EdenWaitOpening" in log:
            if "EDEN_FLAME_SUBMIT" in log or not (
                lead.index(start) < lead.index("EDEN_DUEL_IDLE")
                < lead.index(stop) < lead.index("_Idle_Cross.csv") < lead.index("_Ready_Cross.csv")
            ):
                raise ValueError("等帧对照应只记录空场")
            modes["Idle"] = ("Cross",)
        modes["Ready"] = ("Cross",)
        modes["Opening" if opening else "Fight"] = ("Cross",)
        if "EDEN_IMPACT " not in log:
            raise ValueError("未取得命中时刻")
    grass_gpu = {}
    tails = game or folder.name.startswith(("Detail_", "Route_"))
    fixed_frames, moving_frames = [], []
    tail_report = ["Shot Frames Median_ms P95_ms P99_ms Max_ms Over50 GT_P95_ms RT_raw_P95_ms "
                   "GPU_P95_ms ProcessPeak_MB GPU_LocalPeak_MB StreamingPoolPeak_MB"]
    for mode, names in modes.items():
        for name in names:
            tag = mode + "_" + name
            with (folder / (tag + ".png")).open("rb") as png:
                png.seek(16)
                if struct.unpack(">II", png.read(8)) != (1920, 1080):
                    raise ValueError(f"{tag} 画幅异常")
            frames = [] if tails else None
            metrics = read_capture(root / (folder.name + "_" + tag + ".csv"), DUEL_SHOT if duel else views[name],
                                   environment=environment, tails=frames)
            if frames:
                tail_report.append(tail_metrics(tag, frames))
                fixed_frames.extend(frames)
            result.append(format_metrics(tag, metrics))
            if grass:
                grass_gpu[mode, name] = metrics[4]
    if grass:
        # 正反两次可见采样夹住隐藏组。保留负差值，避免把测试波动算成收益。
        report = ["View LevelGPU_ms HiddenGPU_ms RestoredGPU_ms Delta_ms"]
        deltas = []
        for name in views:
            first, hidden, last = (grass_gpu[mode, name] for mode in ("Level", "Hidden", "Restored"))
            delta = (first + last) * 0.5 - hidden
            deltas.append(delta)
            report.append(f"{name} {first:.4f} {hidden:.4f} {last:.4f} {delta:+.4f}")
        report.append(f"MeanDelta_ms {sum(deltas) / len(deltas):+.4f}")
        (folder / "grass_gpu.log").write_text("\n".join(report) + "\n", encoding="utf-8")
    if folder.name.startswith("Route_"):
        if "-EdenCanopyMotion" in log or "EDEN_CANOPY_FRAME " in log:
            verify_pans(folder, log, "Canopy", CANOPY_PANS, CROWN_SHOTS, 60)
        for name in ROUTE_SECTIONS:
            # 旧版未采集登阶预载区，重读旧 CSV 时不将其计为已覆盖。
            if name == "Ascent" and "EDEN_GARDEN_STREAM " not in log:
                continue
            tag = "Move_" + name
            if f"EDEN_SECTION {name} end " not in log:
                raise ValueError(f"{name} 未穿过终点")
            frames = []
            metrics = read_capture(root / (folder.name + "_" + tag + ".csv"), section=name, tails=frames)
            result.append(format_metrics(tag, metrics))
            tail_report.append(tail_metrics(tag, frames))
            moving_frames.extend(frames)
    if fixed_frames:
        tail_report.append(tail_metrics("FixedViews", fixed_frames))
        if moving_frames:
            tail_report.append(tail_metrics("MovingRoute", moving_frames))
        (folder / "frame_tails.log").write_text("\n".join(tail_report) + "\n", encoding="utf8")
    return "\n".join(result) + "\n"


if __name__ == "__main__":
    folder = Path(sys.argv[1]).resolve()
    if folder.name.startswith(("FieldView_", "ReedView_", "LilyView_", "FirView_")):
        if folder.name.startswith("FirView_"):
            report = "".join(plant_coverage(folder, {k: v for k, v in FIR_RANGES.items() if k.startswith(key)},
                                            "EDEN_FIR_TARGET "+key, (750, 1800), key, proxy=True)
                             for key in ("BlueSpruce","SilverFir"))
        elif folder.name.startswith("LilyView_"):
            report = "".join(plant_coverage(folder, {k: v for k, v in LILY_RANGES.items() if k.startswith(key)},
                                            "EDEN_LILY_TARGET "+key, (307, 205), key)
                             for key in ("WaterLily", "LilyPad"))
        elif folder.name.startswith("ReedView_"):
            report = plant_coverage(folder, REED_RANGES, "EDEN_REED_TARGET ", (600, 890), "香蒲")
        else:
            report = field_coverage(folder)
        (folder / "field_lod.log").write_text(report, encoding="utf-8")
        print(report)
        sys.exit(0)
    report = summarize(folder)
    (folder / "performance.log").write_text(report, encoding="utf-8")
    print(report)
    if folder.name.startswith("Game_"):
        log = (folder / "editor.log").read_text(encoding="utf-8-sig", errors="replace")
        errors = [r for r in log.partition("EDEN_GAME_VIEWS_OK")[2].splitlines() if ": Error:" in r]
        if errors:
            raise RuntimeError(f"已导出镜位统计。退出阶段仍有 {len(errors)} 条错误，首条为 {errors[0]}")
