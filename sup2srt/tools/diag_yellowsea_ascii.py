"""把底部对白对象渲染成 ASCII art, 直接"看"内容结构。"""
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from src.sup_parser import parse_sup_file
from src.track_builder import build_tracks
from src.ass_pipeline import build_palette_snaps, _PixelCache
import numpy as np

SUP = r"C:\Users\user\Documents\Strata\Workspace\The.Yellow.Sea.DC.2010.1080p.BluRay.x264.DTS-WiKi.sup"

ds_list = parse_sup_file(SUP)
tracks, defs = build_tracks(ds_list)
snaps = build_palette_snaps(ds_list)
cache = _PixelCache()

# 几个底部对象
targets = []
for t in tracks:
    seg0 = t.segments[0]
    dur = (t.end_ms - t.start_ms) / 1000.0
    if seg0.y >= 900 and t.width >= 300 and dur >= 1.0:
        targets.append((t, seg0))
targets.sort(key=lambda r: r[0].start_ms)

def ascii_art(pix, cols=110):
    H, W = pix.shape
    # 用非透明 + 亮度近似: 这里直接用 非透明=#, 透明=.
    rows = max(1, int(cols * H / W / 2.1))  # 字符高宽比 ~2.1
    out = []
    for r in range(rows):
        y0 = int(r * H / rows); y1 = int((r + 1) * H / rows)
        line = ""
        for c in range(cols):
            x0 = int(c * W / cols); x1 = int((c + 1) * W / cols)
            block = pix[y0:y1, x0:x1]
            frac = float((block != 0).mean())
            if frac > 0.6: line += "#"
            elif frac > 0.3: line += "+"
            elif frac > 0.1: line += "."
            else: line += " "
        out.append(line)
    return "\n".join(out)

for t, seg in targets[:6]:
    pix = cache.get(t)
    if pix is None:
        continue
    print(f"\n===== obj={t.obj_id} t={t.start_ms/1000:.0f}s pos=({seg.x},{seg.y}) "
          f"size={t.width}x{t.height} =====")
    print(ascii_art(pix))