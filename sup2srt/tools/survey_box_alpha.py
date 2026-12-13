"""调查: 哪些底块片段的调色板颜色是半透明的 (alpha < 240)?

复用 ass_pipeline 的代表帧选择 + 主色聚类逻辑, 额外统计主色 bins 的
平均 alpha (PGS 语义: 0=全透明, 255=不透明)。只读, 不写任何文件。
"""
import sys
from collections import Counter

import numpy as np

from src.sup_parser import parse_sup_file
from src.track_builder import build_tracks
from src.ass_pipeline import (_PixelCache, build_palette_snaps, ycc2rgb,
                              _visible_rect, BOX_COVER, BOX_MIN_H)

SUP = (r"C:\Users\user\Documents\Strata\Workspace"
       r"\The.Yellow.Sea.DC.2010.1080p.BluRay.x264.DTS-WiKi.sup")


def fmt_ms(t):
    if t is None:
        return "??:??:??.???"
    return (f"{t // 3600000:02d}:{(t // 60000) % 60:02d}:"
            f"{(t // 1000) % 60:02d}.{t % 1000:03d}")


def main():
    dss = parse_sup_file(SUP)
    snaps = build_palette_snaps(dss)
    cache = _PixelCache()
    tracks, defs = build_tracks(dss)
    n_seg = sum(len(t.segments) for t in tracks)
    print(f"display_sets={len(dss)} tracks={len(tracks)} segs={n_seg}")

    boxes = []
    for track in tracks:
        for seg in track.segments:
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
                if not w_sum:
                    continue
                a = a_sum / w_sum
                if a > rep_a:
                    rep_a = a
                    rep_pix, rep_pal = pix, pal
            if rep_pix is None:
                continue
            flat = rep_pix[rep_pix != 0]
            vals, cnts = np.unique(flat, return_counts=True)
            total = int(cnts.sum())
            merged, aw = Counter(), Counter()
            for idx, c in zip(vals, cnts):
                e = rep_pal.get(int(idx))
                if e is None:
                    continue
                rgb = ycc2rgb(e[0], e[1], e[2])
                q = (rgb[0] // 8 * 8, rgb[1] // 8 * 8, rgb[2] // 8 * 8)
                merged[q] += int(c)
                aw[q] += int(c) * (e[3] if len(e) > 3 else 255)
            if not merged:
                continue
            ranked = merged.most_common()
            top_rgb, top_c = ranked[0]
            cover = top_c / max(1, total)
            _, vis_h = _visible_rect(track, seg)
            box_alpha = aw[top_rgb] / max(1, merged[top_rgb])
            if cover >= BOX_COVER and vis_h >= BOX_MIN_H:
                boxes.append(dict(obj=track.obj_id, t=seg.start_ms,
                                  t2=seg.end_ms, rgb=top_rgb, a=box_alpha,
                                  h=vis_h, cover=cover, maxa=rep_a))

    print(f"box-like segments (cover>={BOX_COVER}, h>={BOX_MIN_H}): {len(boxes)}")
    hist = Counter(int(b["a"] // 32 * 32) for b in boxes)
    print("box alpha histogram (32-bins):", dict(sorted(hist.items())))
    semi = [b for b in boxes if b["a"] < 240]
    print(f"semi-transparent boxes (alpha<240): {len(semi)}")
    for b in sorted(semi, key=lambda x: x["t"])[:50]:
        print(f"  obj{b['obj']:3d} {fmt_ms(b['t'])} rgb={b['rgb']} "
              f"alpha={b['a']:.0f} h={b['h']} cover={b['cover']:.2f} "
              f"rep_a={b['maxa']:.0f}")
    # 对照: 不透明底块样例
    opaque = [b for b in boxes if b["a"] >= 240]
    print(f"opaque boxes: {len(opaque)}")
    for b in sorted(opaque, key=lambda x: x["t"])[:5]:
        print(f"  obj{b['obj']:3d} {fmt_ms(b['t'])} rgb={b['rgb']} "
              f"alpha={b['a']:.0f} h={b['h']} cover={b['cover']:.2f}")


if __name__ == "__main__":
    main()