# -*- coding: utf-8 -*-
"""高分辨率渲染对比: 项目策略 vs alpha 合成, 看哪种保留文字结构。"""
import os
import struct
import sys
from collections import Counter

import numpy as np

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
from src.sup_parser import decode_rle  # noqa: E402
from src.ass_pipeline import ycc2rgb   # noqa: E402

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
            cur = dict(pts=pts, pcs=p, wds={}, pds=[], ods=[])
        elif cur is None:
            continue
        elif st == 0x14:
            cur["pds"].append(p)
        elif st == 0x15:
            cur["ods"].append(p)
        elif st == 0x80:
            yield cur
            cur = None


def get_obj(ds, want_t=None):
    """返回 ds 中第一个对象: (w,h,pix,pal)"""
    p = ds["pcs"]
    if len(p) < 11 or p[10] < 1:
        return None
    oid = struct.unpack_from(">H", p, 11)[0]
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
    if rle is None or w == 0:
        return None
    pal = {}
    for pp in ds["pds"]:
        for i in range(2, len(pp) - 4, 5):
            pal[pp[i]] = (pp[i + 1], pp[i + 2], pp[i + 3], pp[i + 4])
    try:
        pix = np.frombuffer(decode_rle(bytes(rle), w, h), dtype=np.uint8).reshape(h, w)
    except Exception:
        return None
    return w, h, pix, pal


def ascii_art(img, width=120):
    h, w = img.shape
    chars = " .:-=+*#%@"
    sy = max(1, round(h / max(1, round(width * h / w / 2.1))))
    sx = max(1, w // width)
    rows = []
    for yy in range(0, h, sy):
        row = ""
        for xx in range(0, w, sx):
            blk = img[yy:min(yy + sy, h), xx:min(xx + sx, w)]
            m = float(blk.mean())
            row += chars[min(9, int((255 - m) / 26))]
        rows.append(row)
    return "\n".join(rows)


def render_project(pix, pal):
    """项目的 render_segment_gray 核心逻辑 (不含 pad)。"""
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
    if not mask.any():
        return None, "无调色板覆盖"
    vals = lum[mask]
    lo, hi = float(vals.min()), float(vals.max())
    out = np.full((h, w), 255, dtype=np.uint8)
    if hi - lo < 1.0:
        out[mask] = 0
        return out, f"平坦 lo={lo:.0f}"
    norm = (vals - lo) / (hi - lo) * 255.0
    inv = float(vals.mean()) > 128.0
    if inv:
        norm = 255.0 - norm
    out[mask] = norm.astype(np.uint8)
    return out, f"lo={lo:.0f} hi={hi:.0f} mean={vals.mean():.0f} 反转={inv}"


def render_alpha(pix, pal, bg):
    """alpha 合成: 每像素按 alpha 混到 bg, 用 YCC->RGB 亮度。"""
    h, w = pix.shape
    out = np.full((h, w), float(bg), dtype=np.float32)
    for idx in np.unique(pix):
        e = pal.get(int(idx))
        if e is None:
            continue
        y, cr, cb, a = e
        r, g, b = ycc2rgb(y, cr, cb)
        lum = 0.299 * r + 0.587 * g + 0.114 * b
        sel = (pix == idx)
        af = a / 255.0
        out[sel] = out[sel] * (1 - af) + lum * af
    return out.astype(np.uint8)


# 采样多个时间点
SAMPLE_T = [399.0, 1200.0, 2400.0, 3600.0, 5400.0, 6999.0]
ds_list = list(walk_ds(YELLOW))
shown = 0
for t_sec in SAMPLE_T:
    pts_t = int(t_sec * 90000)
    ds = None
    for d in ds_list:
        if d["pts"] >= pts_t and len(d["ods"]) > 0:
            ds = d
            break
    if ds is None:
        continue
    got = get_obj(ds)
    if got is None:
        continue
    w, h, pix, pal = got
    print("=" * 100)
    print(f"### t={ds['pts']/90000:.2f}s  {w}x{h}  索引种数={len(set(pix.ravel().tolist()))}")
    # Y 直方图 (像素加权, 前12)
    hist = Counter()
    for idx, cnt in Counter(pix.ravel().tolist()).items():
        e = pal.get(idx)
        if e:
            hist[e[0]] += cnt
    top = hist.most_common(12)
    print("  Y 直方图(像素数): " + "  ".join(f"Y{y}:{c}" for y, c in sorted(top)))
    proj, info = render_project(pix, pal)
    print(f"  [项目策略] {info}")
    if proj is not None:
        print(ascii_art(proj))
    ab = render_alpha(pix, pal, 0)
    print("  [alpha合成@黑底]")
    print(ascii_art(ab))
    shown += 1
    if shown >= 4:
        break