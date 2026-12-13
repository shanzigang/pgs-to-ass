# -*- coding: utf-8 -*-
"""深挖黄海 .sup 结构异常: 分片ODS / PDS全表 / PCS / WDS 原始负载。"""
import os
import struct
from collections import Counter

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
YELLOW = r"C:\Users\user\Documents\Strata\Workspace\The.Yellow.Sea.DC.2010.1080p.BluRay.x264.DTS-WiKi.sup"
SINTEL = os.path.join(ROOT, "dist_test", "sintel.sup")


def segments(path):
    data = open(path, "rb").read()
    pos, n = 0, len(data)
    while pos + 13 <= n:
        if data[pos:pos + 2] != b"PG":
            nxt = data.find(b"PG", pos + 1)
            if nxt < 0:
                break
            pos = nxt
            continue
        _m, pts, _d, st, sl = struct.unpack_from(">2sIIBH", data, pos)
        if pos + 13 + sl > n:
            break
        yield st, pts, data[pos + 13:pos + 13 + sl]
        pos += 13 + sl


print("=" * 80)
print("### 黄海: 45 个分片 ODS 首片(0x80) 详情")
segs = list(segments(YELLOW))
first_frags = [(pts, p) for st, pts, p in segs if st == 0x15 and p[3] == 0x80]
last_frags = [(pts, p) for st, pts, p in segs if st == 0x15 and p[3] == 0x40]
print(f"首片数={len(first_frags)} 续片数={len(last_frags)}")
for pts, p in first_frags[:10]:
    oid = struct.unpack_from(">H", p, 0)[0]
    dl = int.from_bytes(p[4:7], "big")
    w, h = struct.unpack_from(">HH", p, 7)
    print(f"  obj={oid:5d} DataLength={dl:6d} 实际payload-7={len(p)-7:6d} "
          f"payload-11={len(p)-11:6d} w={w} h={h} len={len(p)}")
print("  对应续片:")
for pts, p in last_frags[:10]:
    oid = struct.unpack_from(">H", p, 0)[0]
    print(f"  obj={oid:5d} len={len(p)} 头16字节={p[:16].hex(' ')}")

print()
print("=" * 80)
print("### 黄海: PDS 全表 (前2个 + palette_id/version 直方图)")
pds_all = [(pts, p) for st, pts, p in segs if st == 0x14]
print(f"PDS 总数={len(pds_all)}")
pv = Counter((p[0], p[1]) for _pts, p in pds_all)
print(f"  (palette_id, version) 分布: {dict(pv)}")
for pts, p in pds_all[:2]:
    print(f"  --- PDS pts={pts} len={len(p)} palette_id={p[0]} ver={p[1]}")
    for i in range(2, len(p) - 4, 5):
        idx, y, cr, cb, a = p[i], p[i + 1], p[i + 2], p[i + 3], p[i + 4]
        print(f"    idx={idx:3d} Y={y:3d} Cr={cr:3d} Cb={cb:3d} A={a:3d}")

print()
print("=" * 80)
print("### 黄海 vs sintel: PCS / WDS 原始负载")
for label, path in (("黄海", YELLOW), ("sintel", SINTEL)):
    segs2 = list(segments(path))
    pcs = [p for st, _pt, p in segs2 if st == 0x16]
    wds = [p for st, _pt, p in segs2 if st == 0x17]
    print(f"--- {label}: PCS 数={len(pcs)} WDS 数={len(wds)}")
    if pcs:
        p = pcs[0]
        print(f"  PCS[0] len={len(p)}: {p[:24].hex(' ')}")
        w, h = struct.unpack_from(">HH", p, 0)
        print(f"    w={w} h={h} frame_rate={p[4]} comp={struct.unpack_from('>H',p,5)[0]} "
              f"state={p[7]:#x} palupd={p[8]:#x} palid={p[9]} nobj={p[10]}")
        off = 11
        for i in range(min(p[10], 4)):
            oid = struct.unpack_from(">H", p, off)[0]
            wid = p[off + 2]
            cf = p[off + 3]
            x, y = struct.unpack_from(">HH", p, off + 4)
            print(f"    obj[{i}]: id={oid} win={wid} cropflag={cf:#x} pos=({x},{y})")
            off += 8
            if cf & 0xC0:
                off += 8
    if wds:
        for p in wds[:2]:
            print(f"  WDS len={len(p)}: {p.hex(' ')}")

print()
print("=" * 80)
print("### 黄海: PCS 对象 window_id 分布 + 每 ds 对象数分布")
wids = Counter()
nobj_dist = Counter()
for st, _pt, p in segs:
    if st == 0x16:
        n = p[10]
        nobj_dist[n] += 1
        off = 11
        for _ in range(n):
            if off + 8 > len(p):
                break
            wids[p[off + 2]] += 1
            off += 8
            if p[off - 8 + 3] & 0xC0:
                off += 8
print(f"  window_id 分布: {dict(wids)}")
print(f"  每 ds 对象数分布: {dict(sorted(nobj_dist.items()))}")