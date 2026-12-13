# -*- coding: utf-8 -*-
"""黄海 .sup 特效分类盘点 (第二轮): 按类别挑选"完全可见"的代表帧渲染 + 统计。

类别:
  box   实心底块 (主色覆盖>=60% 且对象高>=100)
  color 彩色文字 (主色非灰, Cr/Cb 偏离 128)
  pos   非底部位置 (y < 0.6H) 的可见对象
  fade  同屏 2 对象 (重叠证据)
"""
import os
import sys
from collections import Counter

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)

from src.sup_parser import parse_sup_file, decode_rle

SUP = r"C:\Users\user\Documents\Strata\Workspace\The.Yellow.Sea.DC.2010.1080p.BluRay.x264.DTS-WiKi.sup"
OUTDIR = os.path.join(ROOT, "tools")
FW, FH = 1920, 1080


def ycc2rgb(y, cr, cb):
    r = y + 1.402 * (cr - 128)
    g = y - 0.344136 * (cb - 128) - 0.714136 * (cr - 128)
    b = y + 1.772 * (cb - 128)
    return (max(0, min(255, round(r))),
            max(0, min(255, round(g))),
            max(0, min(255, round(b))))


def render_ds(ds, pals):
    from PIL import Image
    canvas = Image.new("RGBA", (FW, FH), (0, 0, 0, 0))
    placed = 0
    for o in ds.pcs.objects:
        ods = next((c for c in ds.objects if c.object_id == o.object_id), None)
        if ods is None or ods.width <= 0:
            continue
        pix = decode_rle(ods.rle, ods.width, ods.height)
        img = Image.new("RGBA", (ods.width, ods.height))
        px = img.load()
        pal = pals.get(ds.pcs.palette_id, {})
        for i, idx in enumerate(pix):
            e = pal.get(idx)
            if e is None:
                continue
            Y, Cr, Cb, A = e
            px[i % ods.width, i // ods.width] = ycc2rgb(Y, Cr, Cb) + (A,)
        canvas.alpha_composite(img, (o.x, o.y))
        placed += 1
    if placed == 0:
        return None
    bg = Image.new("RGBA", (FW, FH), (40, 40, 60, 255))
    bg.alpha_composite(canvas)
    return bg.convert("RGB")


def main():
    ds_list = parse_sup_file(SUP)

    # 累积调色板快照 (每个 ds 时刻的状态, 存引用; 用新 dict 避免就地修改污染)
    pals = {}
    snaps = []
    for ds in ds_list:
        for pds in ds.palettes:
            pals[pds.palette_id] = {**pals.get(pds.palette_id, {}), **pds.entries}
        snaps.append(dict(pals.get(ds.pcs.palette_id, {})) if ds.pcs else {})

    # 逐对象实例分类 (只统计可见帧: 用到的调色板项平均 alpha > 64)
    stats = Counter()
    picks = {}   # tag -> (ds_index, obj_id)

    def obj_visible_info(ds, o, pal):
        ods = next((c for c in ds.objects if c.object_id == o.object_id), None)
        if ods is None or ods.width <= 0:
            return None
        pix = decode_rle(ods.rle, ods.width, ods.height)
        cnt = Counter(pix)
        nz = sum(c for i, c in cnt.items() if i != 0)
        if nz == 0:
            return None
        a_sum = 0
        w_sum = 0
        for i, c in cnt.items():
            e = pal.get(i)
            if e is None:
                continue
            a_sum += c * (e[3] if len(e) > 3 else 255)
            w_sum += c
        mean_a = a_sum / w_sum if w_sum else 0
        if mean_a <= 64:
            return None
        top_idx, top_c = max(((i, c) for i, c in cnt.items() if i != 0),
                             key=lambda t: t[1])
        e = pal.get(top_idx)
        cover = top_c / nz
        rgb = ycc2rgb(*e[:3]) if e else (0, 0, 0)
        return {"w": ods.width, "h": ods.height, "cover": cover,
                "rgb": rgb, "mean_a": mean_a, "n_obj": len(ds.pcs.objects)}

    for di, ds in enumerate(ds_list):
        if ds.pcs is None or not ds.pcs.objects:
            continue
        pal = snaps[di]
        for o in ds.pcs.objects:
            info = obj_visible_info(ds, o, pal)
            if info is None:
                continue
            stats["visible"] += 1
            is_box = info["cover"] >= 0.60 and info["h"] >= 100
            is_color = (abs(info["rgb"][0] - info["rgb"][2]) > 30 or
                        abs(info["rgb"][1] - info["rgb"][2]) > 30 or
                        abs(info["rgb"][0] - info["rgb"][1]) > 30)
            if is_box:
                stats["box"] += 1
                picks.setdefault("box", (di, o.object_id))
            if is_color:
                stats["color"] += 1
                picks.setdefault("color", (di, o.object_id))
            if o.y < 0.6 * FH:
                stats["pos"] += 1
                picks.setdefault("pos", (di, o.object_id))
            if info["n_obj"] >= 2:
                stats["multi"] += 1
                picks.setdefault("multi", (di, o.object_id))
            # 底部普通字幕参考
            picks.setdefault("plain", (di, o.object_id))

    print(f"可见对象实例统计: {dict(stats)}")
    print(f"  -> 实心底块(主色覆盖>=60%且高>=100): {stats['box']}")
    print(f"  -> 彩色文字: {stats['color']}")
    print(f"  -> 非底部位置: {stats['pos']}")
    print(f"  -> 同屏多对象: {stats['multi']}")

    # 渲染代表帧
    rendered = 0
    for tag, (di, oid) in picks.items():
        ds = ds_list[di]
        img = render_ds(ds, _build_pals_upto(ds_list, di))
        if img is None:
            continue
        p = os.path.join(OUTDIR, f"fx2_{tag}.png")
        img.save(p)
        o = next(x for x in ds.pcs.objects if x.object_id == oid)
        t = ds.pts // 90 / 1000.0
        print(f"已渲染 {tag}: t={t:.1f}s obj=({o.object_id}) pos=({o.x},{o.y}) -> {p}")
        rendered += 1
    print(f"共渲染 {rendered} 帧")


def _build_pals_upto(ds_list, di):
    pals = {}
    for j in range(di + 1):
        for pds in ds_list[j].palettes:
            pals.setdefault(pds.palette_id, {}).update(pds.entries)
    return pals


if __name__ == "__main__":
    main()