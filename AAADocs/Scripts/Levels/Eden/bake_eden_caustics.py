"""@file bake_eden_caustics.py
@brief 离线追踪星庭浅水波面折射的平行光，生成 8×8 循环的线性焦散强度图。使用 Blender 自带的 NumPy。
"""

import struct
import zlib
from pathlib import Path

import numpy as np

SIDE = 8
FRAMES = SIDE ** 2
GUARD = 8
TILE = 256
SIZE = TILE - GUARD * 2
SAMPLES = 4


def waves():
    """以整周期方向波构造无缝水面。缓存每组时间频率的两个分量，避免逐帧重算空间相位。"""
    rng = np.random.default_rng(12817)
    x = (np.arange(SIZE*SAMPLES, dtype=np.float32) + .5) / SAMPLES - .5
    y = x[:, None]
    terms = []
    for cycles, count, amplitude, band in ((1, 9, 2.74, (4, 9)), (2, 13, 1.27, (9, 16)), (3, 8, .46, (17, 24))):
        sine = np.zeros((2, len(x), len(x)), dtype=np.float32)
        cosine = np.zeros_like(sine)
        for i in range(count):
            angle = (i + rng.uniform(-.32, .32)) * (np.pi * 2 / count)
            k = np.rint(np.array([np.cos(angle), np.sin(angle)]) * rng.uniform(*band))
            phase = (k[0]*x + k[1]*y) * (2*np.pi / SIZE) + rng.uniform(0., 2*np.pi)
            # 小角度折射时光点偏移与斜率成正比，按投在参考池底上的像素距离指定振幅。
            delta = (k * (amplitude / np.linalg.norm(k))).astype(np.float32)[:, None, None]
            sine += delta * np.sin(phase)
            cosine += delta * np.cos(phase)
        terms.append((cycles, sine, cosine))
    return x, y, terms


def cast(field, frame):
    """每个像素追踪 16 条光线，跨边界落点按周期折回，双线性分配到相邻四个像素。"""
    x, y, terms = field
    time = frame * (2*np.pi / FRAMES)
    dx, dy = sum(a * np.cos(time*n) + b * np.sin(time*n) for n, a, b in terms)
    sx, sy = (x + dx).ravel(), (y + dy).ravel()
    u, v = np.floor(sx).astype(np.int32), np.floor(sy).astype(np.int32)
    fx, fy = sx-u, sy-v
    energy = np.zeros(SIZE*SIZE)
    for j, vertical in enumerate((1-fy, fy)):
        for i, horizontal in enumerate((1-fx, fx)):
            indices = (v+j) % SIZE * SIZE + (u+i) % SIZE
            energy += np.bincount(indices, weights=horizontal*vertical, minlength=energy.size)
    if abs(energy.sum() / sx.size - 1.) > 1.e-6:
        raise ValueError("折射落点丢失")
    # 只存会聚的光，均匀透射仍由 UE 水体计算。压缩最亮的交叉点，给细线留出灰阶。
    extra = np.maximum(0., energy.reshape(SIZE, SIZE)/(SAMPLES*SAMPLES) - .86)
    return np.rint(255 * (extra / (extra + 3.1))).astype(np.uint8)


def bake():
    field = waves()
    layers = np.stack([cast(field, i) for i in range(FRAMES)])
    if not np.array_equal(cast(field, FRAMES), layers[0]):
        raise ValueError("焦散首尾不闭合")
    diff = np.abs(np.diff(layers.astype(np.float32), axis=0, append=layers[:1])).mean(axis=(1, 2))
    if diff.min() <= 0 or diff[-1] > 1.25*diff.mean():
        raise ValueError("缺帧或循环处跳变")
    print("EDEN_CAUSTICS", layers.shape, "灰度分位", np.percentile(layers, (25, 50, 90, 99, 100)),
          "相邻帧平均差", round(diff.mean(), 3), "首尾", round(diff[-1], 3))
    tile = np.pad(layers, ((0, 0), (GUARD, GUARD), (GUARD, GUARD)), mode="wrap")
    return tile.reshape(SIDE, SIDE, TILE, TILE).transpose(0, 2, 1, 3).reshape(SIDE*TILE, SIDE*TILE)


def save_linear(path, atlas):
    """单通道无伽马 PNG。行首为滤波模式 0，UE 以 G8 导入。"""
    def chunk(name, data):
        return struct.pack(">I", len(data)) + name + data + struct.pack(">I", zlib.crc32(name + data))

    header = struct.pack(">2I5B", atlas.shape[1], atlas.shape[0], 8, 0, 0, 0, 0)
    scan = np.pad(atlas, ((0, 0), (1, 0))).tobytes()
    path.write_bytes(b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", header)
                     + chunk(b"IDAT", zlib.compress(scan)) + chunk(b"IEND", b""))


if __name__ == "__main__":
    output = Path(__file__).resolve().parents[4] / "Saved/Codex/Eden/FBX"
    output.mkdir(parents=True, exist_ok=True)
    save_linear(output / "T_EdenCaustics.png", bake())
