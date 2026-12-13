"""诊断: 跟踪指定 obj_id 的 ODS 重定义 / PCS 列出时间线, 确认碎片化原因。"""
import os
import sys
import hashlib

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from src.sup_parser import parse_sup_file

SUP = r"C:\Users\user\Documents\Strata\Workspace\The.Yellow.Sea.DC.2010.1080p.BluRay.x264.DTS-WiKi.sup"
ds_list = parse_sup_file(SUP)

# 找几个关心的 obj_id: 底部对白 + 一个中部图形
# 先扫一遍, 统计每个 obj_id 被 ODS 重定义(不同md5)的次数 和 在PCS出现的次数
from collections import defaultdict
reddef = defaultdict(int)   # obj_id -> 不同md5的重定义次数
pcs_count = defaultdict(int)
md5_seen = defaultdict(set)
for ds in ds_list:
    for ods in ds.objects:
        if ods.is_first:
            blob = bytes(ods.rle)
            m = hashlib.md5(blob).hexdigest()
            if m not in md5_seen[ods.object_id]:
                md5_seen[ods.object_id].add(m)
                reddef[ods.object_id] += 1
    if ds.pcs is not None:
        seen = set()
        for o in ds.pcs.objects:
            if o.object_id not in seen:
                seen.add(o.object_id)
                pcs_count[o.object_id] += 1

print("obj_id : 重定义(不同md5)次数 : PCS出现次数")
for rid in sorted(reddef.keys(), key=lambda r: -reddef[r])[:15]:
    print(f"  obj={rid:3d} : reddef={reddef[rid]:4d} : pcs={pcs_count[rid]:4d}")

# 深入看一个高重定义的 obj
target = max(reddef.keys(), key=lambda r: reddef[r])
print(f"\n===== 深入 obj={target} (重定义{reddef[target]}次) =====")
events = []
for di, ds in enumerate(ds_list):
    listed = False
    px = py = None
    if ds.pcs is not None:
        for o in ds.pcs.objects:
            if o.object_id == target:
                listed = True
                px, py = o.x, o.y
                break
    reds = []
    for ods in ds.objects:
        if ods.object_id == target and ods.is_first:
            m = hashlib.md5(bytes(ods.rle)).hexdigest()[:8]
            reds.append(m)
    if listed or reds:
        events.append((di, ds.pts // 90, listed, px, py, reds))

# 打印前 40 个事件
print("ds_idx : time_ms : listed : (x,y) : 重定义md5")
for e in events[:40]:
    print(f"  {e[0]:4d} : {e[1]:7d} : {str(e[2]):5s} : ({e[3]},{e[4]}) : {e[5]}")
print(f"... 共 {len(events)} 个事件")

# 统计: 连续 listed 的 run 长度
runs = []
cur = 0
for e in events:
    if e[2]:
        cur += 1
    else:
        if cur: runs.append(cur)
        cur = 0
if cur: runs.append(cur)
print(f"\n连续PCS列出 run 数: {len(runs)}, 长度分布: "
      f"min={min(runs) if runs else 0} max={max(runs) if runs else 0} "
      f"avg={sum(runs)/len(runs) if runs else 0:.1f}")