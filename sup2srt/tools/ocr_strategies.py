# -*- coding: utf-8 -*-
"""决定性实验: 黄海底部对象 x 多种渲染策略 -> 真实 OCR, 找能读出文字的方案。"""
import os
import struct
import sys

import numpy as np
from PIL import Image

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
from src.sup_parser import decode_rle  # noqa: E402
from src.ocr_engine import OcrEngine  # noqa: E402
from src.ass_pipeline import ycc2rgb  # noqa: E402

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
    return w, h, pix, pal


def render_project(pix, pal):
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
        return None
    vals = lum[mask]
    lo, hi = float(vals.min()), float(vals.max())
    out = np.full((h, w), 255, dtype=np.uint8)
    if hi - lo < 1.0:
        out[mask] = 0
        return out
    norm = (vals - lo) / (hi - lo) * 255.0
    if float(vals.mean()) > 128.0:
        norm = 255.0 - norm
    out[mask] = norm.astype(np.uint8)
    return out


def render_alpha_bg(pix, pal, bg):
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


def pad(img, margin=48):
    h, w = img.shape
    out = np.full((h + 2 * margin, w + 2 * margin), 255, dtype=np.uint8)
    out[margin:margin + h, margin:margin + w] = img
    return out


def upscale(img, f):
    im = Image.fromarray(img)
    im = im.resize((im.width * f, im.height * f), Image.LANCZOS)
    return np.array(im)


def boxes_info(lines):
    if not lines:
        return "无框"
    hs = []
    for _t, _s, box in lines:
        try:
            ys = [p[1] for p in box]
            hs.append(max(ys) - min(ys))
        except Exception:
            pass
    return f"{len(lines)}框 高{hs}"


def main():
    ocr = OcrEngine(log=lambda *a: None, lang="korean")
    SAMPLE_T = [399.0, 1212.0, 2405.0, 3614.0, 5400.0, 6999.0]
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
        w, h, pix, pal = got
        print("=" * 90)
        print(f"### t={ds['pts']/90000:.2f}s  {w}x{h}")
        strategies = {
            "A 项目现状": pad(render_project(pix, pal)),
            "B alpha@白": pad(render_alpha_bg(pix, pal, 255)),
            "C alpha@黑": pad(render_alpha_bg(pix, pal, 0)),
            "D 项目+2x": upscale(pad(render_project(pix, pal)), 2),
            "E alpha白+2x": upscale(pad(render_alpha_bg(pix, pal, 255)), 2),
        }
        for name, img in strategies.items():
            if img is None:
                print(f"  [{name}] 渲染为空")
                continue
            text, score = ocr.recognize(img, "korean")
            text1 = (text or "").replace("\n", " / ")[:70]
            print(f"  [{name}] score={score:.2f} | {text1}")
        # det 框详情 (现状策略)
        lines, _ = ocr.recognize_lines(strategies["A 项目现状"], "korean")
        print(f"  [det诊断-现状] {boxes_info(lines)}")
    ocr.close()


if __name__ == "__main__":
    main()