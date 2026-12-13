# -*- coding: utf-8 -*-
"""特效字幕对比截图工具。

对每个"位置不固定"的特效片段:
  orig.png = 把 PGS 位图按对象坐标合成到 1920x1080 黑底 (原始基准)
  ass.png  = ffmpeg 用交付 ASS 在同一时刻渲染
  cmp.png  = 上下拼接 (上 orig 下 ass)
全部保存在 effect_compare/ 供人工评估。忽略字体差异, 只看文字/底图尺寸与坐标。
"""
import os
import subprocess
import sys
from collections import Counter

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
WS = os.path.dirname(ROOT)
FF = r"C:\Users\user\AppData\Roaming\FFmpeg\bin\ffmpeg.exe"
ASS = "The.Yellow.Sea.DC.2010.1080p.BluRay.x264.DTS-WiKi.ass"

import numpy as np
from src.sup_parser import parse_sup_file
from src.track_builder import build_tracks
import src.ass_pipeline as ap

SUP = os.path.join(WS, "The.Yellow.Sea.DC.2010.1080p.BluRay.x264.DTS-WiKi.sup")
OUT = os.path.join(WS, "effect_compare")
os.makedirs(OUT, exist_ok=True)

ds = parse_sup_file(SUP)
tracks, defs = build_tracks(ds)
snaps = ap.build_palette_snaps(ds)
cache = ap._PixelCache()
FW = FH = 1920, 1080
fw, fh = FW


def composite_rgba(seg, info):
    """PGS 位图 -> 黑底 1920x1080 RGB (按对象坐标放置)。"""
    pix, pal = info["rep_pix"], info["rep_pal"]
    canvas = np.zeros((fh, fw, 3), dtype=np.float32)
    if pix is None:
        return canvas
    h, w = pix.shape
    for idx in np.unique(pix):
        idx = int(idx)
        if idx == 0:
            continue
        e = pal.get(idx)
        if e is None:
            continue
        rgb = ap.ycc2rgb(e[0], e[1], e[2])
        alpha = e[3] if len(e) > 3 else 255   # PGS: 0=全透明, 255=不透明
        op = alpha / 255.0
        m = pix == idx
        ys, xs = np.where(m)
        x0, y0 = seg.x + xs.min(), seg.y + ys.min()
        x1, y1 = seg.x + xs.max() + 1, seg.y + ys.max() + 1
        x0c, y0c = max(0, x0), max(0, y0)
        x1c, y1c = min(fw, x1), min(fh, y1)
        if x1c <= x0c or y1c <= y0c:
            continue
        sub = m[y0c - y0:y1c - y0, x0c - x0:x1c - x0]
        region = canvas[y0c:y1c, x0c:x1c]
        region[sub] = np.array(rgb, dtype=np.float32) * op
    return np.clip(canvas, 0, 255).astype(np.uint8)


def _timecode(t_ms):
    ms = int(t_ms)
    return f"{ms // 3600000:02d}_{ms // 60000 % 60:02d}_{ms // 1000 % 60:02d}_{ms % 1000:03d}"


def main():
    # 清理旧的对比图, 只保留本次按时间编码重新生成的结果
    for fn in os.listdir(OUT):
        if fn.endswith(".png"):
            try:
                os.remove(os.path.join(OUT, fn))
            except OSError:
                pass
    n = 0
    made = 0
    used = set()
    for tr in tracks:
        for seg in tr.segments:
            end_ms = seg.end_ms if seg.end_ms is not None else tr.end_ms
            if end_ms is None or end_ms <= seg.start_ms:
                end_ms = seg.start_ms + 200
            info = ap.analyze_segment(tr, seg, cache, snaps, ds)
            if info is None or info["rep_pix"] is None:
                continue
            img = ap.render_segment_gray(tr, seg, info["rep_pix"], info["rep_pal"])
            if img is None:
                continue
            # 位置门控 (与主管线一致): 底部居中 = 正常对白, 跳过
            ys_, xs_ = np.where(img < 128)
            if len(xs_) == 0:
                continue
            ccx = seg.x + (xs_.min() + xs_.max()) / 2.0 - 24
            ccy = seg.y + (ys_.min() + ys_.max()) / 2.0 - 24
            is_fixed = (0.70 * fh <= ccy <= 0.995 * fh and
                        abs(ccx - fw / 2.0) <= 0.20 * fw)
            if is_fixed:
                continue
            n += 1
            t_mid = (seg.start_ms + end_ms) / 2.0 / 1000.0
            base = _timecode(seg.start_ms)
            while base in used:      # 同一时间码的多个片段加后缀去重
                base += "_x"
            used.add(base)
            orig_rgb = composite_rgba(seg, info)
            orig_raw = os.path.join(OUT, f"_{base}_orig.rgb")
            orig_png = os.path.join(OUT, f"{base}_orig.png")
            ass_png = os.path.join(OUT, f"{base}_ass.png")
            cmp_png = os.path.join(OUT, f"{base}_cmp.png")
            with open(orig_raw, "wb") as f:
                f.write(orig_rgb.tobytes())
            subprocess.run([FF, "-y", "-loglevel", "error", "-f", "rawvideo",
                            "-pix_fmt", "rgb24", "-s", f"{fw}x{fh}",
                            "-i", orig_raw, "-frames:v", "1", orig_png],
                           check=True)
            os.remove(orig_raw)
            subprocess.run([FF, "-y", "-loglevel", "error", "-f", "lavfi",
                            "-i", f"color=c=black:s={fw}x{fh}:d=0.1:r=1000",
                            "-vf", f"setpts=PTS+{t_mid}/TB,ass={ASS}",
                            "-frames:v", "1", ass_png], check=True, cwd=WS)
            subprocess.run([FF, "-y", "-loglevel", "error", "-i", orig_png,
                            "-i", ass_png, "-filter_complex", "vstack",
                            "-frames:v", "1", cmp_png], check=True)
            made += 1
    print(f"effect segs={n} comparisons={made}")


if __name__ == "__main__":
    main()