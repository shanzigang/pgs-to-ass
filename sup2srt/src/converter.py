"""
converter.py — 显示集分组、位图渲染与 SRT 生成。

流程:
  1. parse_sup()        -> DisplaySet 列表
  2. group_cues()       -> Cue 列表 (一个 Cue = 一条字幕)
  3. render_cue()       -> 灰度 numpy 数组 (白底黑字, 适合 OCR)
  4. OCR 引擎识别文字
  5. 去重/合并 -> 写 SRT
"""
from __future__ import annotations

from dataclasses import dataclass, field
from typing import Callable, Optional

from .sup_parser import (
    DisplaySet, STATE_ACQUISITION_POINT,
    decode_rle, parse_sup_file,
)

try:
    import numpy as np
except ImportError:  # pragma: no cover
    np = None

MIN_DURATION_MS = 200        # SRT 条目最短时长
UNCLOSED_TAIL_MS = 2000      # 文件结束时仍未关闭的字幕, 默认延续时长
DEFAULT_MIN_SCORE = 0.50     # OCR 平均置信度低于此值的条目被丢弃


@dataclass
class Cue:
    start_ms: int
    end_ms: Optional[int]
    sets: list = field(default_factory=list)  # list[DisplaySet]


@dataclass
class SrtEntry:
    index: int
    start_ms: int
    end_ms: int
    text: str


# ---------------------------------------------------------------------------
# 1. 显示集 -> 字幕线索 (Cue)
# ---------------------------------------------------------------------------

