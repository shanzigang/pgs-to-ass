"""检查 diag 保存的底部对白 PNG: 前景占比/灰度级/是否空白, 定位渲染问题。"""
import os
import glob
import numpy as np
from PIL import Image

OUT = os.path.join(os.path.dirname(os.path.abspath(__file__)), "out_yellowsea_diag")
for p in sorted(glob.glob(os.path.join(OUT, "dialogue_*.png"))):
    img = np.array(Image.open(p).convert("L"))
    h, w = img.shape
    fg = img < 200          # 深色前景
    near_white = img > 235  # 近白
    ratio = float(fg.mean())
    n_gray = len(np.unique(img))
    # 中心区域前景 (文字通常在中间横带)
    mid = img[h//3:2*h//3, :]
    mid_fg = float((mid < 200).mean())
    print(f"{os.path.basename(p)}: {w}x{h} fg={ratio:.3f} mid_fg={mid_fg:.3f} "
          f"gray_levels={n_gray} min={img.min()} max={img.max()} mean={img.mean():.0f}")