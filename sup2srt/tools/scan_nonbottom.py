"""scan_nonbottom.py — 扫描非底部区域对象的分布与时间跨度。"""
import os
import sys
from collections import Counter

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
sys.path.insert(0, ROOT)

from src.sup_parser import parse_sup_file
from src.converter import group_cues, _merge_objects, fmt_timestamp

SUP = r"C:\Users\user\Documents\Strata\Workspace\The.Yellow.Sea.DC.2010.1080p.BluRay.x264.DTS-WiKi.sup"

sets = parse_sup_file(SUP)
cues = group_cues(sets)
W = H = 1920, 1080
W, H = 1920, 1080

rows = []
eff_cues = set()
for ci, cue in enumerate(cues):
    pcs, palettes, objects = _merge_objects(cue)
    if pcs is None:
        continue
    for o in pcs.objects:
        ods = objects.get(o.object_id)
        w = o.crop[2] if o.crop else (ods.width if ods else 0)
        h = o.crop[3] if o.crop else (ods.height if ods else 0)
        cx, cy = o.x + w / 2.0, o.y + h / 2.0
        if cy < 0.62 * H:  # 非底部带
            eff_cues.add(ci)
            rows.append((ci, cue.start_ms, round(cx), round(cy), w, h))

print(f"非底部对象总数: {len(rows)}, 涉及 cue 数: {len(eff_cues)} / {len(cues)}")

# 按位置聚类 (取整到 50px 网格), 看哪些是"常驻覆盖物"
clusters = {}
for ci, ts, cx, cy, w, h in rows:
    key = (cx // 60, cy // 60, w // 60, h // 60)
    clusters.setdefault(key, []).append((ci, ts, cx, cy, w, h))

print("\n位置簇 (>=2 次出现, 按出现次数排序):")
for key, items in sorted(clusters.items(), key=lambda kv: -len(kv[1])):
    if len(items) < 2:
        continue
    ts_list = [it[1] for it in items]
    print(f"  簇 cx~{items[0][2]} cy~{items[0][3]} {items[0][4]}x{items[0][5]}: "
          f"{len(items)} 次, {fmt_timestamp(min(ts_list))} -> {fmt_timestamp(max(ts_list))}")

print("\n单次出现明细 (全部):")
for ci, ts, cx, cy, w, h in sorted(rows, key=lambda r: r[1]):
    print(f"  cue {ci:3d} @ {fmt_timestamp(ts)}: center=({cx},{cy}) size={w}x{h}")
