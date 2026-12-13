"""剖析指定时刻的片段: 主色 bin 构成 / alpha 分布 / 底块判定路径。"""
import sys
from collections import Counter

sys.path.insert(0, ".")
import numpy as np

from src.sup_parser import parse_sup_file
from src.track_builder import build_tracks
from src.ass_pipeline import (build_palette_snaps, _PixelCache,
                              analyze_segment, render_segment_gray,
                              _visible_rect, ycc2rgb, _rgb_dist,
                              BOX_COVER, BOX_MIN_H)

SUP = r"C:\Users\user\Documents\Strata\Workspace\The.Yellow.Sea.DC.2010.1080p.BluRay.x264.DTS-WiKi.sup"

TARGETS = {
    "首尔 00:19:40.095": 1180095,
    "巴士 01:03:23.341": 3803341,
    "裴先生 01:29:41.250": 5381250,
    "东京 01:33:37.153": 5617153,
}


def main():
    ds_list = parse_sup_file(SUP)
    tracks, defs = build_tracks(ds_list)
    snaps = build_palette_snaps(ds_list)
    cache = _PixelCache()

    for label, t_ms in TARGETS.items():
        print(f"\n{'='*70}\n[{label}] t={t_ms}ms")
        for track in tracks:
            for seg in track.segments:
                end_ms = seg.end_ms if seg.end_ms is not None else track.end_ms
                if end_ms is None:
                    end_ms = seg.start_ms + 200
                if not (seg.start_ms - 50 <= t_ms <= end_ms + 50):
                    continue
                vis_w, vis_h = _visible_rect(track, seg)
                info = analyze_segment(track, seg, cache, snaps, ds_list)
                print(f"  track={track.id if hasattr(track,'id') else '?'} "
                      f"seg=[{seg.start_ms},{end_ms}] xy=({seg.x},{seg.y}) "
                      f"vis=({vis_w},{vis_h}) frames={len(seg.frames)}")
                if info is None:
                    print("    analyze_segment -> None (不可见)")
                    continue
                # 重算主色构成 (与 analyze_segment 相同的代表帧逻辑)
                pix, pal = info["rep_pix"], info["rep_pal"]
                flat = pix[pix != 0]
                vals, cnts = np.unique(flat, return_counts=True)
                total = int(cnts.sum())
                merged, aw = Counter(), Counter()
                for idx, c in zip(vals, cnts):
                    e = pal.get(int(idx))
                    if e is None:
                        continue
                    rgb = ycc2rgb(e[0], e[1], e[2])
                    q = (rgb[0] // 8 * 8, rgb[1] // 8 * 8, rgb[2] // 8 * 8)
                    merged[q] += int(c)
                    aw[q] += int(c) * (e[3] if len(e) > 3 else 255)
                print(f"    非透明像素 total={total}")
                for q, c in merged.most_common(6):
                    avg_a = aw[q] / max(1, c)
                    d = _rgb_dist(q, merged.most_common(1)[0][0])
                    print(f"      bin={q} n={c} ({c/total:.1%}) "
                          f"avg_alpha={avg_a:.0f} dist(top)={d:.0f}")
                print(f"    判定: cover={merged.most_common(1)[1]/total if False else merged.most_common(1)[0][1]/total:.2f} "
                      f"vis_h={vis_h} -> text_rgb={info['text_rgb']} "
                      f"box_rgb={info['box_rgb']} box_alpha={info['box_alpha']:.0f}")
                img = render_segment_gray(track, seg, pix, pal)
                if img is not None:
                    ys, xs = np.where(img > 40)
                    if xs.size:
                        print(f"    渲染墨水 bbox: x[{xs.min()},{xs.max()}] "
                              f"y[{ys.min()},{ys.max()}] "
                              f"({xs.max()-xs.min()+1}x{ys.max()-ys.min()+1})")


if __name__ == "__main__":
    main()