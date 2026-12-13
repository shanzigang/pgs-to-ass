"""决定性对比: t=3597750ms
1. 渲染我们的 ASS -> 测量 S67/S27 墨水 bbox (视频坐标)
2. 合成 PGS 真值 obj16+obj17 (含 alpha) 到灰底 -> 测量结构
3. 输出两者行投影, 与截图 diff 区域对照
"""
import os
import subprocess
import sys

import numpy as np
from PIL import Image

WS = r"C:\Users\user\Documents\Strata\Workspace"
SUP = os.path.join(WS, "The.Yellow.Sea.DC.2010.1080p.BluRay.x264.DTS-WiKi.sup")
ASS = "The.Yellow.Sea.DC.2010.1080p.BluRay.x264.DTS-WiKi.ass"
FFMPEG = r"C:\Users\user\AppData\Roaming\FFmpeg\bin\ffmpeg.exe"
T_MS = 3597750
T_S = T_MS / 1000.0


def row_regions(mask, min_gap=6, min_px=20):
    rows = mask.any(axis=1)
    out = []
    y, H = 0, len(rows)
    while y < H:
        if rows[y]:
            y0 = y
            gap = 0
            y1 = y
            while y < H:
                if rows[y]:
                    y1 = y
                    gap = 0
                else:
                    gap += 1
                    if gap > min_gap:
                        break
                y += 1
            band = mask[y0:y1 + 1]
            xs = np.where(band.any(axis=0))[0]
            out.append((y0, y1, int(xs.min()), int(xs.max()), int(band.sum())))
        else:
            y += 1
    return [r for r in out if r[4] >= min_px]


def render_ass():
    out = os.path.join(WS, "sup2srt", "tools", "_t3597_ass.raw")
    vf = (f"setpts=PTS+{T_S}/TB,ass={ASS},format=rgb24")
    cmd = [FFMPEG, "-y", "-f", "lavfi",
           "-i", "color=c=0xFF00FF:s=1920x1080:d=0.1",
           "-vf", vf, "-frames:v", "1", "-f", "rawvideo", out]
    r = subprocess.run(cmd, cwd=WS, capture_output=True, text=True)
    if not os.path.exists(out):
        print("ASS 渲染失败:", r.stderr[-500:])
        return None
    a = np.frombuffer(open(out, "rb").read(), np.uint8).reshape(1080, 1920, 3)
    os.remove(out)
    return a.astype(int)


def composite_pgs():
    sys.path.insert(0, os.path.join(WS, "sup2srt"))
    os.chdir(os.path.join(WS, "sup2srt"))
    from src.sup_parser import parse_sup_file
    from src.track_builder import build_tracks
    from src.ass_pipeline import _PixelCache, build_palette_snaps, ycc2rgb

    dss = parse_sup_file(SUP)
    snaps = build_palette_snaps(dss)
    cache = _PixelCache()
    tracks, defs = build_tracks(dss)
    canvas = np.full((1080, 1920, 3), 128, np.float64)
    found = []
    for track in tracks:
        for seg in track.segments:
            if seg.start_ms <= T_MS < (seg.end_ms or 10**12):
                # 代表帧
                for dsi, defn in seg.frames:
                    pix = cache.get(defn)
                    if pix is None:
                        continue
                    pal = snaps[dsi] if dsi < len(snaps) else {}
                    H, W = pix.shape
                    x0, y0 = seg.x, seg.y
                    if x0 + W > 1920 or y0 + H > 1080:
                        continue
                    reg = canvas[y0:y0 + H, x0:x0 + W]
                    ys, xs = np.mgrid[0:H, 0:W]
                    for yy in range(H):
                        for xx in range(W):
                            idx = pix[yy, xx]
                            if idx == 0:
                                continue
                            e = pal.get(int(idx))
                            if e is None:
                                continue
                            rgb = ycc2rgb(e[0], e[1], e[2])
                            a = (e[3] if len(e) > 3 else 255) / 255.0
                            reg[yy, xx] = a * np.array(rgb) + (1 - a) * reg[yy, xx]
                    found.append((track.obj_id, seg.x, seg.y, W, H))
                    break
    print("PGS 合成对象:", found)
    return canvas.astype(np.uint8)


def main():
    a = render_ass()
    if a is not None:
        ink = np.abs(a - np.array([255, 0, 255])).max(axis=2) > 30
        print("\n=== 我们的 ASS 渲染 (t=57.75) 墨水区域 (视频坐标) ===")
        for y0, y1, x0, x1, px in row_regions(ink):
            print(f"  y[{y0},{y1}] x[{x0},{x1}] px={px}")
    g = composite_pgs()
    ink2 = np.abs(g.astype(int) - 128).max(axis=2) > 12
    print("\n=== PGS 真值合成 (灰底) 墨水区域 ===")
    for y0, y1, x0, x1, px in row_regions(ink2):
        print(f"  y[{y0},{y1}] x[{x0},{x1}] px={px}")
    Image.fromarray(g).save(os.path.join(WS, "sup2srt", "tools",
                                         "_t3597_pgs.png"))
    print("\nPGS 合成已存 sup2srt/tools/_t3597_pgs.png")


if __name__ == "__main__":
    main()