"""用颜色锚点定位截图的垂直裁剪量 C。
obj14/15/17 说明卡 (video): 浅蓝灰条 (192,208,216) obj-y[0,75] -> video y[133,208];
青色面板 (32,96,96) obj-y[76,212] -> video y[209,345]。
在 sup.png 中按行统计这些颜色的像素数, 找出条带/面板的 img y 范围,
反解 C = video_top - img_top。
"""
import numpy as np
from PIL import Image

WS = r"C:\Users\user\Documents\Strata\Workspace"


def rows_with(img, target, tol=28, min_px=200, y0=0, y1=None):
    a = np.asarray(img.convert("RGB"), dtype=np.int16)
    if y1 is None:
        y1 = a.shape[0]
    t = np.array(target, dtype=np.int16)
    m = (np.abs(a - t) <= tol).all(axis=2)
    counts = m[y0:y1].sum(axis=1)
    ys = np.where(counts >= min_px)[0] + y0
    return ys, counts


def main():
    sup = Image.open(WS + r"\sup.png")
    ass = Image.open(WS + r"\ass.png")
    print("sup", sup.size, "ass", ass.size)

    for name, img in [("sup", sup), ("ass", ass)]:
        print(f"\n=== {name}.png ===")
        # 浅蓝灰条 (192,208,216): 只在上半部找
        ys, cnt = rows_with(img, (192, 208, 216), tol=30, min_px=150,
                            y0=0, y1=400)
        if len(ys):
            print(f"  浅蓝灰条 img y[{ys.min()},{ys.max()}] "
                  f"peak={cnt[ys].max()}")
        else:
            print("  浅蓝灰条: 未找到")
        # 青色面板 (32,96,96)
        ys, cnt = rows_with(img, (32, 96, 96), tol=30, min_px=150,
                            y0=0, y1=500)
        if len(ys):
            # 分段
            segs = []
            start = prev = ys[0]
            for y in ys[1:]:
                if y - prev > 3:
                    segs.append((start, prev))
                    start = y
                prev = y
            segs.append((start, prev))
            print("  青色面板 img 段: " +
                  " ".join(f"[{a},{b}]" for a, b in segs))
        else:
            print("  青色面板: 未找到")
        # 亮文字 (200,216,232)
        ys, cnt = rows_with(img, (200, 216, 232), tol=30, min_px=100,
                            y0=0, y1=500)
        if len(ys):
            segs = []
            start = prev = ys[0]
            for y in ys[1:]:
                if y - prev > 3:
                    segs.append((start, prev))
                    start = y
                prev = y
            segs.append((start, prev))
            print("  亮文字 img 段: " +
                  " ".join(f"[{a},{b}]" for a, b in segs))
        else:
            print("  亮文字: 未找到")


if __name__ == "__main__":
    main()