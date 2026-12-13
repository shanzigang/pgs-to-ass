"""在 sup.png/ass.png 中定位特征颜色, 确定坐标映射:
- 青色面板 (32,96,96) 及其 alpha 混合变体
- 浅蓝灰条带 (192,208,216)
- 纯青色文字 (32,96,96) 不透明
- 亮灰文字 (200,200,200)
输出每种颜色的像素 bbox 与行分布。"""
import numpy as np
from PIL import Image

WS = r"C:\Users\user\Documents\Strata\Workspace"


def load(p):
    return np.asarray(Image.open(p).convert("RGB")).astype(int)


def find(img, lo, hi, tag, min_n=50):
    m = np.all((img >= lo) & (img <= hi), axis=2)
    n = int(m.sum())
    if n < min_n:
        print(f"  {tag}: n={n} (<{min_n}, 忽略)")
        return
    ys, xs = np.where(m)
    print(f"  {tag}: n={n} bbox y[{ys.min()},{ys.max()}] x[{xs.min()},{xs.max()}]"
          f" 中心=({(xs.min()+xs.max())//2},{(ys.min()+ys.max())//2})")
    # 行分布 (每 16 行计数)
    rows = np.bincount(ys, minlength=img.shape[0])
    segs, in_seg = [], False
    for y, c in enumerate(rows):
        if c > 20 and not in_seg:
            s = y
            in_seg = True
        elif c <= 20 and in_seg:
            segs.append((s, y - 1))
            in_seg = False
    if in_seg:
        segs.append((s, len(rows) - 1))
    print(f"    行段: {segs[:12]}")


def main():
    for name in ("sup.png", "ass.png"):
        img = load(WS + "\\" + name)
        print(f"\n=== {name} ===")
        # 青色面板混合色 (alpha~228 与暗背景混合 -> 偏暗青): r<60, 60<g<120, 60<b<120, g≈b
        find(img, np.array([0, 56, 56]), np.array([56, 128, 128]), "青色(暗,面板混合)")
        # 亮青 (alpha 混合到亮背景)
        find(img, np.array([56, 128, 128]), np.array([112, 176, 176]), "青色(中亮)")
        # 浅蓝灰条带 (192,208,216) alpha226 混合
        find(img, np.array([144, 168, 184]), np.array([216, 232, 240]), "浅蓝灰条带")
        # 亮灰文字 (200,200,200)
        find(img, np.array([184, 184, 184]), np.array([216, 216, 216]), "亮灰文字")


if __name__ == "__main__":
    main()