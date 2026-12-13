"""对每个 diff 区域, 输出 sup/ass 各自的颜色直方图与分类计数。
区域: A1 y[105,156] x[230,610]  A2 y[157,208] x[75,768]
      A3 y[209,259] x[283,559]  B  y[723,782] x[686,1234]
"""
import numpy as np
from PIL import Image

WS = r"C:\Users\user\Documents\Strata\Workspace"
REGIONS = {
    "A1": (105, 156, 230, 610),
    "A2": (157, 208, 75, 768),
    "A3": (209, 259, 283, 559),
    "B": (723, 782, 686, 1234),
}


def load(p):
    return np.asarray(Image.open(p).convert("RGB")).astype(int)


def hist(img, y0, y1, x0, x1, tag):
    reg = img[y0:y1, x0:x1].reshape(-1, 3)
    q = (reg // 32) * 32
    keys = q[:, 0] << 16 | q[:, 1] << 8 | q[:, 2]
    vals, cnts = np.unique(keys, return_counts=True)
    order = np.argsort(-cnts)[:6]
    r, g, b = reg[:, 0], reg[:, 1], reg[:, 2]
    mx, mn = reg.max(axis=1), reg.min(axis=1)
    nB = int(((mn > 160) & (mx - mn < 50)).sum())
    nT = int(((g > 75) & (np.abs(g - b) < 24) & (r < g - 32)).sum())
    nD = int((mx < 70).sum())
    n = len(reg)
    print(f"  {tag}: B={nB/n*100:.0f}% T={nT/n*100:.0f}% D={nD/n*100:.0f}% | ", end="")
    print(" ".join(f"({(vals[i]>>16)&255},{(vals[i]>>8)&255},{vals[i]&255})"
                   f":{cnts[i]/n*100:.0f}%" for i in order))


def main():
    a = load(WS + r"\sup.png")
    b = load(WS + r"\ass.png")
    for name, (y0, y1, x0, x1) in REGIONS.items():
        print(f"\n区域 {name} y[{y0},{y1}) x[{x0},{x1}):")
        hist(a, y0, y1, x0, x1, "sup")
        hist(b, y0, y1, x0, x1, "ass")


if __name__ == "__main__":
    main()