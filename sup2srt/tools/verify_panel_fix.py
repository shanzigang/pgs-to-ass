"""验证"低覆盖率面板检测"扩展: 把 _plate_inside 兜底也用于 cover<BOX_COVER
的片段。确认 (a) obj17 被正确识别为 box=青面板/text=亮字; (b) 全文件扫描
新增 box 的片段数量与样例, 评估误伤风险。只读分析, 不改管线。"""
import sys
from collections import Counter

import numpy as np

from src.sup_parser import parse_sup_file
from src.track_builder import build_tracks
from src.ass_pipeline import (_PixelCache, build_palette_snaps, ycc2rgb,
                              _visible_rect, _plate_inside, _rgb_dist, _lum,
                              BOX_COVER, BOX_MIN_H)

SUP = (r"C:\Users\user\Documents\Strata\Workspace"
       r"\The.Yellow.Sea.DC.2010.1080p.BluRay.x264.DTS-WiKi.sup")
T = 3597750


def cluster(rep_pix, rep_pal):
    """复现 analyze_segment 的颜色聚类, 返回 (ranked, total, aw, merged)。"""
    flat = rep_pix[rep_pix != 0]
    vals, cnts = np.unique(flat, return_counts=True)
    total = int(cnts.sum())
    merged: Counter = Counter()
    aw: Counter = Counter()
    for idx, c in zip(vals, cnts):
        e = rep_pal.get(int(idx))
        if e is None:
            continue
        rgb = ycc2rgb(e[0], e[1], e[2])
        q = (rgb[0] // 8 * 8, rgb[1] // 8 * 8, rgb[2] // 8 * 8)
        merged[q] += int(c)
        aw[q] += int(c) * (e[3] if len(e) > 3 else 255)
    return merged.most_common(), total, aw, merged


def fill_of(rep_pix, rep_pal, q):
    """量化 bin q 区域的填充率 (像素数 / 包围盒面积)。"""
    ids = []
    for idx, e in rep_pal.items():
        rgb = ycc2rgb(e[0], e[1], e[2])
        if (rgb[0] // 8 * 8, rgb[1] // 8 * 8, rgb[2] // 8 * 8) == q:
            ids.append(idx)
    if not ids:
        return 0.0
    m = np.isin(rep_pix, ids)
    ys, xs = np.where(m)
    if xs.size == 0:
        return 0.0
    return float(m.sum()) / ((xs.max() - xs.min() + 1) * (ys.max() - ys.min() + 1))


def propose(ranked, total, rep_pix, rep_pal, vis_h):
    """提议的新判定: 返回 (box_rgb, text_rgb, 路径说明)。"""
    top_rgb, top_c = ranked[0]
    cover = top_c / max(1, total)
    if vis_h < BOX_MIN_H:
        return None, top_rgb, "vis_h 太小"
    # 高覆盖率: 现有逻辑
    if cover >= BOX_COVER:
        for q, c in ranked[1:]:
            if c >= 0.08 * total and _rgb_dist(q, top_rgb) > 60:
                return top_rgb, q, "cover>=60% 次色8%"
        for q, c in ranked[1:]:
            if c < 0.04 * total or _rgb_dist(q, top_rgb) <= 60:
                continue
            if _plate_inside(rep_pix, rep_pal, top_rgb, q):
                return top_rgb, q, "cover>=60% plate兜底"
        return None, top_rgb, "cover>=60% 但未找到文字色"
    # 低覆盖率: 新增 plate 兜底 (面板检测, min_fill=0.60)
    if cover >= 0.15:
        for q, c in ranked[1:]:
            if c < 0.04 * total or _rgb_dist(q, top_rgb) <= 60:
                continue
            if _plate_inside(rep_pix, rep_pal, top_rgb, q, min_fill=0.60):
                return top_rgb, q, "低cover plate兜底(新增)"
    return None, top_rgb, "普通文字"


def main():
    dss = parse_sup_file(SUP)
    snaps = build_palette_snaps(dss)
    cache = _PixelCache()
    tracks, defs = build_tracks(dss)

    print("=== obj16/obj17 @ t=57.75 详细 ===")
    new_box_count = 0
    samples = []
    for track in tracks:
        for seg in track.segments:
            dsi, defn = seg.frames[0]
            pix = cache.get(defn)
            if pix is None:
                continue
            pal = snaps[dsi] if dsi < len(snaps) else {}
            flat = pix[pix != 0]
            if flat.size == 0:
                continue
            ranked, total, aw, merged = cluster(pix, pal)
            if not ranked:
                continue
            _, vis_h = _visible_rect(track, seg)
            top_rgb, top_c = ranked[0]
            cover = top_c / max(1, total)
            box, text, path = propose(ranked, total, pix, pal, vis_h)

            if seg.start_ms <= T < seg.end_ms:
                print(f"\n  obj{track.obj_id} ({seg.x},{seg.y}) "
                      f"{pix.shape[1]}x{pix.shape[0]} cover={cover*100:.1f}% "
                      f"top={top_rgb} 路径={path}")
                print(f"    -> box_rgb={box} text_rgb={text}")
                for q, c in ranked[:5]:
                    print(f"       bin {q} {c/total*100:5.1f}% "
                          f"fill={fill_of(pix, pal, q):.2f} "
                          f"lum={_lum(q):.0f}")

            if path == "低cover plate兜底(新增)":
                new_box_count += 1
                if len(samples) < 40:
                    samples.append((track.obj_id, seg.start_ms, top_rgb,
                                    box, text, cover,
                                    fill_of(pix, pal, top_rgb),
                                    [f"{q}:{c/total*100:.0f}%"
                                     for q, c in ranked[:4]]))

    print(f"\n=== 全文件: 新增'低cover面板'片段 {new_box_count} 个 ===")
    for oid, t, top, box, text, cover, fill, bins in samples:
        print(f"  obj{oid} t={t/1000:7.1f}s cover={cover*100:4.1f}% "
              f"topfill={fill:.2f} top={top} -> text={text} | {bins}")


if __name__ == "__main__":
    sys.path.insert(0, ".")
    main()