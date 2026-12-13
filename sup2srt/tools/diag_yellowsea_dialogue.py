"""诊断: 单独渲染底部对白轨道并 OCR, 判断对白是否可恢复。

选取 y>=900 且宽度>=300 的轨道 (对白行特征), 逐条:
  - 用定义调色板渲染白底黑字灰度图
  - PaddleOCR 识别
  - 保存前若干张 PNG
"""
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from src.sup_parser import parse_sup_file
from src.track_builder import build_tracks
from src.ass_pipeline import build_palette_snaps, render_segment_gray, _PixelCache
from src.ocr_engine import OcrEngine
import numpy as np

SUP = r"C:\Users\user\Documents\Strata\Workspace\The.Yellow.Sea.DC.2010.1080p.BluRay.x264.DTS-WiKi.sup"
OUT = os.path.join(os.path.dirname(os.path.abspath(__file__)), "out_yellowsea_diag")
os.makedirs(OUT, exist_ok=True)

print("解析 ...")
ds_list = parse_sup_file(SUP)
tracks, defs = build_tracks(ds_list)
snaps = build_palette_snaps(ds_list)
cache = _PixelCache()

# 选底部对白样轨道
cands = []
for t in tracks:
    dur = (t.end_ms - t.start_ms) / 1000.0
    seg0 = t.segments[0]
    if seg0.y >= 900 and t.width >= 300 and dur >= 1.0:
        cands.append((t, seg0, dur))
cands.sort(key=lambda r: r[0].start_ms)
print(f"底部对白样轨道 (y>=900, w>=300, dur>=1s): {len(cands)}")

ocr = OcrEngine(lang="korean")
saved = 0
for idx, (t, seg, dur) in enumerate(cands[:25]):
    pix = cache.get(t)
    if pix is None:
        continue
    # 用最亮显示集的调色板渲染
    pal = {}
    for dsi in seg.set_idxs:
        if dsi < len(snaps) and snaps[dsi]:
            pal = snaps[dsi]
            break
    img = render_segment_gray(t, seg, pix, pal)
    if img is None:
        print(f"#{idx} t={t.start_ms/1000:.0f}s 渲染失败")
        continue
    lines, score = ocr.recognize_lines(img)
    text = " / ".join(t2 for t2, _, _ in lines)
    print(f"#{idx} t={t.start_ms/1000:.0f}s dur={dur:.1f}s pos=({seg.x},{seg.y}) "
          f"size={t.width}x{t.height} score={score:.2f} text={text!r}")
    if saved < 8:
        from PIL import Image
        Image.fromarray(img).save(
            os.path.join(OUT, f"dialogue_{idx:02d}_t{t.start_ms//1000}s.png"))
        saved += 1
print(f"\n已保存 {saved} 张 PNG 到 {OUT}")