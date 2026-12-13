"""@file paint_sky.py
@brief 在球面上绘制多层极光、星云和月晕，输出无缝全景及独立星辰遮罩。
"""

import struct
import zlib
from pathlib import Path

import numpy as np

OUT = Path(__file__).resolve().parents[4] / 'Saved/Codex/Eden/FBX'
W, H = 4096, 2048
rng = np.random.default_rng(3011)
pi = np.pi
field = rng.uniform(-1, 1, (512, 512)).astype('f')


def noise(x, y):
    i = np.floor(x).astype(int)
    j = np.floor(y).astype(int)
    u = x - i
    v = y - j
    u = u * u * (3 - 2 * u)
    v = v * v * (3 - 2 * v)

    def at(a, b):
        return field[(j + b) % 512, (i + a) % 512]

    return ((1 - u) * at(0, 0) + u * at(1, 0)) * (1 - v) + ((1 - u) * at(0, 1) + u * at(1, 1)) * v


def png(name, arr):
    def chunk(tag, blob):
        return struct.pack('>I', len(blob)) + tag + blob + struct.pack('>I', zlib.crc32(tag + blob) & 0xFFFFFFFF)

    raw = b''.join(b'\0' + r.tobytes() for r in np.clip(arr, 0, 255).astype('u1'))
    (OUT / name).write_bytes(
        b'\x89PNG\r\n\x1a\n'
        + chunk(b'IHDR', struct.pack('>IIBBBBB', arr.shape[1], arr.shape[0], 8, 2, 0, 0, 0))
        + chunk(b'IDAT', zlib.compress(raw, 4))
        + chunk(b'IEND', b'')
    )