def group_cues(display_sets: list) -> list:
    """按显示规则把 DisplaySet 分组为 Cue。

    规则 (与主流 PGS 解析器一致):
      - PCS 对象数为 0 的显示集 = 清屏, 关闭当前 Cue;
      - 带新 ODS 对象(或首个非纯调色板更新)的显示集开启新 Cue;
      - 采集点(Acquisition Point)重复且已有打开的 Cue 时跳过(供 seeking);
      - 纯调色板更新(如淡入淡出)不关闭 Cue。
    """
    cues: list[Cue] = []
    open_cue: Optional[Cue] = None

    for ds in display_sets:
        pcs = ds.pcs
        if pcs is None:
            continue
        n_obj = len(pcs.objects)

        if n_obj == 0:
            # 清屏
            if open_cue is not None:
                open_cue.end_ms = max(ds.pts // 90, open_cue.start_ms + MIN_DURATION_MS)
                cues.append(open_cue)
                open_cue = None
            continue

        defines_new_object = any(o.is_first for o in ds.objects)
        if defines_new_object or (open_cue is None and not pcs.palette_update):
            if pcs.state == STATE_ACQUISITION_POINT and open_cue is not None:
                # 采集点重复: 画面与当前 Cue 相同, 跳过
                continue
            if open_cue is not None:
                open_cue.end_ms = max(ds.pts // 90, open_cue.start_ms + MIN_DURATION_MS)
                cues.append(open_cue)
            open_cue = Cue(start_ms=ds.pts // 90, end_ms=None)

        if open_cue is not None:
            open_cue.sets.append(ds)

    if open_cue is not None:
        last_pts = open_cue.sets[-1].pts // 90 if open_cue.sets else open_cue.start_ms
        open_cue.end_ms = max(last_pts + UNCLOSED_TAIL_MS,
                              open_cue.start_ms + MIN_DURATION_MS)
        cues.append(open_cue)

    return cues


# ---------------------------------------------------------------------------
# 2. Cue -> 灰度图像
# ---------------------------------------------------------------------------

def _merge_objects(cue: Cue):
    """按顺序回放 Cue 内所有段, 返回 (最新PCS, 调色板表, 对象表)。"""
    palettes: dict = {}   # palette_id -> entries dict
    objects: dict = {}    # object_id -> ODS
    last_pcs = None
    for ds in cue.sets:
        for pds in ds.palettes:
            palettes.setdefault(pds.palette_id, {}).update(pds.entries)
        for ods in ds.objects:
            if ods.object_id in objects:
                objects[ods.object_id].rle.extend(ods.rle)
            else:
                objects[ods.object_id] = ods
        if ds.pcs is not None:
            last_pcs = ds.pcs
    return last_pcs, palettes, objects


def _pick_palette(pcs, palettes: dict) -> dict:
    if pcs is not None and pcs.palette_id in palettes and palettes[pcs.palette_id]:
        return palettes[pcs.palette_id]
    for entries in palettes.values():
        if entries:
            return entries
    return {}


def render_cue(cue: Cue) -> Optional["np.ndarray"]:
    """把 Cue 合成渲染为白底黑字的灰度图 (H, W) uint8。

    - 透明像素 -> 白色背景
    - 亮度归一化到 0..255; 若文字整体偏亮(常见白字), 自动反转为黑字
    """
    if np is None:
        raise RuntimeError("需要 numpy")
    pcs, palettes, objects = _merge_objects(cue)
    if pcs is None or not pcs.objects:
        return None
    palette = _pick_palette(pcs, palettes)
    if not palette:
        return None

    # 解码所有被引用的对象
    decoded = {}
    for obj in pcs.objects:
        ods = objects.get(obj.object_id)
        if ods is None or ods.width <= 0 or ods.height <= 0:
            continue
        try:
            decoded[obj.object_id] = decode_rle(bytes(ods.rle), ods.width, ods.height)
        except Exception:
            continue
    if not decoded:
        return None

    # 计算合成画布尺寸 (所有对象包围盒)
    min_x = min_y = 10 ** 9
    max_x = max_y = -10 ** 9
    for obj in pcs.objects:
        if obj.object_id not in decoded:
            continue
        ods = objects[obj.object_id]
        if obj.crop:
            cx, cy, cw, ch = obj.crop
            ox0, oy0 = obj.x + cx, obj.y + cy
            w, h = cw, ch
        else:
            ox0, oy0 = obj.x, obj.y
            w, h = ods.width, ods.height
        min_x = min(min_x, ox0)
        min_y = min(min_y, oy0)
        max_x = max(max_x, ox0 + w)
        max_y = max(max_y, oy0 + h)
    if max_x <= min_x or max_y <= min_y:
        return None
    cw_, ch_ = max_x - min_x, max_y - min_y
    if cw_ * ch_ > 16_000_000:
        return None

    # 合成: 存调色板索引, -1 = 透明
    canvas = np.full((ch_, cw_), 255, dtype=np.uint8)  # 先以亮度占位
    mask = np.zeros((ch_, cw_), dtype=bool)
    lum = np.zeros((ch_, cw_), dtype=np.float32)

    for obj in pcs.objects:
        if obj.object_id not in decoded:
            continue
        ods = objects[obj.object_id]
        pix = decoded[obj.object_id]
        if obj.crop:
            cx, cy, cw2, ch2 = obj.crop
            if cx + cw2 > ods.width or cy + ch2 > ods.height:
                continue
            ox0, oy0 = obj.x + cx - min_x, obj.y + cy - min_y
            src = np.array(pix, dtype=np.uint8).reshape(ods.height, ods.width)
            src = src[cy:cy + ch2, cx:cx + cw2]
        else:
            ox0, oy0 = obj.x - min_x, obj.y - min_y
            src = np.array(pix, dtype=np.uint8).reshape(ods.height, ods.width)
        h2, w2 = src.shape
        if ox0 < 0 or oy0 < 0 or ox0 + w2 > cw_ or oy0 + h2 > ch_:
            continue
        region = canvas[oy0:oy0 + h2, ox0:ox0 + w2]
        m = mask[oy0:oy0 + h2, ox0:ox0 + w2]
        l = lum[oy0:oy0 + h2, ox0:ox0 + w2]
        opaque = src != 0
        for idx in np.unique(src[opaque]):
            entry = palette.get(int(idx))
            if entry is None:
                continue
            y_luma = entry[0]
            sel = opaque & (src == idx)
            region[sel] = y_luma
            l[sel] = y_luma
            m |= sel

    if not mask.any():
        return None

    # 亮度归一化 + 极性判断 (目标: 白底黑字)
    vals = lum[mask]
    lo, hi = float(vals.min()), float(vals.max())
    out = np.full((ch_, cw_), 255, dtype=np.uint8)
    if hi - lo < 1.0:
        # 文字为单一亮度 (常见纯色白字): 直接渲染为黑字
        out[mask] = 0
    else:
        norm = (vals - lo) / (hi - lo) * 255.0
        if float(vals.mean()) > 128.0:
            norm = 255.0 - norm  # 亮色文字为主 -> 反转为深色文字
        out[mask] = norm.astype(np.uint8)

    # 四周补白边: PGS 位图常紧贴文字边缘, 检测模型需要周围留白才能画准文本框
    pad = 24
    out = np.pad(out, ((pad, pad), (pad, pad)), constant_values=255)
    return out


# ---------------------------------------------------------------------------
# 3. SRT 输出
# ---------------------------------------------------------------------------

def fmt_timestamp(ms: int) -> str:
    if ms < 0:
        ms = 0
    h, ms = divmod(ms, 3_600_000)
    m, ms = divmod(ms, 60_000)
    s, ms = divmod(ms, 1000)
    return f"{h:02d}:{m:02d}:{s:02d},{ms:03d}"


def write_srt(entries: list, path: str) -> None:
    with open(path, "w", encoding="utf-8-sig", newline="\r\n") as f:
        for e in entries:
            f.write(f"{e.index}\n")
            f.write(f"{fmt_timestamp(e.start_ms)} --> {fmt_timestamp(e.end_ms)}\n")
            f.write(f"{e.text}\n\n")


def dedupe_merge(entries: list) -> list:
    """合并文本相同的相邻条目 (同一画面重复出现的显示集)。"""
    merged: list[SrtEntry] = []
    for e in entries:
        if merged and merged[-1].text.strip() == e.text.strip():
            merged[-1].end_ms = max(merged[-1].end_ms, e.end_ms)
        else:
            merged.append(SrtEntry(index=0, start_ms=e.start_ms,
                                   end_ms=e.end_ms, text=e.text))
    for i, e in enumerate(merged, 1):
        e.index = i
    return merged


# ---------------------------------------------------------------------------
# 4. 顶层转换流程
# ---------------------------------------------------------------------------

def convert_sup_to_srt(sup_path: str,
                       ocr,
                       log: Callable[[str], None] = print,
                       min_score: float = DEFAULT_MIN_SCORE,
                       progress: Callable[[int, int], None] = lambda a, b: None,
                       bilingual: str = "keep",
                       ) -> list:
    """完整流程: SUP 文件 -> OCR -> SrtEntry 列表。ocr 需提供 recognize(img)->(text, score)。

    bilingual: 双语字幕 (同屏多行) 处理方式 —
               keep=保留全部行(默认), top=只保留上行, bottom=只保留下行。
    """
    log(f"解析 {sup_path} ...")
    display_sets = parse_sup_file(sup_path)
    cues = group_cues(display_sets)
    log(f"共 {len(display_sets)} 个显示集, 分组为 {len(cues)} 条字幕")

    raw_entries: list[SrtEntry] = []
    total = len(cues)
    skipped_empty = 0
    skipped_low = 0

    for i, cue in enumerate(cues):
        img = render_cue(cue)
        if img is None:
            skipped_empty += 1
        else:
            text, score = ocr.recognize(img)
            text = text.strip()
            # 双语字幕: 按模式只保留上/下行 (行序为自上而下)
            if bilingual == "top":
                text = text.split("\n", 1)[0].strip()
            elif bilingual == "bottom":
                text = text.rsplit("\n", 1)[-1].strip()
            if not text:
                skipped_empty += 1
            elif score < min_score:
                skipped_low += 1
                log(f"  [低置信度 {score:.2f}] {fmt_timestamp(cue.start_ms)} {text!r} — 已保留")
                raw_entries.append(SrtEntry(0, cue.start_ms, cue.end_ms, text))
            else:
                raw_entries.append(SrtEntry(0, cue.start_ms, cue.end_ms, text))
        progress(i + 1, total)

    entries = dedupe_merge(raw_entries)
    log(f"OCR 完成: {len(entries)} 条字幕 (空白 {skipped_empty}, 低置信度 {skipped_low})")
    return entries