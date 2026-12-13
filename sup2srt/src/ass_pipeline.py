"""
ass_pipeline.py — SUP -> ASS (特效还原) 转换流程。

与 SRT 管线 (converter.py) 的差异:
  - 用 track_builder 的"轨道"替代串行 Cue: 同屏多对象/时间重叠原生保留;
  - 位置: PCS 坐标 -> \\an5 + \\pos (中心对齐到对象包围盒中心);
  - 字号: OCR 行框高度中位数 -> Style Fontsize;
  - 颜色: 调色板 YCrCb -> RGB 主色聚类 -> PrimaryColour;
    实心底块 (主色覆盖 >= BOX_COVER 且较高) -> BorderStyle=4 + BackColour
    (底块调色板 alpha 取反写入 BackColour 的 AA 字节, 还原半透明底块);
  - 淡入淡出: 逐显示集平均 alpha 时间线 -> \\fad(t1,t2,t3)。

文字识别仍走 render 白底黑字灰度图 + PaddleOCR (与 SRT 相同的成熟预处理)。
"""
from __future__ import annotations

from collections import Counter
from dataclasses import dataclass, field
from typing import Callable, Optional

from .ass_writer import AssEvent, AssStyle, write_ass
from .sup_parser import decode_rle, parse_sup_file
from .track_builder import build_tracks

try:
    import numpy as np
except ImportError:  # pragma: no cover
    np = None

FS_MIN, FS_MAX = 12, 220        # 字号合理范围
# libass 渲染系数 K: Fontsize=N 时实测墨水高度 ≈ K×N (PlayRes 与视频分辨率
# 一致时)。本机 ffmpeg/libass + Windows 字体实测 (2026-12):
#   YaHei  0.74  (fs=61 -> 45px, fs=100 -> 73px, 线性)
#   Malgun 0.72  (fs=61 -> 44px)
#   Arial  ~1.05 (混合大小写含下伸部实测 1.13, 纯大写约 0.92, 取中)
# 旧实现 FS_FACTOR=1.0 把 OCR 行框高直接当字号: 既未折算该系数, OCR 检测框
# 又比实际墨水大 ~20%, 还被 min(fs, 对象高) 截断 —— 实测渲染字高只有原版
# 的 ~74% (原版 58px -> 45px), 即用户反馈的"字号偏小"。
K_INK = {"Microsoft YaHei": 0.74, "Malgun Gothic": 0.72, "Arial": 1.05}
BOX_COVER = 0.60                # 主色覆盖比例阈值 (>= 视为实心底块)
BOX_MIN_H = 35                  # 底块最小对象高度 (px)
# 低覆盖率面板检测: 多色特效卡片 (如青色面板+浅色条带的双层卡) 的主色被
# 各背景层分摊, 单一主色占比 < BOX_COVER, 但主色区域仍是实心矩形并包住文字。
# 用空间结构判定兜底 (min_fill 放宽到 0.60 —— 面板带文字孔洞, 填充率低于
# 纯实心底块; 普通文字/柔影填充率 <=0.55, 不会误判)。全片实测命中 24 个
# 面板片段 (含 00:59:57.75 的双层卡), 无误伤。
PANEL_MIN_COVER = 0.15          # 主色覆盖 >= 该值才尝试面板判定
PANEL_FILL = 0.60               # 面板判定的主色区域填充率下限
FADE_FULL = 0.8                 # alpha 达到峰值该比例视为"全亮"
FADE_MIN_MS = 60                # 小于此值的淡变忽略
FADE_MAX_MS = 5000              # 大于此值的淡变视为非常规, 忽略
MERGE_GAP_MS = 500              # 同文本同位置事件合并的最大间隔
CACHE_MAX = 300                 # 像素解码缓存上限 (条目)


def ycc2rgb(y, cr, cb):
    r = y + 1.402 * (cr - 128)
    g = y - 0.344136 * (cb - 128) - 0.714136 * (cr - 128)
    b = y + 1.772 * (cb - 128)
    return (max(0, min(255, int(round(r)))),
            max(0, min(255, int(round(g)))),
            max(0, min(255, int(round(b)))))


def _lum(rgb) -> float:
    return 0.299 * rgb[0] + 0.587 * rgb[1] + 0.114 * rgb[2]


def _rgb_dist(a, b) -> float:
    return abs(a[0] - b[0]) + abs(a[1] - b[1]) + abs(a[2] - b[2])


def pick_font(text: str) -> str:
    """按字符集选字体: 韩文 > CJK > 拉丁。Malgun Gothic 覆盖韩英混排。"""
    for ch in text:
        o = ord(ch)
        if 0xAC00 <= o <= 0xD7AF or 0x1100 <= o <= 0x11FF or 0x3130 <= o <= 0x318F:
            return "Malgun Gothic"
    for ch in text:
        o = ord(ch)
        if 0x4E00 <= o <= 0x9FFF or 0x3040 <= o <= 0x30FF or 0x3400 <= o <= 0x4DBF:
            return "Microsoft YaHei"
    return "Arial"


# ---------------------------------------------------------------------------
# 调色板时间线 / 像素缓存
# ---------------------------------------------------------------------------

def build_palette_snaps(display_sets: list) -> list:
    """每个显示集时刻所引用调色板的冻结快照: list[dict idx->(Y,Cr,Cb,A)]。"""
    pals: dict = {}
    snaps = []
    for ds in display_sets:
        for pds in ds.palettes:
            pals[pds.palette_id] = {**pals.get(pds.palette_id, {}), **pds.entries}
        if ds.pcs is not None:
            snaps.append(dict(pals.get(ds.pcs.palette_id, {})))
        else:
            snaps.append({})
    return snaps


class _PixelCache:
    """对象定义位图解码缓存: (md5, w, h) -> (h, w) uint8 索引数组。

    按 defn 的 md5 缓存 (而非轨道), 使淡变序列中每帧各自独立的 RLE 都能
    命中缓存; 静态字幕的重复定义 (同一 md5) 只解码一次。
    """

    def __init__(self):
        self._c: dict = {}

    def get(self, defn: dict) -> Optional["np.ndarray"]:
        key = (defn["md5"], defn["w"], defn["h"])
        if key not in self._c:
            if len(self._c) >= CACHE_MAX:
                self._c.clear()
            try:
                buf = decode_rle(defn["rle"], defn["w"], defn["h"])
                self._c[key] = np.frombuffer(buf, dtype=np.uint8).reshape(
                    defn["h"], defn["w"])
            except Exception:
                self._c[key] = None
        return self._c[key]


def _visible_rect(track, seg):
    """片段可见区域 (w, h): 优先裁剪框。"""
    if seg.crop and seg.crop[2] > 0 and seg.crop[3] > 0:
        return seg.crop[2], seg.crop[3]
    return track.width, track.height


# ---------------------------------------------------------------------------
# 单对象渲染 (白底黑字灰度图, 与 render_cue 相同的 OCR 预处理策略)
# ---------------------------------------------------------------------------

def render_segment_gray(track, seg, pix: "np.ndarray",
                        pal: dict) -> Optional["np.ndarray"]:
    """把轨道片段渲染为白底黑字灰度图 (含 24px 白边), 供 OCR。

    与 converter.render_cue 相同的策略: 用调色板 Y 亮度 + 归一化 +
    极性自动反转 (亮字为主 -> 反转成深字), 保证 det/rec 输入一致。
    """
    src = pix
    if seg.crop:
        cx, cy, cw, ch = seg.crop
        if cx + cw > track.width or cy + ch > track.height:
            return None
        src = pix[cy:cy + ch, cx:cx + cw]
    h, w = src.shape
    opaque = src != 0
    if not opaque.any():
        return None
    lum = np.zeros((h, w), dtype=np.float32)
    mask = np.zeros((h, w), dtype=bool)
    for idx in np.unique(src[opaque]):
        e = pal.get(int(idx))
        if e is None:
            continue
        sel = opaque & (src == idx)
        lum[sel] = e[0]
        mask |= sel
    if not mask.any():
        return None
    vals = lum[mask]
    lo, hi = float(vals.min()), float(vals.max())
    out = np.full((h, w), 255, dtype=np.uint8)
    if hi - lo < 1.0:
        out[mask] = 0
    else:
        norm = (vals - lo) / (hi - lo) * 255.0
        if float(vals.mean()) > 128.0:
            norm = 255.0 - norm  # 亮色内容为主 -> 反转为深色
        out[mask] = norm.astype(np.uint8)
    return np.pad(out, ((24, 24), (24, 24)), constant_values=255)


