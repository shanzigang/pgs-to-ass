# -*- coding: utf-8 -*-
"""极性假设验证: 带底块字幕被 render 启发式弄反极性 -> OCR 垃圾。

对同一对象 OCR 两个极性 (当前渲染 vs 反色), 对比文本与置信度。
若反色结果明显更好 => 极性启发式是垃圾根因。
"""
import os
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)

import numpy as np

from src.sup_parser import parse_sup_file
from src.track_builder import build_tracks
from src.ass_pipeline import build_palette_snaps, _PixelCache, render_segment_gray
from src.ocr_engine import OcrEngine

SUP = r"C:\Users\user\Documents\Strata\Workspace\The.Yellow.Sea.DC.2010.1080p.BluRay.x264.DTS-WiKi.sup"

TARGETS = [
    ("'—'    @ 6:39.35",  399350),
    ("'문'    @ 1:02:08", 3728430),
    ("'1632'  @ 4:10.54", 250540),
    ("GOOD credits @1:35", 95420),
]
WINDOW = 400

print("解析中 ...")
dss = parse_sup_file(SUP)
tracks, defs = build_tracks(dss)
snaps = build_palette_snaps(dss)
cache = _PixelCache()
ocr = OcrEngine(log=lambda *a: None, lang="korean")
print("OCR 引擎就绪\n")

for label, t in TARGETS:
    print("=" * 88)
    print(f"### {label}")
    for trk in tracks:
        for seg in trk.segments:
            end = seg.end_ms if seg.end_ms is not None else float("inf")
            if not (seg.start_ms - WINDOW <= t <= end + WINDOW) or seg.start_ms > t + WINDOW:
                continue
            best, best_dt = None, None
            for dsi, defn in seg.frames:
                dt = abs(dss[dsi].pts // 90 - t)
                if best_dt is None or dt < best_dt:
                    best, best_dt = (dsi, defn), dt
            dsi, defn = best
            pix = cache.get(defn)
            pal = snaps[dsi] if dsi < len(snaps) else {}
            img = render_segment_gray(trk, seg, pix, pal)
            if img is None:
                continue
            # 该帧的亮度均值 (启发式依据)
            flat = pix[pix != 0]
            lum_sum = lum_n = 0
            for idx in np.unique(flat):
                e = pal.get(int(idx))
                if e is None:
                    continue
                c = int((flat == idx).sum())
                lum_sum += e[0] * c
                lum_n += c
            mean_y = lum_sum / max(1, lum_n)
            cw, ch = ((seg.crop[2], seg.crop[3]) if seg.crop and seg.crop[2] > 0 and seg.crop[3] > 0
                      else (trk.width, trk.height))
            print(f"\n  track obj={trk.obj_id} seg@{seg.start_ms} size={cw}x{ch} "
                  f"meanY={mean_y:.0f} -> 启发式{'反转' if mean_y > 128 else '不反转'}")
            for tag, cand in (("当前", img), ("反色", 255 - img)):
                lines, score = ocr.recognize_lines(cand)
                txt = " / ".join(t for t, s, b in lines) or "(空白)"
                print(f"    [{tag}] conf={score:.2f}  {txt[:70]}")
    print()