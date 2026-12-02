"""将佩洛伊斯原片的局部镜头曲线按源采样率转换为 Sequencer 导入数据。"""
import argparse
from bisect import bisect_right
import json
import math
from pathlib import Path
import sys
import zlib

try:
    import yaml
except ModuleNotFoundError as error:
    if error.name != "yaml":
        raise
    # UE 与系统 Python 均可复用本工程提取工具的独立依赖目录。
    dependencies = Path(__file__).resolve().parents[2] / "Saved/Codex/PyriosOriginalPresentation/python"
    if not (dependencies / "yaml").is_dir():
        raise ModuleNotFoundError("镜头导出需要 PyYAML，请安装到导出工具的 Python 环境。") from error
    sys.path.append(str(dependencies))
    import yaml


def scalar(value):
    return float(str(value).replace("∞", "inf"))


class Curve:
    def __init__(self, track, components):
        if track.get("path") or any(key["weightedMode"] for key in track["curve"]["m_Curve"]):
            raise ValueError("不支持子路径或加权切线")
        self.keys = track["curve"]["m_Curve"]
        self.times = [float(key["time"]) for key in self.keys]
        if not self.times or any(b <= a for a, b in zip(self.times, self.times[1:])):
            raise ValueError("曲线键时间无效")
        self.components = components

    def values(self, key, field):
        raw = key[field]
        return [scalar(raw[c]) for c in self.components] if self.components else [scalar(raw)]

    def at(self, time):
        index = bisect_right(self.times, time + 0.000002) - 1
        if index < 0:
            return self.values(self.keys[0], "value")
        left = self.keys[index]
        start = self.values(left, "value")
        if index + 1 == len(self.times) or abs(time - self.times[index]) <= 0.000002:
            return start
        right = self.keys[index + 1]
        dt = self.times[index + 1] - self.times[index]
        t = (time - self.times[index]) / dt
        h = t*t*(3-2*t)
        values = []
        for a, b, m, n in zip(start, self.values(right, "value"),
                               self.values(left, "outSlope"), self.values(right, "inSlope")):
            values.append(a + h*(b-a) + dt*t*(1-t)*((1-t)*m-t*n)
                          if math.isfinite(m) and math.isfinite(n) else a)
        return values


def convert(path):
    source = path.read_text(encoding="utf-8-sig")
    clip = yaml.load(source[source.index("AnimationClip:"):],
                     Loader=getattr(yaml, "CSafeLoader", yaml.SafeLoader))["AnimationClip"]
    rate = int(clip["m_SampleRate"])
    settings = clip["m_AnimationClipSettings"]
    if rate != clip["m_SampleRate"] or rate <= 0 or settings["m_StartTime"] != 0:
        raise ValueError("未识别的原片时间基准")
    pos, = clip["m_PositionCurves"]
    rot, = clip["m_RotationCurves"]
    lens, = clip["m_FloatCurves"]
    if lens["attribute"] != "script_" + str(zlib.crc32(b"m_Lens.FieldOfView")):
        raise ValueError("镜头视野角绑定不符")
    position, rotation, fov = Curve(pos, "xyz"), Curve(rot, "xyzw"), Curve(lens, "")
    duration = float(settings["m_StopTime"])
    last = round(duration * rate)
    if abs(last/rate - duration) > 0.00001:
        raise ValueError("片尾未落在原片采样帧上")
    for scale in clip.get("m_ScaleCurves") or []:
        for key in scale["curve"]["m_Curve"]:
            if any(abs(scalar(v)-1) > 0.00001 for v in key["value"].values()):
                raise ValueError("存在非单位镜头缩放")
    samples = []
    for i in range(last + 1):
        t = i / rate
        x, y, z = position.at(t)
        qx, qy, qz, qw = rotation.at(t)
        norm = math.sqrt(qx*qx + qy*qy + qz*qz + qw*qw)
        vfov, = fov.at(t)
        if norm < 0.001 or not 0 < vfov < 180:
            raise ValueError(f"{path.name} 第 {i} 帧姿态或视野无效")
        samples.append([100*z, 100*x, 100*y, qz/norm, qx/norm, qy/norm, qw/norm, vfov])
    return {"name": clip["m_Name"], "fps": rate, "frames": samples}


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("source", type=Path)
    parser.add_argument("output", type=Path)
    args = parser.parse_args()
    shots = [convert(path) for path in sorted(args.source.glob("Avatar_Male_Size03_Pyrois_Cam_*.anim"))]
    if not shots:
        parser.error("没有找到镜头原片")
    args.output.write_text(json.dumps(shots, allow_nan=False, separators=(",", ":")), encoding="utf-8")
    print(f"{len(shots)} 段镜头，{sum(len(s['frames']) for s in shots)} 帧")
