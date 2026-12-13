# -*- coding: utf-8 -*-
"""measure_fs.py — 测量底部对白: PGS 对象尺寸 / OCR 行框 / 墨水高度 全链条。"""
import sys, io
sys.stdout = io.TextIOWrapper(sys.stdout.buffer, encoding="utf-8")
sys.path.insert(0, ".")
import numpy as np
from src.sup_parser import parse_sup_file
from src.track_builder import build_tracks
from src import ass_pipeline as ap
from src.ocr_engine import OcrEngine

SUP = r"C:\Users\user\Documents\Strata\Workspace\The.Yellow.Sea.DC.2010.1080p.BluRay.x264.DTS-WiKi.sup"
ds_list = parse_sup_file(SUP)
tracks, defs = build_tracks(ds_list)
snaps = ap.build_palette_snaps(ds_list)
cache = ap._PixelCache()
ocr = OcrEngine(log=lambda *a: None, lang="zh")


def ink_bbox(arr):
    dark = arr < 128
    rows = np.where(dark.any(axis=1))[0]
    cols = np.where(dark.any(axis=0))[0]
    if not len(rows):
        return None
    return (int(cols[0]), int(rows[0]), int(cols[-1]), int(rows[-1]))


n = 0
for t in tracks:
    for seg in t.segments:
        if not seg.y or seg.y < 900:
            continue
        info = ap.analyze_segment(t, seg, cache, snaps, ds_list)
        if info is None:
            continue
        img = ap.render_segment_gray(t, seg, info["rep_pix"], info["rep_pal"])
        if img is None:
            continue
        lines, score = ocr.recognize_lines(img)
        if not lines:
            continue
        heights = sorted(b[3] - b[1] for _, _, b in lines if b[3] > b[1])
        med = heights[len(heights) // 2] if heights else 0
        bb = ink_bbox(np.array(img))
        ih = bb[3] - bb[1] + 1 if bb else 0
        iw = bb[2] - bb[0] + 1 if bb else 0
        text = " / ".join(x for x, _, _ in lines)
        print(f"obj=({seg.x},{seg.y} {t.width}x{t.height}) OCRbox_h={med} "
              f"all={heights} ink={iw}x{ih} score={score:.2f} {text[:32]!r}")
        n += 1
        if n >= 10:
            break
    if n >= 10:
        break