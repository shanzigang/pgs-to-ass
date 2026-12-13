"""ASS 管线结构测试 (不跑 OCR): 验证 analyze_segment 的淡变/颜色/代表帧逻辑。"""
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from collections import Counter
from src.sup_parser import parse_sup_file
from src.track_builder import build_tracks
from src.ass_pipeline import (build_palette_snaps, _PixelCache, analyze_segment,
                              render_segment_gray, _visible_rect)

SUP = r"C:\Users\user\Documents\Strata\Workspace\The.Yellow.Sea.DC.2010.1080p.BluRay.x264.DTS-WiKi.sup"
ds_list = parse_sup_file(SUP)
tracks, defs = build_tracks(ds_list)
snaps = build_palette_snaps(ds_list)
cache = _PixelCache()

stats = Counter()
fade_examples = []
box_examples = []
render_fail = 0
analyze_none = 0
for track in tracks:
    for seg in track.segments:
        info = analyze_segment(track, seg, cache, snaps, ds_list)
        if info is None:
            analyze_none += 1
            stats["analyze_none"] += 1
            continue
        stats["analyzed"] += 1
        if info["fade"]:
            stats["fade"] += 1
            if len(fade_examples) < 8:
                dur = (seg.end_ms or 0) - seg.start_ms
                fade_examples.append(
                    f"obj={track.obj_id} ({seg.x},{seg.y}) {track.width}x{track.height} "
                    f"dur={dur}ms fade={info['fade']} max_a={info['max_a']:.0f}")
        if info["box_rgb"]:
            stats["box"] += 1
            if len(box_examples) < 5:
                box_examples.append(f"obj={track.obj_id} ({seg.x},{seg.y}) "
                                    f"text={info['text_rgb']} box={info['box_rgb']}")
        # 渲染验证
        img = render_segment_gray(track, seg, info["rep_pix"], info["rep_pal"])
        if img is None:
            render_fail += 1
        else:
            stats["render_ok"] += 1

print("stats:", dict(stats))
print(f"analyze_none={analyze_none}  render_fail={render_fail}")
print("\n--- 淡变样例 ---")
for e in fade_examples:
    print(" ", e)
print("\n--- 底块样例 ---")
for e in box_examples:
    print(" ", e)

# 专项: (662,906) 淡变轨道
print("\n--- obj=0 (662,906) 淡变轨道专项 ---")
for track in tracks:
    if track.obj_id != 0:
        continue
    for seg in track.segments:
        if seg.x == 662 and seg.y == 906:
            info = analyze_segment(track, seg, cache, snaps, ds_list)
            if info:
                print(f"  dur={(seg.end_ms or 0)-seg.start_ms}ms "
                      f"frames={len(seg.frames)} fade={info['fade']} "
                      f"max_a={info['max_a']:.1f} text_rgb={info['text_rgb']}")