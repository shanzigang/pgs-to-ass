# -*- coding: utf-8 -*-
"""smoke_modeB.py — 模式 B (裸 .sub, 无 idx) 冒烟测试: 确认截断修复未破坏 PTS 分组路径。"""
import os
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)

from src.vobsub_parser import _assemble_spus  # noqa: E402

# 1) madmax_de.sub 不带 idx
sub_path = os.path.join(ROOT, "dist_test", "vobsub", "madmax_de.sub")
with open(sub_path, "rb") as f:
    sub = f.read()
warns = []
timed = _assemble_spus(sub, [], lambda m: warns.append(m))
print(f"mode B madmax: {len(timed)} SPUs, warnings={len(warns)}")
for m in warns[:5]:
    print("  " + m)

# 2) still.life.sub 不带 idx: 应解析出主体 601 + 附录 19 = 620 个 SPU
base = r"C:\Users\user\Documents\Strata\Workspace\still.life.2013.japanese.1080p.bluray.x264-regret"
with open(base + ".sub", "rb") as f:
    sub2 = f.read()
warns2 = []
timed2 = _assemble_spus(sub2, [], lambda m: warns2.append(m))
print(f"mode B still.life: {len(timed2)} SPUs, warnings={len(warns2)}")
for m in warns2[:5]:
    print("  " + m)
