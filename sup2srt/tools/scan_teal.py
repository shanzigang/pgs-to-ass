"""全文件扫描: 找出含青色(32,96,96)成分的片段 + 底部字幕候选。
用于把 sup.png/ass.png 截图定位到真实时间戳。
截图线索: 青色三行字幕 x中心~421, 行距~52, 总bbox约 x[82,759] w~680 h~145;
底部字幕 x中心~960, 宽~538。
"""
from collections import Counter

import numpy as np

from src.sup_parser import parse_sup_file
from src.track_builder import build_tracks
from src.ass_pipeline import _PixelCache, build_palette_snaps, ycc2rgb

SUP = (r"C:\Users\user\Documents\Strata\Workspace"
       r"\The.Yellow.Sea.DC.2010.1080p.BluRay.x264.DTS-WiKi.sup")


def fmt_ms(t):
    return (f"{t // 3600000:02d}:{(t // 60000) % 60:02d}:"
            f"{(t // 1000) % 60:02d}.{t % 1000:03d}")


def is_tealish(q):
    r, g, b = q
    return r < 80 and 64 <= g < 176 and 64 <= b < 176 and abs(g - b) <= 40


def main():
    dss = parse_sup_file(SUP)
    snaps = build_palette_snaps(dss)
    cache = _PixelCache()
    tracks, defs = build_tracks(dss)

    print(f"轨道数={len(tracks)}")
    for track in tracks:
        for seg in track.segments:
            # 代表帧 = alpha 加权最大帧
            rep_pix = rep_pal = None
            rep_a = -1.0
            for dsi, defn in seg.frames:
                pix = cache.get(defn)
                if pix is None:
                    continue
                flat = pix[pix != 0]
                if flat.size == 0:
                    continue
                pal = snaps[dsi] if dsi < len(snaps) else {}
                vals, cnts = np.unique(flat, return_counts=True)
                a_sum = w_sum = 0
                for idx, c in zip(vals, cnts):
                    e = pal.get(int(idx))
                    if e is None:
                        continue
                    a_sum += int(c) * (e[3] if len(e) > 3 else 255)
                    w_sum += int(c)
                if w_sum and a_sum / w_sum > rep_a:
                    rep_a = a_sum / w_sum
                    rep_pix, rep_pal = pix, pal
            if rep_pix is None:
                continue
            flat = rep_pix[rep_pix != 0]
            vals, cnts = np.unique(flat, return_counts=True)
            merged = Counter()
            for idx, c in zip(vals, cnts):
                e = rep_pal.get(int(idx))
                if e is None:
                    continue
                rgb = ycc2rgb(e[0], e[1], e[2])
                q = (rgb[0] // 32 * 32, rgb[1] // 32 * 32, rgb[2] // 32 * 32)
                merged[q] += int(c)
            total = int(cnts.sum())
            teal_n = sum(c for q, c in merged.items() if is_tealish(q))
            w, h = track.width, track.height
            xc = seg.x + w // 2
            # 青色占比>10% 且 不是底部纯字幕 → 候选说明卡
            if teal_n > 0.10 * total and seg.y < 800:
                top = merged.most_common(3)
                tops = " ".join(f"{q}:{c/total*100:.0f}%" for q, c in top)
                print(f"[TEAL] obj{track.obj_id} {fmt_ms(seg.start_ms)}->"
                      f"{fmt_ms(seg.end_ms)} xy=({seg.x},{seg.y}) "
                      f"wh=({w},{h}) xc={xc} 青色={teal_n/total*100:.0f}%"
                      f"  {tops}")


if __name__ == "__main__":
    main()