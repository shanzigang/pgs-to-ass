# -*- coding: utf-8 -*-
"""临时全量再生成 (写到 tools/_temp.ass, 不覆盖交付物), 供验证混合字号改动。"""
import os
import sys
import time

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
WS = os.path.dirname(ROOT)

from src.ocr_engine import OcrEngine
from src.ass_pipeline import convert_sup_to_ass
from src.ass_writer import write_ass

SUP = os.path.join(WS, "The.Yellow.Sea.DC.2010.1080p.BluRay.x264.DTS-WiKi.sup")
OUT = os.path.join(ROOT, "tools", "_temp.ass")


def main():
    t0 = time.time()
    ocr = OcrEngine(log=print, lang="zh")
    doc = convert_sup_to_ass(SUP, ocr, log=print,
                             progress=lambda a, b: None)
    write_ass(doc.events, doc.styles, OUT, doc.play_x, doc.play_y,
              title="temp")
    print(f"\n完成: {len(doc.events)} 条事件, {len(doc.styles)} 个样式, "
          f"耗时 {time.time() - t0:.0f}s")
    print(f"stats: {dict(doc.stats)}")
    ocr.close()


if __name__ == "__main__":
    main()