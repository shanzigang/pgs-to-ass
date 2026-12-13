"""探测 sup.png/ass.png 的实际结构: 黑边位置、亮色文字行分布,
确定 图坐标 -> 视频坐标 的映射。"""
import numpy as np
from PIL import Image

WS = r"C:\Users\user\Documents\Strata\Workspace"


def load(p):
    return np.asarray(Image.open(p).convert("RGB")).astype(int)


def probe(img, tag):
    H, W, _ = img.shape
    lum = img.mean(axis=2)
    rowmean = lum.mean(axis=1)
    dark = np.where(rowmean < 12)[0]
    print(f"\n=== {tag} ({W}x{H}) ===")
    if dark.size:
        # 连续黑边段
        segs, s = [], dark[0]
        for i in range(1, len(dark)):
            if dark[i] != dark[i - 1] + 1:
                segs.append((s, dark[i - 1]))
                s = dark[i]
        segs.append((s, dark[-1]))
        print("  全暗行段:", segs[:8])
    # 亮色像素 (文字候选) 的行分布
    bright = (lum > 190) & (img.max(axis=2) - img.min(axis=2) < 40)
    rows = np.where(bright.any(axis=1))[0]
    if rows.size:
        segs, s = [], rows[0]
        for i in range(1, len(rows)):
            if rows[i] != rows[i - 1] + 1:
                segs.append((s, rows[i - 1]))
                s = rows[i]
        segs.append((s, rows[-1]))
        keep = [(a, b) for a, b in segs if b - a >= 3]
        print("  亮色行段 (>=4px):", keep[:20])
        for a, b in keep[:20]:
            xs = np.where(bright[a:b + 1].any(axis=0))[0]
            print(f"    y[{a},{b}] x[{xs.min()},{xs.max()}]")


def main():
    for name in ("sup.png", "ass.png"):
        probe(load(WS + "\\" + name), name)


if __name__ == "__main__":
    main()