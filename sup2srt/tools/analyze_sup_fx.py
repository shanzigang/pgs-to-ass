# -*- coding: utf-8 -*-
"""黄海 .sup 特效盘点 (只读分析, 不改任何代码)。

统计: 显示集/段类型分布, 每 PCS 对象数, 位置分布 (是否底部居中),
调色板颜色/alpha 使用, 对象尺寸, 轨道 (object_id 生存期) 数量与最大同屏数。
另渲染代表性帧到 tools\fx_*.png 供人工查看。
"""
import os
import sys
from collections import Counter

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)

from src.sup_parser import (parse_sup_file, decode_rle, HEADER_SIZE,
                            SEG_PDS, SEG_ODS, SEG_PCS, SEG_WDS, SEG_END)

SUP = r"C:\Users\user\Documents\Strata\Workspace\The.Yellow.Sea.DC.2010.1080p.BluRay.x264.DTS-WiKi.sup"
OUTDIR = os.path.join(ROOT, "tools")


def ycc2rgb(y, cr, cb):
    r = y + 1.402 * (cr - 128)
    g = y - 0.344136 * (cb - 128) - 0.714136 * (cr - 128)
    b = y + 1.772 * (cb - 128)
    return (max(0, min(255, round(r))),
            max(0, min(255, round(g))),
            max(0, min(255, round(b))))


def scan_segments(raw):
    """原始字节流段类型计数 (含被解析器跳过的 WDS)。"""
    cnt = Counter()
    off = 0
    n = len(raw)
    while off + HEADER_SIZE <= n:
        if raw[off:off + 2] != b"PG":
            break
        size = int.from_bytes(raw[off + 11:off + 13], "big")
        cnt[raw[off + 10]] += 1
        off += HEADER_SIZE + size
    return cnt


def render_ds(ds, pals, w, h):
    """把一个显示集合成到全帧 RGB (含 alpha), 返回 PIL Image 或 None。"""
    from PIL import Image
    canvas = Image.new("RGBA", (w, h), (0, 0, 0, 0))
    placed = 0
    if ds.pcs is None:
        return None
    for o in ds.pcs.objects:
        ods = None
        for cand in ds.objects:
            if cand.object_id == o.object_id:
                ods = cand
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
            x = i % ods.width
            y = i // ods.width
            px[x, y] = ycc2rgb(Y, Cr, Cb) + (A,)
        canvas.alpha_composite(img, (o.x, o.y))
        placed += 1
    if placed == 0:
        return None
    # 叠到深灰背景上便于查看
    bg = Image.new("RGBA", (w, h), (40, 40, 60, 255))
    bg.alpha_composite(canvas)
    return bg.convert("RGB")


