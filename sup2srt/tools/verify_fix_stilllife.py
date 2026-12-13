# -*- coding: utf-8 -*-
"""验证 still.life 样本修复效果: 仅解析层 (不调 OCR)。"""
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.abspath(os.path.join(HERE, ".."))
sys.path.insert(0, ROOT)

from src.vobsub_parser import parse_idx, _assemble_spus  # noqa: E402

BASE = r"C:\Users\user\Documents\Strata\Workspace\still.life.2013.japanese.1080p.bluray.x264-regret"
IDX = BASE + ".idx"
SUB = BASE + ".sub"


def run(idx_path, sub_path, label):
    print("=" * 60)
    print(label)
    warnings = []

    def log(msg):
        if "警告" in msg or "去重" in msg or "字幕流" in msg:
            warnings.append(msg)

    entries, palette, size = parse_idx(idx_path)
    note = getattr(parse_idx, "_last_note", None)
    print(f"entries: {len(entries)}, palette: {bool(palette)}, size: {size}")
    print(f"note: {note}")

    with open(sub_path, "rb") as f:
        sub = f.read()
    timed = _assemble_spus(sub, entries, log)
    fails = [m for m in warnings if "解析失败" in m]
    print(f"SPU parsed: {len(timed)}/{len(entries)}  (解析失败 {len(fails)})")
    for m in warnings:
        print("  " + m)
    if timed:
        first, last = timed[0], timed[-1]
        print(f"first: ts={first[0]}ms  last: ts={last[0]}ms")
        # 检查关键条目: 原 19 个失败的主条目 filepos 现在应全部成功
        bad = {0x17000, 0x67000, 0x85000, 0x86000, 0xa5800, 0xf9800,
               0xfa800, 0x156000, 0x156800, 0x158000, 0x15a000, 0x1c2800,
               0x221000, 0x222000, 0x223800, 0x225800, 0x2fd800, 0x30a800,
               0x33d000}
        ts_by_fp = {e.filepos: e.start_ms for e in entries}
        missing = [fp for fp in bad if ts_by_fp.get(fp) is None]
        print(f"原失败条目中仍缺失的 filepos: {missing if missing else '无 (全部恢复)'}")
    return len(fails)


if __name__ == "__main__":
    f1 = run(IDX, SUB, "still.life (修复后)")
    # madmax 回归
    madmax_idx = os.path.join(ROOT, "dist_test", "vobsub", "madmax_de.idx")
    madmax_sub = os.path.join(ROOT, "dist_test", "vobsub", "madmax_de.sub")
    if os.path.exists(madmax_idx):
        f2 = run(madmax_idx, madmax_sub, "madmax (回归, 基线 822/822)")
        print("=" * 60)
        print(f"RESULT: still.life fails={f1}, madmax fails={f2}")
    else:
        print(f"RESULT: still.life fails={f1} (madmax 样本不存在, 跳过回归)")
