"""
sup_parser.py — Blu-ray PGS (.sup) 图形字幕解析器（纯 Python 实现）。

格式参考（多来源交叉验证）:
  - blog.thescorpius.com "Presentation Graphic Stream (SUP files) BluRay Subtitle Format"
  - US Patent US20090185789 / US7912305
  - macSubtitleOCR-gui (Swift) PGS 解析实现
  - img-to-pgs-sup (Python) PGS 生成实现

每个段 (segment) 由 13 字节头 + 负载组成:
  Magic(2) = "PG" (0x50 0x47) | PTS(4, 90kHz) | DTS(4, 通常为0)
  | SegmentType(1) | SegmentSize(2, 大端, 负载长度)

段类型:
  0x14 PDS  调色板定义
  0x15 ODS  对象(位图)定义, 可分片
  0x16 PCS  显示合成(控制段)
  0x17 WDS  窗口定义
  0x80 END  显示集结束
"""
from __future__ import annotations

import struct
from dataclasses import dataclass, field
from typing import Optional

MAGIC = b"PG"
HEADER_SIZE = 13
PTS_HZ = 90_000

SEG_PDS = 0x14
SEG_ODS = 0x15
SEG_PCS = 0x16
SEG_WDS = 0x17
SEG_END = 0x80

# PCS 合成状态
STATE_NORMAL = 0x00
STATE_ACQUISITION_POINT = 0x40
STATE_EPOCH_START = 0x80

# ODS 分片标志
ODS_FIRST = 0x80
ODS_LAST = 0x40

# 合理性检查上限, 防止损坏数据导致巨大内存分配
MAX_OBJECT_DIM = 8192
MAX_OBJECT_PIXELS = 4096 * 4096


class SupFormatError(Exception):
    """SUP 文件不是有效的 PGS 流。"""


@dataclass
class CompositionObject:
    object_id: int
    window_id: int
    x: int
    y: int
    crop: Optional[tuple] = None  # (x, y, w, h) 当裁剪标志置位时


@dataclass
class PCS:
    pts: int
    width: int
    height: int
    composition_number: int
    state: int
    palette_update: bool
    palette_id: int
    objects: list = field(default_factory=list)


@dataclass
class PDS:
    palette_id: int
    version: int
    # index -> (Y, Cr, Cb, alpha)
    entries: dict = field(default_factory=dict)


@dataclass
class ODS:
    object_id: int
    version: int
    is_first: bool
    is_last: bool
    width: int
    height: int
    rle: bytearray = field(default_factory=bytearray)


@dataclass
class DisplaySet:
    """一个显示集: 从一个 PCS 到其后的 END。"""
    pts: int
    pcs: Optional[PCS] = None
    palettes: list = field(default_factory=list)   # list[PDS]
    objects: list = field(default_factory=list)    # list[ODS] (已合并分片)


# ---------------------------------------------------------------------------
# 各段负载解析
# ---------------------------------------------------------------------------

def _parse_pcs(data: bytes, pts: int) -> PCS:
    if len(data) < 11:
        raise SupFormatError("PCS 段长度不足")
    width, height = struct.unpack_from(">HH", data, 0)
    frame_rate = data[4]  # 通常为 0x10, 忽略
    comp_number = struct.unpack_from(">H", data, 5)[0]
    state = data[7]
    palette_update = bool(data[8] & 0x80)
    palette_id = data[9]
    num_objects = data[10]

    objects = []
    off = 11
    for _ in range(num_objects):
        if off + 8 > len(data):
            break
        object_id = struct.unpack_from(">H", data, off)[0]
        window_id = data[off + 2]
        crop_flag = data[off + 3]
        x = struct.unpack_from(">H", data, off + 4)[0]
        y = struct.unpack_from(">H", data, off + 6)[0]
        off += 8
        crop = None
        # 裁剪标志: 规范写 0x40, 部分实现用 0x80, 两者都接受
        if crop_flag & 0xC0 and off + 8 <= len(data):
            cx, cy, cw, ch = struct.unpack_from(">HHHH", data, off)
            off += 8
            if cw > 0 and ch > 0:
                crop = (cx, cy, cw, ch)
        objects.append(CompositionObject(object_id, window_id, x, y, crop))

    return PCS(pts=pts, width=width, height=height,
               composition_number=comp_number, state=state,
               palette_update=palette_update, palette_id=palette_id,
               objects=objects)


def _parse_pds(data: bytes) -> PDS:
    if len(data) < 2:
        raise SupFormatError("PDS 段长度不足")
    palette_id = data[0]
    version = data[1]
    entries = {}
    off = 2
    # 每项 5 字节: EntryID, Y, Cr, Cb, Alpha
    while off + 5 <= len(data):
        idx = data[off]
        y, cr, cb, alpha = data[off + 1], data[off + 2], data[off + 3], data[off + 4]
        entries[idx] = (y, cr, cb, alpha)
        off += 5
    return PDS(palette_id=palette_id, version=version, entries=entries)


