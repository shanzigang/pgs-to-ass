"""空间结构判别: 底块+文字 vs 文字+描边。

底块+文字: 主色(底块)区域在四个方向都超出次色(文字)区域 (文字被包在底块内)。
文字+描边: 次色(描边)包围主色(文字笔画), 主色不会整体超出次色。
含正/负对照: S70 (已知底块), 底部字幕 (200,200,200)+阴影 (已知非底块)。
"""
import sys
from collections import Counter

sys.path.insert(0, ".")
import numpy as np

from src.sup_parser import parse_sup_file
from src.track_builder import build_tracks
from src.ass_pipeline import (build_palette_snaps, _PixelCache,
                              analyze_segment, render_segment_gray,
                              _visible_rect, ycc2rgb, _rgb_dist)

SUP = r"C:\Users\user\Documents\Strata\Workspace\The.Yellow.Sea.DC.2010.1080p.BluRay.x264.DTS-WiKi.sup"

# (标签, start_ms, x, y)
CASES = [
    ("漏检1 00:00:10.719 (空OCR)",      10719,   743, 779),
    ("漏检2 00:19:40.095 首尔地址",     1180095,   3, 786),
    ("漏检3 01:03:23.341 巴士售票处",   3803341,   0, 821),
    ("漏检4 01:29:41.250 裴先生",       5381250, 1197, 617),
    ("漏检5 01:33:37.153 东京",         5617153,   0, 645),
    ("对照A S70 01:03:25.676 华城市",   3805676,   1, 803),   # 已知底块
    ("对照B S107 02:09:47.112 葛根汁",  7787112, 288, 134),   # 已知底块
    ("对照C 01:29:39.499 底部字幕",     5379499, 580, 966),   # 已知非底块
]


def mask_stats(mask):
    ys, xs = np.where(mask)
    if xs.size == 0:
        return None
    x0, x1, y0, y1 = xs.min(), xs.max(), ys.min(), ys.max()
    area = (x1 - x0 + 1) * (y1 - y0 + 1)
    n = int(mask.sum())
    return (x0, x1, y0, y1, n, n / area)


def main():
    ds_list = parse_sup_file(SUP)
    tracks, defs = build_tracks(ds_list)
    snaps = build_palette_snaps(ds_list)
    cache = _PixelCache()

    for label, st, x, y in CASES:
        found = False
        for track in tracks:
            for seg in track.segments:
                if not (seg.start_ms == st and seg.x == x and seg.y == y):
                    continue
                found = True
                info = analyze_segment(track, seg, cache, snaps, ds_list)
                if info is None:
                    print(f"[{label}] analyze=None")
                    break
                pix, pal = info["rep_pix"], info["rep_pal"]
                H, W = pix.shape
                flat = pix[pix != 0]
                vals, cnts = np.unique(flat, return_counts=True)
                total = int(cnts.sum())
                merged = Counter()
                idx_of = {}
                for idx, c in zip(vals, cnts):
                    e = pal.get(int(idx))
                    if e is None:
                        continue
                    rgb = ycc2rgb(e[0], e[1], e[2])
                    q = (rgb[0] // 8 * 8, rgb[1] // 8 * 8, rgb[2] // 8 * 8)
                    merged[q] += int(c)
                    idx_of.setdefault(q, []).append(int(idx))
                ranked = merged.most_common()
                top_rgb = ranked[0][0]
                top_mask = np.isin(pix, idx_of[top_rgb])
                # 次色: 第一个 dist>60 且 >=2%
                sec_rgb = None
                for q, c in ranked[1:]:
                    if c >= 0.02 * total and _rgb_dist(q, top_rgb) > 60:
                        sec_rgb = q
                        break
                ts = mask_stats(top_mask)
                print(f"[{label}]")
                if ts:
                    print(f"    主色 {top_rgb}: bbox x[{ts[0]},{ts[1]}] "
                          f"y[{ts[2]},{ts[3]}] n={ts[4]} 填充率={ts[5]:.2f}")
                if sec_rgb is None:
                    print("    无次色 (dist>60,>=2%)")
                else:
                    sec_mask = np.isin(pix, idx_of[sec_rgb])
                    ss = mask_stats(sec_mask)
                    print(f"    次色 {sec_rgb}: bbox x[{ss[0]},{ss[1]}] "
                          f"y[{ss[2]},{ss[3]}] n={ss[4]} 填充率={ss[5]:.2f}")
                    if ts:
                        # 主色在四方向超出次色的像素距离
                        mL = ts[0] - ss[0]      # 左: top 最左 - sec 最左
                        mR = ss[1] - ts[1]      # 右
                        mT = ts[2] - ss[2]      # 上
                        mB = ss[3] - ts[3]      # 下
                        # top 超出 sec 的边数 (>=8px 视为超出)
                        out = sum(1 for m in (mL, mR, mT, mB) if m >= 8)
                        inside = sum(1 for m in (mL, mR, mT, mB) if m <= -8)
                        print(f"    top相对sec的边距 L{mL} R{mR} T{mT} B{mB}"
                              f" -> top超出{out}边, sec超出{inside}边")
                        if out >= 3:
                            print("    判定: 主色包住次色 -> 底块+文字")
                        elif inside >= 3:
                            print("    判定: 次色包住主色 -> 文字+描边")
                        else:
                            print("    判定: 交错/无法确定")
                break
            if found:
                break
        if not found:
            print(f"[{label}] 未找到片段")


if __name__ == "__main__":
    main()