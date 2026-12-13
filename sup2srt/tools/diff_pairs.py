"""终极判定: diff 像素的颜色对 (sup_color -> ass_color) 分布,
以及截图边角颜色 (播放器背景)。不做任何映射假设, 直接看两图差异的本质。"""
import numpy as np
from PIL import Image

WS = r"C:\Users\user\Documents\Strata\Workspace"


def load(p):
    return np.asarray(Image.open(p).convert("RGB")).astype(int)


def main():
    a = load(WS + r"\sup.png")
    b = load(WS + r"\ass.png")
    print("图像尺寸:", a.shape)
    print("四角颜色 sup:", a[0, 0], a[0, -1], a[-1, 0], a[-1, -1])
    print("四角颜色 ass:", b[0, 0], b[0, -1], b[-1, 0], b[-1, -1])
    print("左边缘带 x[0,200] mean sup:", a[:, :200].mean(axis=(0, 1)),
          " ass:", b[:, :200].mean(axis=(0, 1)))
    print("右边缘带 x[1720,1920] mean sup:", a[:, 1720:].mean(axis=(0, 1)),
          " ass:", b[:, 1720:].mean(axis=(0, 1)))

    d = np.abs(a - b).max(axis=2)
    mask = d > 40
    ys, xs = np.where(mask)
    print(f"\ndiff 像素总数: {mask.sum()}")
    # diff 像素的颜色对
    pairs = {}
    for y, x in zip(ys, xs):
        key = (tuple(a[y, x] // 32 * 32), tuple(b[y, x] // 32 * 32))
        pairs[key] = pairs.get(key, 0) + 1
    top = sorted(pairs.items(), key=lambda kv: -kv[1])[:18]
    print("\nTop 颜色对 (sup -> ass): count")
    for (ca, cb), n in top:
        print(f"  {ca} -> {cb}: {n}")

    # diff 区域内 sup/ass 各自的亮度分布
    print("\ndiff 像素亮度: sup mean", a[ys, xs].mean(axis=0),
          " ass mean", b[ys, xs].mean(axis=0))


if __name__ == "__main__":
    main()