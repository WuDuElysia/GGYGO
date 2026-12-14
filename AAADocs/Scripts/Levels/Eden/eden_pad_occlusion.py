"""@file eden_pad_occlusion.py
@brief 水生原型的叶片布局。用 PIE 最终的实例变换烘焙水面遮光数据，不依赖游戏运行时读文件。
"""

import csv
import math
from collections import Counter
from pathlib import Path

# 中心及半径使用米。Blender 输出前已反转本地 Y，导入 UE 后方向与此表相同。
PADS = {
    "WaterLily": (
        ((0., 0., .008), .303, -.64, (.105, .43, .218)),
        ((.349, .332, .005), .177, 1.71, (.186, .49, .178)),
        ((-.33, .19, .002), .121, 2.8, (.047, .305, .194)),
    ),
    "LilyPad": (
        ((0., 0., .005), .254, .22, (.062, .31, .188)),
        ((-.332, -.21, .004), .137, -2.1, (.159, .47, .168)),
    ),
}

# 两处南池相交，放在同一半幅。半幅两端留空以免跨行采样。
SIZE = 2048
DX = 17600. / SIZE
DY = 10000. / SIZE
UV = """
float north = step(0.,Pos.y);
float y = (Pos.y + 9100. - north * 13900.) / 5000.;
return float2(clamp((Pos.x + 1800.) / 17600.,.005,.995),.5*(clamp(y,.01,.99)+north));
"""


def bake(folder):
    """只烘焙叶片对下方水面的柔和遮光。多片重叠时取最大值，避免重复压暗。"""
    from PIL import Image

    data = bytearray(SIZE*SIZE)
    counts = Counter()
    centers = []
    with (folder/"floating.csv").open(encoding="utf8") as file:
        for row in csv.DictReader(file):
            key = row["Plant"]
            x, y, scale, z, w = (float(row[f]) for f in ("X", "Y", "Scale", "Qz", "Qw"))
            if abs(z*z+w*w-1.) > .0001 or not .73 <= scale <= 1.24:
                raise ValueError(row)
            counts[key] += 1
            c, s = 1.-2.*z*z, 2.*w*z
            for (a, b, _), radius, _, _ in PADS[key]:
                u = (x+1800.+100.*scale*(c*a-s*b))/DX
                v = (y+(9100. if y < 0. else 200.)+100.*scale*(s*a+c*b))/DY
                r = radius*scale*100.
                i, j = math.floor(u), math.floor(v)
                half = SIZE//2
                if not 20 < i < SIZE-20 or not 0 <= j < SIZE or not 24 < j % half < half-24:
                    raise ValueError(f"浮叶越过图集边界 {row}")
                centers.append(j*SIZE+i)
                for ty in range(j-13, j+14):
                    for tx in range(i-8, i+9):
                        distance = math.hypot((tx+.5-u)*DX, (ty+.5-v)*DY)
                        t = min(1., max(0., (r+18.-distance)/26.))
                        index = ty*SIZE+tx
                        data[index] = max(data[index], round(255.*t*t*(3.-2.*t)))
    if counts != {"WaterLily": 78, "LilyPad": 156} or min(data[p] for p in centers) < 205:
        raise ValueError(f"浮叶遮光分布与星庭原型不符 {counts}")
    # 同一线性值写到 RGB，按 UE Masks 导入，材质读绿色通道。
    png = folder.parent/"FBX"/"T_EdenPondShade.png"
    raw = Image.frombytes("L", (SIZE, SIZE), bytes(data))
    Image.merge("RGB", (raw, raw, raw)).save(png)
    print("EDEN_POND_SHADE", len(centers), "min_center", min(data[p] for p in centers), png)


if __name__ == "__main__":
    import sys
    bake(Path(sys.argv[1]).resolve())
