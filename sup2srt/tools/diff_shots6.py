"""sup.png vs ass.png 全面 diff: 找出所有差异区域 (行带 + x 范围),
并对每个区域输出两图的主色构成。图像 1920x816, 视频 y = 图 y + 132。
"""
import numpy as np
from PIL import Image

WS = r"C:\Users\user\Documents\Strata\Workspace"


def load(p):
    return np.asarray(Image.open(p).convert("RGB")).astype(int)


def bands(mask, min_gap=8, min_px=30):
    rows = mask.any(axis=1)
    out, y, H = [], 0, len(rows)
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


def top_colors(img, y0, y1, x0, x1, n=5):
    reg = img[y0:y1 + 1, x0:x1 + 1].reshape(-1, 3)
    q = (reg // 32) * 32
    keys = q[:, 0] << 16 | q[:, 1] << 8 | q[:, 2]
    vals, cnts = np.unique(keys, return_counts=True)
    order = np.argsort(-cnts)[:n]
    tot = len(reg)
    return " ".join(f"({(vals[i]>>16)&255},{(vals[i]>>8)&255},{vals[i]&255})"
                    f":{cnts[i]/tot*100:.0f}%" for i in order)


def main():
    a = load(WS + r"\sup.png")
    b = load(WS + r"\ass.png")
    print("尺寸:", a.shape, b.shape)
    d = np.abs(a - b).max(axis=2)
    mask = d > 40
    print("差异像素总数:", int(mask.sum()))
    print("\n=== diff 行带 (图坐标 / 视频坐标=y+132) ===")
    for y0, y1, x0, x1, px in bands(mask):
        print(f"  图 y[{y0},{y1}] x[{x0},{x1}] px={px}  (视频 y[{y0+132},"
              f"{y1+132}])")
        print(f"    sup: {top_colors(a, y0, y1, x0, x1)}")
        print(f"    ass: {top_colors(b, y0, y1, x0, x1)}")


if __name__ == "__main__":
    main()