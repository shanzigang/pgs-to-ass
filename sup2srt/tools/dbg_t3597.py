"""转储 t=00:59:57.750 (3597750ms) 时刻所有 PGS 片段的真值:
几何、量化调色板颜色+计数+平均alpha、各颜色像素的空间 bbox。
用于与 sup.png / ass.png 截图对比。
"""
import sys
from collections import Counter

import numpy as np

from src.sup_parser import parse_sup_file
from src.track_builder import build_tracks
from src.ass_pipeline import (_PixelCache, build_palette_snaps, ycc2rgb,
                              _visible_rect)

SUP = (r"C:\Users\user\Documents\Strata\Workspace"
       r"\The.Yellow.Sea.DC.2010.1080p.BluRay.x264.DTS-WiKi.sup")
T = 3597750


def fmt_ms(t):
    return (f"{t // 3600000:02d}:{(t // 60000) % 60:02d}:"
            f"{(t // 1000) % 60:02d}.{t % 1000:03d}")


def main():
    dss = parse_sup_file(SUP)
    snaps = build_palette_snaps(dss)
    cache = _PixelCache()
    tracks, defs = build_tracks(dss)

    hits = []
    for track in tracks:
        for seg in track.segments:
            if seg.start_ms <= T < seg.end_ms:
                hits.append((track, seg))
    print(f"覆盖 t={fmt_ms(T)} 的片段: {len(hits)}")

    for track, seg in hits:
        # 代表帧 = alpha 加权最大帧
        rep_pix = rep_pal = None
        rep_a = -1.0
        for dsi, defn in seg.frames:
            pix = cache.get(defn)
            if pix is None:
                continue
            flat = pix[pix != 0]
            if flat.size == 0:
                continue
            pal = snaps[dsi] if dsi < len(snaps) else {}
            vals, cnts = np.unique(flat, return_counts=True)
            a_sum = w_sum = 0
            for idx, c in zip(vals, cnts):
                e = pal.get(int(idx))
                if e is None:
                    continue
                a_sum += int(c) * (e[3] if len(e) > 3 else 255)
                w_sum += int(c)
            if w_sum and a_sum / w_sum > rep_a:
                rep_a = a_sum / w_sum
                rep_pix, rep_pal = pix, pal
        if rep_pix is None:
            print(f"\n[obj{track.obj_id}] {fmt_ms(seg.start_ms)}->"
                  f"{fmt_ms(seg.end_ms)} (无像素)")
            continue
        H, W = rep_pix.shape
        vw, vh = _visible_rect(track, seg)
        flat = rep_pix[rep_pix != 0]
        vals, cnts = np.unique(flat, return_counts=True)
        merged, aw = Counter(), Counter()
        for idx, c in zip(vals, cnts):
            e = rep_pal.get(int(idx))
            if e is None:
                continue
            rgb = ycc2rgb(e[0], e[1], e[2])
            q = (rgb[0] // 8 * 8, rgb[1] // 8 * 8, rgb[2] // 8 * 8)
            merged[q] += int(c)
            aw[q] += int(c) * (e[3] if len(e) > 3 else 255)
        total = int(cnts.sum())
        print(f"\n[obj{track.obj_id}] {fmt_ms(seg.start_ms)}->"
              f"{fmt_ms(seg.end_ms)}  xy=({seg.x},{seg.y}) vis=({vw},{vh}) "
              f"frames={len(seg.frames)} 像素={W}x{H} 总墨水={total}")
        for q, c in merged.most_common(10):
            a = aw[q] / max(1, c)
            # 该颜色像素的空间 bbox
            ids = [int(i) for i, e in rep_pal.items()
                   if ycc2rgb(e[0], e[1], e[2]) == q or
                   (ycc2rgb(e[0], e[1], e[2])[0] // 8 * 8 == q[0] and
                    ycc2rgb(e[0], e[1], e[2])[1] // 8 * 8 == q[1] and
                    ycc2rgb(e[0], e[1], e[2])[2] // 8 * 8 == q[2])]
            m = np.isin(rep_pix, ids)
            ys, xs = np.where(m)
            bb = (f"x[{xs.min()},{xs.max()}] y[{ys.min()},{ys.max()}]"
                  if xs.size else "-")
            print(f"  {q} n={c:6d} ({c/total*100:5.1f}%) a={a:5.1f} {bb}")


if __name__ == "__main__":
    main()