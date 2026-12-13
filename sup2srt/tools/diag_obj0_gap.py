"""检查 obj=0 在 28000-32000ms 区间的显示集结构: 是否连续列出? 是否可见?"""
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from src.sup_parser import parse_sup_file

SUP = r"C:\Users\user\Documents\Strata\Workspace\The.Yellow.Sea.DC.2010.1080p.BluRay.x264.DTS-WiKi.sup"
ds_list = parse_sup_file(SUP)

# 全局: 显示集 pts 间隔分布
pts = [ds.pts // 90 for ds in ds_list]
gaps = [pts[i + 1] - pts[i] for i in range(len(pts) - 1)]
big = [(i, gaps[i]) for i in range(len(gaps)) if gaps[i] > 500]
print(f"显示集总数={len(ds_list)}, pts>500ms 的间隔数={len(big)}")
print("最大的几个间隔 (ds下标, 间隔ms):", sorted(big, key=lambda x: -x[1])[:8])

# 28000-32000ms 区间, obj=0 是否列出
print("\n--- 28000-32000ms 区间含 obj=0 的显示集 ---")
cnt = 0
for di, ds in enumerate(ds_list):
    t = ds.pts // 90
    if t < 27000 or t > 33000:
        continue
    if ds.pcs is None:
        continue
    ids = [o.object_id for o in ds.pcs.objects]
    if 0 in ids:
        # obj=0 的位置
        pos = [(o.x, o.y) for o in ds.pcs.objects if o.object_id == 0]
        print(f"  ds={di} t={t}ms  objects={ids}  obj0_pos={pos}")
        cnt += 1
        if cnt > 40:
            print("  ...(截断)")
            break