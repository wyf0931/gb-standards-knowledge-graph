#!/usr/bin/env python3
"""截图客观亮度/色彩统计（纯标准库，无第三方依赖）

用途：为「旧界面黑黢黢」与「新亮色默认」提供可量化证据。
实现：纯 Python 解码 PNG（8-bit RGB / RGBA / 灰度，非隔行，zlib），逐像素统计：
  - 平均相对亮度（WCAG 相对亮度 0..1）
  - 暗像素占比（L < 0.10）/ 亮像素占比（L > 0.50）
  - 平均 HSL 饱和度
  - 有彩像素（s>0.15）色相分布（8 个色相桶）

用法：
    python3 tests/uiux_image_stats.py docs/screenshot-overview.png .qa-tmp/uiux/shot-light.png ...
输出：markdown 表（stdout）。
"""
from __future__ import annotations

import colorsys
import struct
import sys
import zlib
from pathlib import Path


def read_png(path: Path):
    data = path.read_bytes()
    if data[:8] != b"\x89PNG\r\n\x1a\n":
        raise ValueError(f"不是 PNG: {path}")
    pos = 8
    idat = bytearray()
    width = height = bit_depth = color_type = interlace = None
    while pos < len(data):
        (length,) = struct.unpack_from(">I", data, pos)
        ctype = data[pos + 4 : pos + 8]
        chunk = data[pos + 8 : pos + 8 + length]
        pos += 12 + length
        if ctype == b"IHDR":
            width, height, bit_depth, color_type, _, _, interlace = struct.unpack(">IIBBBBB", chunk)
        elif ctype == b"IDAT":
            idat += chunk
        elif ctype == b"IEND":
            break
    if bit_depth != 8 or interlace != 0 or color_type not in (0, 2, 6):
        raise ValueError(f"不支持的 PNG 格式: bit_depth={bit_depth} color_type={color_type} interlace={interlace}")
    channels = {0: 1, 2: 3, 6: 4}[color_type]
    raw = zlib.decompress(bytes(idat))
    stride = width * channels
    rows = []
    prev = bytearray(stride)
    i = 0
    for _ in range(height):
        ftype = raw[i]
        i += 1
        line = bytearray(raw[i : i + stride])
        i += stride
        if ftype == 1:  # Sub
            for x in range(channels, stride):
                line[x] = (line[x] + line[x - channels]) & 0xFF
        elif ftype == 2:  # Up
            for x in range(stride):
                line[x] = (line[x] + prev[x]) & 0xFF
        elif ftype == 3:  # Average
            for x in range(stride):
                left = line[x - channels] if x >= channels else 0
                line[x] = (line[x] + ((left + prev[x]) >> 1)) & 0xFF
        elif ftype == 4:  # Paeth
            for x in range(stride):
                a = line[x - channels] if x >= channels else 0
                b = prev[x]
                c = prev[x - channels] if x >= channels else 0
                p = a + b - c
                pa, pb, pc = abs(p - a), abs(p - b), abs(p - c)
                pr = a if (pa <= pb and pa <= pc) else (b if pb <= pc else c)
                line[x] = (line[x] + pr) & 0xFF
        elif ftype != 0:
            raise ValueError(f"未知 PNG 过滤器 {ftype}")
        rows.append(line)
        prev = line
    return width, height, channels, rows


def rel_luminance(r: int, g: int, b: int) -> float:
    def lin(c: int) -> float:
        s = c / 255.0
        return s / 12.92 if s <= 0.04045 else ((s + 0.055) / 1.055) ** 2.4

    return 0.2126 * lin(r) + 0.7152 * lin(g) + 0.0722 * lin(b)


def stats(path: Path) -> dict:
    width, height, channels, rows = read_png(path)
    n = 0
    lum_sum = 0.0
    dark = light = colorful = 0
    sat_sum = 0.0
    hue_buckets: dict[str, int] = {}
    for row in rows:
        for x in range(0, len(row), channels):
            if channels == 1:
                r = g = b = row[x]
            else:
                r, g, b = row[x], row[x + 1], row[x + 2]
            n += 1
            L = rel_luminance(r, g, b)
            lum_sum += L
            if L < 0.10:
                dark += 1
            if L > 0.50:
                light += 1
            hh, ll, ss = colorsys.rgb_to_hls(r / 255, g / 255, b / 255)
            sat_sum += ss
            if ss > 0.15 and 0.05 < ll < 0.95:
                colorful += 1
                deg = hh * 360
                if deg < 15 or deg >= 345:
                    k = "red"
                elif deg < 45:
                    k = "orange"
                elif deg < 70:
                    k = "yellow"
                elif deg < 165:
                    k = "green"
                elif deg < 200:
                    k = "cyan"
                elif deg < 255:
                    k = "blue"
                elif deg < 300:
                    k = "purple"
                else:
                    k = "magenta"
                hue_buckets[k] = hue_buckets.get(k, 0) + 1
    top_hues = sorted(hue_buckets.items(), key=lambda kv: -kv[1])[:4]
    return {
        "file": str(path),
        "size": f"{width}x{height}",
        "mean_rel_luminance": round(lum_sum / n, 4),
        "dark_pixel_pct": round(100 * dark / n, 1),
        "light_pixel_pct": round(100 * light / n, 1),
        "mean_saturation": round(sat_sum / n, 3),
        "colorful_pixel_pct": round(100 * colorful / n, 1),
        "top_hues": [(k, round(100 * v / max(1, colorful), 1)) for k, v in top_hues],
    }


def main() -> int:
    paths = [Path(p) for p in sys.argv[1:]]
    if not paths:
        print("用法: python3 tests/uiux_image_stats.py <png> [...]", file=sys.stderr)
        return 2
    rows = []
    for p in paths:
        if not p.exists():
            print(f"跳过（不存在）: {p}", file=sys.stderr)
            continue
        rows.append(stats(p))
    print("| 截图 | 尺寸 | 平均相对亮度(0-1) | 暗像素占比(L<0.10) | 亮像素占比(L>0.50) | 平均饱和度 | 有彩像素占比 | 前 4 色相占比 |")
    print("|---|---|---:|---:|---:|---:|---:|---|")
    for r in rows:
        hues = "、".join(f"{k} {v}%" for k, v in r["top_hues"]) or "—"
        print(
            f"| {r['file']} | {r['size']} | {r['mean_rel_luminance']} | {r['dark_pixel_pct']}% | "
            f"{r['light_pixel_pct']}% | {r['mean_saturation']} | {r['colorful_pixel_pct']}% | {hues} |"
        )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
