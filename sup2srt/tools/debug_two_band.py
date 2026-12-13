# -*- coding: utf-8 -*-
"""调试: obj17 的 bright_panel / dark_strip 掩码 y 分布。"""
import os
import sys

import numpy as np

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
WS = os.path.dirname(ROOT)
SUP = os.path.join(WS, "The.Yellow.Sea.DC.2010.1080p.BluRay.x264.DTS-WiKi.sup")

from src.sup_parser import parse_sup_file
from src.track_builder import build_tracks
from src.ass_pipeline import (_PixelCache, build_palette_snaps,
                              analyze_segment, _detect_two_band, ycc2rgb, _lum)

T_MS = 3597750


def main():
    ds_list = parse_sup_file(SUP)
    snaps = build_palette_snaps(ds_list)
    cache = _PixelCache()
    tracks, defs = build_tracks(ds_list)
    for track in tracks:
        if getattr(track, "obj_id", None) != 17:
            continue
        for seg in track.segments:
            end = seg.end_ms if seg.end_ms is not None else 10 ** 12
            if not (seg.start_ms <= T_MS < end):
                continue
            info = analyze_segment(track, seg, cache, snaps, ds_list)
            pix, pal = info["rep_pix"], info["rep_pal"]
            H, W = pix.shape
            tb = _detect_two_band(info)
            print(f"rep_pix {W}x{H}  boundary_y={tb['boundary_y']}")

            # 重建 lum / valid
            q2id, codes = {}, np.zeros(pix.shape, dtype=np.int32)
            lum = np.full(pix.shape, -1.0)
            for idx in np.unique(pix):
                idx = int(idx)
                if idx == 0:
                    continue
                e = pal.get(idx)
                if e is None:
                    continue
                rgb = ycc2rgb(e[0], e[1], e[2])
                q = (rgb[0] // 16 * 16, rgb[1] // 16 * 16, rgb[2] // 16 * 16)
                if q not in q2id:
                    q2id[q] = len(q2id) + 1
                m = pix == idx
                codes[m] = q2id[q]
                lum[m] = _lum(rgb)
            valid = codes != 0

            py0, py1 = 76, 212
            panel_region = np.zeros((H, W), bool)
            panel_region[py0:py1 + 1, :] = True
            bright = valid & (lum > 170) & panel_region
            strip_region = np.zeros((H, W), bool)
            strip_region[0:76, :] = True
            dark = valid & (lum < 60) & strip_region

            for name, mask in (("bright_panel", bright), ("dark_strip", dark)):
                ys, xs = np.where(mask)
                print(f"\n{name}: n={ys.size}")
                if ys.size:
                    print(f"  y range: {ys.min()}..{ys.max()}  "
                          f"center={(ys.min()+ys.max())/2}")
                    print(f"  x range: {xs.min()}..{xs.max()}  "
                          f"center={(xs.min()+xs.max())/2}")
                    # 每行的数量, 找出 y 分布
                    rowcnt = np.bincount(ys, minlength=H)
                    segs = []
                    inb = False
                    for y in range(H):
                        if rowcnt[y] > 0 and not inb:
                            s = y; inb = True
                        elif rowcnt[y] == 0 and inb:
                            segs.append((s, y - 1)); inb = False
                    if inb:
                        segs.append((s, H - 1))
                    print(f"  y 连续段: {segs}")
            return


if __name__ == "__main__":
    main()