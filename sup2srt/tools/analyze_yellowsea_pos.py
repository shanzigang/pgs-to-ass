"""Yellow Sea .sup 位置/轨道分类分析 (不依赖渲染图坐标)。

1) PCS 坐标 y 分布: 顶部/中部/底部 —— 判断是否含底部对白字幕
2) 轨道分类: 水印(超长)/片头字幕/中部图形/底部对白候选
"""
import os
import sys
from collections import Counter

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from src.sup_parser import parse_sup_file
from src.track_builder import build_tracks

SUP = r"C:\Users\user\Documents\Strata\Workspace\The.Yellow.Sea.DC.2010.1080p.BluRay.x264.DTS-WiKi.sup"

ds_list = parse_sup_file(SUP)
print(f"显示集: {len(ds_list)}")

# --- 1) PCS y 分布 ---
band = Counter()
pos_hist = Counter()
for ds in ds_list:
    if ds.pcs is None:
        continue
    for o in ds.pcs.objects:
        y = o.y
        h = o.y + 100  # 粗略
        if y < 150:
            band["顶部(y<150)"] += 1
        elif y < 700:
            band["中部(150-700)"] += 1
        elif y < 900:
            band["下中(700-900)"] += 1
        else:
            band["底部(y>=900)"] += 1
        pos_hist[(o.x, o.y)] += 1
print("\nPCS 对象 y 坐标分布 (按对象实例计):")
for k, v in band.most_common():
    print(f"  {k}: {v}")

print("\nTop 15 位置 (x,y) 出现次数:")
for (x, y), c in pos_hist.most_common(15):
    print(f"  ({x},{y}): {c}")

# --- 2) 轨道分类 ---
tracks, defs = build_tracks(ds_list)
print(f"\n轨道数: {len(tracks)}")

cat = Counter()
dialogue_candidates = []
watermarks = []
for t in tracks:
    dur = (t.end_ms - t.start_ms) / 1000.0
    # 轨道主位置: 第一个 segment
    seg0 = t.segments[0]
    y = seg0.y
    x = seg0.x
    if dur > 60:
        cat["水印/常驻(>60s)"] += 1
        watermarks.append((t.obj_id, x, y, t.width, t.height, dur))
    elif y >= 850:
        cat["底部对白候选(y>=850)"] += 1
        dialogue_candidates.append((t.obj_id, x, y, t.width, t.height, dur,
                                    t.start_ms / 1000.0))
    elif y < 200:
        cat["顶部(片头/台标)"] += 1
    else:
        cat["中部图形"] += 1

print("\n轨道分类:")
for k, v in cat.most_common():
    print(f"  {k}: {v}")

print(f"\n水印/常驻轨道 ({len(watermarks)}):")
for oid, x, y, w, h, dur in watermarks[:20]:
    print(f"  obj={oid} pos=({x},{y}) size={w}x{h} dur={dur:.0f}s")

print(f"\n底部对白候选 ({len(dialogue_candidates)}):")
for oid, x, y, w, h, dur, t0 in dialogue_candidates[:30]:
    print(f"  obj={oid} pos=({x},{y}) size={w}x{h} dur={dur:.1f}s t0={t0:.0f}s")

# 轨道时长分布
dur_hist = Counter()
for t in tracks:
    dur = (t.end_ms - t.start_ms) / 1000.0
    if dur < 1:
        dur_hist["<1s"] += 1
    elif dur < 3:
        dur_hist["1-3s"] += 1
    elif dur < 10:
        dur_hist["3-10s"] += 1
    elif dur < 60:
        dur_hist["10-60s"] += 1
    else:
        dur_hist[">60s"] += 1
print("\n轨道时长分布:")
for k, v in dur_hist.most_common():
    print(f"  {k}: {v}")