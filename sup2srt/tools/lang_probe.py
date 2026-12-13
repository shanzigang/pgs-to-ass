# -*- coding: utf-8 -*-
"""判定 .sup 真实语言: 对 t=57.75 的活动对象分别用 zh / korean 模型 OCR。"""
import os
import sys
import traceback

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
WS = os.path.dirname(ROOT)
SUP = os.path.join(WS, "The.Yellow.Sea.DC.2010.1080p.BluRay.x264.DTS-WiKi.sup")

from src.sup_parser import parse_sup_file
from src.track_builder import build_tracks
from src.ass_pipeline import (_PixelCache, build_palette_snaps,
                              analyze_segment, render_segment_gray)
from src.ocr_engine import OcrEngine

T_MS = 3597750  # 00:59:57.750


def main():
    ds_list = parse_sup_file(SUP)
    snaps = build_palette_snaps(ds_list)
    cache = _PixelCache()
    tracks, defs = build_tracks(ds_list)
    ocr = OcrEngine(log=lambda *a, **k: None, lang="zh")
    n_match = 0
    for track in tracks:
        for seg in track.segments:
            end = seg.end_ms if seg.end_ms is not None else 10 ** 12
            if not (seg.start_ms <= T_MS < end):
                continue
            n_match += 1
            try:
                info = analyze_segment(track, seg, cache, snaps, ds_list)
                if info is None:
                    continue
                img = render_segment_gray(track, seg, info["rep_pix"],
                                          info["rep_pal"])
                if img is None:
                    continue
                oid = getattr(track, "obj_id", "?")
                print(f"\n=== obj{oid} @({seg.x},{seg.y}) gray={img.shape[1]}x{img.shape[0]}"
                      f" text_rgb={info['text_rgb']} box_rgb={info['box_rgb']} ===")
                for lang in ("zh", "korean"):
                    lines, score = ocr.recognize_lines(img, lang=lang)
                    text = " ⏎ ".join(t for t, _, _ in lines)
                    print(f"  [{lang:6s}] score={score:.2f}: {text}")
            except Exception:
                traceback.print_exc()
    print(f"\n[diag] tracks={len(tracks)} 匹配 t={T_MS}ms 的片段数={n_match}")
    ocr.close()


if __name__ == "__main__":
    main()