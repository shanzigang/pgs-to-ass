"""决定性分区检验 (映射: x_img=x_vid, y_img=0.7556*y_vid):
- 真值条带文字独有区: 视频 x17-178 y146-189 -> 图 x17-178 y110-143
  若 sup.png=原 PGS: 应有深色文字 (16,16,24); ass.png 应为纯电影画面
- 我方行1独有区: 图 x570-660 y112-148 (视频 x570-660 y~146-193)
  若 ass.png=我方 ASS: 应有青字+白轮廓; sup.png 应为电影或条带底
"""
import numpy as np
from PIL import Image

WS = r"C:\Users\user\Documents\Strata\Workspace"


def load(p):
    return np.asarray(Image.open(p).convert("RGB")).astype(int)


def stat(img, y0, y1, x0, x1, tag):
    reg = img[y0:y1, x0:x1].reshape(-1, 3)
    mean = reg.mean(axis=0)
    q = (reg // 32) * 32
    keys = q[:, 0] << 16 | q[:, 1] << 8 | q[:, 2]
    vals, cnts = np.unique(keys, return_counts=True)
    order = np.argsort(-cnts)[:5]
    tops = " ".join(f"({(vals[i]>>16)&255},{(vals[i]>>8)&255},{vals[i]&255})"
                    f":{cnts[i]/len(reg)*100:.0f}%" for i in order)
    print(f"  {tag}: mean=({mean[0]:.0f},{mean[1]:.0f},{mean[2]:.0f}) {tops}")


def main():
    a = load(WS + r"\sup.png")
    b = load(WS + r"\ass.png")
    print("真值独有区 图x[30,170] y[112,141] (视频条带文字左段):")
    stat(a, 112, 141, 30, 170, "sup")
    stat(b, 112, 141, 30, 170, "ass")
    print("\n我方独有区 图x[570,660] y[112,148] (行1右段):")
    stat(a, 112, 148, 570, 660, "sup")
    stat(b, 112, 148, 570, 660, "ass")
    print("\n真值面板文字区 图x[300,600] y[170,240] (视频 y225-317 青色面板文字):")
    stat(a, 170, 240, 300, 600, "sup")
    stat(b, 170, 240, 300, 600, "ass")


if __name__ == "__main__":
    main()