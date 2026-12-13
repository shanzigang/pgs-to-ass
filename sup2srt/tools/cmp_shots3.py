"""行均色剖面: 对字幕区域逐行输出平均 RGB, 直接观察两图结构差异。
区域A (上部说明文字): y[90,270] x[60,790]
区域B (下部字幕 diff): y[700,800] x[600,1320]
另: 区域B 内 sup/ass 各自的颜色直方图。
"""
import numpy as np
from PIL import Image

WS = r"C:\Users\user\Documents\Strata\Workspace"


def load(p):
    return np.asarray(Image.open(p).convert("RGB")).astype(int)


def profile(img, y0, y1, x0, x1, tag, step=6):
    print(f"\n--- {tag} 行均色 y[{y0},{y1}) x[{x0},{x1}) ---")
    for y in range(y0, y1, step):
        band = img[y:y + step, x0:x1]
        r, g, b = band[..., 0].mean(), band[..., 1].mean(), band[..., 2].mean()
        print(f"  y{y:4d}: ({r:5.1f},{g:5.1f},{b:5.1f})")


def hist(img, y0, y1, x0, x1, tag):
    reg = img[y0:y1, x0:x1].reshape(-1, 3)
    q = (reg // 32) * 32
    keys = q[:, 0] << 16 | q[:, 1] << 8 | q[:, 2]
    vals, cnts = np.unique(keys, return_counts=True)
    order = np.argsort(-cnts)[:8]
    print(f"\n--- {tag} 区域B 主色 (32-bin) ---")
    for i in order:
        k = vals[i]
        print(f"  ({(k>>16)&255},{(k>>8)&255},{k&255}) n={cnts[i]} "
              f"({cnts[i]/len(q)*100:.1f}%)")


def main():
    a = load(WS + r"\sup.png")
    b = load(WS + r"\ass.png")
    profile(a, 90, 270, 60, 790, "sup 区域A")
    profile(b, 90, 270, 60, 790, "ass 区域A")
    profile(a, 700, 800, 600, 1320, "sup 区域B", step=8)
    profile(b, 700, 800, 600, 1320, "ass 区域B", step=8)
    hist(a, 728, 778, 691, 1230, "sup")
    hist(b, 728, 778, 691, 1230, "ass")


if __name__ == "__main__":
    main()