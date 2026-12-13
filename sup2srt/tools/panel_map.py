"""对图 y[0,300] x[60,780] 做逐行统计与分类图:
判断 sup.png 是否真的渲染了 obj17 面板 (浅条带+青色面板),
以及 ass.png 对应区域是什么。"""
import numpy as np
from PIL import Image

WS = r"C:\Users\user\Documents\Strata\Workspace"
Y0, Y1, X0, X1 = 0, 300, 60, 780


def load(p):
    return np.asarray(Image.open(p).convert("RGB")).astype(int)


def classify(img):
    r, g, b = img[..., 0], img[..., 1], img[..., 2]
    mx, mn = img.max(axis=2), img.min(axis=2)
    cls = np.full(img.shape[:2], ".", dtype="U1")
    # 浅蓝灰条带 (192,208,216)±混合
    cls[(r >= 150) & (r <= 232) & (g >= 176) & (g <= 244) &
        (b >= 192) & (b <= 250) & (b > g) & (g > r)] = "S"
    # 青色 (32,96,96) 混合系
    cls[(r < 72) & (g >= 56) & (g <= 152) & (b >= 56) & (b <= 152) &
        (np.abs(g - b) <= 32)] = "T"
    # 深色文字 (16,16,24) / 暗
    cls[(mx < 56) & (cls == ".")] = "d"
    # 亮文字 (200,216,232) / 亮白
    cls[(r >= 176) & (g >= 192) & (b >= 208) & (b > g) & (g >= r)] = "L"
    cls[(mn > 168) & (mx - mn < 48) & (cls == ".")] = "W"
    return cls


def row_stats(img, tag):
    reg = img[Y0:Y1, X0:X1]
    lum = reg.mean(axis=2)
    print(f"\n=== {tag} 逐行统计 (x[{X0},{X1}]) ===")
    for y in range(0, Y1 - Y0, 10):
        band = lum[y:y + 10]
        print(f"  y{Y0+y:3d}-{Y0+y+9:3d}: mean={band.mean():6.1f} "
              f"std={band.std():5.1f}")


def class_map(cls, tag):
    print(f"\n=== {tag} 分类图 (每6px, 图y[{Y0},{Y1}) x[{X0},{X1})) ===")
    print("     " + "".join(str((x // 60) % 10) for x in range(X0, X1, 6)))
    for y in range(Y0, Y1, 6):
        row = ""
        for x in range(X0, X1, 6):
            cell = cls[y:y + 6, x:x + 6]
            vals, cnts = np.unique(cell, return_counts=True)
            row += str(vals[np.argmax(cnts)])
        print(f"y{y:3d} |{row}|")


def main():
    for name in ("sup.png", "ass.png"):
        img = load(WS + "\\" + name)
        row_stats(img, name)
        class_map(classify(img), name)


if __name__ == "__main__":
    main()