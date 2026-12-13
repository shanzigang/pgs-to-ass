"""分析 Yellow Sea .sup 的全部 Cue: 渲染内容统计, 区分 文字/图形/渲染失败。

对每个 cue:
  - render_cue 渲染灰度图
  - 统计: 前景占比、唯一灰度级数、包围盒、位置
  - 与已识别出文本的 101 条对比
输出: 控制台摘要 + tools/out_yellowsea_cues/ 下抽样 PNG
"""
import os
import sys
from collections import Counter

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from src.sup_parser import parse_sup_file
from src.converter import group_cues, render_cue
import numpy as np

SUP = r"C:\Users\user\Documents\Strata\Workspace\The.Yellow.Sea.DC.2010.1080p.BluRay.x264.DTS-WiKi.sup"
OUT = os.path.join(os.path.dirname(os.path.abspath(__file__)), "out_yellowsea_cues")
os.makedirs(OUT, exist_ok=True)

# 已识别文本的 cue 起始时间 (来自 out_yellowsea_srt.srt)
import re
text_cues = set()
with open(os.path.join(os.path.dirname(os.path.abspath(__file__)),
                       "out_yellowsea_srt.srt"), encoding="utf-8") as f:
    content = f.read()
for m in re.finditer(r"-->\s*(\d{2}):(\d{2}):(\d{2}),(\d{3})", content):
    h, mi, s, ms = map(int, m.groups())
    text_cues.add(((h * 3600 + mi * 60 + s) * 1000 + ms))

print("解析 ...")
ds_list = parse_sup_file(SUP)
print(f"显示集: {len(ds_list)}")
cues = group_cues(ds_list)
print(f"Cue 数: {len(cues)}")

rows = []
samples_saved = 0
for i, cue in enumerate(cues):
    img = render_cue(cue)
    start = cue.start_ms
    has_text = any(abs(start - t) <= 1 for t in text_cues)
    if img is None:
        rows.append((i, start, None, None, None, None, has_text))
        continue
    fg = img < 200  # 非白
    ratio = float(fg.mean())
    n_gray = len(np.unique(img[fg])) if fg.any() else 0
    ys, xs = np.where(fg)
    if len(xs):
        bbox = (int(xs.min()), int(ys.min()), int(xs.max()), int(ys.max()))
    else:
        bbox = (0, 0, 0, 0)
    rows.append((i, start, ratio, n_gray, bbox, img.shape, has_text))

# 分类
n_render_fail = sum(1 for r in rows if r[2] is None)
blank_rows = [r for r in rows if r[2] is not None and r[2] < 0.001]
text_rows = [r for r in rows if r[6]]
blank_rows_no_text = [r for r in rows if r[2] is not None and not r[6]]

print(f"\n渲染失败: {n_render_fail}")
print(f"前景≈0 (渲染空白): {len(blank_rows)}")
print(f"有文本的 cue: {len(text_rows)}")
print(f"无文本的 cue: {len(blank_rows_no_text)}")

# 无文本 cue 的内容特征分布
buckets = Counter()
for r in blank_rows_no_text:
    if r[2] is None:
        buckets["render_none"] += 1
    elif r[2] < 0.001:
        buckets["empty(<0.1%)"] += 1
    elif r[2] < 0.05:
        buckets["sparse(0.1-5%)"] += 1
    elif r[2] < 0.30:
        buckets["medium(5-30%)"] += 1
    else:
        buckets["dense(>30%)"] += 1
print("\n无文本 cue 前景占比分布:")
for k, v in buckets.most_common():
    print(f"  {k}: {v}")

# 颜色复杂度 (文字 cue 通常 <=8 级灰度)
gray_hist = Counter()
for r in blank_rows_no_text:
    if r[3] is None:
        continue
    if r[3] <= 8:
        gray_hist["<=8级(疑似文字)"] += 1
    elif r[3] <= 40:
        gray_hist["9-40级"] += 1
    else:
        gray_hist[">40级(图形)"] += 1
print("\n无文本 cue 灰度级数分布:")
for k, v in gray_hist.most_common():
    print(f"  {k}: {v}")

# 有文本 cue 的对照
gh2 = Counter()
for r in text_rows:
    if r[3] is None:
        continue
    gh2["<=8级" if r[3] <= 8 else ("9-40级" if r[3] <= 40 else ">40级")] += 1
print("\n有文本 cue 灰度级数分布 (对照):")
for k, v in gh2.most_common():
    print(f"  {k}: {v}")

# 位置分析: 无文本 cue 的垂直位置分布
pos_hist = Counter()
for r in blank_rows_no_text:
    if r[4] is None or r[5] is None:
        continue
    x1, y1, x2, y2 = r[4]
    h_img = r[5][0]
    cy = (y1 + y2) / 2 / h_img  # 渲染图含 24px padding, 近似
    if cy < 0.2:
        pos_hist["顶部(<20%)"] += 1
    elif cy < 0.6:
        pos_hist["中部(20-60%)"] += 1
    elif cy < 0.8:
        pos_hist["中下(60-80%)"] += 1
    else:
        pos_hist["底部(>80%)"] += 1
print("\n无文本 cue 垂直位置分布:")
for k, v in pos_hist.most_common():
    print(f"  {k}: {v}")

# 底部区域的无文本 cue —— 最可能是"丢失的对白"
bottom_susp = [r for r in blank_rows_no_text
               if r[4] is not None and r[5] is not None
               and (r[4][1] + r[4][3]) / 2 / r[5][0] > 0.75]
print(f"\n底部(>75%)无文本 cue: {len(bottom_susp)}")
for r in bottom_susp[:15]:
    print(f"  #{r[0]} t={r[1]/1000:.1f}s fg={r[2]:.3f} gray={r[3]} bbox={r[4]}")

# 抽样保存 PNG (无文本 cue, 均匀抽 8 张)
from PIL import Image
saved = 0
if blank_rows_no_text:
    step = max(1, len(blank_rows_no_text) // 8)
    for r in blank_rows_no_text[::step][:8]:
        img = render_cue(cues[r[0]])
        if img is not None:
            Image.fromarray(img).save(
                os.path.join(OUT, f"cue_{r[0]:03d}_t{r[1]//1000}s.png"))
            saved += 1
print(f"\n已保存 {saved} 张抽样 PNG 到 {OUT}")

# 有文本 cue 也抽 4 张对照
saved2 = 0
if text_rows:
    step = max(1, len(text_rows) // 4)
    for r in text_rows[::step][:4]:
        img = render_cue(cues[r[0]])
        if img is not None:
            Image.fromarray(img).save(
                os.path.join(OUT, f"TEXT_{r[0]:03d}_t{r[1]//1000}s.png"))
            saved2 += 1
print(f"已保存 {saved2} 张有文本对照 PNG")