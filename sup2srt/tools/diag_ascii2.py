# -*- coding: utf-8 -*-
"""诊断 v2: 高分辨率 ASCII (step=1) + 双视图 (OCR轮廓 / alpha结构)。

回答两个问题:
  Q1 底部垃圾对象 ("문"/"—"/"99-1"/"1632") 里到底是什么内容?
  Q2 渲染管线丢弃 alpha 是否丢失了关键结构?
"""
import os
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)

import numpy as np

from src.sup_parser import parse_sup_file
from src.track_builder import build_tracks
from src.ass_pipeline import build_palette_snaps, _PixelCache, ycc2rgb

SUP = r"C:\Users\user\Documents\Strata\Workspace\The.Yellow.Sea.DC.2010.1080p.BluRay.x264.DTS-WiKi.sup"
OUT = os.path.join(ROOT, "tools", "diag_ascii2_out.txt")

RAMP = " .:-=+*#%@"

TARGETS = [
    ("GARBAGE '문'   @ 1:02:08.43", 3728430),
    ("GARBAGE '—'    @ 6:39.35",     399350),
    ("GARBAGE '99-1' @ 19:40.09",   1180090),
    ("GARBAGE '1632' @ 4:10.54",     250540),
    ("GOOD 'Jung-hoon You' @ 1:35.42", 95420),
]

WINDOW = 400  # ms 时间窗 (ASS 时间取整到厘秒, start_ms 可能有偏差)


def art(img: np.ndarray, invert_dark: bool = False) -> list:
    """灰度/强度图 -> ASCII 行列表。img 值域 0..255。
    invert_dark=False: 暗->密字符 (适合白底黑字轮廓)。
    invert_dark=True:  亮->密字符 (适合 alpha/亮度结构图)。"""
    lines = []
    for row in img:
        s = ""
        for v in row:
            d = float(v) / 255.0
            if not invert_dark:
                d = 1.0 - d
            idx = int(d * (len(RAMP) - 1) + 0.5)
            s += RAMP[min(idx, len(RAMP) - 1)]
        lines.append(s)
    return lines


def main():
    dss = parse_sup_file(SUP)
    tracks, defs = build_tracks(dss)
    snaps = build_palette_snaps(dss)
    cache = _PixelCache()

    out = []
    for label, t in TARGETS:
        out.append("=" * 110)
        out.append(f"### {label}  (t={t} ms, 窗口 ±{WINDOW}ms)")
        out.append("=" * 110)
        n = 0
        for trk in tracks:
            for seg in trk.segments:
                end = seg.end_ms if seg.end_ms is not None else float("inf")
                if not (seg.start_ms - WINDOW <= t <= end + WINDOW):
                    continue
                if seg.start_ms > t + WINDOW:
                    continue
                vw, vh = ((seg.crop[2], seg.crop[3])
                          if seg.crop and seg.crop[2] > 0 and seg.crop[3] > 0
                          else (trk.width, trk.height))
                best, best_dt = None, None
                for dsi, defn in seg.frames:
                    dt = abs(dss[dsi].pts // 90 - t)
                    if best_dt is None or dt < best_dt:
                        best, best_dt = (dsi, defn), dt
                dsi, defn = best
                pix = cache.get(defn)
                pal = snaps[dsi] if dsi < len(snaps) else {}
                out.append(f"\n-- track obj={trk.obj_id}  seg_start={seg.start_ms} "
                           f"(Δ={seg.start_ms - t:+d}ms)  pos=({seg.x},{seg.y}) "
                           f"size=({vw},{vh})  defn {defn['w']}x{defn['h']}")
                if pix is None or not (pix != 0).any():
                    out.append("   [empty/failed]")
                    continue
                # 调色板统计
                flat = pix[pix != 0]
                vals, cnts = np.unique(flat, return_counts=True)
                order = np.argsort(-cnts)[:6]
                pd = []
                a_sum = w_sum = 0
                for i in range(len(vals)):
                    e = pal.get(int(vals[i]))
                    if e is None:
                        continue
                    a = e[3] if len(e) > 3 else 255
                    a_sum += int(cnts[i]) * a
                    w_sum += int(cnts[i])
                for i in order:
                    e = pal.get(int(vals[i]))
                    if e is None:
                        continue
                    rgb = ycc2rgb(e[0], e[1], e[2])
                    pd.append(f"Y={e[0]},RGB={rgb},A={e[3] if len(e) > 3 else 255}×{int(cnts[i])}px")
                out.append(f"   palette(top6): {' | '.join(pd)}")
                out.append(f"   avg_alpha={a_sum / max(1, w_sum):.0f}")

                # 视图 A: OCR 实际看到的 (Y 亮度, 丢弃 alpha) — 复刻 render_segment_gray 逻辑
                h, w = pix.shape
                lum = np.zeros((h, w), dtype=np.float32)
                mask = np.zeros((h, w), dtype=bool)
                for idx in np.unique(pix[pix != 0]):
                    e = pal.get(int(idx))
                    if e is None:
                        continue
                    sel = (pix != 0) & (pix == idx)
                    lum[sel] = e[0]
                    mask |= sel
                vals2 = lum[mask]
                lo, hi = float(vals2.min()), float(vals2.max())
                viewA = np.full((h, w), 255, dtype=np.uint8)
                if hi - lo < 1.0:
                    viewA[mask] = 0
                else:
                    norm = (vals2 - lo) / (hi - lo) * 255.0
                    if float(vals2.mean()) > 128.0:
                        norm = 255.0 - norm
                    viewA[mask] = norm.astype(np.uint8)
                # 裁剪到内容包围盒
                ys, xs = np.where(mask)
                y0, y1, x0, x1 = ys.min(), ys.max() + 1, xs.min(), xs.max() + 1
                out.append(f"   [A] OCR 轮廓视图 (内容区 {x1-x0}x{y1-y0} @ ({x0},{y0})):")
                for ln in art(viewA[y0:y1, x0:x1]):
                    out.append("   " + ln)

                # 视图 B: alpha 结构图 (alpha 值 -> 亮度)
                alpha_map = np.zeros((h, w), dtype=np.uint8)
                for idx in np.unique(pix[pix != 0]):
                    e = pal.get(int(idx))
                    if e is None:
                        continue
                    a = e[3] if len(e) > 3 else 255
                    alpha_map[(pix != 0) & (pix == idx)] = a
                out.append(f"   [B] alpha 结构视图 (亮=不透明):")
                for ln in art(alpha_map[y0:y1, x0:x1], invert_dark=True):
                    out.append("   " + ln)
                n += 1
        if n == 0:
            out.append("   (窗口内无对象)")
        out.append("")

    with open(OUT, "w", encoding="utf-8") as f:
        f.write("\n".join(out))
    print(f"written {OUT}")


if __name__ == "__main__":
    main()