def cosmos():
    OUT.mkdir(parents=True, exist_ok=True)
    sky = np.zeros((H, W, 3), dtype='f')
    az = (np.arange(W, dtype='f')[None, :] + 0.5) / W * 2 * pi - pi
    co, si = np.cos(az), np.sin(az)
    for y in range(0, H, 64):
        part = sky[y : y + 64]
        el = pi / 2 - (np.arange(y, y + 64, dtype='f')[:, None] + 0.5) * pi / H
        x = co * np.cos(el)
        m = si * np.cos(el)
        z = np.sin(el)

        def add(power, colour):
            part[:] += power[..., None] * np.array(colour, dtype='f')

        part[:] = [5, 7, 25]
        haze = np.exp(-(((el + 0.015) / 0.26) ** 2))
        add(haze, (19, 34, 55))
        add(np.exp(-(((el + 0.01) / 0.09) ** 2)) * (1 + np.cos(az - 0.6) * 0.6), (12, 11, 24))
        add(np.exp(-(((el + 0.56) / 0.23) ** 2)), (22, 42, 67))
        a = m + 0.4 * x - 0.37 * z
        b = z + 0.47 * m - 0.3 * x
        n = sum(noise(a * f + 42 * x, b * f + 16) * f ** (-0.58) for f in [3, 7, 16, 34, 69, 158, 378])
        galaxy = np.exp(-(((b + 0.24 * n) / 0.21) ** 2)) * np.maximum(0.46 + n, 0)
        add(galaxy, (32, 24, 54))
        add(np.clip(galaxy - 0.5, 0, 1) ** 2, (63, 33, 56))
        # 三道极光使用不同弧度，向上逐渐弥散，底缘留有间断。
        for idx, (base, span, phase) in enumerate([(0.31, 0.21, 0.5), (0.52, 0.33, 1.45), (0.155, 0.095, 2.8)]):
            wave = az + 0.12 * np.sin(az * 5 + phase) + 0.07 * np.sin(az * 7 + phase * 2)
            edge = (
                base
                + 0.125 * np.cos(3 * wave + phase)
                + 0.086 * np.sin(6 * wave - phase)
                + 0.012 * np.cos(20 * wave + phase)
            )
            d = el - edge
            u = az + 0.08 * d + 0.04 * np.sin(7 * az + d) + idx
            tex = (
                0.57
                + 0.17 * np.cos(u * 61)
                + 0.10 * np.sin(185 * u + 12 * np.sin(24 * u))
                + 0.085 * np.sin(393 * u + np.cos(133 * u) * 9)
            )
            band = (0.59 + 0.41 * np.sin(az * 4 + phase + idx)) * np.clip((el - 0.02) * 7, 0, 1)
            if idx == 2:
                band *= 0.45
            h = np.exp(-np.maximum(d, 0) / span * 1.5) * np.clip(1 + d / 0.018, 0, 1)
            add(band * tex * h, [(14, 235, 156), (44, 95, 137), (12, 136, 129)][idx])
            add(band * np.exp(-(((d - 0.021) / 0.050) ** 2)), [(17, 56, 45), (29, 38, 56), (9, 33, 32)][idx])
            add(band * np.exp(-(((d - 0.01) / 0.19) ** 2)), (2, 22, 28))
        cloud = sum(
            noise(m * t + x * 0.18 * t + 200, z * t * 2.6 + x * t * 0.12 + 31) * v
            for t, v in [(3, 0.58), (6, 0.3), (12, 0.16), (27, 0.09), (60, 0.05), (140, 0.04)]
        )
        add(np.maximum(0.28 + cloud, 0) * np.exp(-(((el + 0.072) / 0.16) ** 2)), (20, 14, 32))
        add(np.maximum(0.12 + cloud, 0) * np.exp(-(((el + 0.42) / 0.17) ** 2)), (95, 69, 105))
        # 月面与云状暗纹
        md = np.arccos(np.clip(np.cos(el) * np.cos(0.29) * np.cos(az + 0.54) + np.sin(el) * np.sin(0.29), -1, 1))
        add(np.exp(-md * 8), (46, 65, 78))
        add(np.exp(-abs(md - 0.022) * 105), (17, 19, 23))
        lunar = np.clip(1 - (md - 0.018) * 1000, 0, 1)
        face = 0.95 + 0.035 * noise(a * 180, b * 180) + 0.042 * noise(a * 60, b * 60)
        part[:] = part * (1 - lunar[..., None]) + np.array([98, 155, 188]) * (face * lunar)[..., None]
    stars = np.zeros_like(sky)
    for i in range(31000):
        a = rng.uniform(-pi, pi)
        b = np.arcsin(rng.uniform(-0.88, 1))
        if (
            np.sin(b) + 0.47 * np.sin(a) * np.cos(b) - 0.3 * np.cos(a) * np.cos(b)
        ) ** 2 > 0.05 and rng.random() < 0.46:
            continue
        if (a + 0.54) ** 2 + (b - 0.29) ** 2 < 0.004:
            continue
        x = int((a + pi) * W / (2 * pi))
        y = int((pi / 2 - b) * H / pi)
        if not 16 < y < H - 16:
            continue
        power = rng.random() ** 4
        flare = power > 0.94
        r = 12 if flare else 3
        yy, xx = np.ogrid[-r : r + 1, -r : r + 1]
        dist = xx * xx + yy * yy
        lum = np.exp(-dist / (0.24 + 0.85 * power)) * (52 + 209 * power)
        if flare:
            lum += (
                29 * np.exp(-dist / 27)
                + 63 * np.exp(-abs(xx) * 2 - abs(yy) * 0.43)
                + 44 * np.exp(-abs(xx) * 0.63 - abs(yy) * 3)
            )
        col = [0.8, 0.91, 1] if rng.random() < 0.68 else [1, 0.84, 0.63]
        stars[y - r : y + r + 1, np.arange(x - r, x + r + 1) % W] += lum[:, :, None] * np.array(col)
    png('T_EdenSky.png', sky)
    png('T_EdenStars.png', stars)
    print('EDEN_SKY_READY')


if __name__ == '__main__':
    cosmos()
