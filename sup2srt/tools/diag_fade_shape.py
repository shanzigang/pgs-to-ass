"""检查 obj=0 在 (662,906) 的连续重定义序列: 形状是否不变, alpha 是否渐变(=淡变)。"""
import os
import sys
import hashlib

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from src.sup_parser import parse_sup_file, decode_rle
from src.ass_pipeline import build_palette_snaps
import numpy as np

SUP = r"C:\Users\user\Documents\Strata\Workspace\The.Yellow.Sea.DC.2010.1080p.BluRay.x264.DTS-WiKi.sup"
ds_list = parse_sup_file(SUP)
snaps = build_palette_snaps(ds_list)

# 找 obj=0 在 (662,906) 的连续 ODS 序列 (ds 2..16)
frames = []
for di in range(2, 17):
    ds = ds_list[di]
    pos = None
    if ds.pcs is not None:
        for o in ds.pcs.objects:
            if o.object_id == 0:
                pos = (o.x, o.y)
                break
    ods = None
    for o in ds.objects:
        if o.object_id == 0 and o.is_first:
            ods = o
            break
    if ods is not None:
        frames.append((di, ds.pts//90, pos, ods))

print(f"共 {len(frames)} 帧")
print("ds : time : pos : size : md5 : 平均alpha : 形状mask哈希")
prev_mask = None
for di, t, pos, ods in frames:
    buf = decode_rle(bytes(ods.rle), ods.width, ods.height)
    pix = np.frombuffer(buf, dtype=np.uint8).reshape(ods.height, ods.width)
    mask = (pix != 0)
    mask_hash = hashlib.md5(mask.tobytes()).hexdigest()[:8]
    # 平均 alpha (用该 ds 的调色板)
    pal = snaps[di] if di < len(snaps) else {}
    a_sum = w = 0
    for idx in np.unique(pix[mask]):
        e = pal.get(int(idx))
        if e is None: continue
        a_sum += int(e[3]) if len(e) > 3 else 255
        w += 1
    avg_a = a_sum / w if w else 0
    same = "" if prev_mask is None else ("形状同" if prev_mask == mask_hash else "形状变")
    print(f"  {di:3d} : {t:6d} : {pos} : {ods.width}x{ods.height} : "
          f"{hashlib.md5(bytes(ods.rle)).hexdigest()[:8]} : a={avg_a:5.1f} : "
          f"{mask_hash} {same}")
    prev_mask = mask_hash