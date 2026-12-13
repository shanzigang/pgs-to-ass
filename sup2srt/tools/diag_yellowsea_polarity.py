"""深入诊断底部对白对象: 每个主色的空间结构 (包围盒/填充率), 判断 底块 vs 文字;
并测试多种渲染极性下 OCR 的结果。"""
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from src.sup_parser import parse_sup_file, decode_rle
from src.track_builder import build_tracks
from src.ass_pipeline import build_palette_snaps, _PixelCache, ycc2rgb
from src.ocr_engine import OcrEngine
import numpy as np
from PIL import Image

SUP = r"C:\Users\user\Documents\Strata\Workspace\The.Yellow.Sea.DC.2010.1080p.BluRay.x264.DTS-WiKi.sup"
OUT = os.path.join(os.path.dirname(os.path.abspath(__file__)), "out_yellowsea_diag")
os.makedirs(OUT, exist_ok=True)

ds_list = parse_sup_file(SUP)
tracks, defs = build_tracks(ds_list)
snaps = build_palette_snaps(ds_list)
cache = _PixelCache()

target = None
for t in tracks:
    seg0 = t.segments[0]
    if seg0.y >= 900 and t.width >= 1000 and 155000 <= t.start_ms <= 160000:
        target = t
        break
seg = target.segments[0]
pix = cache.get(target)  # (H, W) uint8 索引
H, W = pix.shape
print(f"对象 {W}x{H}, 非透明 {int((pix!=0).sum())}/{W*H}")

vals, cnts = np.unique(pix[pix != 0], return_counts=True)
order = np.argsort(-cnts)

print("\n主色空间结构 (前8):")
for k in order[:8]:
    idx = int(vals[k]); c = int(cnts[k])
    m = (pix == idx)
    ys, xs = np.where(m)
    bx = (xs.min(), ys.min(), xs.max(), ys.max())
    bw, bh = bx[2]-bx[0]+1, bx[3]-bx[1]+1
    fill = c / (bw*bh)
    e = None
    for dsi in seg.set_idxs:
        if dsi < len(snaps) and snaps[dsi]:
            e = snaps[dsi].get(idx); break
    ycc = e if e else "?"
    rgb = ycc2rgb(e[0], e[1], e[2]) if e else "?"
    print(f"  idx={idx} n={c} bbox={bx} {bw}x{bh} fill={fill:.2f} ycc={ycc} rgb={rgb}")

# 整体: 每行非透明像素数 (看是否矩形块)
row_nonzero = (pix != 0).sum(axis=1)
print(f"\n每行非透明像素: min={row_nonzero.min()} max={row_nonzero.max()} mean={row_nonzero.mean():.0f}")
print(f"  首5行: {row_nonzero[:5].tolist()}")
print(f"  中行: {row_nonzero[H//2-2:H//2+3].tolist()}")

# 主色 idx=127 的行分布 (是否整行 => 底块)
top_idx = int(vals[order[0]])
row_top = (pix == top_idx).sum(axis=1)
print(f"\n主色 idx={top_idx} 每行像素: 首5={row_top[:5].tolist()} 中={row_top[H//2-2:H//2+3].tolist()}")

# --- 渲染极性测试 ---
ocr = OcrEngine(lang="korean")
pal = None
for dsi in seg.set_idxs:
    if dsi < len(snaps) and snaps[dsi]:
        pal = snaps[dsi]; break

lum = np.full((H, W), 255.0, dtype=np.float32)
mask = np.zeros((H, W), dtype=bool)
for idx in np.unique(pix[pix != 0]):
    e = pal.get(int(idx)) if pal else None
    if e is None: continue
    sel = (pix != 0) & (pix == idx)
    lum[sel] = e[0]; mask |= sel
v = lum[mask]
lo, hi = float(v.min()), float(v.max())
print(f"\nlum[mask]: min={lo:.0f} max={hi:.0f} mean={v.mean():.0f} -> invert={'YES' if v.mean()>128 else 'NO'}")

def make_img(mode):
    out = np.full((H, W), 255, dtype=np.uint8)
    if mode == "invert":
        norm = (v - lo)/(hi-lo)*255
        out[mask] = (255-norm).astype(np.uint8)
    elif mode == "noinvert":
        norm = (v - lo)/(hi-lo)*255
        out[mask] = norm.astype(np.uint8)
    elif mode == "alpha":  # 非透明=黑
        out[mask] = 0
    elif mode == "dark_as_ink":  # 暗像素=墨 (Y<128 -> 黑), 亮=白
        out[mask] = np.where(lum[mask] < 128, 0, 255).astype(np.uint8)
    return np.pad(out, ((24,24),(24,24)), constant_values=255)

for mode in ["invert", "noinvert", "alpha", "dark_as_ink"]:
    img = make_img(mode)
    lines, score = ocr.recognize_lines(img)
    txt = " / ".join(t for t,_,_ in lines)
    print(f"  mode={mode:12s} fg={float((img<200).mean()):.3f} score={score:.2f} text={txt!r}")
    Image.fromarray(img).save(os.path.join(OUT, f"polarity_{mode}.png"))
print("\nPNG 已保存")