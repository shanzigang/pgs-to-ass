# -*- coding: utf-8 -*-
"""用中文模型 (zh) 重测黄海 .sup 采样对象 — 验证"语言模型用错"假设。"""
import os
import struct
import sys

import numpy as np

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
from src.sup_parser import decode_rle  # noqa: E402
from src.ocr_engine import OcrEngine  # noqa: E402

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


def get_obj(ds):
    p = ds["pcs"]
    if len(p) < 11 or p[10] < 1:
        return None
    oid = struct.unpack_from(">H", p, 11)[0]
    x = y = 0
    off = 11
    oid2, x2, y2 = struct.unpack_from(">H", p, off)[0], 0, 0
    x2, y2 = struct.unpack_from(">HH", p, off + 4)
    rle, w, h = None, 0, 0
    for op in ds["ods"]:
        if struct.unpack_from(">H", op, 0)[0] != oid:
            continue
        if op[3] & 0x80:
            w, h = struct.unpack_from(">HH", op, 7)
            rle = bytearray(op[11:])
        elif rle is not None:
            rle.extend(op[4:])
    if rle is None or w == 0 or h == 0:
        return None
    pal = {}
    for pp in ds["pds"]:
        for i in range(2, len(pp) - 4, 5):
            pal[pp[i]] = (pp[i + 1], pp[i + 2], pp[i + 3], pp[i + 4])
    try:
        pix = np.frombuffer(decode_rle(bytes(rle), w, h), dtype=np.uint8).reshape(h, w)
    except Exception:
        return None
    return w, h, pix, pal, x2, y2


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
    m = 48
    out = np.full((h + 2 * m, w + 2 * m), 255, dtype=np.uint8)
    out[m:m + h, m:m + w] = img
    return out


def main():
    ocr = OcrEngine(log=lambda *a: None, lang="zh")
    SAMPLE_T = [10.0, 399.0, 1212.0, 2074.0, 2405.0, 3354.0, 3614.0,
                5402.0, 6241.0, 6999.0, 7537.0, 8000.0]
    ds_list = list(walk_ds(YELLOW))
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
        w, h, pix, pal, x, y = got
        img = render_proj(pix, pal)
        text, score = ocr.recognize(img, "zh")
        text1 = (text or "").replace("\n", " / ")[:60] or "(无文字)"
        print(f"t={ds['pts']/90000:7.1f}s {w}x{h}@({x},{y}) score={score:.2f} | {text1}")
    ocr.close()


if __name__ == "__main__":
    main()