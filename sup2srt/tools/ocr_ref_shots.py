# -*- coding: utf-8 -*-
"""OCR 用户参考截图 sup.png / ass.png, 确认内容与语言。"""
import os
import sys

import numpy as np
from PIL import Image

WS = r"C:\Users\user\Documents\Strata\Workspace"
sys.path.insert(0, os.path.join(WS, "sup2srt"))

from src.ocr_engine import OcrEngine


def to_gray(path):
    return np.array(Image.open(path).convert("L"), dtype=np.uint8)


def run(eng, path, lang):
    g = to_gray(path)
    lines, score = eng.recognize_lines(g, lang=lang)
    print(f"\n=== {os.path.basename(path)} [{lang}] 平均置信度 {score:.3f} "
          f"({len(lines)} 行) ===")
    for text, s, box in lines:
        print(f"  [{s:.2f}] x{box[0]:.0f} y{box[1]:.0f}-{box[3]:.0f}  {text!r}")
    return score


def main():
    eng = OcrEngine(log=lambda m: None, lang="zh")
    for name in ("sup.png", "ass.png"):
        p = os.path.join(WS, name)
        if not os.path.exists(p):
            print(f"{name}: 不存在")
            continue
        sc = run(eng, p, "zh")
        if sc < 0.55:
            run(eng, p, "korean")


if __name__ == "__main__":
    main()