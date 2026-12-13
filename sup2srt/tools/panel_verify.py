"""验证面板存在性: 在面板无文字区域比较 sup/ass 颜色。
映射: image = 0.75*video + (240, 1.5)
- 浅条带 (video y133-208) -> image y101-157; 条带文字 video x17-435 -> image x253-566
  无文字条带区: image x[600,860] y[105,155]
- 青色面板 (video y209-345) -> image y158-260; 文字到 video x794 -> image x835
  无文字面板区: image x[250,450] y[245,258] (面板下缘, 文字之下)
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
    order = np.argsort(-cnts)[:4]
    tops = " ".join(f"({(vals[i]>>16)&255},{(vals[i]>>8)&255},{vals[i]&255})"
                    f":{cnts[i]/len(reg)*100:.0f}%" for i in order)
    print(f"  {tag}: mean=({mean[0]:.0f},{mean[1]:.0f},{mean[2]:.0f}) {tops}")


def main():
    a = load(WS + r"\sup.png")
    b = load(WS + r"\ass.png")
    print("条带无文字区 image x[600,860] y[105,155] (期望 sup=浅蓝灰条带):")
    stat(a, 105, 155, 600, 860, "sup")
    stat(b, 105, 155, 600, 860, "ass")
    print("\n面板下缘无文字区 image x[250,450] y[243,258] (期望 sup=青色):")
    stat(a, 243, 258, 250, 450, "sup")
    stat(b, 243, 258, 250, 450, "ass")
    print("\n面板左侧无文字区 image x[245,255] y[160,255] (期望 sup=青色):")
    stat(a, 160, 255, 245, 255, "sup")
    stat(b, 160, 255, 245, 255, "ass")
    print("\n面板外对照区 image x[900,1100] y[160,255] (两图应相同=电影画面):")
    stat(a, 160, 255, 900, 1100, "sup")
    stat(b, 160, 255, 900, 1100, "ass")


if __name__ == "__main__":
    main()