def _text_mask_img(track, seg, info):
    """文字墨水掩膜 (render_segment_gray 图像坐标, 含 24px 白边); 无则 None。

    用调色板把与文字主色接近的不透明像素标为"文字"。实心底块不会被误测
    (文字色 != 底块色); 无底块时对象内只有文字及抗锯齿变体, 阈值放宽。
    """
    pix, pal = info["rep_pix"], info["rep_pal"]
    if pix is None or not pal:
        return None
    text_rgb = info["text_rgb"]
    box_rgb = info["box_rgb"]
    opaque = pix != 0
    if not opaque.any():
        return None
    thr = max(40, _rgb_dist(text_rgb, box_rgb) // 2) if box_rgb else 90
    tm = np.zeros(pix.shape, dtype=bool)
    for idx in np.unique(pix[opaque]):
        e = pal.get(int(idx))
        if e is None:
            continue
        if _rgb_dist(ycc2rgb(e[0], e[1], e[2]), text_rgb) <= thr:
            tm |= pix == idx
    if not tm.any():
        return None
    m = tm
    if seg.crop:
        cx, cy, cw, ch = seg.crop
        if cx + cw > pix.shape[1] or cy + ch > pix.shape[0]:
            return None
        m = tm[cy:cy + ch, cx:cx + cw]
    return np.pad(m, ((24, 24), (24, 24)), constant_values=False)


def _text_ink_heights(track, seg, info, lines):
    """逐 OCR 行框测文字像素的行向墨水高度 -> 列表 (无法测定时 [])。"""
    mi = _text_mask_img(track, seg, info)
    if mi is None:
        return []
    h_img, w_img = mi.shape
    hs = []
    for _, _, b in lines:
        x1, y1, x2, y2 = (int(round(v)) for v in b)
        ya, yb = max(0, y1 - 2), min(h_img, y2 + 3)
        xa, xb = max(0, x1 - 2), min(w_img, x2 + 3)
        if ya >= yb or xa >= xb:
            continue
        rows = np.where(mi[ya:yb, xa:xb].any(axis=1))[0]
        if len(rows) >= 3:
            hs.append(int(rows[-1] - rows[0] + 1))
    return hs


def _ink_col_median(track, seg, info, line_box):
    """线框内文字掩膜的逐列墨水高度中位数 -> 近似单字高度 (抗倾斜膨胀)。

    倾斜文字的"行向包围盒高"含基线爬升量, 会严重高估字高; 而任一竖直列
    只穿过单个字形, 其高度即字高。取列高中位数对倾斜/多元素都稳健。
    """
    mi = _text_mask_img(track, seg, info)
    if mi is None:
        return 0
    x1, y1, x2, y2 = (int(round(v)) for v in line_box)
    ya, yb = max(0, y1 - 2), min(mi.shape[0], y2 + 3)
    xa, xb = max(0, x1 - 2), min(mi.shape[1], x2 + 3)
    if ya >= yb or xa >= xb:
        return 0
    sub = mi[ya:yb, xa:xb]
    ext = []
    for xc in np.where(sub.any(axis=0))[0]:
        rr = np.where(sub[:, xc])[0]
        if len(rr) >= 3:
            ext.append(int(rr[-1] - rr[0] + 1))
    if not ext:
        return 0
    ext.sort()
    return ext[len(ext) // 2]


def _ink_pca(img, thr=128):
    """灰度图(白底黑字)文字墨水的 PCA 主方向 -> (角度deg, 质心x, 质心y, bbox)。

    用于检测倾斜特效字 (如片头 "二十世纪福克斯电影公司")。角度为图像坐标
    (y 向下) 下主方向与水平轴夹角, 归一化到 (-90, 90]; 向右上倾斜为负。
    """
    mi = img < thr
    ys, xs = np.where(mi)
    if len(xs) < 20:
        return None
    pts = np.stack([xs, ys], 1).astype(np.float64)
    mean = pts.mean(0)
    cov = np.cov((pts - mean).T)
    w, v = np.linalg.eigh(cov)
    major = v[:, int(np.argmax(w))]
    ang = float(np.degrees(np.arctan2(major[1], major[0])))
    if ang > 90:
        ang -= 180
    if ang < -90:
        ang += 180
    return ang, float(mean[0]), float(mean[1]), (
        int(xs.min()), int(ys.min()), int(xs.max()), int(ys.max()))


# ---------------------------------------------------------------------------
# 片段分析: 颜色 / 底块 / 淡变
# ---------------------------------------------------------------------------

def _detect_fade(times: list, alphas: list, max_a: float):
    """alpha 时间线 -> \\fad(t1,t2,t3) 或 None。

    t1=淡入, t2=全亮, t3=淡出 (毫秒)。端点明显暗于峰值才计为淡变;
    恒定 (哪怕半透明) 不视为淡变。
    """
    if max_a >= 245 or len(alphas) < 3:
        return None
    thr = FADE_FULL * max_a
    full_idx = [i for i, a in enumerate(alphas) if a >= thr]
    if not full_idx:
        return None
    dur = times[-1] - times[0]
    if dur <= 0:
        return None
    t1 = times[full_idx[0]] - times[0]
    t3 = times[-1] - times[full_idx[-1]]
    if alphas[0] >= 0.5 * max_a:      # 起点已接近峰值 -> 无淡入
        t1 = 0
    if alphas[-1] >= 0.5 * max_a:     # 终点已接近峰值 -> 无淡出
        t3 = 0
    if t1 == 0 and t3 == 0:
        return None
    t1 = min(t1, FADE_MAX_MS)
    t3 = min(t3, FADE_MAX_MS)
    t2 = max(0, dur - t1 - t3)
    return (t1, t2, t3)


def _plate_inside(pix, pal, top_q, sec_q,
                  min_fill=0.70, margin=8, min_sides=3):
    """空间结构判定: 是否为 "底块 + 文字" 布局。

    主色 (量化到 top_q) 区域填充率 >= min_fill (近似实心矩形), 且次色
    (量化到 sec_q) 的包围盒严格位于主色包围盒内部 (主色在至少 min_sides
    个方向超出次色 >= margin 像素)。用于捕捉文字占比低 (4%-8%)、颜色占比
    阈值漏检的底块 (如大白底板上压小字)。文字+描边结构下次色 (描边) 反而
    包住主色 (笔画), 填充率也低, 不会被误判为底块。
    """
    top_ids, sec_ids = [], []
    for idx, e in pal.items():
        rgb = ycc2rgb(e[0], e[1], e[2])
        q = (rgb[0] // 8 * 8, rgb[1] // 8 * 8, rgb[2] // 8 * 8)
        if q == top_q:
            top_ids.append(idx)
        elif q == sec_q:
            sec_ids.append(idx)
    if not top_ids or not sec_ids:
        return False
    top = np.isin(pix, top_ids)
    ys, xs = np.where(top)
    if xs.size == 0:
        return False
    fill = float(top.sum()) / ((int(xs.max()) - int(xs.min()) + 1)
                               * (int(ys.max()) - int(ys.min()) + 1))
    if fill < min_fill:
        return False
    sec = np.isin(pix, sec_ids)
    ys2, xs2 = np.where(sec)
    if xs2.size == 0:
        return False
    sides = 0
    if xs.min() <= xs2.min() - margin:
        sides += 1                      # 主色左缘超出次色
    if xs.max() >= xs2.max() + margin:
        sides += 1                      # 主色右缘超出次色
    if ys.min() <= ys2.min() - margin:
        sides += 1                      # 主色上缘超出次色
    if ys.max() >= ys2.max() + margin:
        sides += 1                      # 主色下缘超出次色
    return sides >= min_sides


def _box_rect(info, box_rgb):
    """底块色 (量化 top_q) 在代表帧中的包围盒 (对象坐标 x0,y0,x1,y1)。

    与 _plate_inside 相同的量化匹配; 供矢量底块矩形 (p1 绘图) 精确定位。
    """
    pix, pal = info["rep_pix"], info["rep_pal"]
    ids = []
    for idx, e in pal.items():
        rgb = ycc2rgb(e[0], e[1], e[2])
        q = (rgb[0] // 8 * 8, rgb[1] // 8 * 8, rgb[2] // 8 * 8)
        if q == box_rgb:
            ids.append(idx)
    if not ids:
        return None
    ys, xs = np.where(np.isin(pix, ids))
    if xs.size == 0:
        return None
    return (int(xs.min()), int(ys.min()), int(xs.max()), int(ys.max()))


def _detect_two_band(info):
    """检测"双层卡片": 上/下两条横向色带 + 各自极性文字。

    典型: 00:59:57.75 "姜宇信/刑警 1组组长" —— 上层浅色条带压深色首行,
    下层青色面板压亮色后续行。逐行取主色码 (量化 //16) 分组为色带, 要求:
      - 至少两条色带且上下紧邻 (间隙 <= 10px);
      - 上带比下带亮; 上带有深色文字 (lum<60), 下带有亮色文字 (lum>170);
      - 各带像素数充足。
    不满足任一条返回 None, 调用方退回单底块 (BorderStyle=4) 路径。
    返回的坐标/包围盒均为对象 (rep_pix) 坐标, 由调用方 + (seg.x, seg.y)。
    """
    pix, pal = info["rep_pix"], info["rep_pal"]
    if pix is None or not pal or np is None:
        return None
    H, W = pix.shape
    if H < 40 or W < 40:
        return None

    # 逐像素量化色码 (//16) + 亮度
    q2id: dict = {}
    codes = np.zeros(pix.shape, dtype=np.int32)   # 0 = 透明/未知
    lum = np.full(pix.shape, -1.0)
    for idx in np.unique(pix):
        idx = int(idx)
        if idx == 0:
            continue
        e = pal.get(idx)
        if e is None:
            continue
        rgb = ycc2rgb(e[0], e[1], e[2])
        q = (rgb[0] // 16 * 16, rgb[1] // 16 * 16, rgb[2] // 16 * 16)
        if q not in q2id:
            q2id[q] = len(q2id) + 1
        m = pix == idx
        codes[m] = q2id[q]
        lum[m] = _lum(rgb)
    valid = codes != 0

    # 实心色带候选: 量化色 (//16) 直方图取面积前二, 且包围盒填充率 >= 0.55
    # (排除稀疏的文字色)。不用逐行主色分组 —— 密集文字行会让面板主色被截断
    # 成多段, 导致 panel_region 只覆盖面板上半。
    merged: Counter = Counter()
    for idx in np.unique(pix):
        idx = int(idx)
        if idx == 0:
            continue
        e = pal.get(idx)
        if e is None:
            continue
        rgb = ycc2rgb(e[0], e[1], e[2])
        q = (rgb[0] // 16 * 16, rgb[1] // 16 * 16, rgb[2] // 16 * 16)
        merged[q] += int((pix == idx).sum())
    total = int(valid.sum())
    if total < 400:
        return None

    # 各色码的包围盒 + 填充率 + 实际 RGB + 加权平均 alpha (对象坐标)
    def band_info(code):
        m = codes == code
        ys, xs = np.where(m)
        if xs.size == 0:
            return None
        rect = (int(xs.min()), int(ys.min()), int(xs.max()), int(ys.max()))
        fill = float(m.sum()) / ((rect[2] - rect[0] + 1)
                                 * (rect[3] - rect[1] + 1))
        r_sum = g_sum = b_sum = a_sum = n = 0.0
        uidx, cnts = np.unique(pix[m], return_counts=True)
        for idx, c in zip(uidx, cnts):
            e = pal.get(int(idx))
            if e is None:
                continue
            rgb = ycc2rgb(e[0], e[1], e[2])
            cf = float(c)
            r_sum += rgb[0] * cf
            g_sum += rgb[1] * cf
            b_sum += rgb[2] * cf
            a_sum += (e[3] if len(e) > 3 else 255) * cf
            n += cf
        if n == 0:
            return None
        return rect, fill, (int(r_sum / n), int(g_sum / n), int(b_sum / n)), a_sum / n

    cands = []   # [(code, area, rect, fill, rgb, alpha)]
    for q, c in merged.most_common():
        if c < 0.05 * total:
            break
        code = q2id.get(q)
        if code is None:
            continue
        b = band_info(code)
        if b is None:
            continue
        rect, fill, rgb, alpha = b
        if fill < 0.55:
            continue
        cands.append((code, c, rect, fill, rgb, alpha))
        if len(cands) >= 2:
            break
    if len(cands) < 2:
        return None
    A, B = cands[0], cands[1]
    if _rgb_dist(A[4], B[4]) <= 60:
        return None
    # 按 y 排序: 上带 = y_min 较小者 (条带), 下带 = 面板; 须上下紧邻
    top, bot = (A, B) if A[2][1] <= B[2][1] else (B, A)
    t_rect, b_rect = top[2], bot[2]
    gap = b_rect[1] - t_rect[3]
    if gap < -2 or gap > 10 or b_rect[1] <= t_rect[1]:
        return None           # 两色带须上下紧邻 (间隙 -2..10)
    s_rect, s_rgb, s_alpha = t_rect, top[4], top[5]
    p_rect, p_rgb, p_alpha = b_rect, bot[4], bot[5]

    # 极性校验: 上带较亮 (条带) 压深色文字, 下带较暗 (面板) 压亮色文字
    if _lum(s_rgb) <= _lum(p_rgb):
        return None
    strip_region = np.zeros((H, W), bool)
    strip_region[t_rect[1]:t_rect[3] + 1, :] = True
    panel_region = np.zeros((H, W), bool)
    panel_region[b_rect[1]:b_rect[3] + 1, :] = True
    dark_strip = valid & (lum < 60) & strip_region
    bright_panel = valid & (lum > 170) & panel_region
    if int(dark_strip.sum()) < 30 or int(bright_panel.sum()) < 30:
        return None

    # 文字主色 + 墨水包围盒中心 (对象坐标)
    def dominant_rgb(mask):
        idxs = pix[mask]
        if idxs.size == 0:
            return None
        cnt: Counter = Counter()
        uidx, cnts = np.unique(idxs, return_counts=True)
        for idx, c in zip(uidx, cnts):
            e = pal.get(int(idx))
            if e is None:
                continue
            rgb = ycc2rgb(e[0], e[1], e[2])
            cnt[(rgb[0] // 8 * 8, rgb[1] // 8 * 8, rgb[2] // 8 * 8)] += int(c)
        return cnt.most_common(1)[0][0] if cnt else None

    def ink_center(mask):
        ys, xs = np.where(mask)
        if xs.size == 0:
            return None
        return ((int(xs.min()) + int(xs.max())) / 2.0,
                (int(ys.min()) + int(ys.max())) / 2.0,
                int(xs.min()))

    dark_rgb, bright_rgb = dominant_rgb(dark_strip), dominant_rgb(bright_panel)
    dark_c, bright_c = ink_center(dark_strip), ink_center(bright_panel)
    if dark_rgb is None or bright_rgb is None:
        return None
    if dark_c is None or bright_c is None:
        return None
    return {
        "strip_rect": s_rect, "strip_rgb": s_rgb, "strip_alpha": s_alpha,
        "panel_rect": p_rect, "panel_rgb": p_rgb, "panel_alpha": p_alpha,
        "dark_rgb": dark_rgb, "bright_rgb": bright_rgb,
        "dark_c": dark_c, "bright_c": bright_c,
        "boundary_y": (t_rect[3] + b_rect[1]) / 2.0,
    }


def _detect_bands(info, min_h=25, max_gap=2, min_dist=60):
    """行主色色带分割 -> [{rect,rgb,alpha,text_rgb}] (上->下)。

    _detect_two_band 用"色块包围盒填充率"找色带, 但多色带卡片里文字色与
    另一带的底色量化后相同 (如浅色大标题 vs 浅色小字、深色标题 vs 深色面板),
    色块包围盒跨带 -> 填充率被压低而漏检。改为逐行取主色: 每行文字占少数,
    不会污染该行底色; 连续同色行聚合成带, 再要求 >=2 带、上下紧邻、色距足。
    每带另测"与底色对比强烈的文字主色"供文字着色。
    """
    pix, pal = info["rep_pix"], info["rep_pal"]
    if pix is None or not pal or np is None:
        return []
    H, W = pix.shape
    if H < 40 or W < 40:
        return []
    # 逐行主色 (量化 //16)
    row_q: list = []
    for y in range(H):
        vals = pix[y]
        vals = vals[vals != 0]
        if vals.size == 0:
            row_q.append(None)
            continue
        uidx, cnts = np.unique(vals, return_counts=True)
        qcnt: Counter = Counter()
        for idx, c in zip(uidx, cnts):
            e = pal.get(int(idx))
            if e is None:
                continue
            rgb = ycc2rgb(e[0], e[1], e[2])
            qcnt[(rgb[0] // 16 * 16, rgb[1] // 16 * 16, rgb[2] // 16 * 16)] += int(c)
        row_q.append(qcnt.most_common(1)[0][0] if qcnt else None)
    # 连续同色行聚合成带, 丢弃过短带
    bands: list = []
    cur = None
    for y, q in enumerate(row_q):
        if q is not None and cur is not None and cur[0] == q:
            cur[2] = y
        else:
            if cur is not None:
                bands.append(cur)
            cur = [q, y, y] if q is not None else None
    if cur is not None:
        bands.append(cur)
    bands = [b for b in bands if b[2] - b[1] + 1 >= min_h]
    if len(bands) < 2:
        return []
    out = []
    for q, y0, y1 in bands:
        # 带内实际 RGB/alpha 均值 + 文字主色 (与底色距离 > min_dist)
        r_sum = g_sum = b_sum = a_sum = n = 0.0
        tcnt: Counter = Counter()
        sub = pix[y0:y1 + 1]
        for idx in np.unique(sub):
            idx = int(idx)
            if idx == 0:
                continue
            e = pal.get(idx)
            if e is None:
                continue
            rgb = ycc2rgb(e[0], e[1], e[2])
            cf = float((sub == idx).sum())
            r_sum += rgb[0] * cf
            g_sum += rgb[1] * cf
            b_sum += rgb[2] * cf
            a_sum += (e[3] if len(e) > 3 else 255) * cf
            n += cf
            if _rgb_dist(rgb, q) > min_dist:
                tcnt[(rgb[0] // 8 * 8, rgb[1] // 8 * 8, rgb[2] // 8 * 8)] += int(cf)
        if n == 0:
            continue
        band_rgb = (int(r_sum / n), int(g_sum / n), int(b_sum / n))
        text_rgb = tcnt.most_common(1)[0][0] if tcnt else None
        out.append({"rect": (0, y0, W - 1, y1), "rgb": band_rgb,
                    "alpha": a_sum / n, "text_rgb": text_rgb})
    # 同色相邻带合并 (同一面板被文字行切成多段时还原为整带, 防止丢行)
    merged: list = []
    for b in out:
        if merged:
            p = merged[-1]
            gap = b["rect"][1] - p["rect"][3]
            if gap <= max_gap and _rgb_dist(p["rgb"], b["rgb"]) < min_dist:
                p["rect"] = (p["rect"][0], p["rect"][1], p["rect"][2],
                             b["rect"][3])
                continue
        merged.append(b)
    out = merged
    # 只保留上下紧邻且色距足够的带链
    keep = [out[0]]
    for prev, cur_b in zip(out, out[1:]):
        gap = cur_b["rect"][1] - prev["rect"][3]
        if gap > max_gap or _rgb_dist(prev["rgb"], cur_b["rgb"]) < min_dist:
            continue
        keep.append(cur_b)
    if len(keep) < 2:
        return []
    return keep


def analyze_segment(track, seg, cache: "_PixelCache", snaps: list,
                    ds_list: list) -> dict:
    """逐帧分析片段, 返回分析结果或 None (全程不可见)。

    遍历 seg.frames (每个显示集上实际生效的对象定义), 逐帧解码并用该帧
    调色板算平均 alpha:
      - alpha 时间线 -> 淡变检测;
      - alpha 最高 (最亮/色彩最完整) 的帧作为代表帧 rep_pix/rep_pal,
        供渲染 + OCR + 颜色聚类;
      - 代表帧索引直方图 -> 主色 / 实心底块判定。

    返回 {"rep_pix","rep_pal","text_rgb","box_rgb","box_alpha","fade","max_a"}。
    """
    times, alphas = [], []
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
        if not w_sum:
            continue
        a = a_sum / w_sum
        times.append(ds_list[dsi].pts // 90)
        alphas.append(a)
        if a > rep_a:
            rep_a = a
            rep_pix, rep_pal = pix, pal
    if rep_pix is None or not alphas:
        return None
    max_a = max(alphas)

    # 颜色聚类 (代表帧): 主色量化 + 实心底块判定
    flat = rep_pix[rep_pix != 0]
    vals, cnts = np.unique(flat, return_counts=True)
    total = int(cnts.sum())
    merged: Counter = Counter()
    aw: Counter = Counter()      # 各量化 bin 的 像素数×alpha 加权和
    for idx, c in zip(vals, cnts):
        e = rep_pal.get(int(idx))
        if e is None:
            continue
        rgb = ycc2rgb(e[0], e[1], e[2])
        q = (rgb[0] // 8 * 8, rgb[1] // 8 * 8, rgb[2] // 8 * 8)
        merged[q] += int(c)
        aw[q] += int(c) * (e[3] if len(e) > 3 else 255)
    if not merged:
        return None
    ranked = merged.most_common()
    top_rgb, top_c = ranked[0]
    cover = top_c / max(1, total)

    _, vis_h = _visible_rect(track, seg)
    text_rgb, box_rgb = top_rgb, None
    box_alpha = 255.0            # PGS 语义: 0=全透明, 255=不透明
    if cover >= BOX_COVER and vis_h >= BOX_MIN_H:
        # 实心底块: 找第一个与底块色差异明显的次色作为文字色
        for q, c in ranked[1:]:
            if c >= 0.08 * total and _rgb_dist(q, top_rgb) > 60:
                text_rgb, box_rgb = q, top_rgb
                break
        if box_rgb is None:
            # 放宽底块: 次色占比略低 (4%-8%) 但空间结构成立 —— 主色
            # (底块) 填充率高且包住次色 (文字) 包围盒。如大白底板上压
            # 深色小字 ("裴先生" 场景), 纯颜色占比会漏检。
            for q, c in ranked[1:]:
                if c < 0.04 * total or _rgb_dist(q, top_rgb) <= 60:
                    continue
                if _plate_inside(rep_pix, rep_pal, top_rgb, q):
                    text_rgb, box_rgb = q, top_rgb
                    break
        if box_rgb is not None:
            # 底块平均 alpha -> BackColour AA 字节 (半透明底块还原)
            box_alpha = aw[box_rgb] / max(1, merged[box_rgb])
    elif vis_h >= BOX_MIN_H and cover >= PANEL_MIN_COVER:
        # 低覆盖率面板 (多色特效卡片): 主色被各背景层分摊, 占比 < BOX_COVER,
        # 但主色区域仍是实心矩形并包住文字色 (如 00:59:57.75 的青色面板 +
        # 浅色条带双层卡)。min_fill 放宽到 PANEL_FILL 以容纳面板上的文字孔
        # 洞; "不被主色包住" 的次背景层 (条带) 会被 sides 判定排除, 循环继续
        # 寻找真正被包住的文字色。全片实测命中 24 个面板, 无误伤。
        for q, c in ranked[1:]:
            if c < 0.04 * total or _rgb_dist(q, top_rgb) <= 60:
                continue
            if _plate_inside(rep_pix, rep_pal, top_rgb, q,
                             min_fill=PANEL_FILL):
                text_rgb, box_rgb = q, top_rgb
                break
        if box_rgb is not None:
            box_alpha = aw[box_rgb] / max(1, merged[box_rgb])
    else:
        # 普通文字: 若主色偏暗且存在足量大亮色, 亮色更可能是文字
        if _lum(text_rgb) < 50:
            for q, c in ranked[1:]:
                if c >= 0.15 * total and _lum(q) > 140:
                    text_rgb = q
                    break

    fade = _detect_fade(times, alphas, max_a)
    return {"rep_pix": rep_pix, "rep_pal": rep_pal, "text_rgb": text_rgb,
            "box_rgb": box_rgb, "box_alpha": box_alpha,
            "fade": fade, "max_a": max_a}


# ---------------------------------------------------------------------------
# 主流程
# ---------------------------------------------------------------------------

@dataclass
class AssDocument:
    events: list = field(default_factory=list)   # list[AssEvent]
    styles: list = field(default_factory=list)   # list[AssStyle]
    play_x: int = 1920
    play_y: int = 1080
    stats: dict = field(default_factory=dict)


def convert_sup_to_ass(sup_path: str, ocr, log=print, min_score=0.50,
                       progress: Optional[Callable] = None) -> AssDocument:
    """SUP -> ASS 文档 (不写盘; 由调用方 write_ass)。"""
    if np is None:
        raise RuntimeError("需要 numpy")

    log(f"解析 {sup_path} ...")
    display_sets = parse_sup_file(sup_path)
    log(f"共 {len(display_sets)} 个显示集")
    tracks, defs = build_tracks(display_sets)
    n_seg = sum(len(t.segments) for t in tracks)
    log(f"提取 {len(tracks)} 条轨道 / {n_seg} 个片段 (支持同屏重叠)")

    fw = fh = 0
    for ds in display_sets:
        if ds.pcs is not None:
            fw, fh = ds.pcs.width, ds.pcs.height
            break
    fw, fh = fw or 1920, fh or 1080

    snaps = build_palette_snaps(display_sets)
    cache = _PixelCache()
    style_pool: dict = {}
    styles: list = []
    events: list = []
    stats = Counter()

    def get_style(font, fs, primary, outline, border_style, back, back_alpha,
                  outline_w=1.5, primary_alpha=0, angle=0.0):
        key = (font, fs, primary, outline, border_style, back, back_alpha,
               outline_w, primary_alpha, angle)
        name = style_pool.get(key)
        if name is None:
            name = f"S{len(styles)}"
            style_pool[key] = name
            styles.append(AssStyle(name=name, fontname=font, fontsize=fs,
                                   primary=primary, outline=outline,
                                   back=back, back_alpha=back_alpha,
                                   border_style=border_style,
                                   outline_w=outline_w,
                                   primary_alpha=primary_alpha, angle=angle))
        return name

    def _char_components(mask, merge_gap=3, min_px=6):
        """把文字墨水掩膜切成连通域(近似单字)包围盒列表 [x0,y0,x1,y1,px]。

        通用做法: 不假设横排/竖排, 直接对墨水做 8-连通标记, 再合并抗锯齿断连
        (间隙<=merge_gap)。这样竖排、横排、收缩、混排都能统一按字处理。
        """
        from collections import deque
        H, W = mask.shape
        seen = np.zeros_like(mask)
        out: list = []
        for y, x in np.argwhere(mask):
            if seen[y, x]:
                continue
            q = deque([(int(y), int(x))])
            seen[y, x] = 1
            miny = maxy = int(y)
            minx = maxx = int(x)
            n = 0
            while q:
                cy, cx = q.popleft()
                n += 1
                if cy < miny: miny = cy
                if cy > maxy: maxy = cy
                if cx < minx: minx = cx
                if cx > maxx: maxx = cx
                for dy in (-1, 0, 1):
                    ny = cy + dy
                    if ny < 0 or ny >= H:
                        continue
                    for dx in (-1, 0, 1):
                        nx = cx + dx
                        if nx < 0 or nx >= W:
                            continue
                        if mask[ny, nx] and not seen[ny, nx]:
                            seen[ny, nx] = 1
                            q.append((ny, nx))
            out.append([minx, miny, maxx, maxy, n])
        # 合并邻近连通域 (同一字的笔画/部件)
        merged = True
        while merged:
            merged = False
            for i in range(len(out)):
                for j in range(i + 1, len(out)):
                    a, b = out[i], out[j]
                    gx = max(0, max(a[0], b[0]) - min(a[2], b[2]))
                    gy = max(0, max(a[1], b[1]) - min(a[3], b[3]))
                    if gx <= merge_gap and gy <= merge_gap:
                        out[i] = [min(a[0], b[0]), min(a[1], b[1]),
                                  max(a[2], b[2]), max(a[3], b[3]),
                                  a[4] + b[4]]
                        out.pop(j)
                        merged = True
                        break
                if merged:
                    break
        return [c for c in out if c[4] >= min_px]

    def try_column_layout(track, seg, info, text, font, img, end_ms):
        r"""通用按字布局: 连通域切字 -> 检测竖列(任意位置) -> 竖列逐字竖排,
        其余按横排成行还原。兼容纯竖排、混排(横排+侧边竖列)、收缩字宽。

        取代"整段必须竖排"的旧判据, 因此混排招牌(如 横排店名+侧边竖排"民宿")
        与纯竖排招牌都能正确还原坐标/尺寸。
        """
        # 用"全部墨水"掩膜 (白底灰渲染图里任何深色), 而非单一文字色掩膜 ——
        # 混排招牌常由两种颜色组成 (如深色横排+红色竖列), 单色掩膜会漏掉其一。
        mi = (img < 128)
        if not mi.any():
            return False
        comps = _char_components(mi)
        if len(comps) < 2 or len(comps) > 12:
            return False
        chars = [c for c in text if not c.isspace()]
        if len(chars) < 2 or len(chars) > 12:
            return False

        # 竖列检测: 按 x 中心聚类, 列内 >=2 字且列高>列宽*1.3
        comps_sorted = sorted(comps, key=lambda c: (c[0] + c[2]) / 2.0)
        clusters: list = []
        for c in comps_sorted:
            cx = (c[0] + c[2]) / 2.0
            cw = c[2] - c[0] + 1
            placed = False
            for cl in clusters:
                mcx = sum((a[0] + a[2]) / 2.0 for a in cl) / len(cl)
                if abs(cx - mcx) <= max(6, 0.6 * cw):
                    cl.append(c)
                    placed = True
                    break
            if not placed:
                clusters.append([c])
        vert_cols = []
        horiz = []
        for cl in clusters:
            xs0 = min(a[0] for a in cl)
            xs1 = max(a[2] for a in cl)
            ys0 = min(a[1] for a in cl)
            ys1 = max(a[3] for a in cl)
            if len(cl) >= 2 and (ys1 - ys0 + 1) > 1.3 * (xs1 - xs0 + 1):
                vert_cols.append(cl)
            else:
                horiz.extend(cl)
        if not vert_cols:
            return False                      # 无竖列 -> 交给常规横排分支
        # 只允许单一竖列: 两行横排字幕会因上下字对齐产生多个"伪竖列", 必须排除
        if len(vert_cols) != 1:
            return False
        # 竖列至少 2 字且不能占满全部字符 (否则是纯竖排, 交给 try_vertical)
        v = len(vert_cols[0])
        if v < 2 or v >= len(chars):
            return False
        # 竖列必须足够窄 (单字宽), 否则是整段横排被误聚类
        _cl = vert_cols[0]
        _cx0 = min(a[0] for a in _cl)
        _cx1 = max(a[2] for a in _cl)
        _medw = sorted((a[2] - a[0] + 1) for a in comps)[len(comps) // 2]
        if (_cx1 - _cx0 + 1) > 1.6 * _medw:
            return False
        # 字形分配: 先横排(按行/列序), 后竖列(自上而下), 与 OCR 文本顺序一致
        horiz.sort(key=lambda c: ((c[1] + c[3]) // 12, (c[0] + c[2]) // 2))
        vert_cols.sort(key=lambda cl: -(min(a[0] for a in cl) +
                                        max(a[2] for a in cl)) / 2.0)
        fade = info["fade"]
        text_rgb = info["text_rgb"]
        outline = (0, 0, 0) if _lum(text_rgb) > 128 else (255, 255, 255)
        cx_crop = seg.crop[0] if seg.crop else 0
        cy_crop = seg.crop[1] if seg.crop else 0

        def _emit(ch, box):
            x0, y0, x1, y1 = box[0], box[1], box[2], box[3]
            bh = y1 - y0 + 1
            bw = x1 - x0 + 1
            fs_i = max(FS_MIN, min(FS_MAX, int(round(bh / K_INK.get(font, 1.0)))))
            px = int(seg.x + (x0 + x1) / 2.0 - 24 + cx_crop)
            py = int(seg.y + (y0 + y1) / 2.0 - 24 + cy_crop)
            st = get_style(font, fs_i, text_rgb, outline, 1, None, 0)
            events.append(AssEvent(
                start_ms=seg.start_ms, end_ms=end_ms, text=ch, style=st,
                cx=px, cy=py, fade=fade, layer=1,
                tags=f"\\an5\\pos({px},{py})"))

        ci = 0
        # 横排部分: 每行一个事件, 带 fscx 收缩
        if horiz:
            rows: list = []
            for c in horiz:
                cy = (c[1] + c[3]) / 2.0
                for r in rows:
                    if abs(cy - r[0]) <= max(8, 0.5 * (c[3] - c[1] + 1)):
                        r[1].append(c)
                        break
                else:
                    rows.append([cy, [c]])
            # 横排必须构成单行 (混排招牌只有一行横排), 否则结构不明 -> 放弃。
            # 横排字符数 = 全部字符 - 竖列字符数, 与连通域个数无关 (汉字常粘连)。
            if len(rows) != 1:
                return False
            n_h = len(chars) - v
            for _, rcs in rows:
                rcs.sort(key=lambda c: c[0])
                x0 = min(c[0] for c in rcs)
                y0 = min(c[1] for c in rcs)
                x1 = max(c[2] for c in rcs)
                y1 = max(c[3] for c in rcs)
                # 字形直接取自整段 OCR 文本切片 (阅读序: 横排在先), 保证内容正确
                s = "".join(chars[ci:ci + n_h])
                ci += n_h
                if not s:
                    continue
                _use = [c for c in s if not c.isspace()]
                bh = y1 - y0 + 1
                bw = x1 - x0 + 1
                fs_i = max(FS_MIN, min(FS_MAX,
                                       int(round(bh / K_INK.get(font, 1.0)))))
                _units = sum(1.0 if ord(ch2) > 0x2E00 else 0.5
                             for ch2 in _use)
                _nat = _units * fs_i * 0.76
                _hs = ""
                if _nat > 0:
                    sc = bw / _nat
                    if 0.5 <= sc <= 0.93 or 1.08 <= sc <= 1.6:
                        _hs = f"\\fscx({int(round(sc * 100))})"
                px = int(seg.x + (x0 + x1) / 2.0 - 24 + cx_crop)
                py = int(seg.y + (y0 + y1) / 2.0 - 24 + cy_crop)
                st = get_style(font, fs_i, text_rgb, outline, 1, None, 0)
                events.append(AssEvent(
                    start_ms=seg.start_ms, end_ms=end_ms, text=s, style=st,
                    cx=px, cy=py, fade=fade, layer=1,
                    tags=f"\\an5\\pos({px},{py}){_hs}"))
        # 竖列部分: 逐字竖排, 字形取自整段 OCR 文本切片 (保证内容正确)
        for cl in vert_cols:
            cl.sort(key=lambda c: c[1])
            for c in cl:
                if ci < len(chars):
                    _emit(chars[ci], c)
                    ci += 1
        # 底块矢量矩形
        if info["box_rgb"] is not None:
            bb = _box_rect(info, info["box_rgb"])
            if bb is not None:
                x0, y0, x1, y1 = bb
                rw, rh = x1 - x0 + 1, y1 - y0 + 1
                rx, ry = seg.x + x0, seg.y + y0
                back_alpha = max(0, min(255,
                                        255 - int(round(info["box_alpha"]))))
                if back_alpha > 8:
                    st_rect = get_style(
                        "Arial", 2, info["box_rgb"], info["box_rgb"], 1, None,
                        0, outline_w=0.0, primary_alpha=back_alpha)
                    events.append(AssEvent(
                        start_ms=seg.start_ms, end_ms=end_ms,
                        text=f"m 0 0 l {rw} 0 {rw} {rh} 0 {rh}",
                        style=st_rect, cx=rx, cy=ry, fade=fade, layer=0,
                        tags=f"\\an7\\pos({rx},{ry})\\p1"))
        stats["vertical"] += 1
        log(f"  [按字布局 @{seg.start_ms}ms] 横{len(horiz)} 竖列{len(vert_cols)} "
            f"{''.join(chars)}")
        return True

    def try_two_band(track, seg, info, lines, font, fs, end_ms):
        r"""双层卡片 -> 4 事件 (\p1 条带矩形 + \p1 面板矩形 + 深色条带文字 +
        亮色面板文字)。成功追加 events 并返回 True; 非双层卡返回 False。"""
        tb = _detect_two_band(info)
        if tb is None:
            return False
        # OCR 行按条带/面板分界 (对象坐标) 拆两组; img -> 对象: -24 pad + crop
        cy_crop = seg.crop[1] if seg.crop else 0
        cx_crop = seg.crop[0] if seg.crop else 0
        strip_items, panel_items = [], []
        for txt, _sc, box in lines:
            obj_yc = (box[1] + box[3]) / 2.0 - 24 + cy_crop
            if obj_yc < tb["boundary_y"]:
                strip_items.append((txt, box))
            else:
                panel_items.append((txt, box))
        if not strip_items or not panel_items:
            return False
        strip_texts = [t for t, _ in strip_items]
        panel_texts = [t for t, _ in panel_items]
        fade = info["fade"]

        def group_fs(items):
            # 条带/面板各自测字号: 大标题与小正文不应共用同一字号
            hs = []
            for t, b in items:
                hs += _text_ink_heights(track, seg, info, [(t, 1.0, b)])
            if not hs:
                return fs
            hs.sort()
            g = int(round(hs[len(hs) // 2] / K_INK.get(font, 1.0)))
            return max(FS_MIN, min(FS_MAX, g))
        fs_s = group_fs(strip_items)
        fs_p = group_fs(panel_items)

        def rect_event(rect, rgb, alpha):
            x0, y0, x1, y1 = rect
            w, h = x1 - x0 + 1, y1 - y0 + 1
            aa = max(0, min(255, 255 - int(round(alpha))))
            px_, py_ = seg.x + x0, seg.y + y0
            st = get_style("Arial", 2, rgb, rgb, 1, None, 0,
                           outline_w=0.0, primary_alpha=aa)
            events.append(AssEvent(
                start_ms=seg.start_ms, end_ms=end_ms,
                text=f"m 0 0 l {w} 0 {w} {h} 0 {h}", style=st,
                cx=px_, cy=py_, fade=fade, layer=0,
                tags=f"\\an7\\pos({px_},{py_})\\p1"))

        rect_event(tb["strip_rect"], tb["strip_rgb"], tb["strip_alpha"])
        rect_event(tb["panel_rect"], tb["panel_rgb"], tb["panel_alpha"])
        # 条带文字: 深色, 描边同色 (视觉上无边框); 左对齐还原 PGS
        dx, dy, dxmin = tb["dark_c"]
        sx, sy = int(seg.x + dxmin), int(seg.y + dy)
        st_d = get_style(font, fs_s, tb["dark_rgb"], tb["dark_rgb"], 1, None, 0)
        events.append(AssEvent(
            start_ms=seg.start_ms, end_ms=end_ms,
            text="\n".join(strip_texts), style=st_d,
            cx=sx, cy=sy, fade=fade, layer=1,
            tags=f"\\an4\\pos({sx},{sy})"))
        # 面板文字: 亮色 + 深色描边; 逐行左对齐 + 按行宽 \fscx 收缩防溢出
        # (整段 \N 拼接共用一个字号会使最长行超出面板宽度, 故逐行还原)
        bx, by, bxmin = tb["bright_c"]
        st_p = get_style(font, fs_p, tb["bright_rgb"], (0, 0, 0), 1, None, 0)
        for t, b in panel_items:
            px_ = int(seg.x + b[0] - 24 + cx_crop)
            py_ = int(seg.y + (b[1] + b[3]) / 2.0 - 24 + cy_crop)
            _hs = ""
            _ow = b[2] - b[0]
            _chs = [c for c in t if not c.isspace()]
            _cjk = sum(1 for c in _chs if ord(c) > 0x2E00)
            _u = (sum(1.0 if ord(c) > 0x2E00 else 0.5 for c in _chs)
                  if _chs and _cjk >= 0.8 * len(_chs) else 0)
            _nat = _u * fs_p * 0.76      # CJK 自然字宽≈0.76×字号 (实测)
            if _ow > 0 and _nat > 0:
                _sc = _ow / _nat
                if 0.5 <= _sc <= 0.93 or 1.08 <= _sc <= 1.3:
                    _hs = f"\\fscx({int(round(_sc * 100))})"
            events.append(AssEvent(
                start_ms=seg.start_ms, end_ms=end_ms, text=t, style=st_p,
                cx=px_, cy=py_, fade=fade, layer=1,
                tags=f"\\an4\\pos({px_},{py_}){_hs}"))
        stats["two_band"] += 1
        log(f"  [双层卡 @{seg.start_ms}ms] 条带={strip_texts[0][:10]!r} "
            f"面板={panel_texts[0][:10]!r}")
        return True

    def try_bands(track, seg, info, items, font, fs, end_ms):
        r"""多色带卡片 (>=2 条紧邻色带): 逐带矢量背景 + 逐带文字 (各自字号/颜色)。

        修复 _detect_two_band 因文字色跨带串色而漏检的卡 (如 "工程概况":
        浅灰带+黑面板, 但浅色标题与浅色小字同量化色)。带背景用 \p1 矩形,
        文字按行中心归入色带, 每带单独测字号并取带内对比色作文字色。
        """
        bands = _detect_bands(info)
        if len(bands) < 2:
            return False
        fade = info["fade"]
        cx_crop = seg.crop[0] if seg.crop else 0
        cy_crop = seg.crop[1] if seg.crop else 0
        # 末带向下扩展, 覆盖未归带的下方面板文字 (背景与文字同带还原)
        if items:
            maxc = max((b[1] + b[3]) / 2.0 - 24 + cy_crop for _t, _s, b in items)
            last = bands[-1]
            if maxc + 6 > last["rect"][3]:
                last["rect"] = (last["rect"][0], last["rect"][1],
                                last["rect"][2], int(maxc) + 6)
        for bd in bands:
            x0, y0, x1, y1 = bd["rect"]
            w, h = x1 - x0 + 1, y1 - y0 + 1
            px_, py_ = seg.x + x0, seg.y + y0
            aa = max(0, min(255, 255 - int(round(bd.get("alpha", 255)))))
            st = get_style("Arial", 2, bd["rgb"], bd["rgb"], 1, None, 0,
                           outline_w=0.0, primary_alpha=aa)
            events.append(AssEvent(
                start_ms=seg.start_ms, end_ms=end_ms,
                text=f"m 0 0 l {w} 0 {w} {h} 0 {h}", style=st,
                cx=px_, cy=py_, fade=fade, layer=0,
                tags=f"\\an7\\pos({px_},{py_})\\p1"))
        used = False
        for bd in bands:
            by0, by1 = bd["rect"][1], bd["rect"][3]
            grp = [(t, b) for t, _s, b in items
                   if by0 <= (b[1] + b[3]) / 2.0 - 24 + cy_crop <= by1]
            if not grp:
                continue
            hs = []
            for t, b in grp:
                hs += _text_ink_heights(track, seg, info, [(t, 1.0, b)])
            if hs:
                hs.sort()
                g = int(round(hs[len(hs) // 2] / K_INK.get(font, 1.0)))
            else:
                g = fs
            g = max(FS_MIN, min(FS_MAX, g))
            # 墨水掩膜误 capture 底条时用行框高封顶 (与通用路径一致)
            _lh = sorted(b[3] - b[1] for _t, b in grp if b[3] > b[1])
            if _lh:
                g = min(g, max(FS_MIN, int(round(
                    (_lh[len(_lh) // 2] * 0.83) / K_INK.get(font, 1.0)))))
            tcol = bd.get("text_rgb") or info["text_rgb"]
            outline = (0, 0, 0) if _lum(tcol) > 128 else (255, 255, 255)
            for t, b in grp:
                ox, oy = int(b[0]) - 24 + cx_crop, int(b[1]) - 24 + cy_crop
                px_, py_ = seg.x + ox, seg.y + oy
                # 横向收缩还原 (与通用路径同逻辑): 收缩字宽用 \fscx 拉回原宽
                _hs = ""
                _ow = b[2] - b[0]
                _chs = [c for c in t if not c.isspace()]
                _cjk = sum(1 for c in _chs if ord(c) > 0x2E00)
                _u = (sum(1.0 if ord(c) > 0x2E00 else 0.5 for c in _chs)
                      if _chs and _cjk >= 0.8 * len(_chs) else 0)
                _nat = _u * g * 0.76      # CJK 自然字宽≈0.76×字号 (实测)
                if _ow > 0 and _nat > 0:
                    _sc = _ow / _nat
                    if 0.5 <= _sc <= 0.93 or 1.08 <= _sc <= 1.3:
                        _hs = f"\\fscx({int(round(_sc * 100))})"
                st = get_style(font, g, tcol, outline, 1, None, 0)
                events.append(AssEvent(
                    start_ms=seg.start_ms, end_ms=end_ms, text=t, style=st,
                    cx=px_, cy=py_, fade=fade, layer=1,
                    tags=f"\\an7\\pos({px_},{py_}){_hs}"))
            used = True
        if not used:
            return False
        stats["bands"] += 1
        log(f"  [多色带卡 @{seg.start_ms}ms] 带数={len(bands)} "
            + " | ".join(f"{b['rgb']}" for b in bands))
        return True

    def try_mixed_size(track, seg, info, items, font, fs, end_ms):
        r"""混合字号片段 (框内小字 + 框外/异号大字, 如 "建筑师事务所 空间")。

        _merge_lines 会把同一视觉行上不同大小的检测框并成一行, 只剩一个
        包围盒 -> 整行被迫用同一 (偏大) 字号, 导致溢出屏幕、压没底块。
        这里改用合并前的原始检测框: 底块照常矢量渲染, 文字逐框以各自
        墨水高度/位置输出。仅当 >=2 框、高度差 >=1.5 且水平不重叠才触发。
        """
        if len(items) < 2 or info["box_rgb"] is None:
            return False
        hs = [b[3] - b[1] for _, _, b in items]
        if max(hs) < 1.5 * max(1, min(hs)):
            return False
        order = sorted(items, key=lambda it: it[2][0])
        for a, b in zip(order, order[1:]):      # 需水平不重叠 (独立元素)
            if b[2][0] < a[2][2]:
                return False
        fade = info["fade"]
        text_rgb = info["text_rgb"]
        outline = (0, 0, 0) if _lum(text_rgb) > 128 else (255, 255, 255)
        bbox = _box_rect(info, info["box_rgb"])
        if bbox is None:
            return False
        x0, y0, x1, y1 = bbox
        rw, rh = x1 - x0 + 1, y1 - y0 + 1
        rx, ry = seg.x + x0, seg.y + y0
        back_alpha = max(0, min(255, 255 - int(round(info["box_alpha"]))))
        if back_alpha > 8:
            st_rect = get_style("Arial", 2, info["box_rgb"], info["box_rgb"],
                                1, None, 0, outline_w=0.0,
                                primary_alpha=back_alpha)
            events.append(AssEvent(
                start_ms=seg.start_ms, end_ms=end_ms,
                text=f"m 0 0 l {rw} 0 {rw} {rh} 0 {rh}",
                style=st_rect, cx=rx, cy=ry, fade=fade, layer=0,
                tags=f"\\an7\\pos({rx},{ry})\\p1"))
        cx_crop = seg.crop[0] if seg.crop else 0
        cy_crop = seg.crop[1] if seg.crop else 0
        for txt, _sc, b in order:
            ink = _text_ink_heights(track, seg, info, [(txt, _sc, b)])
            ink_i = ink[0] if ink else 0
            fs_i = int(round(ink_i / K_INK.get(font, 1.0))) if ink_i else fs
            fs_i = max(FS_MIN, min(FS_MAX, fs_i))
            ox, oy = int(b[0]) - 24 + cx_crop, int(b[1]) - 24 + cy_crop
            px_, py_ = seg.x + ox, seg.y + oy
            st = get_style(font, fs_i, text_rgb, outline, 1, None, 0)
            events.append(AssEvent(
                start_ms=seg.start_ms, end_ms=end_ms, text=txt,
                style=st, cx=px_, cy=py_, fade=fade, layer=1,
                tags=f"\\an7\\pos({px_},{py_})"))
        stats["mixed"] += 1
        log(f"  [混合字号 @{seg.start_ms}ms] " +
            " | ".join(f"{t!r} h{b[3] - b[1]:.0f}" for t, _, b in order))
        return True

    def try_vertical(track, seg, info, lines, text, font, fs, end_ms):
        r"""竖排文字: 墨水包围盒高>>宽且行向投影带数==字数时逐字竖排还原。

        竖排招牌/店名 (如 "旅\n馆") OCR 常并成单行, 横排渲染会丢失竖列结构、
        坐标也对不上。这里用行向投影把墨水切成与字数相等的行带, 每字以
        \an5\pos 落到各自行带中心, 底块照常矢量矩形还原。
        """
        mi = _text_mask_img(track, seg, info)
        if mi is None:
            return False
        ys, xs = np.where(mi)
        if not len(xs):
            return False
        w = int(xs.max() - xs.min() + 1)
        h = int(ys.max() - ys.min() + 1)
        if h < 1.4 * w:                      # 非竖排 (横排交给其他分支)
            return False
        chars = [c for c in text if not c.isspace()]
        if len(chars) < 2:
            return False
        rows = mi.any(axis=1)
        bands: list = []
        s = None
        for y in range(rows.shape[0]):
            if rows[y] and s is None:
                s = y
            elif not rows[y] and s is not None:
                bands.append([s, y - 1])
                s = None
        if s is not None:
            bands.append([s, rows.shape[0] - 1])
        merged: list = []                    # 合并抗锯齿断连 (间隙<=3)
        for b in bands:
            if merged and b[0] - merged[-1][1] <= 3:
                merged[-1][1] = b[1]
            else:
                merged.append(b)
        merged = [b for b in merged if b[1] - b[0] >= 4]
        if len(merged) != len(chars):
            return False
        fade = info["fade"]
        text_rgb = info["text_rgb"]
        outline = (0, 0, 0) if _lum(text_rgb) > 128 else (255, 255, 255)
        cx_crop = seg.crop[0] if seg.crop else 0
        cy_crop = seg.crop[1] if seg.crop else 0
        if info["box_rgb"] is not None:
            bb = _box_rect(info, info["box_rgb"])
            if bb is not None:
                x0, y0, x1, y1 = bb
                rw, rh = x1 - x0 + 1, y1 - y0 + 1
                rx, ry = seg.x + x0, seg.y + y0
                back_alpha = max(0,
                                  min(255, 255 - int(round(info["box_alpha"]))))
                if back_alpha > 8:
                    st_rect = get_style(
                        "Arial", 2, info["box_rgb"], info["box_rgb"], 1, None, 0,
                        outline_w=0.0, primary_alpha=back_alpha)
                    events.append(AssEvent(
                        start_ms=seg.start_ms, end_ms=end_ms,
                        text=f"m 0 0 l {rw} 0 {rw} {rh} 0 {rh}",
                        style=st_rect, cx=rx, cy=ry, fade=fade, layer=0,
                        tags=f"\\an7\\pos({rx},{ry})\\p1"))
        ccx = (xs.min() + xs.max()) / 2.0    # 单列: 列中心共用
        for ch, (ya, yb) in zip(chars, merged):
            bh = yb - ya + 1
            fs_i = int(round(bh / K_INK.get(font, 1.0)))
            fs_i = max(FS_MIN, min(FS_MAX, fs_i))
            px = int(seg.x + ccx - 24 + cx_crop)
            py = int(seg.y + (ya + yb) / 2.0 - 24 + cy_crop)
            st = get_style(font, fs_i, text_rgb, outline, 1, None, 0)
            events.append(AssEvent(
                start_ms=seg.start_ms, end_ms=end_ms, text=ch, style=st,
                cx=px, cy=py, fade=fade, layer=1,
                tags=f"\\an5\\pos({px},{py})"))
        stats["vertical"] += 1
        log(f"  [竖排 @{seg.start_ms}ms] {''.join(chars)} x{len(chars)}")
        return True

    def try_tilted(track, seg, info, img, lines, font, fs, end_ms):
        r"""倾斜特效字: 文字墨水 PCA 主方向偏角 >=6° 时整体旋转还原。

        片头 "二十世纪福克斯电影公司" 等 logo 字沿倾斜基线排布, 水平渲染
        会失真。这里用 \frz 把整块文字绕质心旋转回原角度; 若有底块, 底块
        四角同步旋转 (矢量多边形) 保持与文字一致。
        """
        # 把连通域按 bbox 邻近聚成若干空间组, 取墨水最多的一组做 PCA。
        # 避免多组分离文字 (如片头字幕块 + 远处单独一行) 把整体主方向拉成
        # 斜角, 造成水平排版被误判为倾斜。单一连续文字块不受影响。
        img_p = img
        comps = _char_components(img < 128)
        if comps:
            groups: list = []
            for c in sorted(comps, key=lambda c: -c[4]):
                for g in groups:
                    gx0 = min(a[0] for a in g) - 40
                    gx1 = max(a[2] for a in g) + 40
                    gy0 = min(a[1] for a in g) - 40
                    gy1 = max(a[3] for a in g) + 40
                    if (c[0] <= gx1 and c[2] >= gx0 and
                            c[1] <= gy1 and c[3] >= gy0):
                        g.append(c)
                        break
                else:
                    groups.append([c])
            g = max(groups, key=lambda gc: sum(a[4] for a in gc))
            m = np.zeros(img.shape, dtype=bool)
            for c in g:
                m[max(0, c[1] - 4):c[3] + 5, max(0, c[0] - 4):c[2] + 5] = True
            img_p = np.where(m, img, 255)
        r = _ink_pca(img_p)
        if r is None:
            return False
        ang, cx_i, cy_i, _bb = r
        # 细长比: 真倾斜 logo 是细长斜带 (主/次轴长度比大), 而多行水平块接近
        # 方块 (比值小)。用该比值区分, 避免水平排版因轻微噪声被误判倾斜。
        _mi2 = img_p < 128
        _ys, _xs = np.where(_mi2)
        _ratio = 0.0
        if len(_xs) >= 20:
            _pts = np.stack([_xs, _ys], 1).astype(np.float64)
            _cov = np.cov((_pts - _pts.mean(0)).T)
            _wv = np.sort(np.linalg.eigvalsh(_cov))[::-1]
            _ratio = float(np.sqrt(_wv[0] / max(_wv[1], 1e-9)))
        # 只处理明显倾斜 (logo 类); 排除竖排与水平排版
        if abs(ang) < 8 or abs(ang) > 45 or _ratio < 2.5:
            return False
        if (_bb[3] - _bb[1]) > (_bb[2] - _bb[0]):
            return False
        fade = info["fade"]
        text_rgb = info["text_rgb"]
        outline = (0, 0, 0) if _lum(text_rgb) > 128 else (255, 255, 255)
        cx_crop = seg.crop[0] if seg.crop else 0
        cy_crop = seg.crop[1] if seg.crop else 0
        th = np.radians(ang)           # 底块四角旋转, 与文字 \frz 视觉方向一致
        if info["box_rgb"] is not None:
            bb = _box_rect(info, info["box_rgb"])
            if bb is not None:
                x0, y0, x1, y1 = bb
                rcx, rcy = (x0 + x1) / 2.0, (y0 + y1) / 2.0
                corners = [(x0, y0), (x1, y0), (x1, y1), (x0, y1)]
                pts = []
                for px_, py_ in corners:
                    dx, dy = px_ - rcx, py_ - rcy
                    pts.append((dx * np.cos(th) - dy * np.sin(th),
                                dx * np.sin(th) + dy * np.cos(th)))
                scx = seg.x + rcx + cx_crop
                scy = seg.y + rcy + cy_crop
                back_alpha = max(0, min(255, 255 - int(round(info["box_alpha"]))))
                st_rect = get_style("Arial", 2, info["box_rgb"], info["box_rgb"],
                                    1, None, 0, outline_w=0.0,
                                    primary_alpha=back_alpha)
                path = "m %.0f %.0f" % pts[0] + \
                    "".join(" l %.0f %.0f" % p for p in pts[1:])
                events.append(AssEvent(
                    start_ms=seg.start_ms, end_ms=end_ms, text=path,
                    style=st_rect, cx=scx, cy=scy, fade=fade, layer=0,
                    tags=f"\\an5\\pos({scx},{scy})\\p1"))
        text = "\n".join(t for t, _, _ in lines).strip()
        px = int(seg.x + cx_i - 24 + cx_crop)
        py = int(seg.y + cy_i - 24 + cy_crop)
        # 字号: 倾斜文字的行向墨水高含基线爬升量, 会高估字高 -> 用抗倾斜的
        # 列高中位数 (单字高) 测量, 避免渲染字号偏大。
        ub = (min(b[0] for _, _, b in lines), min(b[1] for _, _, b in lines),
              max(b[2] for _, _, b in lines), max(b[3] for _, _, b in lines))
        ink_t = _ink_col_median(track, seg, info, ub)
        fs_t = int(round(ink_t / K_INK.get(font, 1.0))) if ink_t else fs
        # CJK 全角: 字宽≈字号, 用 "行宽/字数" 作下限, 防止列高测量偏小
        _nch = max(1, len(text.replace("\n", "").replace("\r", "")))
        fs_adv = (ub[2] - ub[0]) / _nch
        fs_t = int(round(max(fs_t, fs_adv)))
        fs_t = max(FS_MIN, min(FS_MAX, fs_t))
        st = get_style(font, fs_t, text_rgb, outline, 1, None, 0, angle=-ang)
        events.append(AssEvent(
            start_ms=seg.start_ms, end_ms=end_ms, text=text, style=st,
            cx=px, cy=py, fade=fade, layer=1,
            tags=f"\\an5\\pos({px},{py})\\frz({-ang:.1f})"))
        stats["tilted"] += 1
        log(f"  [倾斜特效 @{seg.start_ms}ms] ang={ang:.1f} {text[:14]!r}")
        return True

    total = max(1, n_seg)
    done = 0
    for track in tracks:
        for seg in track.segments:
            done += 1
            if progress:
                progress(done, total)
            end_ms = seg.end_ms if seg.end_ms is not None else track.end_ms
            if end_ms is None or end_ms <= seg.start_ms:
                end_ms = seg.start_ms + 200

            # 颜色 / 底块 / 淡变 + 代表帧 (先分析, 渲染依赖其输出)
            info = analyze_segment(track, seg, cache, snaps, display_sets)
            if info is None:
                stats["skip_invisible"] += 1
                continue

            img = render_segment_gray(track, seg, info["rep_pix"],
                                      info["rep_pal"])
            if img is None:
                stats["skip_render"] += 1
                continue
            lines, items, score = ocr.recognize_lines_and_items(img)
            text = "\n".join(t for t, _, _ in lines).strip()
            if not text:
                stats["skip_empty"] += 1
                continue
            if score < min_score:
                log(f"  [低置信度 {score:.2f}] {text[:30]!r} — 已保留")
                stats["low_conf"] += 1

            font = pick_font(text)

            # 字号: 实测文字像素墨水高度 / libass 渲染系数 (见 K_INK)。
            # 旧实现 (OCR 行框高直接当字号) 渲染出来偏小 ~22%: OCR 检测框
            # 含 ~20% 边距膨胀, 且 libass 字号单位并不等于像素高度。
            ink_hs = _text_ink_heights(track, seg, info, lines)
            if ink_hs:
                ink_hs.sort()
                med_ink = ink_hs[len(ink_hs) // 2]
            else:
                heights = sorted(b[3] - b[1] for _, _, b in lines if b[3] > b[1])
                # 0.83: OCR 检测框 ≈ 1.2 × 墨水高 (本机实测均值)
                med_ink = heights[len(heights) // 2] * 0.83 if heights else 0
            _, vis_h = _visible_rect(track, seg)
            fs = int(round(med_ink / K_INK.get(font, 1.0))) if med_ink else 32
            fs = max(FS_MIN, min(FS_MAX, fs, (vis_h * 2) if vis_h > 0 else FS_MAX))
            # 墨水掩膜有时误 capture 半透明底条 (其高度远大于 OCR 行框), 会把
            # 底条高当字高 -> 字号偏大。用行框高换算的字号封顶纠偏。
            if lines:
                _lh = sorted(b[3] - b[1] for _, _, b in lines if b[3] > b[1])
                if _lh:
                    fs_lb = int(round((_lh[len(_lh) // 2] * 0.83) /
                                      K_INK.get(font, 1.0)))
                    fs = min(fs, fs_lb)
            # 横向收缩还原: 原文按收缩字宽 (如 80%) 排版时, 全角字宽会超长,
            # 用 \fscx 按 "原行宽/自然字宽" 横向缩放。仅单行横排文字。
            hscale_tag = ""
            if len(lines) == 1:
                b0 = lines[0][2]
                ow, oh = b0[2] - b0[0], b0[3] - b0[1]
                if ow > oh:
                    _chs = [c for c in text if not c.isspace()]
                    # 仅对 CJK 为主的文字做字宽缩放 (0.5em/char 模型不适用于拉丁)
                    _cjk = sum(1 for c in _chs if ord(c) > 0x2E00)
                    if _chs and _cjk >= 0.8 * len(_chs):
                        _units = sum(1.0 if ord(c) > 0x2E00 else 0.5
                                     for c in _chs)
                    else:
                        _units = 0
                    # CJK 自然字宽≈0.76×字号 (实测), 归一化后正常文字 sc≈1
                    _nat = _units * fs * 0.76
                    if ow > 0 and _nat > 0:
                        _sc = ow / _nat
                        if 0.5 <= _sc <= 0.93 or 1.08 <= _sc <= 1.3:
                            hscale_tag = f"\\fscx({int(round(_sc * 100))})"

            # 第一步: 位置门控。正常对白固定在底部高度且水平居中; 这类字幕
            # 一律不加底色 (底色/边框只属于位置不固定的特效字幕)。用文字墨水
            # 包围盒中心判定, 不受裁剪框/整帧尺寸影响。
            is_fixed = False
            ys_, xs_ = np.where(img < 128)
            if len(xs_):
                cx_crop = seg.crop[0] if seg.crop else 0
                cy_crop = seg.crop[1] if seg.crop else 0
                ccx = seg.x + (xs_.min() + xs_.max()) / 2.0 - 24 + cx_crop
                ccy = seg.y + (ys_.min() + ys_.max()) / 2.0 - 24 + cy_crop
                is_fixed = (0.70 * fh <= ccy <= 0.995 * fh and
                            abs(ccx - fw / 2.0) <= 0.20 * fw)
            if is_fixed:
                info["box_rgb"] = None

            # 竖排招牌字: 高>>宽且行数==字数时逐字竖排还原。必须优先于双层卡/
            # 多色带分支, 否则纯竖排招牌会被这些分支抢先判成横排 (坐标/方向全错)。
            if not is_fixed and try_vertical(track, seg, info, lines, text,
                                             font, fs, end_ms):
                continue

            # 按字布局 (全墨水连通域 + 整段OCR切片): 处理混排招牌 (横排+侧边异色
            # 竖列)。字形取自整段 OCR 文本而非逐块识别, 不会引入错字; 字块数与
            # 字符数不匹配时自动放弃, 回退常规横排分支。
            if not is_fixed and try_column_layout(track, seg, info, text,
                                                  font, img, end_ms):
                continue

            # 双层卡片 (色带 + 面板): 多事件矢量还原, 优先于单底块。不再以
            # box_rgb 为前提 —— 多色带卡片单色覆盖率不足 0.6 时 box 为 None,
            # 旧门控会让这类卡丢失底图。仅对位置不固定的特效字幕启用。
            if not is_fixed and try_two_band(track, seg, info, lines,
                                             font, fs, end_ms):
                continue

            # 多色带卡片 (行主色分割): 无单底块但有多条紧邻色带的特效卡
            if not is_fixed and info["box_rgb"] is None and try_bands(
                    track, seg, info, items, font, fs, end_ms):
                continue

            # 混合字号 (框内小字 + 框外/异号大字): 按原始检测框逐个还原
            if info["box_rgb"] is not None and try_mixed_size(
                    track, seg, info, items, font, fs, end_ms):
                continue

            # 第二步: 位置不固定的倾斜特效字 (logo 类) 整体旋转还原
            if not is_fixed and try_tilted(track, seg, info, img, lines,
                                           font, fs, end_ms):
                continue

            text_rgb = info["text_rgb"]
            box_rgb = info["box_rgb"]
            fade = info["fade"]
            if fade:
                stats["faded"] += 1
            if box_rgb:
                stats["box"] += 1
            elif _lum(text_rgb) < 200:
                stats["colored"] += 1

            # 位置: 对象包围盒中心
            vis_w, vis_h2 = _visible_rect(track, seg)
            cx = seg.x + vis_w // 2
            cy = seg.y + vis_h2 // 2
            if cy < 0.60 * fh:
                stats["positioned"] += 1

            outline = (0, 0, 0) if _lum(text_rgb) > 128 else (255, 255, 255)
            if box_rgb:
                # 实心底块 -> p1 矢量矩形背景 (layer 0) + 文本覆盖 (layer 1)。
                # BorderStyle=4 为非标准值, 多数播放器不渲染底块; p1 矢量在
                # 所有支持 ASS 的播放器上都可靠 (与双层卡片同一机制)。
                back_alpha = max(0, min(255, 255 - int(round(info["box_alpha"]))))
                if back_alpha > 8:
                    stats["box_semi"] += 1
                bbox = _box_rect(info, box_rgb)
                if bbox is not None:
                    x0, y0, x1, y1 = bbox
                    rw, rh = x1 - x0 + 1, y1 - y0 + 1
                    rx, ry = seg.x + x0, seg.y + y0
                else:
                    rw, rh, rx, ry = vis_w, vis_h2, seg.x, seg.y
                st_rect = get_style("Arial", 2, box_rgb, box_rgb, 1, None, 0,
                                    outline_w=0.0, primary_alpha=back_alpha)
                events.append(AssEvent(
                    start_ms=seg.start_ms, end_ms=end_ms,
                    text=f"m 0 0 l {rw} 0 {rw} {rh} 0 {rh}",
                    style=st_rect, cx=rx, cy=ry, fade=fade, layer=0,
                    tags=f"\\an7\\pos({rx},{ry})\\p1"))
                st_text = get_style(font, fs, text_rgb, outline, 1, None, 0)
                events.append(AssEvent(
                    start_ms=seg.start_ms, end_ms=end_ms, text=text,
                    style=st_text, cx=cx, cy=cy, fade=fade, layer=1,
                    tags=f"\\an5\\pos({cx},{cy}){hscale_tag}"))
            else:
                st_text = get_style(font, fs, text_rgb, outline, 1, None, 0)
                events.append(AssEvent(
                    start_ms=seg.start_ms, end_ms=end_ms, text=text,
                    style=st_text, cx=cx, cy=cy, fade=fade,
                    tags=f"\\an5\\pos({cx},{cy}){hscale_tag}"))

    # 轻量合并: 同文本、位置近似 (8px 量化, 容忍复用槽重定义带来的微小位置
    # 漂移)、间隔 <= MERGE_GAP_MS 的事件链式合并为一条; 样式/淡变/位置以簇内
    # 最长事件为模板 (最具代表性), 避免 200ms 碎片决定最终样式。
    events.sort(key=lambda e: (e.start_ms, e.end_ms))
    groups: dict = {}
    for ev in events:
        key = (ev.text, (ev.cx + 4) // 8, (ev.cy + 4) // 8)
        groups.setdefault(key, []).append(ev)
    merged_events: list = []
    for key, evs in groups.items():
        evs.sort(key=lambda e: e.start_ms)
        clusters: list = []
        cur = [evs[0].start_ms, evs[0].end_ms, [evs[0]]]
        for nxt in evs[1:]:
            if nxt.start_ms - cur[1] <= MERGE_GAP_MS:
                cur[1] = max(cur[1], nxt.end_ms)
                cur[2].append(nxt)
            else:
                clusters.append(cur)
                cur = [nxt.start_ms, nxt.end_ms, [nxt]]
        clusters.append(cur)
        for start, end, members in clusters:
            tmpl = max(members, key=lambda e: e.end_ms - e.start_ms)
            fade = tmpl.fade
            if fade is None:
                fade = next((m.fade for m in members if m.fade is not None),
                            None)
            merged_events.append(AssEvent(
                start_ms=start, end_ms=end, text=tmpl.text, style=tmpl.style,
                cx=tmpl.cx, cy=tmpl.cy, fade=fade,
                tags=tmpl.tags, layer=tmpl.layer))
    merged_events.sort(key=lambda e: (e.start_ms, e.end_ms))
    n_merged = len(events) - len(merged_events)
    if n_merged:
        log(f"合并重复事件 {n_merged} 条")

    doc = AssDocument(events=merged_events, styles=styles,
                      play_x=fw, play_y=fh, stats=dict(stats))
    log(f"ASS 生成完成: {len(merged_events)} 条事件, {len(styles)} 个样式 "
        f"(底块 {stats['box']}, 双层卡 {stats['two_band']}, "
        f"淡变 {stats['faded']}, 非底部定位 {stats['positioned']})")
    return doc