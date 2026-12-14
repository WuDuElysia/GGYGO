"""@file eden_planting.py
@brief 星庭离线布景和 UE PCG 共用的物种规格与草场样件规则。坐标沿用点表的 UE 厘米。
"""

import math
import random

# 层名、最小密度、随机缩放、最远绘制距离（厘米）、网格权重。
LAYERS = {
    "Grass": ("低草", 0.32, 0.72, 1.22, 4600, {"MeadowRush": 1}),
    "Reed": ("水岸香蒲", 0.32, 0.75, 1.30, 13400, {"Cattail": 1}),
    "Fern": ("林下蕨类", 0.32, 0.67, 1.19, 10500, {"RoyalFern": 1}),
    "Stone": ("浅滩石群", 0.32, 0.54, 1.46, 10800, {"RiverPebbles": 1}),
    "Bloom": ("星花与金盏", 0.32, 0.69, 1.17, 8400, {"StarBell": 1, "SunCup": 1}),
    "Fir": ("山麓冷杉与云杉", 0.32, 0.57, 1.42, 36000, {"SilverFir": 4, "BlueSpruce": 5}),
    "Sward": ("风拂草甸", 0.32, 0.76, 1.24, 4860, {"Silkgrass": 1}),
    "Lilies": ("星辉百合", 0.32, 0.81, 1.28, 7100, {"StarLily": 1}),
    "Waterlilies": ("池中睡莲", 0.32, 0.88, 1.17, 9200, {"WaterLily": 1}),
    "Pads": ("浮叶群落", 0.32, 0.74, 1.23, 6600, {"LilyPad": 1}),
}
INNER_LAYERS = {"Sward", "Lilies"}


def study_planting(rows, regions):
    """只在战斗平地重排，沿用原地表的落花与草皮分区。其余物种、池岸和石径不参与。"""
    if regions.shape != (2048, 2048, 4):
        raise ValueError("地表分区须为 2048 × 2048 RGBA")
    result = list(rows)
    flowers = []
    sites = []
    for index, row in enumerate(rows):
        layer = row["Layer"]
        if layer not in INNER_LAYERS or float(row["Density"]) < LAYERS[layer][1]:
            continue
        x, y = float(row["X"]) / 100, float(row["Y"]) / 100
        radius = math.hypot(x - 62, y)
        if radius >= 40:
            continue

        # PNG 顶行对应 UE 的 Y=-128 m。取周围约 1.6 m 的地表均值，避免一株草跟着单个像素跳。
        u, v = int((x + 64) * 8), int((y + 128) * 8)
        _, petals, turf, wet = regions[v - 6 : v + 7, u - 6 : u + 7].mean(axis=(0, 1))
        if wet > 0.06:
            continue
        if layer == "Lilies":
            flowers.append(index)
            continue

        # 保留土隙中的少量孤草，外围渐变回原密度。只用原有草根的高度，禁止额外地形投射。
        rng = random.Random(int(row["Seed"]))
        fade = min(1.0, (40 - radius) / 6)
        if rng.random() < fade * 0.38 * max(0.0, 1 - turf / 0.31):
            result[index] = dict(row, Density="0")
            continue

        # 给主轴和近身战斗留白。花团在有落瓣、又有低草承接的地段聚集。
        if radius > 6 and abs(y) > 1.45:
            score = 0.52 * petals + 0.30 * turf + 0.18 * rng.random()
            sites.append((score, index))

    if not flowers or len(sites) < len(flowers):
        raise ValueError("缺少战斗平地的原花簇或合格草根，拒绝生成空样件")
    # 复用原种子和数量，按空间顺序配对。所有修改均只作用于返回值。
    selected = sorted(i for _, i in sorted(sites, reverse=True)[: len(flowers)])
    for old, site in zip(flowers, selected):
        result[old] = dict(rows[old], **{key: rows[site][key] for key in ("X", "Y", "Z")})
    return result
