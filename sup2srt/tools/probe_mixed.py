# -*- coding: utf-8 -*-
"""探针: 打印 t≈1748.3s 片段的原始 OCR 检测框 (合并前) 与颜色/底块信息。"""
import os
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
WS = os.path.dirname(ROOT)

import numpy as np
from src.sup_parser import parse_sup_file
from src.track_builder import build_tracks
from src.ass_pipeline import (analyze_segment, render_segment_gray,
                              build_palette_snaps, _PixelCache, _box_rect,
                              _text_ink_heights)
from src.ocr_engine import OcrEngine

SUP = os.path.join(WS, "The.Yellow.Sea.DC.2010.1080p.BluRay.x264.DTS-WiKi.sup")
TARGET = 1748329

def main():
    dss = parse_sup_file(SUP)
    tracks, defs = build_tracks(dss)
    snaps = build_palette_snaps(dss)
    cache = _PixelCache()
    seg = None
    for t in tracks:
        for s in t.segments:
            if abs(s.start_ms - TARGET) < 400:
                seg, track = s, t
                break
        if seg:
            break
    if seg is None:
        print("segment not found")
        return
    print(f"seg start={seg.start_ms} end={seg.end_ms} x={seg.x} y={seg.y} "
          f"crop={seg.crop}")
    info = analyze_segment(track, seg, cache, snaps, dss)
    print("text_rgb=", info["text_rgb"], " box_rgb=", info["box_rgb"],
          " box_alpha=", info["box_alpha"])
    img = render_segment_gray(track, seg, info["rep_pix"], info["rep_pal"])
    ocr = OcrEngine(log=print, lang="zh")
    eng = ocr._load_engine("zh")
    bgr = np.stack([img, img, img], axis=-1)
    res = eng.predict(bgr)
    items = ocr._extract_items(res)
    print(f"\nraw items ({len(items)}):")
    for t_, s_, b_ in items:
        h = b_[3] - b_[1]
        w = b_[2] - b_[0]
        print(f"  {t_!r:20} score={s_:.2f} box=({b_[0]:.0f},{b_[1]:.0f},"
              f"{b_[2]:.0f},{b_[3]:.0f}) h={h:.0f} w={w:.0f}")
    lines, score = ocr.recognize_lines(img)
    print(f"\nmerged lines ({len(lines)}):")
    for t_, s_, b_ in lines:
        print(f"  {t_!r:20} box=({b_[0]:.0f},{b_[1]:.0f},{b_[2]:.0f},"
              f"{b_[3]:.0f})")
    ink = _text_ink_heights(track, seg, info, lines)
    print("ink_hs(merged)=", ink)
    bb = _box_rect(info, info["box_rgb"])
    print("box_rect=", bb)
    ocr.close()

if __name__ == "__main__":
    main()