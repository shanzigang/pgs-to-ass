# -*- coding: utf-8 -*-
"""探针: 给定 t(ms), 打印片段位置/底块/检测框 + 文字掩膜 PCA 倾斜角, 存灰度图。"""
import os
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
WS = os.path.dirname(ROOT)

import numpy as np
from src.sup_parser import parse_sup_file
from src.track_builder import build_tracks
from src.ass_pipeline import (analyze_segment, render_segment_gray,
                              build_palette_snaps, _PixelCache,
                              _visible_rect, _box_rect)
from src.ocr_engine import OcrEngine

SUP = os.path.join(WS, "The.Yellow.Sea.DC.2010.1080p.BluRay.x264.DTS-WiKi.sup")
TARGET = int(sys.argv[1]) if len(sys.argv) > 1 else 48715
OUT = sys.argv[2] if len(sys.argv) > 2 else "sup2srt/tools/_probe_gray.png"


def _text_mask(track, seg, info):
    """返回与 render_segment_gray 同坐标系的文字布尔掩膜 (含24px白边)。"""
    pix, pal = info["rep_pix"], info["rep_pal"]
    text_rgb, box_rgb = info["text_rgb"], info["box_rgb"]
    opaque = pix != 0
    if not opaque.any():
        return None
    thr = max(40, _rgb_dist(text_rgb, box_rgb) // 2) if box_rgb else 90
    tm = np.zeros(pix.shape, dtype=bool)
    for idx in np.unique(pix[opaque]):
        e = pal.get(int(idx))
        if e is None:
            continue
        if _rgb_dist(ycc2rgb(e[0], e[1], e[2]), text_rgb) <= thr:
            tm |= pix == idx
    m = tm
    if seg.crop:
        cx, cy, cw, ch = seg.crop
        if cx + cw > pix.shape[1] or cy + ch > pix.shape[0]:
            return None
        m = tm[cy:cy + ch, cx:cx + cw]
    return np.pad(m, ((24, 24), (24, 24)), constant_values=False)


def _rgb_dist(a, b):
    return int(sum(abs(x - y) for x, y in zip(a, b)))


def ycc2rgb(y, cb, cr):
    r = 1.164 * (y - 16) + 1.596 * (cr - 128)
    g = 1.164 * (y - 16) - 0.813 * (cr - 128) - 0.391 * (cb - 128)
    b = 1.164 * (y - 16) + 2.018 * (cb - 128)
    return (int(max(0, min(255, r))), int(max(0, min(255, g))),
            int(max(0, min(255, b))))


def pca_angle(mi):
    ys, xs = np.where(mi)
    if len(xs) < 20:
        return None
    pts = np.stack([xs, ys], 1).astype(float)
    mean = pts.mean(0)
    cov = np.cov((pts - mean).T)
    w, v = np.linalg.eigh(cov)
    major = v[:, int(np.argmax(w))]
    ang = np.degrees(np.arctan2(major[1], major[0]))
    return float(ang), (float(mean[0]), float(mean[1])), (float(xs.min()),
            float(ys.min()), float(xs.max()), float(ys.max()))


def main():
    dss = parse_sup_file(SUP)
    tracks, defs = build_tracks(dss)
    snaps = build_palette_snaps(dss)
    cache = _PixelCache()
    seg = track = None
    for t in tracks:
        for s in t.segments:
            if abs(s.start_ms - TARGET) < 600:
                seg, track = s, t
                break
        if seg:
            break
    if seg is None:
        print("segment not found")
        return
    fw = tracks[0].width
    fh = tracks[0].height
    info = analyze_segment(track, seg, cache, snaps, dss)
    vis_w, vis_h = _visible_rect(track, seg)
    cx = seg.x + vis_w // 2
    cy = seg.y + vis_h // 2
    print(f"seg start={seg.start_ms} end={seg.end_ms} x={seg.x} y={seg.y} "
          f"crop={seg.crop}")
    print(f"frame={fw}x{fh} vis={vis_w}x{vis_h} center=({cx},{cy}) "
          f"cy/fh={cy/fh:.2f} |cx-fw/2|/fw={abs(cx-fw/2)/fw:.2f}")
    print("text_rgb=", info["text_rgb"], "box_rgb=", info["box_rgb"],
          "box_alpha=", info["box_alpha"])
    img = render_segment_gray(track, seg, info["rep_pix"], info["rep_pal"])
    ocr = OcrEngine(log=print, lang="zh")
    bgr = np.stack([img, img, img], axis=-1)
    res = ocr._load_engine("zh").predict(bgr)
    items = ocr._extract_items(res)
    print(f"raw items ({len(items)}):")
    for t_, s_, b_ in items:
        print(f"  {t_!r:22} score={s_:.2f} box=({b_[0]:.0f},{b_[1]:.0f},"
              f"{b_[2]:.0f},{b_[3]:.0f})")
    mi = _text_mask(track, seg, info)
    if mi is not None:
        r = pca_angle(mi)
        if r:
            ang, mean, bbox = r
            print(f"text mask: pca_angle={ang:.1f}deg centroid=({mean[0]:.0f},"
                  f"{mean[1]:.0f}) bbox=({bbox[0]:.0f},{bbox[1]:.0f},"
                  f"{bbox[2]:.0f},{bbox[3]:.0f})")
    if img is not None:
        from PIL import Image
        Image.fromarray(img).save(OUT)
        print("saved gray ->", OUT)
    ocr.close()


if __name__ == "__main__":
    main()