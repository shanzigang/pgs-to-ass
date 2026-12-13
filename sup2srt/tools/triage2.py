# -*- coding: utf-8 -*-
"""量化分诊 v2: orig 用 pix!=0 的真实对象范围 (与 alpha 无关), ass 读渲染 PNG。"""
import os
import sys
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
WS = os.path.dirname(ROOT)
OUT = os.path.join(WS, "effect_compare")
import numpy as np
from PIL import Image
from src.sup_parser import parse_sup_file
from src.track_builder import build_tracks
import src.ass_pipeline as ap

ds = parse_sup_file(os.path.join(WS, "The.Yellow.Sea.DC.2010.1080p.BluRay.x264.DTS-WiKi.sup"))
tracks, defs = build_tracks(ds)
snaps = ap.build_palette_snaps(ds)
cache = ap._PixelCache()
fw = fh = 1920, 1080
FW, FH = 1920, 1080


def ass_bbox(path):
    im = np.asarray(Image.open(path).convert("RGB")).astype(np.int16)
    m = im.max(axis=2) > 24
    if not m.any():
        return None
    ys, xs = np.where(m)
    return (xs.min(), ys.min(), xs.max(), ys.max())


def main():
    n = 0
    rows = []
    for tr in tracks:
        for seg in tr.segments:
            end_ms = seg.end_ms if seg.end_ms is not None else tr.end_ms
            if end_ms is None or end_ms <= seg.start_ms:
                end_ms = seg.start_ms + 200
            info = ap.analyze_segment(tr, seg, cache, snaps, ds)
            if info is None or info["rep_pix"] is None:
                continue
            img = ap.render_segment_gray(tr, seg, info["rep_pix"], info["rep_pal"])
            if img is None:
                continue
            ys_, xs_ = np.where(img < 128)
            if len(xs_) == 0:
                continue
            ccx = seg.x + (xs_.min() + xs_.max()) / 2.0 - 24
            ccy = seg.y + (ys_.min() + ys_.max()) / 2.0 - 24
            if 0.70 * FH <= ccy <= 0.995 * FH and abs(ccx - FW / 2) <= 0.20 * FW:
                continue
            n += 1
            t_mid = (seg.start_ms + end_ms) / 2.0 / 1000.0
            base = f"{n:03d}_{t_mid:09.3f}".replace(".", "_")
            pix = info["rep_pix"]
            oy, ox = np.where(pix != 0)
            if len(ox) == 0:
                continue
            ob = (seg.x + ox.min(), seg.y + oy.min(), seg.x + ox.max(), seg.y + oy.max())
            apng = os.path.join(OUT, f"{base}_ass.png")
            ab = ass_bbox(apng) if os.path.exists(apng) else None
            if ab is None:
                rows.append((base, ob, None, 9e9))
                continue
            ow, oh = ob[2] - ob[0] + 1, ob[3] - ob[1] + 1
            aw, ah = ab[2] - ab[0] + 1, ab[3] - ab[1] + 1
            sdw, sdh = abs(aw - ow) / ow, abs(ah - oh) / oh
            cdist = (((ab[0] + ab[2]) / 2 - (ob[0] + ob[2]) / 2) ** 2 +
                     ((ab[1] + ab[3]) / 2 - (ob[1] + ob[3]) / 2) ** 2) ** 0.5
            sev = max(sdw, sdh) + cdist / 1000.0
            rows.append((base, (ow, oh), (aw, ah), sev))
    rows.sort(key=lambda r: -r[3])
    bad = [r for r in rows if r[3] > 0.15]
    print(f"total={len(rows)} mismatch(>15%)={len(bad)}")
    for r in rows[:35]:
        print(f"{r[0]} sev={r[3]:.2f} orig_wh={r[1]} ass_wh={r[2]}")


if __name__ == "__main__":
    main()