def main():
    raw = open(SUP, "rb").read()
    print(f"文件大小: {len(raw):,} 字节")
    seg_cnt = scan_segments(raw)
    names = {SEG_PDS: "PDS", SEG_ODS: "ODS", SEG_PCS: "PCS",
             SEG_WDS: "WDS", SEG_END: "END"}
    print("段类型分布:", {names.get(k, hex(k)): v for k, v in seg_cnt.most_common()})

    ds_list = parse_sup_file(SUP)
    print(f"显示集总数: {len(ds_list)}")

    fw = Counter((ds.pcs.width, ds.pcs.height) for ds in ds_list if ds.pcs)
    print(f"帧尺寸 (PCS): {dict(fw.most_common(3))}")
    fw, fh = fw.most_common(1)[0][0]

    objs_per_pcs = Counter()
    pos_counter = Counter()
    obj_sizes = Counter()
    pal_entries = 0
    alpha_partial = 0
    non_gray = 0
    for ds in ds_list:
        if ds.pcs is not None:
            objs_per_pcs[len(ds.pcs.objects)] += 1
            for o in ds.pcs.objects:
                pos_counter[(o.x, o.y)] += 1
        for ods in ds.objects:
            obj_sizes[(ods.width, ods.height)] += 1
        for pds in ds.palettes:
            for (Y, Cr, Cb, A) in pds.entries.values():
                pal_entries += 1
                if A < 255:
                    alpha_partial += 1
                if (Cr, Cb) != (128, 128):
                    non_gray += 1

    print(f"每 PCS 对象数分布: {dict(sorted(objs_per_pcs.items()))}")
    print(f"调色板条目总数: {pal_entries:,}  其中 alpha<255: {alpha_partial:,} "
          f"({100.0 * alpha_partial / max(pal_entries, 1):.1f}%)  非灰(Cr,Cb≠128): {non_gray:,}")

    # 位置分析
    print(f"不同 (x,y) 位置数: {len(pos_counter)}")
    bottom = [(p, c) for p, c in pos_counter.most_common() if p[1] >= 0.60 * fh]
    top = [(p, c) for p, c in pos_counter.most_common() if p[1] < 0.60 * fh]
    print(f"底部区域 (y>=0.6H) 位置数: {len(bottom)}, 出现次数合计 {sum(c for _, c in bottom):,}")
    print(f"非底部 (y<0.6H) 位置数: {len(top)}, 出现次数合计 {sum(c for _, c in top):,}")
    print("非底部位置 TOP10 (x, y, 次数):")
    for (x, y), c in top[:10]:
        print(f"  ({x},{y}) x{c}")
    print("全部位置 TOP10:")
    for (x, y), c in pos_counter.most_common(10):
        print(f"  ({x},{y}) x{c}")

    # 对象尺寸
    print(f"不同对象尺寸数: {len(obj_sizes)}")
    print("最大 10 个尺寸 (w,h,次数):")
    for (w, h), c in obj_sizes.most_common(10):
        print(f"  {w}x{h} x{c}")
    tall = [(s, c) for s, c in obj_sizes.items() if s[1] >= 110]
    print(f"高度>=110 的对象尺寸数: {len(tall)} (可能是实心底块/图形)")

    # 轨道模拟: object_id 生存期 -> 轨道数 / 最大同屏
    defs_md5 = {}
    import hashlib
    active = set()
    max_conc = 0
    tracks = 0
    for ds in ds_list:
        for ods in ds.objects:
            if ods.is_first:
                defs_md5[ods.object_id] = hashlib.md5(bytes(ods.rle)).hexdigest()
        if ds.pcs is None:
            continue
        listed = {o.object_id for o in ds.pcs.objects}
        for oid in list(active):
            if oid not in listed:
                active.discard(oid)
        for oid in listed:
            if oid not in active:
                active.add(oid)
                tracks += 1
        max_conc = max(max_conc, len(active))
    print(f"轨道数 (object_id 生存期): {tracks}, 最大同屏对象数: {max_conc}")
    overlap_ds = sum(1 for ds in ds_list if ds.pcs and len(ds.pcs.objects) >= 2)
    print(f"同屏 >=2 对象的显示集: {overlap_ds}")

    # ---- 渲染代表性帧 ----
    pals = {}
    picks = {}

    def note(tag, ds):
        if tag not in picks:
            picks[tag] = ds

    for i, ds in enumerate(ds_list):
        if ds.pcs is None:
            continue
        note("first", ds)
        if i == len(ds_list) // 2:
            note("mid", ds)
        n_obj = len(ds.pcs.objects)
        if n_obj >= 2:
            note("multi2", ds)
        for o in ds.pcs.objects:
            if o.y < 0.4 * fh:
                note("poshigh", ds)
            if o.y < 0.6 * fh and o.x > 0.15 * fw:
                note("posside", ds)
        for pds in ds.palettes:
            if any(A < 255 for (_, _, _, A) in pds.entries.values()):
                note("alpha", ds)
        if ds.objects and max(ods.height for ods in ds.objects) >= 150:
            note("tall", ds)

    for tag, ds in sorted(picks.items()):
        # 累积该 ds 之前的调色板
        for j in range(len(ds_list)):
            for pds in ds_list[j].palettes:
                pals.setdefault(pds.palette_id, {}).update(pds.entries)
            if ds_list[j] is ds:
                break
        img = render_ds(ds, pals, fw, fh)
        if img is None:
            continue
        p = os.path.join(OUTDIR, f"fx_{tag}.png")
        img.save(p)
        t = ds.pts // 90 / 1000.0
        objs = [(o.object_id, o.x, o.y) for o in ds.pcs.objects] if ds.pcs else []
        print(f"已渲染 {tag}: t={t:.1f}s 对象={objs} -> {p}")


if __name__ == "__main__":
    main()