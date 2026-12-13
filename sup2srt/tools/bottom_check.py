"""底部字幕区结构判定: obj16 (灰字+半透明柔影, 影铺满 bbox) vs
我方 S27 (灰字+不透明黑描边, 无底)。 generously 覆盖映射不确定区。
图坐标 y[700,800] x[400,1350]。统计文字像素 bbox 与暗色背景。"""
import numpy as np
from PIL import Image

WS = r"C:\Users\user\Documents\Strata\Workspace"


def load(p):
    return np.asarray(Image.open(p).convert("RGB")).astype(int)


def analyze(img, tag):
    reg = img[700:800, 400:1350]
    r, g, b = reg[..., 0], reg[..., 1], reg[..., 2]
    mx, mn = reg.max(axis=2), reg.min(axis=2)
    neutral = (mx - mn) < 25
    text = neutral & (mn > 150)          # 亮灰文字
    dark = mx < 80                        # 暗色 (描边/阴影/夜景)
    mid = neutral & (mn > 80) & (mn <= 150)
    n = reg.shape[0] * reg.shape[1]
    print(f"  {tag}: text(亮灰)={text.sum():5d}({text.sum()/n*100:4.1f}%) "
          f"dark={dark.sum():5d}({dark.sum()/n*100:4.1f}%) "
          f"mid={mid.sum():5d}({mid.sum()/n*100:4.1f}%)")
    if text.sum():
        ys, xs = np.where(text)
        print(f"        文字bbox: y[{ys.min()+700},{ys.max()+700}] "
              f"x[{xs.min()+400},{xs.max()+400}]")
    # 暗色像素是否构成矩形底块? 看暗色像素的行/列覆盖
    if dark.sum():
        ys, xs = np.where(dark)
        print(f"        暗色bbox: y[{ys.min()+700},{ys.max()+700}] "
              f"x[{xs.min()+400},{xs.max()+400}]")
    return text


def main():
    a = load(WS + r"\sup.png")
    b = load(WS + r"\ass.png")
    print("底部字幕区 图y[700,800] x[400,1350]:")
    ta = analyze(a, "sup")
    tb = analyze(b, "ass")
    # 文字像素重合度
    both = (ta & tb).sum()
    print(f"\n  文字像素: sup={ta.sum()} ass={tb.sum()} 交集={both} "
          f"IoU={both/max(1,(ta|tb).sum()):.2f}")
    # 逐行文字计数对比 (看行位置)
    print("\n  逐行文字计数 (y: sup/ass):")
    for y in range(0, 100, 5):
        print(f"    y={y+700}: {ta[y:y+5].sum():4d} / {tb[y:y+5].sum():4d}")


if __name__ == "__main__":
    main()