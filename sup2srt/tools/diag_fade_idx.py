"""检查淡变序列中 pix 索引数组是否变化 (还是只有调色板 alpha 变)。"""
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from src.sup_parser import parse_sup_file, decode_rle
import numpy as np

SUP = r"C:\Users\user\Documents\Strata\Workspace\The.Yellow.Sea.DC.2010.1080p.BluRay.x264.DTS-WiKi.sup"
ds_list = parse_sup_file(SUP)

frames = {}
for di in [2, 3, 4, 14, 16]:
    ds = ds_list[di]
    for o in ds.objects:
        if o.object_id == 0 and o.is_first:
            buf = decode_rle(bytes(o.rle), o.width, o.height)
            frames[di] = np.frombuffer(buf, dtype=np.uint8).reshape(o.height, o.width)
            break

ref = frames[2]
for di, pix in frames.items():
    same = np.array_equal(ref, pix)
    diff = int((ref != pix).sum())
    print(f"ds={di}: 与ds=2索引数组 {'完全相同' if same else f'不同 ({diff} 像素)'}, "
          f"唯一索引数={len(np.unique(pix[pix!=0]))}")