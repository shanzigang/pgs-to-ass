"""检查 diff 带内的文字像素构成: 白轮廓(我们的S67特征)、
深色文字(16,16,24 条带文字)、亮文字(200,216,232 面板文字)。
区域: 带1 image y[110,151] x[238,606] (映射到视频 y145-199)"""
import numpy as np
from PIL import Image

WS = r"C:\Users\user\Documents\Strata\Workspace"


def load(p):
    return np.asarray(Image.open(p).convert("RGB")).astype(int)


def counts(img, y0, y1, x0, x1):
    reg = img[y0:y1, x0:x1]
    r, g, b = reg[..., 0], reg[..., 1], reg[..., 2]
    mx, mn = reg.max(axis=2), reg.min(axis=2)
    n = reg.shape[0] * reg.shape[1]
    white = ((mn > 235)).sum()                      # 纯白 (我们的轮廓)
    near_white = ((mn > 200) & (mx - mn < 30)).sum()
    dark = (mx < 60).sum()                          # 深色文字/暗部
    teal_dark = ((r < 70) & (g >= 60) & (g <= 140) & (b >= 60) & (b <= 140)
                 & (np.abs(g - b) < 30)).sum()      # 青色文字
    light_teal = ((r >= 160) & (g >= 180) & (b >= 196) & (b > g) & (g > r)).sum()
    return dict(n=n, white=int(white), near_white=int(near_white),
                dark=int(dark), teal_dark=int(teal_dark),
                light_teal=int(light_teal))


def main():
    a = load(WS + r"\sup.png")
    b = load(WS + r"\ass.png")
    regions = {
        "带1(条带/行1) y[110,151] x[238,606]": (110, 151, 238, 606),
        "带2(行2) y[162,203] x[80,762]": (162, 203, 80, 762),
        "带3(行3) y[215,253] x[290,520]": (215, 253, 290, 520),
        "带B(底字幕) y[729,777] x[691,1228]": (729, 777, 691, 1228),
    }
    for name, (y0, y1, x0, x1) in regions.items():
        ca = counts(a, y0, y1, x0, x1)
        cb = counts(b, y0, y1, x0, x1)
        print(f"\n{name}:")
        for k in ("white", "near_white", "dark", "teal_dark", "light_teal"):
            print(f"  {k:11s}: sup={ca[k]:6d} ({ca[k]/ca['n']*100:4.1f}%)  "
                  f"ass={cb[k]:6d} ({cb[k]/cb['n']*100:4.1f}%)")


if __name__ == "__main__":
    main()