def _parse_ods(data: bytes) -> ODS:
    if len(data) < 4:
        raise SupFormatError("ODS 段长度不足")
    object_id = struct.unpack_from(">H", data, 0)[0]
    version = data[2]
    flags = data[3]
    is_first = bool(flags & ODS_FIRST)
    is_last = bool(flags & ODS_LAST)

    if is_first:
        # 首片: DataLength(3, 含宽高4字节) + Width(2) + Height(2), 之后是 RLE
        if len(data) < 11:
            raise SupFormatError("ODS 首片段长度不足")
        width, height = struct.unpack_from(">HH", data, 7)
        rle = bytearray(data[11:])
    else:
        # 后续片: 只有 RLE 数据
        width = height = 0
        rle = bytearray(data[4:])

    if not (0 < width <= MAX_OBJECT_DIM and 0 < height <= MAX_OBJECT_DIM
            and width * height <= MAX_OBJECT_PIXELS):
        if is_first:
            raise SupFormatError(f"ODS 对象尺寸不合理: {width}x{height}")
    return ODS(object_id=object_id, version=version, is_first=is_first,
               is_last=is_last, width=width, height=height, rle=rle)


# ---------------------------------------------------------------------------
# RLE 解码
# ---------------------------------------------------------------------------

def decode_rle(rle: bytes, width: int, height: int) -> bytearray:
    """PGS RLE 解码为调色板索引像素数组 (width*height, 0=透明)。

    编码规则 (按行):
      C              单个颜色 C 像素 (C != 0)
      00 00          行结束
      00 0L LLLLLL   L 个透明像素 (L 为 1..63, 或 2 字节扩展至 16383)
      00 1L LLLLLL   L 个颜色像素, 后跟 1 字节颜色
      (0x40 位: 长度扩展为 14 位; 0x80 位: 跟随颜色字节)
    """
    if not (0 < width <= MAX_OBJECT_DIM and 0 < height <= MAX_OBJECT_DIM
            and width * height <= MAX_OBJECT_PIXELS):
        raise SupFormatError(f"RLE 尺寸不合理: {width}x{height}")
    pixels = bytearray(width * height)  # 0 = 透明
    i, n = 0, len(rle)
    x = y = 0

    def put(color: int, run: int):
        nonlocal x
        if y < height and x < width and run > 0:
            cnt = min(run, width - x)
            if color != 0:
                base = y * width + x
                pixels[base:base + cnt] = bytes([color]) * cnt
        x += run

    while i < n and y < height:
        b = rle[i]
        i += 1
        if b != 0:
            put(b, 1)
            continue
        if i >= n:
            break
        flags = rle[i]
        i += 1
        if flags == 0:  # 00 00 -> 行结束
            x = 0
            y += 1
            continue
        run = flags & 0x3F
        if flags & 0x40:
            if i >= n:
                break
            run = (run << 8) | rle[i]
            i += 1
        color = 0
        if flags & 0x80:
            if i >= n:
                break
            color = rle[i]
            i += 1
        put(color, run)

    return pixels


# ---------------------------------------------------------------------------
# 文件级解析: 段流 -> 显示集列表
# ---------------------------------------------------------------------------

def parse_sup(data: bytes) -> list:
    """解析整个 .sup 文件, 返回 DisplaySet 列表 (PCS..END 为一组)。

    对损坏/偏移的数据做前向重同步: 在预期位置找不到 "PG" 魔数时,
    向后扫描下一个合法的 "PG" 段头。
    """
    display_sets: list[DisplaySet] = []
    pos = 0
    n = len(data)
    current: Optional[DisplaySet] = None
    warned = False

    while pos + HEADER_SIZE <= n:
        if data[pos:pos + 2] != MAGIC:
            # 重同步: 向后找下一个 "PG"
            nxt = data.find(MAGIC, pos + 1)
            if nxt < 0:
                break
            if not warned:
                warned = True
            pos = nxt
            continue

        _magic, pts, _dts, seg_type, seg_len = struct.unpack_from(">2sIIBH", data, pos)
        payload_start = pos + HEADER_SIZE
        payload_end = min(payload_start + seg_len, n)
        if payload_end < payload_start + seg_len:
            break  # 文件在段中间截断
        payload = data[payload_start:payload_end]
        pos = payload_end

        try:
            if seg_type == SEG_PCS:
                current = DisplaySet(pts=pts, pcs=_parse_pcs(payload, pts))
            elif seg_type == SEG_PDS:
                if current is not None:
                    current.palettes.append(_parse_pds(payload))
            elif seg_type == SEG_ODS:
                if current is not None:
                    ods = _parse_ods(payload)
                    if ods.is_first:
                        current.objects.append(ods)
                    elif current.objects:
                        # 追加到同一对象的分片
                        current.objects[-1].rle.extend(ods.rle)
            elif seg_type == SEG_END:
                if current is not None and current.pcs is not None:
                    display_sets.append(current)
                current = None
            # WDS 对 OCR 无影响, 跳过
        except SupFormatError:
            # 单个段损坏: 丢弃当前显示集, 继续
            current = None
            continue

    if not display_sets:
        raise SupFormatError("文件中没有完整的显示集 (不是有效的 SUP/PGS 字幕?)")
    return display_sets


def parse_sup_file(path: str) -> list:
    with open(path, "rb") as f:
        return parse_sup(f.read())