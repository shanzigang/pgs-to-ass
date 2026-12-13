# -*- coding: utf-8 -*-
"""诊断 still.life idx+sub 的 19 条解析失败：逐条模拟分区与拼接，定位失败原因。"""
import os
import sys

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
sys.path.insert(0, ROOT)

BASE = r"C:\Users\user\Documents\Strata\Workspace\still.life.2013.japanese.1080p.bluray.x264-regret"
from src.vobsub_parser import (parse_idx, _scan_subtitle_pes, _be16,
                               _SUB_STREAM_IDS)

entries, palette, size = parse_idx(BASE + ".idx")
buf = open(BASE + ".sub", "rb").read()
n = len(buf)
print(f"idx: {len(entries)} 条, palette={palette is not None}, size={size}, sub={n} 字节")

FAILED = [19, 74, 93, 95, 113, 178, 180, 250, 252, 254, 256,
          327, 397, 399, 401, 403, 569, 582, 618]

bounds = [e.filepos for e in entries] + [n]


def analyze(i, verbose=True):
    lo, hi = bounds[i], min(bounds[i + 1], n)
    pes = _scan_subtitle_pes(buf, lo, hi)
    if verbose:
        print(f"\n#{i+1} 区间 [0x{lo:x}, 0x{hi:x}) = {hi-lo} 字节, PES 数={len(pes)}")
        print(f"  filepos 处字节: {buf[lo:lo+16].hex(' ')}")
    if not pes:
        print("  -> 区间内无字幕 PES")
        return
    for k, (sid, pts, payload) in enumerate(pes):
        head = payload[:12].hex(" ") if payload else "(空)"
        sz = _be16(payload, 0) if len(payload) >= 8 else -1
        print(f"  PES[{k}] sid=0x{sid:02x} pts={pts} len={len(payload)} "
              f"size字段={sz} 头12字节: {head}")
    # 模拟 _build_spu 两种约定
    for skip in (pes[0][0] == 0xBD, pes[0][0] != 0xBD):
        b = bytearray()
        for _sid, _pts, payload in pes:
            if payload:
                b += payload[1:] if skip else payload
        if len(b) >= 8:
            sz = _be16(bytes(b), 0)
            ctrl = _be16(bytes(b), 2)
            print(f"  拼接(skip={skip}): 总长={len(b)} size={sz} ctrl={ctrl} "
                  f"|size-len|={abs(sz-len(b))} ctrl合法={4 <= ctrl < len(b)}")


print("========== 失败样本 ==========")
for i in FAILED[:8]:
    analyze(i)

print("\n========== 成功样本对照 ==========")
for i in (0, 1, 50, 200, 500):
    if i not in FAILED:
        analyze(i)

# 失败条目的前一条是否"越界"覆盖了本条 filepos：
# 检查 filepos_i 是否落在前一条字幕区间中部
print("\n========== 失败点向前回溯 ==========")
for i in FAILED[:6]:
    lo = bounds[i]
    # 向前找最近的 pack header
    j = buf.rfind(b"\x00\x00\x01\xba", 0, lo)
    # 向前找最近的字幕 PES 起始码
    k = -1
    for sid in _SUB_STREAM_IDS:
        m = buf.rfind(bytes([0, 0, 1, sid]), 0, lo)
        if m > k:
            k = m
    print(f"#{i+1} filepos=0x{lo:x}: 最近pack头=0x{j:x}(距{lo-j}), "
          f"最近字幕PES=0x{k:x}(距{lo-k})" if k >= 0 else
          f"#{i+1} filepos=0x{lo:x}: 最近pack头=0x{j:x}(距{lo-j}), 前方无字幕PES")
    print(f"  filepos 前 16 字节: {buf[max(0,lo-16):lo].hex(' ')}")