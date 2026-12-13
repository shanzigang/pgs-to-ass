# -*- coding: utf-8 -*-
"""测量 Fox 片段的行向/列向墨水高度, 核对字号估计。"""
import os
import sys
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
WS = os.path.dirname(ROOT)
import numpy as np
from src.sup_parser import parse_sup_file
from src.track_builder import build_tracks
import src.ass_pipeline as ap
from src.ocr_engine import OcrEngine

SUP = os.path.join(WS, "The.Yellow.Sea.DC.2010.1080p.BluRay.x264.DTS-WiKi.sup")
TARGET = 48715
ds = parse_sup_file(SUP)
tracks, defs = build_tracks(ds)
snaps = ap.build_palette_snaps(ds)
cache = ap._PixelCache()
for tr in tracks:
    for seg in tr.segments:
        if seg.start_ms <= TARGET < (seg.end_ms or tr.end_ms or 10**12):
            info = ap.analyze_segment(tr, seg, cache, snaps, ds)
            img = ap.render_segment_gray(tr, seg, info["rep_pix"], info["rep_pal"])
            ocr = OcrEngine(log=lambda *a: None, lang="zh")
            lines, items, score = ocr.recognize_lines_and_items(img)
            ocr.close()
            print("lines:", [(t, tuple(round(v) for v in b)) for t, _, b in lines])
            print("row heights:", ap._text_ink_heights(tr, seg, info, lines))
            for _, _, b in lines:
                print("col median:", ap._ink_col_median(tr, seg, info, b))
            ub = (min(b[0] for _, _, b in lines), min(b[1] for _, _, b in lines),
                  max(b[2] for _, _, b in lines), max(b[3] for _, _, b in lines))
            print("union col median:", ap._ink_col_median(tr, seg, info, ub))
            break
    else:
        continue
    break