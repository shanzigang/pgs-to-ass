# -*- coding: utf-8 -*-
"""smoke_fs.py — 新字号逻辑冒烟测试: 墨水掩码测量 + K 系数 -> fs。"""
import sys, io
sys.stdout = io.TextIOWrapper(sys.stdout.buffer, encoding="utf-8")
sys.path.insert(0, ".")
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

samples = []
n = 0
for t in tracks:  # 底部对白样本
    for seg in t.segments:
        if seg.y >= 900:
            samples.append((t, seg)); n += 1; break
    if n >= 3:
        break
for i, t in enumerate(tracks):  # 其它轨道样本 (片尾/特效/底块)
    if i % 90 == 7 and t.segments:
        samples.append((t, t.segments[len(t.segments) // 2]))
    if len(samples) >= 12:
        break

for t, seg in samples:
    info = ap.analyze_segment(t, seg, cache, snaps, ds_list)
    if info is None:
        print(f"obj=({seg.x},{seg.y} {t.width}x{t.height}) -> invisible skip")
        continue
    img = ap.render_segment_gray(t, seg, info["rep_pix"], info["rep_pal"])
    if img is None:
        print("render None skip"); continue
    lines, score = ocr.recognize_lines(img)
    if not lines:
        print("no lines skip"); continue
    text = "\n".join(x for x, _, _ in lines).strip()
    font = ap.pick_font(text)
    ink_hs = ap._text_ink_heights(t, seg, info, lines)
    heights = sorted(b[3] - b[1] for _, _, b in lines if b[3] > b[1])
    med_h = heights[len(heights) // 2] if heights else 0
    if ink_hs:
        ink_hs.sort()
        med_ink = ink_hs[len(ink_hs) // 2]
    else:
        med_ink = med_h * 0.83 if med_h else 0
    _, vis_h = ap._visible_rect(t, seg)
    fs = int(round(med_ink / ap.K_INK.get(font, 1.0))) if med_ink else 32
    fs_c = max(ap.FS_MIN, min(ap.FS_MAX, fs, (vis_h * 2) if vis_h > 0 else ap.FS_MAX))
    box = "BOX" if info["box_rgb"] else "---"
    print(f"{box} obj=({seg.x},{seg.y} {t.width}x{t.height}) font={font} "
          f"OCRbox={med_h} ink_hs={ink_hs} -> fs {fs}->{fs_c} {text[:24]!r}")