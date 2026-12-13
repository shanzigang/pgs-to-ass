"""对比诊断: 同一底部对白轨道, 用 (A) converter.render_cue 和 (B) ass_pipeline.render_segment_gray
分别渲染 + OCR; 并 dump 对象调色板/像素统计, 找出差异。"""
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from src.sup_parser import parse_sup_file, decode_rle
from src.track_builder import build_tracks
from src.converter import Cue, render_cue
from src.ass_pipeline import build_palette_snaps, render_segment_gray, _PixelCache
from src.ocr_engine import OcrEngine
import numpy as np

SUP = r"C:\Users\user\Documents\Strata\Workspace\The.Yellow.Sea.DC.2010.1080p.BluRay.x264.DTS-WiKi.sup"
OUT = os.path.join(os.path.dirname(os.path.abspath(__file__)), "out_yellowsea_diag")
os.makedirs(OUT, exist_ok=True)

ds_list = parse_sup_file(SUP)
tracks, defs = build_tracks(ds_list)
snaps = build_palette_snaps(ds_list)
cache = _PixelCache()

# 找 t≈158s 的底部对白
target = None
for t in tracks:
    seg0 = t.segments[0]
    if seg0.y >= 900 and t.width >= 1000 and 155000 <= t.start_ms <= 160000:
        target = t
        break
if target is None:
    print("未找到目标轨道")
    sys.exit(1)
seg = target.segments[0]
print(f"目标: obj={target.obj_id} pos=({seg.x},{seg.y}) size={target.width}x{target.height} "
      f"t={target.start_ms/1000:.1f}s sets={len(seg.set_idxs)}")

# --- dump 调色板与像素 ---
pix = cache.get(target)
vals, cnts = np.unique(pix[pix != 0], return_counts=True)
print(f"\n非透明像素调色板索引数: {len(vals)}")
print("索引 -> (Y,Cr,Cb,A) [取最亮显示集调色板]:")
best_pal = None
for dsi in seg.set_idxs:
    if dsi < len(snaps) and snaps[dsi]:
        best_pal = snaps[dsi]
        break
for idx, c in sorted(zip(vals, cnts), key=lambda r: -r[1])[:12]:
    e = best_pal.get(int(idx)) if best_pal else None
    print(f"  idx={idx} count={c} ycc={e}")

# alpha 统计
alphas = []
for dsi in seg.set_idxs[:5]:
    pal = snaps[dsi] if dsi < len(snaps) else {}
    a_sum = w_sum = 0
    for idx, c in zip(vals, cnts):
        e = pal.get(int(idx))
        if e is None:
            continue
        a_sum += int(c) * (e[3] if len(e) > 3 else 255)
        w_sum += int(c)
    alphas.append(a_sum / max(1, w_sum))
print(f"\n前5个显示集平均alpha: {[f'{a:.0f}' for a in alphas]}")

ocr = OcrEngine(lang="korean")

# --- (A) render_cue 路径 ---
cue_sets = [ds_list[i] for i in seg.set_idxs]
cue = Cue(start_ms=target.start_ms, end_ms=target.end_ms, sets=cue_sets)
imgA = render_cue(cue)
if imgA is None:
    print("\n(A) render_cue 返回 None")
else:
    linesA, scoreA = ocr.recognize_lines(imgA)
    txtA = " / ".join(t for t, _, _ in linesA)
    fgA = float((imgA < 200).mean())
    print(f"\n(A) render_cue: {imgA.shape} fg={fgA:.3f} score={scoreA:.2f} text={txtA!r}")
    from PIL import Image
    Image.fromarray(imgA).save(os.path.join(OUT, "cmpA_rendercue.png"))

# --- (B) render_segment_gray 路径 ---
imgB = render_segment_gray(target, seg, pix, best_pal or {})
if imgB is None:
    print("\n(B) render_segment_gray 返回 None")
else:
    linesB, scoreB = ocr.recognize_lines(imgB)
    txtB = " / ".join(t for t, _, _ in linesB)
    fgB = float((imgB < 200).mean())
    print(f"(B) render_segment_gray: {imgB.shape} fg={fgB:.3f} score={scoreB:.2f} text={txtB!r}")
    from PIL import Image
    Image.fromarray(imgB).save(os.path.join(OUT, "cmpB_segment.png"))

# --- (C) 行投影结构 (判断是否文字) ---
if imgA is not None:
    g = imgA < 200
    rowprof = g.mean(axis=1)
    # 找前景行的连续段
    bands = []
    inb = False
    for i, v in enumerate(rowprof):
        if v > 0.05 and not inb:
            start = i; inb = True
        elif v <= 0.05 and inb:
            bands.append((start, i)); inb = False
    if inb: bands.append((start, len(rowprof)))
    print(f"\n(C) render_cue 行投影前景带: {len(bands)} 段 -> {bands[:8]}")