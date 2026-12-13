# -*- coding: utf-8 -*-
"""精确分析 obj17 (双层卡) 的像素几何: 条带/面板边界 + 各行文字位置。"""
import os
import sys
from collections import Counter

import numpy as np

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
WS = os.path.dirname(ROOT)
SUP = os.path.join(WS, "The.Yellow.Sea.DC.2010.1080p.BluRay.x264.DTS-WiKi.sup")

from src.sup_parser import parse_sup_file
from src.track_builder import build_tracks
from src.ass_pipeline import (_PixelCache, build_palette_snaps, ycc2rgb)

T_MS = 3597750


def main():
    ds_list = parse_sup_file(SUP)
    snaps = build_palette_snaps(ds_list)
    cache = _PixelCache()
    tracks, defs = build_tracks(ds_list)
    for track in tracks:
        if getattr(track, "obj_id", None) != 17:
            continue
        for seg in track.segments:
            end = seg.end_ms if seg.end_ms is not None else 10 ** 12
            if not (seg.start_ms <= T_MS < end):
                continue
            # 取 alpha 最高的代表帧
            best = None
            best_a = -1
            for dsi, defn in seg.frames:
                pix = cache.get(defn)
                if pix is None:
                    continue
                pal = snaps[dsi] if dsi < len(snaps) else {}
                flat = pix[pix != 0]
                if flat.size == 0:
                    continue
                vals, cnts = np.unique(flat, return_counts=True)
                a_sum = w_sum = 0
                for idx, c in zip(vals, cnts):
                    e = pal.get(int(idx))
                    if e is None:
                        continue
                    a_sum += int(c) * (e[3] if len(e) > 3 else 255)
                    w_sum += int(c)
                if not w_sum:
                    continue
                a = a_sum / w_sum
                if a > best_a:
                    best_a = a
                    best = (pix, pal)
            pix, pal = best
            H, W = pix.shape
            print(f"obj17 @({seg.x},{seg.y}) {W}x{H} 代表帧 alpha={best_a:.0f}")

            # 每行: 主色 (量化/16) + 该行各主要颜色的 x 范围
            print("\n--- 行结构 (y: 主色 rgb 占比, 次要色) ---")
            row_info = []
            for y in range(H):
                row = pix[y]
                opaque = row != 0
                if not opaque.any():
                    row_info.append((y, None, 0))
                    continue
                cnt = Counter()
                for idx in row[opaque]:
                    e = pal.get(int(idx))
                    if e is None:
                        continue
                    rgb = ycc2rgb(e[0], e[1], e[2])
                    q = (rgb[0] // 16 * 16, rgb[1] // 16 * 16, rgb[2] // 16 * 16)
                    cnt[q] += 1
                tot = int(opaque.sum())
                top = cnt.most_common(3)
                row_info.append((y, top, tot))
            # 压缩输出: 只打印主色变化的行
            prev = None
            for y, top, tot in row_info:
                if top is None:
                    key = "empty"
                else:
                    key = tuple(t[0] for t in top[:2])
                if key != prev:
                    desc = ", ".join(f"{c}x{n}" for c, n in top[:3]) if top else "-"
                    print(f"  y={y:3d} (tot={tot:3d}): {desc}")
                    prev = key

            # 文字行定位: 暗色 (lum<60) 与 亮色 (lum>170) 像素的 y 分布
            print("\n--- 文字像素 y 分布 ---")
            dark_rows, bright_rows = [], []
            for y in range(H):
                row = pix[y]
                opaque = row != 0
                if not opaque.any():
                    continue
                nd = nb = 0
                for idx in row[opaque]:
                    e = pal.get(int(idx))
                    if e is None:
                        continue
                    rgb = ycc2rgb(e[0], e[1], e[2])
                    lum = 0.299 * rgb[0] + 0.587 * rgb[1] + 0.114 * rgb[2]
                    if lum < 60:
                        nd += 1
                    elif lum > 170:
                        nb += 1
                if nd > 3:
                    dark_rows.append(y)
                if nb > 3:
                    bright_rows.append(y)

            def bands(rows):
                out = []
                if not rows:
                    return out
                rows = sorted(rows)
                s = p = rows[0]
                for r in rows[1:]:
                    if r - p > 3:
                        out.append((s, p))
                        s = r
                    p = r
                out.append((s, p))
                return out
            print(f"  暗色文字行带: {bands(dark_rows)}")
            print(f"  亮色文字行带: {bands(bright_rows)}")
            return


if __name__ == "__main__":
    main()