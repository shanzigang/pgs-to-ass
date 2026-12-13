"""test_vobsub_full.py — madmax_de 完整转换 (后台验证用)。

输出 dist_test/vobsub/out_de.srt, 并打印进度与前后若干条。
"""
import os
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)

from src.converter import fmt_timestamp, write_srt  # noqa: E402
from src.vobsub_parser import convert_vobsub_to_srt  # noqa: E402

OUT = os.path.join(ROOT, "dist_test", "vobsub", "out_de.srt")


def main():
    from src.ocr_engine import OcrEngine
    eng = OcrEngine(log=print, lang="latin")

    def progress(i, total):
        if i % 50 == 0 or i == total:
            print(f"  进度 {i}/{total}", flush=True)

    entries = convert_vobsub_to_srt(
        os.path.join(ROOT, "dist_test", "vobsub", "madmax_de.sub"),
        os.path.join(ROOT, "dist_test", "vobsub", "madmax_de.idx"),
        eng, log=print, progress=progress, bilingual="keep")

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