"""决定性 OCR 实验: 底部对白对象, 测试 对比度拉伸/放大/模型 组合, 打印原始检测框数。"""
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from src.sup_parser import parse_sup_file
from src.track_builder import build_tracks
from src.ass_pipeline import build_palette_snaps, _PixelCache
from src.ocr_engine import OcrEngine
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
    if seg0.y >= 900 and t.width >= 400 and dur >= 1.5:
        targets.append((t, seg0))
targets.sort(key=lambda r: r[0].start_ms)
targets = targets[:4]

ocr = OcrEngine(lang="korean")

def lum_of(t, seg):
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
    return lum, (pix != 0)

def render(lum, mask, stretch=False, scale=1, invert=True, pad=24):
    v = lum[mask]
    lo, hi = float(v.min()), float(v.max())
    H, W = lum.shape
    out = np.full((H, W), 255, dtype=np.uint8)
    if hi - lo < 1:
        out[mask] = 0
    else:
        if stretch:
            # 百分位拉伸 (2%-98%)
            plo, phi = np.percentile(v, 2), np.percentile(v, 98)
            if phi - plo < 1: plo, phi = lo, hi
            norm = np.clip((lum - plo) / (phi - plo), 0, 1) * 255
        else:
            norm = (lum - lo) / (hi - lo) * 255
        if invert:
            norm = 255 - norm
        out[mask] = norm[mask].astype(np.uint8)
    out = np.pad(out, ((pad, pad), (pad, pad)), constant_values=255)
    if scale != 1:
        out = np.array(Image.fromarray(out).resize((out.shape[1]*scale, out.shape[0]*scale),
                                                    Image.LANCZOS))
    return out

from PIL import Image

def raw_count(img, lang):
    bgr = np.stack([img, img, img], axis=-1)
    eng = ocr._load_engine(lang)
    try:
        res = eng.predict(bgr)
    except Exception as e:
        return -1, str(e)
    items = ocr._extract_items(res)
    return len(items), ""

for t, seg in targets:
    lum, mask = lum_of(t, seg)
    print(f"\n===== obj={t.obj_id} t={t.start_ms/1000:.0f}s {t.width}x{t.height} =====")
    for stretch in [False, True]:
        for scale in [1, 2]:
            img = render(lum, mask, stretch=stretch, scale=scale)
            for lang in ["korean", "latin"]:
                n, err = raw_count(img, lang)
                lines, score = ocr.recognize_lines(img, lang=lang)
                txt = " / ".join(x for x, _, _ in lines)[:40]
                print(f"  stretch={int(stretch)} scale={scale} {lang:6s} "
                      f"det={n} score={score:.2f} text={txt!r} {err}")