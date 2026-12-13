# -*- coding: utf-8 -*-
"""诊断: 把指定时刻的 PGS 对象渲染成 ASCII 艺术, 检查 OCR 输入的真实内容。

用途: 复查《黄海》ASS 输出中垃圾事件 ("문"/"1632"/"—" 等) 的来源——
这些对象里到底是真文字 (OCR 失败) 还是噪声/图形 (检测模型误报)。
"""
import os
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)

import numpy as np

from src.sup_parser import parse_sup_file
from src.track_builder import build_tracks
from src.ass_pipeline import (build_palette_snaps, _PixelCache,
                              render_segment_gray, _visible_rect, ycc2rgb)

SUP = r"C:\Users\user\Documents\Strata\Workspace\The.Yellow.Sea.DC.2010.1080p.BluRay.x264.DTS-WiKi.sup"
OUT = os.path.join(ROOT, "tools", "diag_ascii_out.txt")

# 亮度 -> 字符 (暗=文字 -> 密字符; 亮=背景 -> 空格)
RAMP = " .:-=+*#%@"

# (标签, 目标毫秒) — 取自 ASS 输出中的事件时间
TARGETS = [
    ("GARBAGE '문'   @ 1:02:08.43", 3728430),
    ("GARBAGE '1632' @ 4:10.54",     250540),
    ("GARBAGE '—'    @ 6:39.35",     399350),
    ("GARBAGE '99-1' @ 19:40.09",   1180090),
    ("GOOD   'Jung-hoon You' @ 1:35.42 (对照)", 95420),
]


def ascii_art(img: np.ndarray, max_cols: int = 190) -> str:
    """灰度图 (255=白底, 0=黑字) -> ASCII。字符高:宽 ~ 2:1, 故行采样步长=2列步长。"""
    h, w = img.shape
    step = max(1, round(w / max_cols))
    small = img[:: step * 2 if h > step * 2 else 1, :: step]
    # 块平均更平滑
    hh = (h + step * 2 - 1) // (step * 2)
    ww = (w + step - 1) // step
    acc = np.zeros((hh, ww), dtype=np.float64)
    cnt = np.zeros((hh, ww), dtype=np.float64)
    for y in range(hh):
        for x in range(ww):
            blk = img[y * step * 2:(y + 1) * step * 2, x * step:(x + 1) * step]
            if blk.size:
                acc[y, x] = blk.mean()
                cnt[y, x] = 1
    mask = cnt > 0
    acc[mask] /= cnt[mask]
    lines = []
    for row in acc:
        s = ""
        for v in row:
            darkness = (255.0 - float(v)) / 255.0   # 0=白 1=黑
            idx = int(darkness * (len(RAMP) - 1) + 0.5)
            s += RAMP[min(idx, len(RAMP) - 1)]
        lines.append(s)
    return "\n".join(lines)


def main():
    dss = parse_sup_file(SUP)
    tracks, defs = build_tracks(dss)
    snaps = build_palette_snaps(dss)
    cache = _PixelCache()

    out = []
    for label, t in TARGETS:
        out.append("=" * 100)
        out.append(f"### {label}  (t={t} ms)")
        out.append("=" * 100)
        n = 0
        for trk in tracks:
            for seg in trk.segments:
                end = seg.end_ms if seg.end_ms is not None else float("inf")
                if not (seg.start_ms <= t <= end):
                    continue
                vw, vh = _visible_rect(trk, seg)
                cx, cy = seg.x + vw // 2, seg.y + vh // 2
                # 选时间上最接近目标的帧
                best, best_dt = None, None
                for dsi, defn in seg.frames:
                    dt = abs(dss[dsi].pts // 90 - t)
                    if best_dt is None or dt < best_dt:
                        best, best_dt = (dsi, defn), dt
                dsi, defn = best
                pix = cache.get(defn)
                pal = snaps[dsi] if dsi < len(snaps) else {}
                out.append(f"\n-- track obj={trk.obj_id}  pos=({seg.x},{seg.y}) "
                           f"center=({cx},{cy})  crop={seg.crop}  "
                           f"defn {defn['w']}x{defn['h']}  frames={len(seg.frames)}")
                if pix is None:
                    out.append("   [decode failed]")
                    continue
                flat = pix[pix != 0]
                if flat.size == 0:
                    out.append("   [empty object]")
                    continue
                vals, cnts = np.unique(flat, return_counts=True)
                a_sum = w_sum = 0
                pal_desc = []
                for idx, c in zip(vals, cnts):
                    e = pal.get(int(idx))
                    if e is None:
                        continue
                    a_sum += int(c) * (e[3] if len(e) > 3 else 255)
                    w_sum += int(c)
                    rgb = ycc2rgb(e[0], e[1], e[2])
                    pal_desc.append(f"idx{idx}:Y={e[0]},RGB={rgb},A={e[3] if len(e)>3 else 255}({int(c)}px)")
                avg_a = a_sum / max(1, w_sum)
                ink = flat.size and 100.0 * flat.size / (pix.size)
                out.append(f"   palette: {' | '.join(pal_desc[:8])}")
                out.append(f"   avg_alpha={avg_a:.0f}  opaque_px={flat.size} ({100.0*flat.size/pix.size:.1f}% of frame)")
                img = render_segment_gray(trk, seg, pix, pal)
                if img is None:
                    out.append("   [render failed]")
                    continue
                out.append("   OCR 输入 (白底黑字, 下=ASCII):")
                for ln in ascii_art(img).splitlines():
                    out.append("   " + ln)
                n += 1
        if n == 0:
            out.append("   (该时刻无覆盖对象)")
        out.append("")

    text = "\n".join(out)
    with open(OUT, "w", encoding="utf-8") as f:
        f.write(text)
    print(f"written {OUT} ({len(out)} lines)")


if __name__ == "__main__":
    main()