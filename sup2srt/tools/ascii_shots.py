"""ASCII 可视化: 对指定区域输出 sup/ass 两图的亮度字符图,
直接观察文字/面板结构。区域来自 diff_shots6 的输出。"""
import numpy as np
from PIL import Image

WS = r"C:\Users\user\Documents\Strata\Workspace"
RAMP = " .:-=+*#%@"


def load(p):
    return np.asarray(Image.open(p).convert("RGB")).astype(int)


def ascii_map(img, y0, y1, x0, x1, cols=100, rows=14, tag=""):
    reg = img[y0:y1 + 1, x0:x1 + 1]
    lum = reg.mean(axis=2)
    H, W = lum.shape
    ys = np.linspace(0, H, rows + 1).astype(int)
    xs = np.linspace(0, W, cols + 1).astype(int)
    print(f"--- {tag} 图y[{y0},{y1}] x[{x0},{x1}] ---")
    for i in range(rows):
        line = ""
        for j in range(cols):
            blk = lum[ys[i]:max(ys[i + 1], ys[i] + 1),
                      xs[j]:max(xs[j + 1], xs[j] + 1)]
            v = blk.mean()
            line += RAMP[min(9, int(v / 25.6))]
        print("  |" + line + "|")


def main():
    a = load(WS + r"\sup.png")
    b = load(WS + r"\ass.png")
    # 区域 A: 上部三行 (图 y[105,260] x[70,770])
    for y0, y1, x0, x1, name in [
            (105, 160, 70, 770, "A1"),
            (157, 210, 70, 770, "A2"),
            (210, 260, 70, 770, "A3"),
            (720, 785, 680, 1240, "B")]:
        ascii_map(a, y0, y1, x0, x1, tag=f"{name} sup")
        ascii_map(b, y0, y1, x0, x1, tag=f"{name} ass")
        print()


if __name__ == "__main__":
    main()