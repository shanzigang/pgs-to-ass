"""2D 分类图: 把字幕区域按 20px 块渲染成字符地图, 直接对比两图结构。
像素分类: B=亮(近白) T=青 D=暗(黑) o=其他
块字符 = 多数类; 另附每块亮像素占比。
"""
import numpy as np
from PIL import Image

WS = r"C:\Users\user\Documents\Strata\Workspace"


def load(p):
    return np.asarray(Image.open(p).convert("RGB")).astype(int)


def classify(img):
    r, g, b = img[..., 0], img[..., 1], img[..., 2]
    mx, mn = img.max(axis=2), img.min(axis=2)
    bright = (mn > 160) & (mx - mn < 50)
    teal = (g > 75) & (np.abs(g - b) < 24) & (r < g - 32)
    dark = mx < 70
    out = np.full(img.shape[:2], ".", dtype="<U1")
    out[dark] = "D"
    out[teal] = "T"
    out[bright] = "B"
    return out


def block_map(cls, y0, y1, x0, x1, bs=20):
    rows = []
    for by in range(y0, y1, bs):
        line = ""
        for bx in range(x0, x1, bs):
            blk = cls[by:by + bs, bx:bx + bs].ravel()
            n = blk.size
            cnt = {c: int((blk == c).sum()) for c in "BTDo."}
            # 优先显示有内容的类
            ch = max(cnt, key=lambda c: cnt[c])
            if cnt[ch] * 3 < n:
                ch = "."
            line += ch
        rows.append(line)
    return rows


def main():
    a = load(WS + r"\sup.png")
    b = load(WS + r"\ass.png")
    ca, cb = classify(a), classify(b)
    for tag, cls in (("sup", ca), ("ass", cb)):
        print(f"\n===== {tag} 区域A (上部说明文字) y[95,265) x[60,790) =====")
        for ln in block_map(cls, 95, 265, 60, 790):
            print("  " + ln)
    for tag, cls in (("sup", ca), ("ass", cb)):
        print(f"\n===== {tag} 区域B (下部字幕) y[710,790) x[650,1270) =====")
        for ln in block_map(cls, 710, 790, 650, 1270):
            print("  " + ln)


if __name__ == "__main__":
    main()