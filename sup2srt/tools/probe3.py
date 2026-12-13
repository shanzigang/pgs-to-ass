# -*- coding: utf-8 -*-
"""探测指定时刻的 OCR 行/项、墨水包围盒宽高比, 判断竖排/收缩类型。"""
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
targets = [int(x) for x in (sys.argv[1:] or ["3824090", "3580972"])]
ds = parse_sup_file(SUP)
tracks, defs = build_tracks(ds)
snaps = ap.build_palette_snaps(ds)
cache = ap._PixelCache()
ocr = OcrEngine(log=lambda *a: None, lang="zh")
for tr in tracks:
    for seg in tr.segments:
        end_ms = seg.end_ms if seg.end_ms is not None else tr.end_ms or 10**12
        for T in targets:
            if seg.start_ms <= T < end_ms:
                info = ap.analyze_segment(tr, seg, cache, snaps, ds)
                img = ap.render_segment_gray(tr, seg, info["rep_pix"], info["rep_pal"])
                lines, items, score = ocr.recognize_lines_and_items(img)
                print(f"--- T={T} seg={seg.start_ms}-{end_ms} x={seg.x} y={seg.y}")
                print("  lines:", [(t, tuple(round(v) for v in b)) for t, _, b in lines])
                print("  items:", [(t, tuple(round(v) for v in b)) for t, _s, b in items])
                mi = ap._text_mask_img(tr, seg, info)
                if mi is not None:
                    ys, xs = np.where(mi)
                    w = xs.max() - xs.min() + 1
                    h = ys.max() - ys.min() + 1
                    print(f"  ink bbox w={w} h={h} aspect(h/w)={h/max(1,w):.2f}")
for T in targets:
    pass
ocr.close()