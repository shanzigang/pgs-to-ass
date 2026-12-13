"""验证 track_builder 重构: 轨道数应大幅下降, 淡变轨道应跨越整个淡变。"""
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from src.sup_parser import parse_sup_file
from src.track_builder import build_tracks

SUP = r"C:\Users\user\Documents\Strata\Workspace\The.Yellow.Sea.DC.2010.1080p.BluRay.x264.DTS-WiKi.sup"
ds_list = parse_sup_file(SUP)
tracks, defs = build_tracks(ds_list)

n_seg = sum(len(t.segments) for t in tracks)
n_frames = sum(len(s.frames) for t in tracks for s in t.segments)
short = sum(1 for t in tracks if t.end_ms and (t.end_ms - t.start_ms) < 1000)
print(f"tracks={len(tracks)}  segments={n_seg}  frames={n_frames}  <1s tracks={short}")

# 找 obj=0 在 (662,906) 附近的淡变轨道 (之前碎片化为 ~16 条)
print("\n--- obj=0 轨道 (前 20 条, 关注 612x33 淡变) ---")
cnt = 0
for t in tracks:
    if t.obj_id != 0:
        continue
    for s in t.segments:
        if s.x == 662 and s.y == 906:
            dur = (s.end_ms or 0) - s.start_ms
            print(f"  track obj=0 start={t.start_ms} end={t.end_ms} "
                  f"seg({s.x},{s.y}) {s.start_ms}->{s.end_ms} dur={dur}ms "
                  f"frames={len(s.frames)}")
            cnt += 1
            if cnt >= 20:
                break
    if cnt >= 20:
        break

# 统计: 每轨道平均 frames, 最大 frames
mx = max(tracks, key=lambda t: sum(len(s.frames) for s in t.segments))
mxf = sum(len(s.frames) for s in mx.segments)
print(f"\n最大 frames 轨道: obj={mx.obj_id} {mx.width}x{mx.height} "
      f"{mx.start_ms}->{mx.end_ms} frames={mxf}")