# -*- coding: utf-8 -*-
"""统计诊断: 全文件底部对象的尺寸/墨迹密度分布。

普通对白: 宽矮 (aspect>4), 墨迹 10~35% (细笔画)。
图标/装饰: 近方形 (aspect~1), 墨迹 30~60%。
底板/大图: 墨迹 >60%。
"""
import os
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)

import numpy as np

from src.sup_parser import parse_sup_file
from src.track_builder import build_tracks
from src.ass_pipeline import _PixelCache

SUP = (sys.argv[1] if len(sys.argv) > 1 else
       r"C:\Users\user\Documents\Strata\Workspace\The.Yellow.Sea.DC.2010.1080p.BluRay.x264.DTS-WiKi.sup")
print(f"文件: {SUP}")

dss = parse_sup_file(SUP)
tracks, defs = build_tracks(dss)
cache = _PixelCache()

print(f"总轨道数: {len(tracks)}")

# 按位置分类: 底部 (中心y>900), 中部 (300<y<=900), 顶部 (y<=300)
buckets = {"bottom": [], "middle": [], "top": [], "other": []}
for trk in tracks:
    seg = trk.segments[0] if trk.segments else None
    if seg is None:
        continue
    cw, ch = ((seg.crop[2], seg.crop[3]) if seg.crop and seg.crop[2] > 0 and seg.crop[3] > 0
              else (trk.width, trk.height))
    cy = seg.y + ch // 2
    defn = trk.defn
    pix = cache.get(defn)
    ink = -1.0
    if pix is not None:
        nz = int((pix != 0).sum())
        ink = 100.0 * nz / pix.size
    rec = (trk.obj_id, seg.x, seg.y, cw, ch, cy, ink, len(trk.segments))
    if cy > 900:
        buckets["bottom"].append(rec)
    elif cy > 300:
        buckets["middle"].append(rec)
    elif cy >= 0:
        buckets["top"].append(rec)
    else:
        buckets["other"].append(rec)

for name, recs in buckets.items():
    if not recs:
        continue
    print(f"\n=== {name}: {len(recs)} 条轨道 ===")
    widths = [r[3] for r in recs]
    heights = [r[4] for r in recs]
    inks = [r[6] for r in recs if r[6] >= 0]
    aspects = [r[3] / max(1, r[4]) for r in recs]
    print(f"  宽: min={min(widths)} max={max(widths)} 中位={int(np.median(widths))}")
    print(f"  高: min={min(heights)} max={max(heights)} 中位={int(np.median(heights))}")
    print(f"  宽高比: min={min(aspects):.1f} max={max(aspects):.1f} 中位={np.median(aspects):.1f}")
    if inks:
        print(f"  墨迹%: min={min(inks):.0f} max={max(inks):.0f} 中位={np.median(inks):.0f}")
    # 分类计数
    square = sum(1 for r in recs if 0.7 <= r[3] / max(1, r[4]) <= 1.4)
    wide = sum(1 for r in recs if r[3] / max(1, r[4]) > 4)
    dense = sum(1 for r in recs if r[6] > 60)
    thin = sum(1 for r in recs if 5 <= r[6] <= 35)
    print(f"  近方形(aspect 0.7-1.4): {square} | 宽行(aspect>4): {wide}")
    print(f"  高密度(墨迹>60%): {dense} | 细笔画(墨迹5-35%): {thin}")
    # 样本
    print("  样本 (obj,x,y,w,h,cy,ink%,nseg):")
    for r in recs[:12]:
        print(f"    {r[0]:4d} ({r[1]:4d},{r[2]:4d}) {r[3]:4d}x{r[4]:3d} cy={r[5]:4d} ink={r[6]:5.1f}% segs={r[7]}")