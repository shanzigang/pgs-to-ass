# -*- coding: utf-8 -*-
"""端到端追踪黄海 .sup: 窗口裁剪 / 调色板覆盖 / alpha 使用 / 渲染实况。

A. 全文件: ODS 对象尺寸 vs WDS 窗口尺寸 (裁剪是否生效)
B. 抽样对象 (底部垃圾 / 电话号 / 中部): 索引直方图 + 调色板覆盖 + alpha + ASCII 渲染
"""
import os
import struct
import sys
from collections import Counter

import numpy as np

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
from src.sup_parser import decode_rle  # noqa: E402

YELLOW = r"C:\Users\user\Documents\Strata\Workspace\The.Yellow.Sea.DC.2010.1080p.BluRay.x264.DTS-WiKi.sup"


def walk_ds(path):
    """按显示集遍历: 每个 ds = {pts, pcs, wds:{win:(x,y,w,h)}, pds:[payload], ods:[payload]}"""
    data = open(path, "rb").read()
    pos, n = 0, len(data)
    cur = None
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
        p = data[pos + 13:pos + 13 + sl]
        pos += 13 + sl
        if st == 0x16:  # PCS -> 新 ds
            cur = dict(pts=pts, pcs=p, wds={}, pds=[], ods=[])
        elif cur is None:
            continue
        elif st == 0x17:  # WDS
            off = 0
            nw = p[0] if len(p) >= 1 else 0
            # 首字节为窗口数? 验证: len == 1 + nw*9
            if len(p) == 1 + nw * 9:
                for i in range(nw):
                    b = p[1 + i * 9: 10 + i * 9]
                    wid, x, y, w, h = struct.unpack(">BHHHH", b)
                    cur["wds"][wid] = (x, y, w, h)
            else:
                cur["wds"][("__raw", len(p))] = p.hex()
        elif st == 0x14:
            cur["pds"].append(p)
        elif st == 0x15:
            cur["ods"].append(p)
        elif st == 0x80:  # END
            yield cur
            cur = None
    if cur is not None:
        yield cur


def pds_entries(p):
    out = {}
    for i in range(2, len(p) - 4, 5):
        out[p[i]] = (p[i + 1], p[i + 2], p[i + 3], p[i + 4])
    return out


print("=" * 80)
print("### A. 全文件: ODS 尺寸 vs WDS 窗口 (黄海)")
clip_needed = 0
clip_total = 0
size_mismatch_examples = []
pos_mismatch = 0
ds_count = 0
for ds in walk_ds(YELLOW):
    ds_count += 1
    p = ds["pcs"]
    if len(p) < 11:
        continue
    nobj = p[10]
    # ODS: 按 object_id 合并分片 (首片含宽高)
    ods_info = {}
    for op in ds["ods"]:
        if len(op) < 4:
            continue
        oid = struct.unpack_from(">H", op, 0)[0]
        flags = op[3]
        if flags & 0x80:
            w, h = struct.unpack_from(">HH", op, 7)
            ods_info[oid] = [w, h, bytearray(op[11:])]
        else:
            if oid in ods_info:
                ods_info[oid][2].extend(op[4:])
    off = 11
    for _ in range(nobj):
        if off + 8 > len(p):
            break
        oid = struct.unpack_from(">H", p, off)[0]
        wid = p[off + 2]
        cf = p[off + 3]
        x, y = struct.unpack_from(">HH", p, off + 4)
        off += 8
        if cf & 0xC0:
            off += 8
        win = ds["wds"].get(wid)
        if win is None:
            continue
        wx, wy, ww, wh = win
        if (wx, wy) != (x, y):
            pos_mismatch += 1
        if oid in ods_info:
            ow, oh, _rle = ods_info[oid]
            clip_total += 1
            if ow > ww or oh > wh:
                clip_needed += 1
                if len(size_mismatch_examples) < 8:
                    size_mismatch_examples.append(
                        (ds["pts"] / 90000, oid, wid, (x, y), (ow, oh), (ww, wh)))
print(f"ds 总数={ds_count}  对象-窗口配对={clip_total}  对象超出窗口={clip_needed}")
print(f"PCS位置 != WDS窗口位置 的次数: {pos_mismatch}")
for t, oid, wid, pos, osize, wsize in size_mismatch_examples:
    print(f"  t={t:8.2f}s obj={oid} win={wid} pos={pos} ODS={osize} 窗口={wsize}")

print()
print("=" * 80)
print("### B. 抽样对象详查")


