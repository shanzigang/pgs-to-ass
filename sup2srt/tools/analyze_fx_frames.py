# -*- coding: utf-8 -*-
"""程序化分析 tools\fx_*.png: 前景 bbox、主色、实心底块检测。"""
import os
from collections import Counter

from PIL import Image

OUTDIR = os.path.join(os.path.dirname(os.path.abspath(__file__)))
BG = (40, 40, 60)


def analyze(path):
    img = Image.open(path).convert("RGB")
    w, h = img.size
    px = img.load()
    fg = []
    colors = Counter()
    for y in range(0, h, 2):
        for x in range(0, w, 2):
            c = px[x, y]
            if abs(c[0] - BG[0]) > 12 or abs(c[1] - BG[1]) > 12 or abs(c[2] - BG[2]) > 12:
                fg.append((x, y))
                colors[c] += 1
    if not fg:
        print(f"{os.path.basename(path)}: 无前景")
        return
    xs = [p[0] for p in fg]
    ys = [p[1] for p in fg]
    bbox = (min(xs), min(ys), max(xs), max(ys))
    top = colors.most_common(6)
    total = sum(colors.values())
    print(f"{os.path.basename(path)}: 前景采样 {total:,}  bbox={bbox} "
          f"(w={bbox[2]-bbox[0]}, h={bbox[3]-bbox[1]})")
    for c, n in top:
        print(f"    颜色 RGB{c} 占比 {100.0 * n / total:5.1f}%")


for name in sorted(os.listdir(OUTDIR)):
    if name.startswith("fx") and name.endswith(".png"):
        analyze(os.path.join(OUTDIR, name))