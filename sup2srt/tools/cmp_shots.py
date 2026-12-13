"""比较 sup.png 与 ass.png (同一视频帧 00:59:57.750):
1. 尺寸/模式
2. 逐像素差异图 -> 差异区域 bbox (即字幕所在处)
3. 各差异区域: sup vs ass 的颜色统计 (主色、占比、亮度分布)
4. 两图各自的 "字幕墨水" 区域独立定位 (亮/暗像素簇)
"""
import numpy as np
from PIL import Image

WS = r"C:\Users\user\Documents\Strata\Workspace"


def load(p):
    im = Image.open(p).convert("RGB")
    return np.asarray(im).astype(int), im.size


def main():
    a, size_a = load(WS + r"\sup.png")
    b, size_b = load(WS + r"\ass.png")
    print(f"sup.png: {size_a}  ass.png: {size_b}")
    if size_a != size_b:
        print("尺寸不同! 无法逐像素对比")
        return
    H, W, _ = a.shape
    diff = np.abs(a - b).max(axis=2)
    print(f"差异像素 (>20): {int((diff > 20).sum())}")

    # 粗网格定位差异区域 (8x8 块)
    bs = 16
    ys, xs = np.where(diff > 20)
    if xs.size == 0:
        print("两图完全一致")
        return
    print(f"全图差异 bbox: x[{xs.min()},{xs.max()}] y[{ys.min()},{ys.max()}]")

    # 按 64px 网格聚类差异块
    grid = {}
    for y, x in zip(ys[::7], xs[::7]):
        grid[(y // 64, x // 64)] = grid.get((y // 64, x // 64), 0) + 1
    blocks = sorted(grid.items(), key=lambda kv: -kv[1])[:12]
    print("差异聚集块 (row,col)->计数:")
    for (gy, gx), c in blocks:
        print(f"  y[{gy*64},{gy*64+64}) x[{gx*64},{gx*64+64}) : {c}")

    # 对最大差异区域做颜色分析
    def region_stats(img, mask):
        px = img[mask]
        if px.size == 0:
            return None
        # 量化主色
        q = (px // 24) * 24
        keys = q[:, 0].astype(np.int32) << 16 | q[:, 1] << 8 | q[:, 2]
        vals, cnts = np.unique(keys, return_counts=True)
        order = np.argsort(-cnts)[:5]
        out = []
        for i in order:
            k = vals[i]
            r, g, bl = (k >> 16) & 255, (k >> 8) & 255, k & 255
            out.append(((int(r), int(g), int(bl)), int(cnts[i])))
        lum = px.mean(axis=1)
        return out, float(lum.mean()), float(np.median(lum))

    # 用最大差异块扩展出区域
    top = blocks[0][0]
    ry0, rx0 = top[0] * 64, top[1] * 64
    ry1, rx1 = ry0 + 64 * 4, rx0 + 64 * 4
    ry1, rx1 = min(ry1, H), min(rx1, W)
    m = np.zeros((H, W), bool)
    m[ry0:ry1, rx0:rx1] = diff[ry0:ry1, rx0:rx1] > 20
    print(f"\n分析区域 y[{ry0},{ry1}) x[{rx0},{rx1}):")
    for tag, img in (("sup", a), ("ass", b)):
        st = region_stats(img, m)
        if st:
            cols, lm, medl = st
            print(f"  {tag}: 主色 {cols}  平均亮度={lm:.0f} 中位={medl:.0f}")


if __name__ == "__main__":
    main()