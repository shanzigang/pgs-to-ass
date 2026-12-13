"""聚焦诊断 obj17: teal/bright/dark 各 bin 的精确 bbox + fill, 以及
_plate_inside(teal, X) 在不同 min_fill 下的结果。确定低覆盖率面板路径的
合适阈值, 兼顾捕获 obj17 与不误伤普通文字。"""
import sys
from collections import Counter

import numpy as np

from src.sup_parser import parse_sup_file
from src.track_builder import build_tracks
from src.ass_pipeline import (_PixelCache, build_palette_snaps, ycc2rgb,
                              _plate_inside, _rgb_dist)

SUP = (r"C:\Users\user\Documents\Strata\Workspace"
       r"\The.Yellow.Sea.DC.2010.1080p.BluRay.x264.DTS-WiKi.sup")
T = 3597750


def bin_info(pix, pal, q):
    ids = [idx for idx, e in pal.items()
           if (lambda r: (r[0] // 8 * 8, r[1] // 8 * 8, r[2] // 8 * 8))(
               ycc2rgb(e[0], e[1], e[2])) == q]
    if not ids:
        return None
    m = np.isin(pix, ids)
    ys, xs = np.where(m)
    area = (int(xs.max()) - int(xs.min()) + 1) * (int(ys.max()) - int(ys.min()) + 1)
    return {
        "n": int(m.sum()),
        "bbox": (int(ys.min()), int(ys.max()), int(xs.min()), int(xs.max())),
        "fill": float(m.sum()) / area,
    }


def sides_report(pix, pal, top_q, sec_q, margin=8):
    """复现 _plate_inside 的 sides 计数, 返回明细。"""
    def ids_of(q):
        return [idx for idx, e in pal.items()
                if (lambda r: (r[0] // 8 * 8, r[1] // 8 * 8, r[2] // 8 * 8))(
                    ycc2rgb(e[0], e[1], e[2])) == q]
    top = np.isin(pix, ids_of(top_q))
    sec = np.isin(pix, ids_of(sec_q))
    ys, xs = np.where(top)
    ys2, xs2 = np.where(sec)
    t_bb = (ys.min(), ys.max(), xs.min(), xs.max())
    s_bb = (ys2.min(), ys2.max(), xs2.min(), xs2.max())
    det = {}
    det["left"] = bool(t_bb[2] <= s_bb[2] - margin)
    det["right"] = bool(t_bb[3] >= s_bb[3] + margin)
    det["top"] = bool(t_bb[0] <= s_bb[0] - margin)
    det["bottom"] = bool(t_bb[1] >= s_bb[1] + margin)
    det["n_sides"] = sum(det.values())
    return t_bb, s_bb, det


def main():
    dss = parse_sup_file(SUP)
    snaps = build_palette_snaps(dss)
    cache = _PixelCache()
    tracks, defs = build_tracks(dss)

    for track in tracks:
        for seg in track.segments:
            if not (seg.start_ms <= T < seg.end_ms):
                continue
            if track.obj_id != 17:
                continue
            dsi, defn = seg.frames[0]
            pix = cache.get(defn)
            pal = snaps[dsi] if dsi < len(snaps) else {}
            teal = (32, 96, 96)
            strip = (192, 208, 216)
            bright = (200, 216, 232)
            dark = (16, 16, 24)
            for name, q in [("teal", teal), ("strip", strip),
                            ("bright", bright), ("dark", dark)]:
                info = bin_info(pix, pal, q)
                if info:
                    y0, y1, x0, x1 = info["bbox"]
                    print(f"{name:7s} {q} n={info['n']:6d} "
                          f"fill={info['fill']:.4f} "
                          f"y[{y0},{y1}]x[{x0},{x1}]")
            print()
            for sec_name, sec_q in [("strip", strip), ("bright", bright),
                                    ("dark", dark)]:
                t_bb, s_bb, det = sides_report(pix, pal, teal, sec_q)
                print(f"_plate_inside(teal, {sec_name}): "
                      f"top_bbox y[{t_bb[0]},{t_bb[1]}]x[{t_bb[2]},{t_bb[3]}] "
                      f"sec_bbox y[{s_bb[0]},{s_bb[1]}]x[{s_bb[2]},{s_bb[3]}]")
                print(f"    sides: {det}  "
                      f"-> min_fill=0.70:{_plate_inside(pix,pal,teal,sec_q,0.70)} "
                      f"0.65:{_plate_inside(pix,pal,teal,sec_q,0.65)} "
                      f"0.60:{_plate_inside(pix,pal,teal,sec_q,0.60)} "
                      f"0.55:{_plate_inside(pix,pal,teal,sec_q,0.55)}")


if __name__ == "__main__":
    sys.path.insert(0, ".")
    main()