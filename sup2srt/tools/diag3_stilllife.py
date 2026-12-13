# -*- coding: utf-8 -*-
"""诊断3: 验证重复时间戳假设 + 附录块数据有效性 + 去重后 filepos 单调性。"""
import os
import sys

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
sys.path.insert(0, ROOT)

BASE = r"C:\Users\user\Documents\Strata\Workspace\still.life.2013.japanese.1080p.bluray.x264-regret"
from src.vobsub_parser import parse_idx, _scan_subtitle_pes, _build_spu, _be16

entries, palette, size = parse_idx(BASE + ".idx")
buf = open(BASE + ".sub", "rb").read()
n = len(buf)
print(f"总条目={len(entries)}, sub=0x{n:x}")

# 1) 重复 start_ms 统计
from collections import Counter
cnt = Counter(e.start_ms for e in entries)
dups = {ts: c for ts, c in cnt.items() if c > 1}
print(f"唯一时间戳={len(cnt)}, 重复时间戳={len(dups)} (多出 {len(entries)-len(cnt)} 条)")

# 列出重复对
print("\n== 重复时间戳对 (主条目 vs 附录) ==")
by_ts = {}
for i, e in enumerate(entries):
    by_ts.setdefault(e.start_ms, []).append(i)
pairs = []
for ts, idxs in sorted(by_ts.items()):
    if len(idxs) > 1:
        pairs.append((ts, idxs))
        fps = ", ".join(f"0x{entries[i].filepos:x}" for i in idxs)
        print(f"  ts={ts} ({ts//3600000:02d}:{ts//60000%60:02d}:{ts//1000%60:02d}:{ts%1000:03d}): "
              f"条目 {['#'+str(i+1) for i in idxs]} filepos=[{fps}]")

# 2) 去重(保留文件顺序第一条)后 filepos 单调性
seen = set()
dedup = []
for e in entries:
    if e.start_ms not in seen:
        seen.add(e.start_ms)
        dedup.append(e)
print(f"\n去重后={len(dedup)} 条")
fps = [e.filepos for e in dedup]
non_mono = [(i, fps[i-1], fps[i]) for i in range(1, len(fps)) if fps[i] <= fps[i-1]]
print(f"去重后 filepos 非单调处: {len(non_mono)}")
for i, a, b in non_mono[:10]:
    print(f"  #{i}: 0x{a:x} -> 0x{b:x}")

# 3) 对每个附录条目: 用"排序 filepos 边界"取区间, 尝试构建 SPU, 并与主条目 SPU 对比
print("\n== 附录条目区域解析验证 ==")
sorted_fp = sorted(set(fps) | {n})  # 所有去重后 filepos + EOF
import bisect
def region_of(fp):
    j = bisect.bisect_right(sorted_fp, fp)
    hi = sorted_fp[j] if j < len(sorted_fp) else n
    return fp, hi

# 主条目 SPU 缓存 (ts -> spu data)
main_spu = {}
for e in dedup:
    lo, hi = region_of(e.filepos)
    pes = _scan_subtitle_pes(buf, lo, hi)
    if not pes:
        continue
    pts = next((p for _s, p, _d in pes if p is not None), None)
    spu = _build_spu(pes, pts)
    if spu is not None:
        main_spu[e.start_ms] = (spu, e.filepos)

ok = bad = 0
for ts, idxs in pairs:
    for i in idxs:
        e = entries[i]
        lo, hi = region_of(e.filepos)
        pes = _scan_subtitle_pes(buf, lo, hi)
        pts = next((p for _s, p, _d in pes if p is not None), None) if pes else None
        spu = _build_spu(pes, pts) if pes else None
        tag = "主" if e.filepos == main_spu.get(ts, (None, None))[1] else "附"
        if spu is None:
            bad += 1
            print(f"  ts={ts} {tag} filepos=0x{e.filepos:x} 区间[0x{lo:x},0x{hi:x}) -> 解析失败!")
        else:
            ok += 1
            # 与同 ts 的另一份对比 (取第一份为基准)
print(f"区域解析: 成功={ok}, 失败={bad}")

# 4) 内容一致性: 每个重复对的两份 SPU data 是否一致
print("\n== 重复对内容一致性 ==")
same = diff = 0
for ts, idxs in pairs:
    datas = []
    for i in idxs:
        e = entries[i]
        lo, hi = region_of(e.filepos)
        pes = _scan_subtitle_pes(buf, lo, hi)
        pts = next((p for _s, p, _d in pes if p is not None), None) if pes else None
        spu = _build_spu(pes, pts) if pes else None
        datas.append(spu.data if spu else None)
    if all(d == datas[0] for d in datas):
        same += 1
    else:
        diff += 1
        print(f"  ts={ts}: 内容不一致! 长度={[len(d) if d else None for d in datas]}")
print(f"内容完全一致={same}, 不一致={diff}")

# 5) PTS 与 idx timestamp 交叉验证 (抽 3 对)
print("\n== PTS 交叉验证 (抽样) ==")
for ts, idxs in pairs[:3]:
    for i in idxs:
        e = entries[i]
        lo, hi = region_of(e.filepos)
        pes = _scan_subtitle_pes(buf, lo, hi)
        pts = next((p for _s, p, _d in pes if p is not None), None) if pes else None
        if pts is not None:
            print(f"  ts={ts} filepos=0x{e.filepos:x}: PTS//90={pts//90}ms, idx={ts}ms, "
                  f"差={pts//90 - ts}ms")