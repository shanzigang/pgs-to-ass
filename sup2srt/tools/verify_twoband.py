# -*- coding: utf-8 -*-
"""双层卡渲染像素级验证 (t=3597750ms, obj17)。

1. 用 ffmpeg 在灰底 (128,128,128) 上渲染交付 .ass 的一帧;
2. 合成 PGS 真值 (obj16+obj17, 含 alpha) 到同一灰底;
3. 对两者分别测量:
   - 卡片墨水包围盒 + 行投影色带;
   - 条带区 (video y≈133..208) 与面板区 (y≈209..345) 的平均色;
   - 文字极性: 条带区应有深色字 (lum<60), 面板区应有亮色字 (lum>170);
4. 输出 PASS/FAIL 对照。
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
GRAY = 128

# obj17 期望视频坐标
STRIP_Y = (133, 208)     # 条带 video y
PANEL_Y = (209, 345)     # 面板 video y
CARD_X = (1, 842)


def render_ass_gray():
    """在灰底上渲染 ASS 一帧, 返回 (1080,1920,3) int 数组。"""
    out = os.path.join(WS, "sup2srt", "tools", "_vtw_gray.raw")
    vf = (f"setpts=PTS+{T_S}/TB,ass={ASS},format=rgb24")
    cmd = [FFMPEG, "-y", "-f", "lavfi",
           "-i", f"color=c=0x808080:s=1920x1080:d=0.1",
           "-vf", vf, "-frames:v", "1", "-f", "rawvideo", out]
    r = subprocess.run(cmd, cwd=WS, capture_output=True, text=True)
    if not os.path.exists(out):
        print("ASS 渲染失败:", r.stderr[-800:])
        return None
    a = np.frombuffer(open(out, "rb").read(), np.uint8).reshape(1080, 1920, 3)
    os.remove(out)
    return a.astype(int)


def composite_pgs_gray():
    """合成 PGS 真值 (含 alpha) 到灰底。"""
    sys.path.insert(0, os.path.join(WS, "sup2srt"))
    os.chdir(os.path.join(WS, "sup2srt"))
    from src.sup_parser import parse_sup_file
    from src.track_builder import build_tracks
    from src.ass_pipeline import _PixelCache, build_palette_snaps, ycc2rgb

    dss = parse_sup_file(SUP)
    snaps = build_palette_snaps(dss)
    cache = _PixelCache()
    tracks, defs = build_tracks(dss)
    canvas = np.full((1080, 1920, 3), GRAY, np.float64)
    found = []
    for track in tracks:
        for seg in track.segments:
            if seg.start_ms <= T_MS < (seg.end_ms or 10 ** 12):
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
    return canvas.astype(int)


def lum(a):
    return 0.299 * a[..., 0] + 0.587 * a[..., 1] + 0.114 * a[..., 2]


def analyze(img, label):
    """测量卡片结构。img: (1080,1920,3) int。"""
    L = lum(img)
    # 卡片墨水 = 与灰底明显不同的像素
    diff = np.abs(img - GRAY).max(axis=2)
    ink = diff > 12
    ys, xs = np.where(ink)
    print(f"\n=== {label} ===")
    if xs.size == 0:
        print("  无墨水像素!")
        return None
    print(f"  墨水 bbox: x[{xs.min()},{xs.max()}] y[{ys.min()},{ys.max()}]")

    # 行投影 (限定在卡片 x 范围内, 找连续色带)
    sub = ink[:, CARD_X[0]:CARD_X[1] + 1]
    rows = sub.any(axis=1)
    bands = []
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
                    if gap > 6:
                        break
                y += 1
            bands.append((y0, y1))
        else:
            y += 1
    print(f"  行色带 (video y): {bands}")

    # 条带区 / 面板区平均色 (排除文字: 只取该区域内非深色非亮色像素的平均)
    def region_stats(y0, y1, name):
        reg = img[y0:y1 + 1, CARD_X[0]:CARD_X[1] + 1]
        Lr = lum(reg)
        # 背景 = 该区域亮度中位数附近的像素 (文字是离群的深色/亮色)
        med = np.median(Lr)
        bg_mask = np.abs(Lr - med) < 25
        bg = reg[bg_mask]
        bg_rgb = bg.mean(axis=0) if bg.size else np.array([0, 0, 0])
        dark_px = int((Lr < 60).sum())
        bright_px = int((Lr > 170).sum())
        print(f"  {name} y[{y0},{y1}]: 背景平均RGB=({bg_rgb[0]:.0f},"
              f"{bg_rgb[1]:.0f},{bg_rgb[2]:.0f})  深色字px={dark_px} "
              f"亮色字px={bright_px}")
        return bg_rgb, dark_px, bright_px

    s_rgb, s_dark, s_bright = region_stats(*STRIP_Y, "条带")
    p_rgb, p_dark, p_bright = region_stats(*PANEL_Y, "面板")
    return {"strip_rgb": s_rgb, "panel_rgb": p_rgb,
            "s_dark": s_dark, "s_bright": s_bright,
            "p_dark": p_dark, "p_bright": p_bright}


def main():
    a = render_ass_gray()
    g = composite_pgs_gray()
    Image.fromarray(g.astype(np.uint8)).save(
        os.path.join(WS, "sup2srt", "tools", "_vtw_pgs.png"))
    ra = analyze(a, "ASS 渲染 (灰底)") if a is not None else None
    rg = analyze(g, "PGS 真值 (灰底)")
    Image.fromarray(a.astype(np.uint8)).save(
        os.path.join(WS, "sup2srt", "tools", "_vtw_ass.png"))

    if ra and rg:
        print("\n=== 判定 ===")
        ok = True
        # 1. 条带应比面板亮
        if not (ra["strip_rgb"].mean() > ra["panel_rgb"].mean() + 20):
            print("  FAIL: ASS 条带未比面板亮"); ok = False
        else:
            print("  PASS: ASS 条带亮于面板")
        # 2. 条带区有深色字, 面板区有亮色字
        if not (ra["s_dark"] >= 30):
            print(f"  FAIL: ASS 条带无深色字 (s_dark={ra['s_dark']})"); ok = False
        else:
            print("  PASS: ASS 条带含深色字")
        if not (ra["p_bright"] >= 30):
            print(f"  FAIL: ASS 面板无亮色字 (p_bright={ra['p_bright']})"); ok = False
        else:
            print("  PASS: ASS 面板含亮色字")
        # 3. 与 PGS 真值结构一致 (极性相同)
        if (rg["s_dark"] >= 30 and rg["p_bright"] >= 30
                and ra["strip_rgb"].mean() > ra["panel_rgb"].mean()):
            print("  PASS: 与 PGS 真值极性一致 (条带深字/面板亮字)")
        print("\n总体:", "PASS" if ok else "FAIL")
    print("\n图: sup2srt/tools/_vtw_ass.png, _vtw_pgs.png")


if __name__ == "__main__":
    main()