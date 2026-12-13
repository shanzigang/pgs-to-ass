# -*- coding: utf-8 -*-
"""验证底块字幕 (原 BorderStyle=4, 现 \\p1 矢量矩形)。

把新 ASS 渲染在黑底上 (匹配 PGS 画面背景), 与 PGS 真值样本裁到同一
区域上下拼接, 便于目检底块是否出现且几何贴合。

用法: python verify_box.py <T_MS> <pgs_truth.png> [label]
"""
import os
import subprocess
import sys

import numpy as np
from PIL import Image

WS = r"C:\Users\user\Documents\Strata\Workspace"
ASS = "The.Yellow.Sea.DC.2010.1080p.BluRay.x264.DTS-WiKi.ass"
FFMPEG = r"C:\Users\user\AppData\Roaming\FFmpeg\bin\ffmpeg.exe"


def render_ass_black(T_MS):
    T_S = T_MS / 1000.0
    out = os.path.join(WS, "sup2srt", "tools", "_box_black.raw")
    vf = f"setpts=PTS+{T_S}/TB,ass={ASS},format=rgb24"
    cmd = [FFMPEG, "-y", "-f", "lavfi",
           "-i", "color=c=0x000000:s=1920x1080:d=0.1:r=1000",
           "-vf", vf, "-frames:v", "1", "-f", "rawvideo", out]
    r = subprocess.run(cmd, cwd=WS, capture_output=True, text=True)
    if not os.path.exists(out):
        print("ASS 渲染失败:", r.stderr[-800:])
        return None
    a = np.frombuffer(open(out, "rb").read(), np.uint8).reshape(1080, 1920, 3)
    os.remove(out)
    return a


def bbox(img, thr=50, pad=20):
    ink = img.astype(int).max(axis=2) > thr
    ys, xs = np.where(ink)
    if xs.size == 0:
        return None
    return (max(xs.min() - pad, 0), max(ys.min() - pad, 0),
            min(xs.max() + pad, 1919), min(ys.max() + pad, 1079))


def main():
    T_MS = int(sys.argv[1])
    pgs_path = sys.argv[2]
    label = sys.argv[3] if len(sys.argv) > 3 else "box"
    a = render_ass_black(T_MS)
    if a is None:
        return
    g = np.array(Image.open(pgs_path).convert("RGB"))
    tools = os.path.join(WS, "sup2srt", "tools")
    Image.fromarray(a).save(os.path.join(tools, f"_box_{label}_ass.png"))

    gb = bbox(g)
    ab = bbox(a)
    print(f"PGS 墨水 bbox: {gb}")
    print(f"ASS 墨水 bbox: {ab}")
    if gb is None:
        print("PGS 真值无墨水!")
        return
    if ab is None:
        print("ASS 无墨水 — 底块/文字未渲染!")
        return

    x0 = min(gb[0], ab[0]); y0 = min(gb[1], ab[1])
    x1 = max(gb[2], ab[2]); y1 = max(gb[3], ab[3])
    gc = g[y0:y1 + 1, x0:x1 + 1]
    ac = a[y0:y1 + 1, x0:x1 + 1]
    sep = np.full((10, ac.shape[1], 3), 60, np.uint8)
    stack = np.vstack([gc, sep, ac])
    outp = os.path.join(tools, f"_box_{label}_compare.png")
    Image.fromarray(stack).save(outp)
    print(f"saved: {outp} (上=PGS真值, 下=ASS渲染) 尺寸={stack.shape[1]}x{stack.shape[0]}")


if __name__ == "__main__":
    main()