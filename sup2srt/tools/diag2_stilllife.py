# -*- coding: utf-8 -*-
"""诊断2: filepos 单调性 + 失败点精细解剖。"""
import os
import sys

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
sys.path.insert(0, ROOT)

BASE = r"C:\Users\user\Documents\Strata\Workspace\still.life.2013.japanese.1080p.bluray.x264-regret"
from src.vobsub_parser import parse_idx, _scan_subtitle_pes, _be16, _SUB_STREAM_IDS

entries, palette, size = parse_idx(BASE + ".idx")
buf = open(BASE + ".sub", "rb").read()
n = len(buf)
fps = [e.filepos for e in entries]
print(f"entries={len(entries)}, sub={n} (0x{n:x})")

# 1) 单调性检查
print("\n== filepos 非单调/异常处 ==")
bad = 0
for i in range(1, len(fps)):
    if fps[i] is None or fps[i - 1] is None:
        print(f"  #{i}: filepos=None (前={fps[i-1]})")
        bad += 1
    elif fps[i] < fps[i - 1]:
        print(f"  #{i}: filepos 回退 0x{fps[i]:x} < 前一条 0x{fps[i-1]:x} (差 {fps[i-1]-fps[i]})")
        bad += 1
    elif fps[i] == fps[i - 1]:
        print(f"  #{i}: filepos 与前一条相同 0x{fps[i]:x}")
        bad += 1
if bad == 0:
    print("  全部严格递增")

# 2) 区间大小分布
sizes = []
for i in range(len(fps)):
    lo = fps[i]
    hi = min(fps[i + 1], n) if i + 1 < len(fps) else n
    sizes.append((hi - lo, i))
sizes.sort(reverse=True)
print("\n== 最大的 8 个区间 ==")
for sz, i in sizes[:8]:
    print(f"  #{i+1} filepos=0x{fps[i]:x} 区间={sz} 字节")

# 3) 失败条目精细解剖
FAILED = [19, 74, 93, 95, 113, 178, 180, 250, 252, 254, 256,
          327, 397, 399, 401, 403, 569, 582, 618]
print("\n== 失败条目解剖 ==")
for i in FAILED[:6]:
    lo = fps[i]
    hi = min(fps[i + 1], n) if i + 1 < len(fps) else n
    print(f"\n--- #{i+1} 区间[0x{lo:x}, 0x{hi:x}) = {hi-lo} 字节 ---")
    print(f"  前一条 filepos=0x{fps[i-1]:x}, 后一条 filepos=0x{fps[i+1]:x}" if i + 1 < len(fps) else "")
    # filepos 处及之后的字节
    print(f"  filepos 处 32 字节: {buf[lo:lo+32].hex(' ')}")
    # 从 filepos 起向前后各找 pack 头
    j = buf.find(b"\x00\x00\x01\xba", lo)
    print(f"  向后最近 pack 头: {('0x%x' % j) if j >= 0 else '无'} (距 {j - lo if j >= 0 else '-'})")
    # 区间内 PES 概况 (只列前 4 个和后 2 个)
    pes = _scan_subtitle_pes(buf, lo, hi)
    print(f"  区间内 PES 数={len(pes)}")
    for k in list(range(min(4, len(pes)))) + (list(range(max(4, len(pes) - 2), len(pes))) if len(pes) > 6 else []):
        sid, pts, payload = pes[k]
        print(f"    PES[{k}] sid=0x{sid:02x} pts={pts} len={len(payload)} 头8: {payload[:8].hex(' ')}")
    # 拼接结果
    if pes:
        for skip in (True, False):
            b = bytearray()
            for _s, _p, pl in pes:
                if pl:
                    b += pl[1:] if skip else pl
            b = bytes(b)
            if len(b) >= 8:
                print(f"  拼接 skip={skip}: len={len(b)} size={_be16(b,0)} ctrl={_be16(b,2)}")

# 4) 失败点前的区域（前一条的区间尾部）里有什么：
#    本条字幕的首 PES 是否落在前一条区间内?
print("\n== 失败条目的首 PES 实际位置 ==")
for i in FAILED[:6]:
    lo = fps[i]
    # 在 [lo-0x2000, lo) 里找所有字幕 PES 起点
    found = []
    pos = max(0, lo - 0x2000)
    while pos + 4 < lo:
        if buf[pos] == 0 and buf[pos + 1] == 0 and buf[pos + 2] == 1 and buf[pos + 3] in _SUB_STREAM_IDS:
            found.append((pos, buf[pos + 3]))
        pos += 1
    print(f"  #{i+1} filepos=0x{lo:x}: 前方 0x2000 内字幕 PES 起点: "
          + ", ".join(f"0x{p:x}(0x{s:02x},距{lo-p})" for p, s in found[-4:]))