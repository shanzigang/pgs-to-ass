"""扫描全文件: 底块候选 (cover>=0.60, vis_h>=35) 但 box_rgb=None 的片段,
统计最佳次色 (dist>60) 的占比分布, 找出因 8% 阈值漏检的底块。
对命中片段做 OCR, 输出文字以供人工判断是否为 "文字压底块"。
"""
import sys
from collections import Counter

sys.path.insert(0, ".")
import numpy as np

from src.sup_parser import parse_sup_file
from src.track_builder import build_tracks
from src.ass_pipeline import (build_palette_snaps, _PixelCache,
                              analyze_segment, render_segment_gray,
                              _visible_rect, ycc2rgb, _rgb_dist, _lum,
                              BOX_COVER, BOX_MIN_H)
from src.ocr_engine import OcrEngine

SUP = r"C:\Users\user\Documents\Strata\Workspace\The.Yellow.Sea.DC.2010.1080p.BluRay.x264.DTS-WiKi.sup"


def main():
    ds_list = parse_sup_file(SUP)
    tracks, defs = build_tracks(ds_list)
    snaps = build_palette_snaps(ds_list)
    cache = _PixelCache()
    ocr = OcrEngine(lang="zh")

    hits = []
    n_box_cand = 0
    for track in tracks:
        for seg in track.segments:
            info = analyze_segment(track, seg, cache, snaps, ds_list)
            if info is None:
                continue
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
            if not merged:
                continue
            ranked = merged.most_common()
            top_rgb, top_c = ranked[0]
            cover = top_c / max(1, total)
            _, vis_h = _visible_rect(track, seg)
            if not (cover >= BOX_COVER and vis_h >= BOX_MIN_H):
                continue
            n_box_cand += 1
            if info["box_rgb"] is not None:
                continue           # 已检测为底块
            # 漏检候选: 找最佳次色
            best = None
            for q, c in ranked[1:]:
                if c >= 0.02 * total and _rgb_dist(q, top_rgb) > 60:
                    best = (q, c)
                    break
            if best is None:
                continue
            q, c = best
            frac = c / total
            if frac >= 0.08:
                continue           # 不该发生 (box_rgb 应为 None 且次色>=8%?)
            hits.append((seg.start_ms, seg.x, seg.y, vis_h, top_rgb,
                         frac, q, aw[q] / max(1, c), info["text_rgb"],
                         aw[top_rgb] / max(1, top_c)))

    print(f"底块候选 (cover>={BOX_COVER}, vis_h>={BOX_MIN_H}): {n_box_cand}")
    print(f"次色占比 2%-8% 的漏检候选: {len(hits)}")
    for h in hits:
        (st, x, y, vh, top_rgb, frac, q, q_a, text_rgb, top_a) = h
        sec = f"{q}(n={frac:.1%},a={q_a:.0f},d={_rgb_dist(q, top_rgb):.0f})"
        print(f"  t={st/1000:9.2f}s ({st//3600000:02d}:"
              f"{st//60000%60:02d}:{st//1000%60:02d}.{st%1000:03d}) "
              f"xy=({x},{y}) h={vh} top={top_rgb}(a={top_a:.0f}) "
              f"sec={sec} text={text_rgb}")
        # OCR 该片段
        img = None
        for track in tracks:
            for seg in track.segments:
                if seg.start_ms == st and seg.x == x and seg.y == y:
                    info = analyze_segment(track, seg, cache, snaps, ds_list)
                    if info:
                        img = render_segment_gray(track, seg,
                                                  info["rep_pix"],
                                                  info["rep_pal"])
                    break
            if img is not None:
                break
        if img is not None:
            lines, score = ocr.recognize_lines(img)
            txt = " / ".join(t for t, _, _ in lines)
            print(f"      OCR({score:.2f}): {txt[:60]!r}")


if __name__ == "__main__":
    main()