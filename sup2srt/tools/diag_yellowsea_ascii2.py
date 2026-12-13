"""高分辨率 ASCII: 把底部对象按亮度分块渲染, 看清字形。"""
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

targets = []
for t in tracks:
    seg0 = t.segments[0]
    dur = (t.end_ms - t.start_ms) / 1000.0
    if seg0.y >= 900 and t.width >= 300 and dur >= 1.0:
        targets.append((t, seg0))
targets.sort(key=lambda r: r[0].start_ms)

RAMP = " .:-=+*#%@"  # 暗->亮

def lum_image(t, seg):
    """返回 (H,W) float 亮度图, 非透明用调色板 Y, 透明=0。"""
    pix = cache.get(t)
    pal = None
    for dsi in seg.set_idxs:
        if dsi < len(snaps) and snaps[dsi]:
            pal = snaps[dsi]; break
    H, W = pix.shape
    lum = np.zeros((H, W), dtype=np.float32)
    for idx in np.unique(pix[pix != 0]):
        e = pal.get(int(idx)) if pal else None
        if e is None: continue
        lum[(pix != 0) & (pix == idx)] = e[0]
    return lum

def ascii_chunk(lum, x0, x1, rows=20):
    H, W = lum.shape
    sub = lum[:, x0:x1]
    w = x1 - x0
    cols = max(1, int(rows * (w / H) / 2.0))
    out = []
    for r in range(rows):
        y0 = int(r * H / rows); y1 = max(y0+1, int((r+1) * H / rows))
        line = ""
        for c in range(cols):
            cx0 = int(c * w / cols); cx1 = max(cx0+1, int((c+1) * w / cols))
            blk = sub[y0:y1, cx0:cx1]
            m = float(blk.mean())
            # 归一化到 RAMP (0..255)
            li = min(len(RAMP)-1, int(m / 256 * len(RAMP)))
            line += RAMP[li]
        out.append(line)
    return "\n".join(out)

# 看 t=158s (1471x61) 和 t=167s (498x61), 分块
for t, seg in targets:
    if not (155000 <= t.start_ms <= 170000):
        continue
    lum = lum_image(t, seg)
    W = lum.shape[1]
    print(f"\n===== obj={t.obj_id} t={t.start_ms/1000:.0f}s size={W}x{lum.shape[0]} =====")
    nchunk = max(1, W // 350)
    cw = W // nchunk
    for i in range(nchunk):
        x0, x1 = i*cw, (i+1)*cw if i < nchunk-1 else W
        print(f"--- chunk {i} (x {x0}-{x1}) ---")
        print(ascii_chunk(lum, x0, x1, rows=18))
    if t.start_ms > 170000:
        break