def dump_obj(ds, oid, label):
    p = ds["pcs"]
    nobj = p[10]
    off = 11
    tgt = None
    for _ in range(nobj):
        if off + 8 > len(p):
            break
        _oid = struct.unpack_from(">H", p, off)[0]
        wid = p[off + 2]
        cf = p[off + 3]
        x, y = struct.unpack_from(">HH", p, off + 4)
        off += 8
        crop = None
        if cf & 0xC0 and off + 8 <= len(p):
            crop = struct.unpack_from(">HHHH", p, off)
            off += 8
        if _oid == oid:
            tgt = (wid, x, y, crop)
            break
    if tgt is None:
        print(f"  [{label}] obj={oid} 不在 PCS 中!")
        return
    wid, x, y, crop = tgt
    win = ds["wds"].get(wid)
    # ODS 数据
    rle = None
    w = h = 0
    for op in ds["ods"]:
        _oid = struct.unpack_from(">H", op, 0)[0]
        if _oid != oid:
            continue
        if op[3] & 0x80:
            w, h = struct.unpack_from(">HH", op, 7)
            rle = bytearray(op[11:])
        elif rle is not None:
            rle.extend(op[4:])
    if rle is None:
        print(f"  [{label}] obj={oid} 无 ODS 数据!")
        return
    # 调色板: 本 ds 内 PDS 依序合并 (模拟 build_palette_snaps 但只看本 ds 之前的最新)
    pal_merged = {}
    pal_latest = {}
    for pp in ds["pds"]:
        e = pds_entries(pp)
        pal_merged.update(e)
        pal_latest = e
    try:
        pix = np.frombuffer(decode_rle(bytes(rle), w, h), dtype=np.uint8).reshape(h, w)
    except Exception as ex:
        print(f"  [{label}] 解码失败: {ex}")
        return
    hist = Counter(pix.ravel().tolist())
    print(f"  [{label}] t={ds['pts']/90000:.2f}s obj={oid} win={wid} pos=({x},{y}) "
          f"ODS={w}x{h} 窗口={win} crop={crop}")
    print(f"    本ds PDS数={len(ds['pds'])} 合并调色板条目={len(pal_merged)} 最新PDS条目={len(pal_latest)}")
    used = sorted(hist)
    print(f"    使用索引: {used[:20]}{'...' if len(used)>20 else ''} (共{len(used)}种)")
    miss_m = [i for i in used if i not in pal_merged]
    miss_l = [i for i in used if i not in pal_latest]
    stale = [i for i in used if i in pal_merged and i not in pal_latest]
    print(f"    合并快照缺失索引: {miss_m[:10]}  最新PDS缺失: {miss_l[:10]}  陈旧条目(仅合并有): {stale[:10]}")
    # alpha / Y 统计 (按像素加权)
    tot = w * h
    a_sum = y_sum = 0
    opaque_px = 0
    for i in used:
        cnt = hist[i]
        e = pal_merged.get(i)
        if e is None:
            continue
        if i != 0:
            opaque_px += cnt
            a_sum += e[3] * cnt
            y_sum += e[0] * cnt
    if opaque_px:
        print(f"    非零索引像素={opaque_px} ({100*opaque_px/tot:.1f}%) "
              f"加权平均alpha={a_sum/opaque_px:.1f} 加权平均Y={y_sum/opaque_px:.1f}")
    # ASCII 渲染 (模拟 render_segment_gray, 不含裁剪/窗口)
    lum = np.zeros((h, w), dtype=np.float32)
    mask = np.zeros((h, w), dtype=bool)
    for i in used:
        e = pal_merged.get(i)
        if e is None or i == 0:
            continue
        sel = (pix == i)
        lum[sel] = e[0]
        mask |= sel
    if mask.any():
        vals = lum[mask]
        lo, hi = float(vals.min()), float(vals.max())
        out = np.full((h, w), 255, dtype=np.uint8)
        if hi - lo < 1.0:
            out[mask] = 0
        else:
            norm = (vals - lo) / (hi - lo) * 255.0
            inv = float(vals.mean()) > 128.0
            if inv:
                norm = 255.0 - norm
            out[mask] = norm.astype(np.uint8)
        print(f"    渲染: lo={lo:.0f} hi={hi:.0f} mean={vals.mean():.1f} 反转={inv}")
        # ASCII: 每 8x4 像素块取均值 -> 字符
        step_y, step_x = max(1, h // 16), max(1, w // 60)
        chars = " .:-=+*#%@"
        print("    ASCII (黑=暗 白=亮):")
        for yy in range(0, h, step_y * 2):
            row = ""
            for xx in range(0, w, step_x):
                blk = out[yy:min(yy + step_y * 2, h), xx:min(xx + step_x, w)]
                m = float(blk.mean())
                row += chars[min(9, int((255 - m) / 26))]
            print("      " + row)


# 抽样: t≈399s 底部 "—" 对象; t≈6999s 电话号; t≈3600s 中部
targets = [(399.0, "底部399s"), (3600.0, "中部3600s"), (6999.0, "电话6999s")]
ds_list = list(walk_ds(YELLOW))
for t_sec, label in targets:
    pts_t = int(t_sec * 90000)
    # 找时间最接近且含对象的 ds
    best = None
    for ds in ds_list:
        if ds["pts"] >= pts_t and len(ds["ods"]) > 0:
            best = ds
            break
    if best is None:
        print(f"[{label}] 未找到")
        continue
    p = best["pcs"]
    nobj = p[10]
    print(f"--- {label}: ds pts={best['pts']/90000:.2f}s nobj={nobj}")
    off = 11
    for _ in range(min(nobj, 3)):
        if off + 8 > len(p):
            break
        oid = struct.unpack_from(">H", p, off)[0]
        off += 8
        if p[off - 8 + 3] & 0xC0:
            off += 8
        dump_obj(best, oid, label)