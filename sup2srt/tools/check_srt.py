# -*- coding: utf-8 -*-
"""check_srt.py — 校验 SRT 时间轴与内容完整性。用法: python check_srt.py <file.srt>"""
import re
import sys

sys.stdout.reconfigure(encoding="utf-8")
path = sys.argv[1] if len(sys.argv) > 1 else r"tools\out_stilllife.srt"

t = open(path, encoding="utf-8-sig").read()
blocks = [b for b in t.strip().split("\n\n") if b.strip()]


def ms(s):
    h, m, rest = s.split(":")
    sec, mss = rest.split(",")
    return ((int(h) * 60 + int(m)) * 60 + int(sec)) * 1000 + int(mss)


pat = re.compile(r"(\d\d:\d\d:\d\d,\d\d\d) --> (\d\d:\d\d:\d\d,\d\d\d)")
ts = [pat.search(b).groups() for b in blocks]
starts = [ms(a) for a, _ in ts]
ends = [ms(b) for _, b in ts]
texts = [b.split("\n", 2)[2].strip() for b in blocks]

print(f"file: {path}")
print(f"cues: {len(blocks)}")
print(f"starts strictly increasing: {all(starts[i] < starts[i + 1] for i in range(len(starts) - 1))}")
print(f"end > start: {all(ends[i] > starts[i] for i in range(len(starts)))}")
print(f"dup starts: {len(starts) - len(set(starts))}")
print(f"empty texts: {sum(1 for x in texts if not x)}")
mid = len(texts) // 2
print(f"sample mid [{mid}]: {texts[mid]!r}")
