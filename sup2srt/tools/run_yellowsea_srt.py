# -*- coding: utf-8 -*-
"""黄海 .sup 基线转换: 现有 SRT 流程 (串行 Cue, 重叠被拆散), 用于与 ASS 输出对比。"""
import os
import sys
import time

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)

from src.ocr_engine import OcrEngine
from src.converter import convert_sup_to_srt, write_srt

SUP = r"C:\Users\user\Documents\Strata\Workspace\The.Yellow.Sea.DC.2010.1080p.BluRay.x264.DTS-WiKi.sup"
OUT = os.path.join(ROOT, "tools", "out_yellowsea_srt.srt")


def main():
    t0 = time.time()
    ocr = OcrEngine(log=print, lang="korean")
    entries = convert_sup_to_srt(
        SUP, ocr, log=print,
        progress=lambda a, b: print(f"  进度 {a}/{b}", flush=True) if a % 50 == 0 else None,
    )
    write_srt(entries, OUT)
    ov = sum(1 for i in range(len(entries) - 1)
             if entries[i + 1].start_ms < entries[i].end_ms)
    print(f"完成: {len(entries)} 条, 串行化后时间轴重叠对数: {ov}, "
          f"耗时 {time.time() - t0:.0f}s")
    print(f"已保存 {OUT}")
    ocr.close()


if __name__ == "__main__":
    main()