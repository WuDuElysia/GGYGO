"""@file bake_eden_treeline.py
@brief 用实机 PCG 的树位和星庭两种树的远景投影，烘焙三池共用的分层林带。"""

import csv
import math
import sys
from collections import Counter
from pathlib import Path

from PIL import Image

# 以战区中心为圆心，按地面半径分四排。高度保留上下护边，避免相邻排的 mip 泄漏。
WIDTH, ROWS, SAMPLES = 4096, 128, 2
BOTTOM, HEIGHT = -3., 26.
INNER, STEP = 99., 8.25
# 对应 bake_eden_conifers.py 的两种树在自制图集内的投影范围（米）。
SPECIES = {"SilverFir": (0, 3.55, 13.56), "BlueSpruce": (1, 3.92, 9.71)}


def bake(folder):
    """输入为 Residency 导出的实际世界变换。不能用散布种子或候选点估计树位。"""
    with (folder / "pond_instances.csv").open(encoding="utf8") as stream:
        placements = []
        for row in csv.DictReader(stream):
            name = row["Plant"]
            if name not in SPECIES:
                continue
            x, y = float(row["X"])*.01-62., float(row["Y"])*.01
            distance = math.hypot(x, y)
            placements.append((distance, math.atan2(y, x), name, row))
    counts = Counter(t[2] for t in placements)
    if counts != {"SilverFir": 453, "BlueSpruce": 605}:
        raise ValueError(f"星庭林带数量有变化，复核布景 {counts}")
    destination = folder.parent / "FBX"
    atlas = Image.open(destination / "Conifers/T_EdenConifer.png")
    if atlas.mode != "RGBA" or atlas.size != (2048, 2048):
        raise ValueError("需要星庭原针叶图集的两组树冠投影")
    # 红色为云杉比例，绿色为枝叶覆盖，蓝色为枝梢受光。背景全零，缩小后直接作预乘权重。
    tiles = {}
    for name, (kind, _, _) in SPECIES.items():
        for axis in range(2):
            a = 1024+axis*512
            b = kind*1024
            tile = atlas.crop((a, b, a+512, b+1024))
            rgb = Image.merge("RGB", (Image.new("L", tile.size, kind*255),
                                      Image.new("L", tile.size, 255), tile.getchannel("G")))
            rgb.putalpha(tile.getchannel("A"))
            tiles[name, axis] = rgb

    w, h = WIDTH*SAMPLES, ROWS*SAMPLES
    layers = [Image.new("RGB", (w, h)) for _ in range(4)]
    for radius, angle, name, row in sorted(placements, reverse=True, key=lambda p: p[0]):
        band = math.floor((radius-INNER)/STEP)
        scale = float(row["Scale"])
        yaw = 2.*math.atan2(float(row["Qz"]), float(row["Qw"]))
        z = float(row["Z"])*.01
        _, half, high = SPECIES[name]
        top, bottom = z+high*scale, z-1.4*scale
        if not 0 <= band < 4 or not 0 < scale or top > HEIGHT+BOTTOM-1.:
            raise ValueError(f"林带超出径向分层或高度范围 {row}")
        axis = int(abs(math.cos(yaw-angle)) > math.sqrt(.5))
        center = (.5+angle/math.tau)*w
        extent = math.atan2(half*scale, radius)*w/math.tau
        left, right = round(center-extent), round(center+extent)
        y0 = round((HEIGHT+BOTTOM-top)*h/HEIGHT)
        y1 = round((HEIGHT+BOTTOM-bottom)*h/HEIGHT)
        spray = tiles[name, axis].resize((right-left, y1-y0), Image.Resampling.LANCZOS)
        if math.sin(yaw-angle+axis*math.pi*.5) < 0.:
            spray = spray.transpose(Image.Transpose.FLIP_LEFT_RIGHT)
        for shift in (-w, 0, w):
            if right+shift > 0 and left+shift < w:
                layers[band].paste(spray, (left+shift, y0), spray)

    output = Image.new("RGB", (WIDTH, ROWS*4))
    for i, layer in enumerate(layers):
        row = layer.resize((WIDTH, ROWS), Image.Resampling.LANCZOS)
        mask = row.getchannel("G")
        if not mask.getbbox() or mask.getbbox()[1] < 4:
            raise ValueError(f"第 {i} 层树冠缺失或越过护边")
        output.paste(row, (0, i*ROWS))
        print("EDEN_TREELINE", i, mask.getbbox(), sum(value > 96 for value in mask.tobytes()))
    output.save(destination / "T_EdenTreeline.png")
    print("EDEN_TREELINE_OK", dict(counts), output.size)


if __name__ == "__main__":
    bake(Path(sys.argv[1]).resolve())
