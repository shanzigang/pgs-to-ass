"""精确定位 sup.png / ass.png 的差异区域与各自的墨水区域。
1. diff>20 的全部连通块 (行投影分段) -> 每块 bbox + 像素数
2. 每图独立定位: 亮墨水 (近白/亮灰) 与 青色墨水 的 bbox
"""
import numpy as np
from PIL import Image

WS = r"C:\Users\user\Documents\Strata\Workspace"


def load(p):
    return np.asarray(Image.open(p).convert("RGB")).astype(int)


def row_regions(mask, min_gap=8, min_px=30):
    """按行投影把 mask 切成若干行带, 返回 [(y0,y1,x0,x1,px)]"""
    rows = mask.any(axis=1)
    out = []
    y = 0
    H = len(rows)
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
            cols = band.any(axis=0)
            xs = np.where(cols)[0]
            out.append((y0, y1, int(xs.min()), int(xs.max()),
                        int(band.sum())))
        else:
            y += 1
    return [r for r in out if r[4] >= min_px]


def main():
    a = load(WS + r"\sup.png")
    b = load(WS + r"\ass.png")
    H, W, _ = a.shape
    diff = np.abs(a - b).max(axis=2) > 20

    print("=== 差异区域 (sup vs ass) ===")
    for y0, y1, x0, x1, px in row_regions(diff):
        print(f"  y[{y0},{y1}] x[{x0},{x1}] px={px}")

    def ink_masks(img):
        r, g, bl = img[..., 0], img[..., 1], img[..., 2]
        mx = img.max(axis=2)
        mn = img.min(axis=2)
        bright = (mn > 165) & (mx - mn < 45)          # 近白/亮灰
        teal = (g > 75) & (np.abs(g - bl) < 22) & (r < g - 35)
        return bright, teal

    for tag, img in (("sup", a), ("ass", b)):
        bright, teal = ink_masks(img)
        print(f"\n=== {tag}.png 亮墨水 ===")
        for y0, y1, x0, x1, px in row_regions(bright):
            print(f"  y[{y0},{y1}] x[{x0},{x1}] px={px}")
        print(f"=== {tag}.png 青色墨水 ===")
        for y0, y1, x0, x1, px in row_regions(teal):
            print(f"  y[{y0},{y1}] x[{x0},{x1}] px={px}")


if __name__ == "__main__":
    main()