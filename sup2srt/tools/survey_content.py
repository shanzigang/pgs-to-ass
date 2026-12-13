# -*- coding: utf-8 -*-
"""内容普查: 全时间轴系统采样 + 节奏统计, 判定 .sup 内容性质。"""
import os
import struct
import sys
from collections import Counter

import numpy as np

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
from src.sup_parser import decode_rle  # noqa: E402
from src.ocr_engine import OcrEngine  # noqa: E402
from src.ass_pipeline import render_segment_gray  # noqa: E402

YELLOW = r"C:\Users\user\Documents\Strata\Workspace\The.Yellow.Sea.DC.2010.1080p.BluRay.x264.DTS-WiKi.sup"


class DS:
    __slots__ = ("pts", "pcs", "pds", "ods")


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
            cur = DS()
            cur.pts, cur.pcs, cur.pds, cur.ods = pts, p, [], []
        elif cur is None:
            continue
        elif st == 0x14:
            cur.pds.append(p)
        elif st == 0x15:
            cur.ods.append(p)
        elif st == 0x80:
            yield cur
            cur = None


def decode_obj(ds):
    """返回 [(oid,w,h,pix,pal,nseg)]"""
    p = ds.pcs
    if len(p) < 11 or p[10] < 1:
        return []
    pal = {}
    for pp in ds.pds:
        for i in range(2, len(pp) - 4, 5):
            pal[pp[i]] = (pp[i + 1], pp[i + 2], pp[i + 3], pp[i + 4])
    out = []
    off = 11
    metas = []
    for _ in range(p[10]):
        if off + 8 > len(p):
            break
        oid = struct.unpack_from(">H", p, off)[0]
        metas.append((oid, p[off + 4], p[off + 5]))  # oid, x, y
        off += 8
        if p[off - 8 + 3] & 0xC0:
            off += 8
    # ODS 合并
    segs = {}
    for op in ds.ods:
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
        if rle is None or w == 0:
            continue
        try:
            pix = np.frombuffer(decode_rle(bytes(rle), w, h), dtype=np.uint8).reshape(h, w)
        except Exception:
            continue
        out.append((oid, w, h, pix, pal, len(ops), x, y))
    return out


def render_proj(pix, pal):
    """项目 render_segment_gray 的等效实现 (pad 48, 白底)。"""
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
    m = 48
    out = np.full((h + 2 * m, w + 2 * m), 255, dtype=np.uint8)
    out[m:m + h, m:m + w] = img
    return out


def main():
    print("遍历全文件...")
    all_ds = list(walk_ds(YELLOW))
    n = len(all_ds)
    dur = (all_ds[-1].pts - all_ds[0].pts) / 90000
    print(f"ds 总数={n}  时长={dur:.0f}s  平均间隔={dur / n:.2f}s")

    # 节奏统计
    gaps = []
    nonempty = 0
    for i in range(1, n):
        if len(all_ds[i].ods) > 0:
            nonempty += 1
            gaps.append((all_ds[i].pts - all_ds[i - 1].pts) / 90000)
    gaps = np.array(gaps)
    print(f"非空 ds={nonempty}  间隔: mean={gaps.mean():.2f}s std={gaps.std():.2f} "
          f"min={gaps.min():.2f} max={gaps.max():.2f}")
    # 间隔分布
    hist = Counter()
    for g in gaps:
        hist[round(g)] += 1
    print("间隔分布(秒:次数): " + "  ".join(f"{k}:{v}" for k, v in sorted(hist.items()) if v > 5))

    # 对象尺寸分类
    size_cls = Counter()
    obj_total = 0
    for ds in all_ds:
        for oid, w, h, pix, pal, nseg, x, y in decode_obj(ds):
            obj_total += 1
            size_cls[(w // 50 * 50, h // 50 * 50)] += 1
    print(f"对象总数={obj_total}")
    print("尺寸Top10 (宽x高,50px桶): " + "  ".join(f"{w}x{h}:{c}" for (w, h), c in size_cls.most_common(10)))

    # 系统采样: 每 ~500s 一个非空 ds, OCR 第一个对象
    ocr = OcrEngine(log=lambda *a: None, lang="korean")
    print()
    print("=" * 90)
    print("系统采样 OCR (每~500s):")
    sample_t = list(range(0, int(dur), 500))
    results = []
    for t_sec in sample_t:
        pts_t = all_ds[0].pts + t_sec * 90000
        ds = None
        for d in all_ds:
            if d.pts >= pts_t and len(d.ods) > 0:
                ds = d
                break
        if ds is None:
            continue
        objs = decode_obj(ds)
        if not objs:
            continue
        oid, w, h, pix, pal, nseg, x, y = objs[0]
        img = render_proj(pix, pal)
        text, score = ocr.recognize(img, "korean")
        text1 = (text or "").replace("\n", " / ")[:50] or "(无文字)"
        nidx = len(set(pix.ravel().tolist()))
        results.append((ds.pts / 90000, w, h, x, y, nseg, nidx, score, text1))
        print(f"  t={ds.pts/90000:7.1f}s {w}x{h}@({x},{y}) 分片={nseg} 索引={nidx} "
              f"score={score:.2f} | {text1}")
    ocr.close()

    # 统计: 含韩文字符的结果
    print()
    kr = sum(1 for r in results if any("\uac00" <= c <= "\ud7a3" for c in r[8]))
    print(f"采样 {len(results)} 个, 含韩文: {kr}, 无文字: {sum(1 for r in results if r[8]=='(无文字)')}")


if __name__ == "__main__":
    main()