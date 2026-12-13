# -*- coding: utf-8 -*-
"""spotcheck_ja.py — 抽样验证 zh 模型能否识别 still.life 日语字幕。"""
import os
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)

from src.converter import fmt_timestamp  # noqa: E402
from src.ocr_engine import OcrEngine  # noqa: E402
from src.vobsub_parser import _assemble_spus, parse_idx, render_spu  # noqa: E402

BASE = r"C:\Users\user\Documents\Strata\Workspace\still.life.2013.japanese.1080p.bluray.x264-regret"

entries, palette, size = parse_idx(BASE + ".idx")
with open(BASE + ".sub", "rb") as f:
    sub = f.read()
timed = _assemble_spus(sub, entries, lambda m: None)
n = len(timed)
print(f"共 {n} 条 SPU")

sample = sorted(set(list(range(6)) + [n // 2 - 2, n // 2, n // 2 + 2]
                    + list(range(n - 6, n))))

for lang in ("zh", "latin"):
    eng = OcrEngine(log=lambda m: None, lang=lang)
    print(f"\n===== 模型: {lang} =====")
    for i in sample:
        ts, spu = timed[i]
        img = render_spu(spu, palette)
        if img is None:
            print(f"[{i:3d}] {fmt_timestamp(ts)}  (渲染为空)")
            continue
        text, score = eng.recognize(img)
        first = (text or "").strip().split("\n")[0] if text else ""
        print(f"[{i:3d}] {fmt_timestamp(ts)}  score={score:.2f}  {first!r}")
    eng.close()
