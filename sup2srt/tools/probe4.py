# -*- coding: utf-8 -*-
"""打印指定 seg 的不透明调色板构成 + info 的 text/box 颜色判定。"""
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
TARGETS = [3580972, 3824090]
ds = parse_sup_file(SUP)
tracks, defs = build_tracks(ds)
snaps = ap.build_palette_snaps(ds)
cache = ap._PixelCache()
for tr in tracks:
    for seg in tr.segments:
        end_ms = seg.end_ms if seg.end_ms is not None else tr.end_ms or 10**12
        hit = next((t for t in TARGETS if seg.start_ms <= t < end_ms), None)
        if hit is None:
            continue
        info = ap.analyze_segment(tr, seg, cache, snaps, ds)
        pix, pal = info["rep_pix"], info["rep_pal"]
        cnt = Counter(pix[pix != 0].tolist())
        print(f"--- seg={seg.start_ms}-{end_ms} x={seg.x} y={seg.y} T={hit}")
        print(f"    text_rgb={info['text_rgb']} box_rgb={info['box_rgb']} "
              f"box_alpha={info.get('box_alpha')}")
        for idx, c in cnt.most_common(8):
            e = pal.get(idx)
            rgb = ap.ycc2rgb(e[0], e[1], e[2]) if e else None
            print(f"    pal[{idx}] n={c} rgb={rgb} alpha={e[3] if e else None}")