"""输出 (662,906) 淡变轨道的逐帧 alpha 时间线, 核对 _detect_fade 是否如实。"""
import os
import sys

import numpy as np

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from src.sup_parser import parse_sup_file
from src.track_builder import build_tracks
from src.ass_pipeline import build_palette_snaps, _PixelCache, _detect_fade

SUP = r"C:\Users\user\Documents\Strata\Workspace\The.Yellow.Sea.DC.2010.1080p.BluRay.x264.DTS-WiKi.sup"
ds_list = parse_sup_file(SUP)
tracks, _ = build_tracks(ds_list)
snaps = build_palette_snaps(ds_list)
cache = _PixelCache()

for track in tracks:
    if track.obj_id != 0:
        continue
    for seg in track.segments:
        if seg.x == 662 and seg.y == 906:
            times, alphas = [], []
            for dsi, defn in seg.frames:
                pix = cache.get(defn)
                if pix is None:
                    continue
                flat = pix[pix != 0]
                if flat.size == 0:
                    continue
                pal = snaps[dsi]
                vals, cnts = np.unique(flat, return_counts=True)
                a_sum = w_sum = 0
                for idx, c in zip(vals, cnts):
                    e = pal.get(int(idx))
                    if e is None:
                        continue
                    a_sum += int(c) * (e[3] if len(e) > 3 else 255)
                    w_sum += int(c)
                if w_sum:
                    times.append(ds_list[dsi].pts // 90)
                    alphas.append(a_sum / w_sum)
            print("逐帧 (time_ms, mean_alpha):")
            for t, a in zip(times, alphas):
                print(f"  {t:6d}  {a:6.1f}")
            max_a = max(alphas)
            print(f"max_a={max_a:.1f}  _detect_fade -> {_detect_fade(times, alphas, max_a)}")
            sys.exit(0)