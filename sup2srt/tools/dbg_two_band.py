# -*- coding: utf-8 -*-
"""调试 3618114 为何 _detect_two_band 返回 None (不做全量再生成)。"""
import os
import sys
from collections import Counter

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
WS = os.path.dirname(ROOT)

import numpy as np
from src.sup_parser import parse_sup_file
from src.track_builder import build_tracks
import src.ass_pipeline as ap

SUP = os.path.join(WS, "The.Yellow.Sea.DC.2010.1080p.BluRay.x264.DTS-WiKi.sup")
TARGET = 3618114

ds = parse_sup_file(SUP)
tracks, defs = build_tracks(ds)
snaps = ap.build_palette_snaps(ds)
cache = ap._PixelCache()

for tr in tracks:
    for seg in tr.segments:
        if seg.start_ms <= TARGET < (seg.end_ms or tr.end_ms or 10**12):
            info = ap.analyze_segment(tr, seg, cache, snaps, ds)
            pix, pal = info["rep_pix"], info["rep_pal"]
            print("seg", seg.start_ms, seg.end_ms, "pix", None if pix is None else pix.shape)
            if pix is None:
                break
            H, W = pix.shape
            q2id = {}
            codes = np.zeros(pix.shape, dtype=np.int32)
            lum = np.full(pix.shape, -1.0)
            merged = Counter()
            for idx in np.unique(pix):
                idx = int(idx)
                if idx == 0:
                    continue
                e = pal.get(idx)
                if e is None:
                    continue
                rgb = ap.ycc2rgb(e[0], e[1], e[2])
                q = (rgb[0] // 16 * 16, rgb[1] // 16 * 16, rgb[2] // 16 * 16)
                if q not in q2id:
                    q2id[q] = len(q2id) + 1
                m = pix == idx
                codes[m] = q2id[q]
                lum[m] = ap._lum(rgb)
                merged[q] += int(m.sum())
            total = int((codes != 0).sum())
            print("total valid", total)
            for q, c in merged.most_common(6):
                code = q2id.get(q)
                m = codes == code
                ys, xs = np.where(m)
                rect = (int(xs.min()), int(ys.min()), int(xs.max()), int(ys.max())) if xs.size else None
                fill = float(m.sum()) / ((rect[2]-rect[0]+1)*(rect[3]-rect[1]+1)) if rect else 0
                print(f"  q={q} area%={100*c/total:.1f} fill={fill:.2f} rect={rect} lum={ap._lum(q):.0f}")
            print("two_band ->", ap._detect_two_band(info))
            for b in ap._detect_bands(info):
                print("  band", b["rect"], b["rgb"], "txt", b["text_rgb"])
            break
    else:
        continue
    break