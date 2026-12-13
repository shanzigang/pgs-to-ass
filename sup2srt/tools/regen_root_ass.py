# -*- coding: utf-8 -*-
"""再生成交付物 ASS 到工作区根路径 (SUP 同名), 并打印面板相关事件供核对。"""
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
OUT = os.path.join(WS, "The.Yellow.Sea.DC.2010.1080p.BluRay.x264.DTS-WiKi.ass")


def main():
    t0 = time.time()
    # 字幕源为中文, 交付物由统一中文模型生成 (run_yellowsea_ass.py 的
    # "korean" 是错误配置, 会读成韩文/乱码)。
    ocr = OcrEngine(log=print, lang="zh")
    doc = convert_sup_to_ass(SUP, ocr, log=print,
                             progress=lambda a, b: None)
    write_ass(doc.events, doc.styles, OUT, doc.play_x, doc.play_y,
              title="The.Yellow.Sea (sup2srt ASS)")
    print(f"\n完成: {len(doc.events)} 条事件, {len(doc.styles)} 个样式, "
          f"耗时 {time.time() - t0:.0f}s")
    print(f"stats: {dict(doc.stats)}")
    print(f"已保存 {OUT}")

    # 打印 t≈3596s (obj17 双层卡) 附近的事件 + 样式, 核对 box/text 颜色
    print("\n=== t=3594~3600s 事件 ===")
    style_by_name = {s.name: s for s in doc.styles}
    for ev in doc.events:
        if 3594000 <= ev.start_ms <= 3600000:
            st = style_by_name.get(ev.style)
            sec = ev.start_ms / 1000.0
            print(f"  [{sec:.2f}s] style={ev.style} "
                  f"back=({st.back if st else '?'}) back_alpha={st.back_alpha if st else '?'} "
                  f"border={st.border_style if st else '?'} primary={st.primary if st else '?'}")
            print(f"      text={ev.text[:40]!r}")
    ocr.close()


if __name__ == "__main__":
    main()