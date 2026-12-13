# -*- coding: utf-8 -*-
"""单元测试: _detect_two_band 在 obj17 (t=3597750) 上的检测结果。

不依赖 OCR (纯像素), 快速验证双层卡检测 + 条带/面板几何 + 文字色/中心。
"""
import os
import sys

import numpy as np

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
WS = os.path.dirname(ROOT)
SUP = os.path.join(WS, "The.Yellow.Sea.DC.2010.1080p.BluRay.x264.DTS-WiKi.sup")

from src.sup_parser import parse_sup_file
from src.track_builder import build_tracks
from src.ass_pipeline import (_PixelCache, build_palette_snaps,
                              analyze_segment, _detect_two_band)

T_MS = 3597750


def main():
    ds_list = parse_sup_file(SUP)
    snaps = build_palette_snaps(ds_list)
    cache = _PixelCache()
    tracks, defs = build_tracks(ds_list)
    found = 0
    for track in tracks:
        for seg in track.segments:
            end = seg.end_ms if seg.end_ms is not None else 10 ** 12
            if not (seg.start_ms <= T_MS < end):
                continue
            info = analyze_segment(track, seg, cache, snaps, ds_list)
            if info is None:
                continue
            _, vis_h = (seg.crop[3], seg.crop[2]) if seg.crop else (0, 0)
            tb = _detect_two_band(info)
            tag = "obj?"
            print(f"=== track obj_id={getattr(track,'obj_id','?')} "
                  f"seg=({seg.x},{seg.y}) [{seg.start_ms}..{end}] ===")
            print(f"  text_rgb={info['text_rgb']} box_rgb={info['box_rgb']} "
                  f"box_alpha={info['box_alpha']:.0f}")
            if tb is None:
                print("  _detect_two_band -> None")
            else:
                found += 1
                print("  _detect_two_band -> OK")
                print(f"    strip_rect={tb['strip_rect']} "
                      f"rgb={tb['strip_rgb']} alpha={tb['strip_alpha']:.0f}")
                print(f"    panel_rect={tb['panel_rect']} "
                      f"rgb={tb['panel_rgb']} alpha={tb['panel_alpha']:.0f}")
                print(f"    dark_rgb={tb['dark_rgb']}  dark_c={tb['dark_c']}")
                print(f"    bright_rgb={tb['bright_rgb']}  "
                      f"bright_c={tb['bright_c']}")
                print(f"    boundary_y={tb['boundary_y']}")
                # 期望 (来自 obj17_geom.py): 条带 y=0..75, 面板 y=76..212,
                # 暗字 y=13..57, 亮字 y=90..132 & 149..191
                sr, pr = tb["strip_rect"], tb["panel_rect"]
                ok = True
                if not (sr[1] <= 5 and sr[3] >= 60 and sr[3] <= 90):
                    ok = False; print("    [WARN] strip y 范围异常")
                if not (pr[1] >= 60 and pr[3] >= 180):
                    ok = False; print("    [WARN] panel y 范围异常")
                dc = tb["dark_c"][1]
                if not (5 <= dc <= 65):
                    ok = False; print("    [WARN] dark_c.y 异常")
                bc = tb["bright_c"][1]
                if not (80 <= bc <= 200):
                    ok = False; print("    [WARN] bright_c.y 异常")
                print(f"    => 几何校验 {'PASS' if ok else 'FAIL'}")
    if not found:
        print("\n[!] 未检测到任何双层卡 (obj17 应至少命中 1 次)")


if __name__ == "__main__":
    main()