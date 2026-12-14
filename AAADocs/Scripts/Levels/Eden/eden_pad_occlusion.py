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
// 最西侧的香蒲中心位于 u=0.00513。只在图集最外两列收口，保留西侧入水轮廓。
return float2(clamp((Pos.x + 1800.) / 17600.,.001,.999),.5*(clamp(y,.01,.99)+north));
"""


def bake(folder):
    """从实机的最终布局烘焙到最近浮叶或香蒲茎丛的距离。所有距离单位为厘米。"""
    from PIL import Image

    data = bytearray(SIZE*SIZE)
    counts = Counter()
    centers = []
    half = SIZE//2

    def footprint(x, y, radius):
        u = (x+1800.)/DX
        v = (y+(9100. if y < 0. else 200.))/DY
        i, j = math.floor(u), math.floor(v)
        if not 0 <= i < SIZE or not 0 <= j < SIZE:
            raise ValueError(f"水生植物越过图集边界 {(x, y)}")
        centers.append(j*SIZE+i)
        # 轮廓内 18 到外 54 厘米。按最近距离合并相交的投影，重叠处没有双重波圈。
        extent = radius+54.
        dx, dy = math.ceil(extent/DX), math.ceil(extent/DY)
        bottom = half if y > 0 else 0
        if i-dx < 0 or i+dx >= SIZE or j-dy < bottom or j+dy >= bottom+half:
            raise ValueError(f"投影超出水面分区 {(x, y)}")
        for ty in range(j-dy, j+dy+1):
            for tx in range(i-dx, i+dx+1):
                d = math.hypot((tx+.5-u)*DX, (ty+.5-v)*DY)
                value = round(255.*min(1., max(0., (extent-d)/72.)))
                index = ty*SIZE+tx
                data[index] = max(data[index], value)

    with (folder/"placements.csv").open(encoding="utf8") as file:
        for row in csv.DictReader(file):
            key = row["Mesh"].removeprefix("SM_Eden_")
            if key not in PADS and key != "Cattail":
                continue
            x, y, height, scale, z, w = (float(row[f]) for f in ("X", "Y", "Z", "Sx", "Qz", "Qw"))
            if abs(z*z+w*w-1.) > .0001 or not .73 <= scale <= 1.31:
                raise ValueError(row)
            counts[key] += 1
            if key == "Cattail":
                # 茎根低于原点 4.2 厘米。只在穿过水面的簇上方画近似包络，陆地植株不应发波。
                if height-4.2*scale < -16.:
                    footprint(x, y, 17.*scale)
                    counts["WaterContact"] += 1
            else:
                c, s = 1.-2.*z*z, 2.*w*z
                for (a, b, _), radius, _, _ in PADS[key]:
                    footprint(x+100.*scale*(c*a-s*b), y+100.*scale*(s*a+c*b), radius*scale*100.)
    if counts != {"WaterLily": 78, "LilyPad": 156, "Cattail": 966, "WaterContact": 271}:
        raise ValueError(f"水面布局有变化，请重新核对 {counts}")
    if min(data[p] for p in centers) < 195:
        raise ValueError("水生植物中心未被覆盖")
    if any(any(data[j:j+3]) or any(data[j+SIZE-3:j+SIZE]) for j in range(0, SIZE*SIZE, SIZE)):
        raise ValueError("距离场已经触及横向采样边界，请调整图集范围")
    # 使用线性 G8 保留渐变，避免四像素块压缩在窄波纹上产生折角。
    png = folder.parent/"FBX"/"T_EdenPondShade.png"
    raw = Image.frombytes("L", (SIZE, SIZE), bytes(data))
    raw.save(png)
    print("EDEN_POND_SHADE", counts, len(centers), "min_center", min(data[p] for p in centers), png)


if __name__ == "__main__":
    import sys
    bake(Path(sys.argv[1]).resolve())
