# -*- coding: utf-8 -*-
"""test_stilllife_full.py — still.life 日语样本完整转换 (后台验证用)。

输出 tools/out_stilllife.srt, 打印进度与前后若干条。
"""
import os
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)

from src.converter import fmt_timestamp, write_srt  # noqa: E402
from src.vobsub_parser import convert_vobsub_to_srt  # noqa: E402

BASE = r"C:\Users\user\Documents\Strata\Workspace\still.life.2013.japanese.1080p.bluray.x264-regret"
OUT = os.path.join(ROOT, "tools", "out_stilllife.srt")


def main():
    from src.ocr_engine import OcrEngine
    eng = OcrEngine(log=print, lang="zh")  # 日语走 zh 模型 (GUI 默认选项即含 日本語)

    def progress(i, total):
        if i % 50 == 0 or i == total:
            print(f"  进度 {i}/{total}", flush=True)

    try:
        entries = convert_vobsub_to_srt(
            BASE + ".sub", BASE + ".idx",
            eng, log=print, progress=progress, bilingual="keep")
    finally:
        eng.close()

    write_srt(entries, OUT)
    print(f"\n写出 {OUT} ({len(entries)} 条)")
    print("--- 前 5 条 ---")
    for e in entries[:5]:
        print(f"{fmt_timestamp(e.start_ms)} --> {fmt_timestamp(e.end_ms)}\n{e.text}\n")
    print("--- 后 5 条 ---")
    for e in entries[-5:]:
        print(f"{fmt_timestamp(e.start_ms)} --> {fmt_timestamp(e.end_ms)}\n{e.text}\n")


if __name__ == "__main__":
    main()
