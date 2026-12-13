# -*- coding: utf-8 -*-
"""黄海 .sup -> ASS (特效还原) 端到端测试: 真实 OCR + 完整管线。"""
import os
import sys
import time

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)

from src.ocr_engine import OcrEngine
from src.ass_pipeline import convert_sup_to_ass
from src.ass_writer import write_ass

SUP = r"C:\Users\user\Documents\Strata\Workspace\The.Yellow.Sea.DC.2010.1080p.BluRay.x264.DTS-WiKi.sup"
OUT = os.path.join(ROOT, "tools", "out_yellowsea_ass.ass")


def main():
    t0 = time.time()
    # 字幕源为中文 (zh 统一模型); 此前误配 "korean" 会把汉字读成韩文/乱码。
    ocr = OcrEngine(log=print, lang="zh")
    doc = convert_sup_to_ass(
        SUP, ocr, log=print,
        progress=lambda a, b: print(f"  进度 {a}/{b}", flush=True) if a % 50 == 0 else None,
    )
    write_ass(doc.events, doc.styles, OUT, doc.play_x, doc.play_y,
              title="The.Yellow.Sea (sup2srt ASS)")
    print(f"完成: {len(doc.events)} 条事件, {len(doc.styles)} 个样式, "
          f"耗时 {time.time() - t0:.0f}s")
    print(f"stats: {doc.stats}")
    print(f"已保存 {OUT}")
    ocr.close()


if __name__ == "__main__":
    main()