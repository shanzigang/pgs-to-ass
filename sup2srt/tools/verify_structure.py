# -*- coding: utf-8 -*-
"""原始段结构验证: sintel/korean (已知正常) vs 黄海 (垃圾输出)。

检查项:
  A. 段类型直方图 + 13 字节头自洽性
  B. ODS: state 字节直方图 (首片/续片), DataLength(3B) 与实际长度一致性
  C. PDS: (负载长-2) % 5 整除性 (5字节/项 步长验证)
  D. PCS: palette_id 分布, 对象裁剪标志使用
"""
import os
import struct
import sys
from collections import Counter

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
MAGIC = b"PG"
HEADER = 13


def walk(path):
    data = open(path, "rb").read()
    pos, n = 0, len(data)
    types = Counter()
    ods_states = Counter()
    dlen_ok = dlen_bad = 0
    pds_mod = Counter()
    pds_samples = []
    pcs_pal = Counter()
    crop_flags = Counter()
    ods_first_hex, ods_cont_hex = [], []
    bad_magic = 0
    while pos + HEADER <= n:
        if data[pos:pos + 2] != MAGIC:
            nxt = data.find(MAGIC, pos + 1)
            if nxt < 0:
                break
            bad_magic += 1
            pos = nxt
            continue
        _m, _pts, _dts, stype, slen = struct.unpack_from(">2sIIBH", data, pos)
        if pos + HEADER + slen > n:
            break
        payload = data[pos + HEADER:pos + HEADER + slen]
        pos += HEADER + slen
        types[stype] += 1
        if stype == 0x15:  # ODS
            flags = payload[3] if len(payload) > 3 else 0xFF
            ods_states[flags] += 1
            if flags & 0x80:
                if len(payload) >= 11:
                    dl = int.from_bytes(payload[4:7], "big")
                    if dl == len(payload) - 7:
                        dlen_ok += 1
                    else:
                        dlen_bad += 1
                if len(ods_first_hex) < 3:
                    ods_first_hex.append(payload[:20].hex(" "))
            else:
                if len(ods_cont_hex) < 3:
                    ods_cont_hex.append(payload[:20].hex(" "))
        elif stype == 0x14:  # PDS
            pds_mod[(len(payload) - 2) % 5] += 1
            if len(pds_samples) < 3:
                pds_samples.append((len(payload), payload[:17].hex(" ")))
        elif stype == 0x16:  # PCS
            if len(payload) >= 10:
                pcs_pal[payload[9]] += 1
            if len(payload) >= 11:
                off = 11
                for _ in range(payload[10]):
                    if off + 8 > len(payload):
                        break
                    cf = payload[off + 3]
                    crop_flags[cf & 0xC0] += 1
                    off += 8
                    if cf & 0xC0:
                        off += 8
    return dict(types=types, ods_states=ods_states, dlen_ok=dlen_ok,
                dlen_bad=dlen_bad, pds_mod=pds_mod, pds_samples=pds_samples,
                pcs_pal=pcs_pal, crop_flags=crop_flags,
                ods_first=ods_first_hex, ods_cont=ods_cont_hex,
                bad_magic=bad_magic, total_bytes=n)


FILES = [
    ("SINTEL ", os.path.join(ROOT, "dist_test", "sintel.sup")),
    ("KOREAN ", os.path.join(ROOT, "dist_test", "korean.sup")),
    ("YELLOW ", r"C:\Users\user\Documents\Strata\Workspace\The.Yellow.Sea.DC.2010.1080p.BluRay.x264.DTS-WiKi.sup"),
]

for label, path in FILES:
    if not os.path.exists(path):
        print(f"{label}: 文件不存在 {path}")
        continue
    r = walk(path)
    print("=" * 80)
    print(f"### {label}  ({r['total_bytes']} bytes, 重同步次数={r['bad_magic']})")
    print(f"  段类型: {dict(r['types'])}")
    print(f"  ODS state 字节: {dict(r['ods_states'])}")
    print(f"  ODS 首片 DataLength 校验: ok={r['dlen_ok']} bad={r['dlen_bad']}")
    print(f"  PDS (len-2)%5 分布: {dict(r['pds_mod'])}")
    for ln, hx in r["pds_samples"]:
        print(f"    PDS len={ln}: {hx}")
    print(f"  PCS palette_id 分布: {dict(r['pcs_pal'])}")
    print(f"  PCS 对象裁剪标志: {dict(r['crop_flags'])}")
    for hx in r["ods_first"]:
        print(f"  ODS首片: {hx}")
    for hx in r["ods_cont"]:
        print(f"  ODS续片: {hx}")