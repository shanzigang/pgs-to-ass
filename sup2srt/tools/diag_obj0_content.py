"""确认 obj=0/1 (常驻槽位) 是图形还是文字: 渲染几帧 ASCII + OCR。"""
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from src.sup_parser import parse_sup_file
from src.ocr_engine import OcrEngine
from src.ass_pipeline import build_palette_snaps
import numpy as np
from PIL import Image

SUP = r"C:\Users\user\Documents\Strata\Workspace\The.Yellow.Sea.DC.2010.1080p.BluRay.x264.DTS-WiKi.sup"
ds_list = parse_sup_file(SUP)
snaps = build_palette_snaps(ds_list)
from src.sup_parser import decode_rle

ocr = OcrEngine(lang="korean")

RAMP = " .:-=+*#%@"

def get_pix(ods):
    buf = decode_rle(bytes(ods.rle), ods.width, ods.height)
    return np.frombuffer(buf, dtype=np.uint8).reshape(ods.height, ods.width)

def lum_img(pix, pal):
    H, W = pix.shape
    lum = np.zeros((H, W), dtype=np.float32)
    for idx in np.unique(pix[pix != 0]):
        e = pal.get(int(idx))
        if e is None: continue
        lum[(pix != 0) & (pix == idx)] = e[0]
    return lum

def ascii_art(lum, cols=100, rows=14):
    H, W = lum.shape
    out = []
    for r in range(rows):
        y0 = int(r*H/rows); y1 = max(y0+1, int((r+1)*H/rows))
        line = ""
        for c in range(cols):
            x0 = int(c*W/cols); x1 = max(x0+1, int((c+1)*W/cols))
            m = float(lum[y0:y1, x0:x1].mean())
            line += RAMP[min(len(RAMP)-1, int(m/256*len(RAMP)))]
        out.append(line)
    return "\n".join(out)

def render_ocr(lum):
    H, W = lum.shape
    out = np.full((H, W), 255, dtype=np.uint8)
    mask = lum > 0
    if not mask.any():
        return np.pad(out, ((24,24),(24,24)), constant_values=255)
    v = lum[mask]
    lo, hi = float(v.min()), float(v.max())
    if hi - lo < 1:
        out[mask] = 0
    else:
        norm = (v - lo)/(hi-lo)*255
        if float(v.mean()) > 128:
            norm = 255 - norm
        out[mask] = norm.astype(np.uint8)
    return np.pad(out, ((24,24),(24,24)), constant_values=255)

# 收集 obj=0 在不同时刻的 ODS
samples = []
for di, ds in enumerate(ds_list):
    for ods in ds.objects:
        if ods.object_id == 0 and ods.is_first:
            samples.append((di, ds.pts//90, ods))
    if len(samples) >= 400:
        break

# 取几个分散的样本
picks = [samples[0], samples[len(samples)//4], samples[len(samples)//2], samples[-1]]
for di, t, ods in picks:
    pal = snaps[di] if di < len(snaps) else {}
    pix = get_pix(ods)
    lum = lum_img(pix, pal)
    print(f"\n===== obj=0 ds={di} t={t}ms size={ods.width}x{ods.height} =====")
    print(ascii_art(lum))
    img = render_ocr(lum)
    lines, score = ocr.recognize_lines(img, lang="korean")
    txt = " / ".join(x for x,_,_ in lines)[:50]
    print(f"  OCR(korean): score={score:.2f} text={txt!r}")