"""对 sup.png / ass.png 的字幕区域分别 OCR, 确认两张截图各自显示的内容。
区域 (image 坐标):
  顶部卡片: y[95,265] x[70,880]   (映射视频 y124-351 x-227-853, 覆盖 obj17)
  底部字幕: y[715,790] x[670,1250] (覆盖 obj16)
"""
import sys, os
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import numpy as np
from PIL import Image
from src.ocr_engine import OcrEngine

WS = r"C:\Users\user\Documents\Strata\Workspace"


def crop(img, y0, y1, x0, x1, scale=2):
    reg = img.crop((x0, y0, x1, y1))
    return reg.resize((reg.width * scale, reg.height * scale), Image.LANCZOS)


def main():
    eng = OcrEngine(log=lambda m: None)
    regions = {
        "顶部卡片": (95, 265, 70, 880),
        "底部字幕": (715, 790, 670, 1250),
    }
    for fname in ("sup.png", "ass.png"):
        img = Image.open(os.path.join(WS, fname)).convert("RGB")
        print(f"\n===== {fname} =====")
        for name, (y0, y1, x0, x1) in regions.items():
            im = crop(img, y0, y1, x0, x1)
            arr = np.asarray(im.convert("L"))
            text, score = eng.recognize(arr)
            print(f"  [{name}] (置信度 {score:.2f}):")
            for line in text.splitlines():
                print(f"    | {line}")


if __name__ == "__main__":
    main()