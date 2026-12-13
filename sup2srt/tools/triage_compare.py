# -*- coding: utf-8 -*-
"""量化分诊: 对每个特效片段比较 orig 与 ass 渲染的非黑像素包围盒。

输出尺寸/中心偏差, 按严重度排序, 便于人工复核最不一致的片段。
忽略字体形状, 只看整体包围盒 (尺寸+坐标)。
"""
import os
from PIL import Image
import numpy as np

OUT = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))),
                   "..", "effect_compare")
OUT = os.path.abspath(OUT)


def bbox(path):
    im = np.asarray(Image.open(path).convert("RGB")).astype(np.int16)
    mask = im.max(axis=2) > 24
    if not mask.any():
        return None
    ys, xs = np.where(mask)
    return (xs.min(), ys.min(), xs.max(), ys.max())


def main():
    bases = sorted({f[:f.rfind("_")] for f in os.listdir(OUT)
                    if f.endswith("_orig.png")})
    rows = []
    for b in bases:
        o = bbox(os.path.join(OUT, f"{b}_orig.png"))
        a = bbox(os.path.join(OUT, f"{b}_ass.png"))
        if o is None or a is None:
            rows.append((b, o, a, 9e9))
            continue
        ow, oh = o[2] - o[0] + 1, o[3] - o[1] + 1
        aw, ah = a[2] - a[0] + 1, a[3] - a[1] + 1
        ocx, ocy = (o[0] + o[2]) / 2, (o[1] + o[3]) / 2
        acx, acy = (a[0] + a[2]) / 2, (a[1] + a[3]) / 2
        sdw = abs(aw - ow) / max(1, ow)
        sdh = abs(ah - oh) / max(1, oh)
        cdist = ((acx - ocx) ** 2 + (acy - ocy) ** 2) ** 0.5
        sev = max(sdw, sdh) + cdist / 1000.0
        rows.append((b, (ow, oh, int(ocx), int(ocy)),
                     (aw, ah, int(acx), int(acy)), sev))
    rows.sort(key=lambda r: -r[3])
    bad = [r for r in rows if r[3] > 0.15]
    print(f"total={len(rows)} mismatch(>15%)={len(bad)}")
    for r in rows[:40]:
        print(f"{r[0]} sev={r[3]:.2f} orig={r[1]} ass={r[2]}")


if __name__ == "__main__":
    main()