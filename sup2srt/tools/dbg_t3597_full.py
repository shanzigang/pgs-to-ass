"""完整转储 obj16/obj17 的所有颜色 (含 alpha 与 bbox), 判定 alpha 约定与面板结构。"""
import sys
from collections import Counter

import numpy as np

from src.sup_parser import parse_sup_file
from src.track_builder import build_tracks
from src.ass_pipeline import (_PixelCache, build_palette_snaps, ycc2rgb,
                              _visible_rect)

SUP = (r"C:\Users\user\Documents\Strata\Workspace"
       r"\The.Yellow.Sea.DC.2010.1080p.BluRay.x264.DTS-WiKi.sup")
T = 3597750


def main():
    dss = parse_sup_file(SUP)
    snaps = build_palette_snaps(dss)
    cache = _PixelCache()
    tracks, defs = build_tracks(dss)

    for track in tracks:
        for seg in track.segments:
            if not (seg.start_ms <= T < seg.end_ms):
                continue
            # 取第一帧即可 (obj17 frames=1)
            dsi, defn = seg.frames[0]
            pix = cache.get(defn)
            if pix is None:
                continue
            pal = snaps[dsi] if dsi < len(snaps) else {}
            H, W = pix.shape
            flat = pix[pix != 0]
            if flat.size == 0:
                continue
            print(f"\n=== obj{track.obj_id} xy=({seg.x},{seg.y}) {W}x{H} "
                  f"帧数={len(seg.frames)} 墨水={flat.size} ===")
            # 逐调色板条目统计 (不量化, 精确颜色)
            vals, cnts = np.unique(flat, return_counts=True)
            rows = []
            for idx, c in zip(vals, cnts):
                e = pal.get(int(idx))
                if e is None:
                    continue
                rgb = ycc2rgb(e[0], e[1], e[2])
                a = e[3] if len(e) > 3 else 255
                m = pix == idx
                ys, xs = np.where(m)
                bb = f"y[{ys.min()},{ys.max()}]x[{xs.min()},{xs.max()}]"
                rows.append((int(c), rgb, int(a), bb))
            rows.sort(reverse=True)
            for c, rgb, a, bb in rows[:16]:
                print(f"  rgb=({rgb[0]:3d},{rgb[1]:3d},{rgb[2]:3d}) "
                      f"a={a:3d} n={c:6d} ({c/flat.size*100:5.1f}%) {bb}")
            print(f"  ... 共 {len(rows)} 种颜色, 总像素 {flat.size}")


if __name__ == "__main__":
    sys.path.insert(0, ".")
    main()