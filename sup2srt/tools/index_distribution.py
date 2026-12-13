# -*- coding: utf-8 -*-
"""索引数分布 + 低索引(类字幕)对象排查: 确认文件中是否藏有真正的对白字幕。"""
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
        if st == 0x16:
            cur = dict(pts=pts, pcs=p, pds=[], ods=[])
        elif cur is None:
            continue
        elif st == 0x14:
            cur["pds"].append(p)
        elif st == 0x15:
            cur["ods"].append(p)
        elif st == 0x80:
            yield cur
            cur = None


def ascii_art(img, width=100):
    h, w = img.shape
    chars = " .:-=+*#%@"
    sy = max(1, h // 14)
    sx = max(1, w // width)
    rows = []
    for yy in range(0, h, sy):
        row = ""
        for xx in range(0, w, sx):
            blk = img[yy:min(yy + sy, h), xx:min(xx + sx, w)]
            row += chars[min(9, int((255 - float(blk.mean())) / 26))]
        rows.append(row)
    return "\n".join(rows)


def render_proj(pix, pal):
    h, w = pix.shape
    opaque = pix != 0
    lum = np.zeros((h, w), dtype=np.float32)
    mask = np.zeros((h, w), dtype=bool)
    for idx in np.unique(pix[opaque]):
        e = pal.get(int(idx))
        if e is None:
            continue
        sel = opaque & (pix == idx)
        lum[sel] = e[0]
        mask |= sel
    img = np.full((h, w), 255, dtype=np.uint8)
    if mask.any():
        vals = lum[mask]
        lo, hi = float(vals.min()), float(vals.max())
        if hi - lo >= 1.0:
            norm = (vals - lo) / (hi - lo) * 255.0
            if float(vals.mean()) > 128.0:
                norm = 255.0 - norm
            img[mask] = norm.astype(np.uint8)
        else:
            img[mask] = 0
    return img


def main():
    records = []
    shown = 0
    for ds in walk_ds(YELLOW):
        p = ds["pcs"]
        if len(p) < 11 or p[10] < 1:
            continue
        pal = {}
        for pp in ds["pds"]:
            for i in range(2, len(pp) - 4, 5):
                pal[pp[i]] = (pp[i + 1], pp[i + 2], pp[i + 3], pp[i + 4])
        metas = []
        off = 11
        for _ in range(p[10]):
            if off + 8 > len(p):
                break
            oid = struct.unpack_from(">H", p, off)[0]
            x, y = struct.unpack_from(">HH", p, off + 4)
            metas.append((oid, x, y))
            off += 8
            if p[off - 8 + 3] & 0xC0:
                off += 8
        segs = {}
        for op in ds["ods"]:
            oid = struct.unpack_from(">H", op, 0)[0]
            segs.setdefault(oid, []).append(op)
        for oid, x, y in metas:
            ops = segs.get(oid)
            if not ops:
                continue
            rle, w, h = None, 0, 0
            for op in ops:
                if op[3] & 0x80:
                    w, h = struct.unpack_from(">HH", op, 7)
                    rle = bytearray(op[11:])
                elif rle is not None:
                    rle.extend(op[4:])
            if rle is None or w == 0 or h == 0:
                continue
            try:
                pix = np.frombuffer(decode_rle(bytes(rle), w, h), dtype=np.uint8).reshape(h, w)
            except Exception:
                continue
            nidx = len(set(pix.ravel().tolist()))
            records.append((ds["pts"] / 90000, x, y, w, h, nidx, pix, pal))
            if nidx <= 20 and shown < 3:
                print("=" * 90)
                print(f"### 低索引对象 t={ds['pts']/90000:.1f}s {w}x{h}@({x},{y}) 索引={nidx}")
                print(ascii_art(render_proj(pix, pal)))
                shown += 1

    print()
    print("=" * 90)
    print(f"对象总数={len(records)}")
    buckets = Counter()
    for r in records:
        n = r[5]
        if n <= 4:
            buckets["2-4"] += 1
        elif n <= 8:
            buckets["5-8"] += 1
        elif n <= 16:
            buckets["9-16"] += 1
        elif n <= 32:
            buckets["17-32"] += 1
        elif n <= 64:
            buckets["33-64"] += 1
        else:
            buckets["65+"] += 1
    print("索引数分布: " + "  ".join(f"{k}:{v}" for k, v in
          sorted(buckets.items(), key=lambda kv: ["2-4", "5-8", "9-16", "17-32", "33-64", "65+"].index(kv[0]))))
    low = [r for r in records if r[5] <= 20]
    print(f"\n索引<=20 的对象: {len(low)} 个")
    if low:
        ys = [r[2] for r in low]
        print(f"  y 范围: {min(ys)}~{max(ys)}  平均={sum(ys)/len(ys):.0f}  (1080p: y>800=底部)")
        print(f"  底部(y>800): {sum(1 for y in ys if y > 800)}  顶部(y<300): {sum(1 for y in ys if y < 300)}")
        print("  明细(前25):")
        for r in sorted(low, key=lambda r: r[0])[:25]:
            print(f"    t={r[0]:7.1f}s {r[3]}x{r[4]}@({r[1]},{r[2]}) 索引={r[5]}")


if __name__ == "__main__":
    main()