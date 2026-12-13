"""
vobsub_parser.py — VobSub (idx+sub, DVD 字幕) 解析、渲染与 SRT 生成。

文件格式:
  .idx  文本索引: timestamp (起始时间) + filepos (.sub 内字节偏移, 十六进制)
        + palette (16 色调色板) + size (画面尺寸)。
  .sub  图像数据: MPEG 节目流 (Program Stream)。每条字幕由一个或多个连续的
        字幕 PES 包 (stream_id 0x20-0x3F 或 0xBD) 组成, 各包 payload 拼接后
        即一个 SPU (Subtitle Packet Unit):
          [0:2]            SPU 总大小
          [2:4]            控制序列起始偏移 (control_start)
          [4:control_start) 像素 RLE 数据 (2bpp 四色, 上/下两场交错)
          [control_start:] 控制序列链: [delay:2][next:2][命令...0xFF]
        命令: 0x00/0x01 开始显示, 0x02 停止显示 (时长=delay*1024/90 ms),
        0x03 调色板映射 (2B), 0x04 alpha (2B), 0x05 显示区域 (6B),
        0x06 像素数据地址 (4B: 上场/下场字节偏移), 0xFF 结束。

计时: 起始时间取 idx timestamp (无 filepos 时取 PES PTS); 结束时间优先取
SPU 内 StopDisplay 的 delay, 缺失时回退到下一条字幕的起始时间。

兼容性说明:
  - BDSup2Sub 风格 (.sub 内 stream_id=0xBD): 每个 PES payload 首字节为
    流标记 (0x20-0x3F), 拼接时跳过;
  - 经典风格 (stream_id=0x20-0x3F): payload 无标记, 直接拼接;
  - 两种约定均会尝试, 以 SPU 大小字段/控制链校验为准。
"""
from __future__ import annotations

import bisect
import os
import re
from dataclasses import dataclass
from typing import Callable, Optional

try:
    import numpy as np
except ImportError:  # pragma: no cover
    np = None

from .converter import MIN_DURATION_MS, SrtEntry, dedupe_merge

TIMESTAMP_RE = re.compile(r"timestamp:\s*\(?\s*(\d+):(\d+):(\d+)[:.](\d+)")
FILEPOS_RE = re.compile(r"filepos:\s*([0-9a-fA-F]+)")
PALETTE_RE = re.compile(r"palette:\s*([0-9a-fA-F,\s]+)")
ID_RE = re.compile(r"id:\s*([^,\r\n]+)")
SIZE_RE = re.compile(r"size:\s*(\d+)\s*x\s*(\d+)")

# 字幕 PES 的 stream_id: DVD 字幕 0x20-0x3F, 或私有流 1 (BDSup2Sub 常用 0xBD)
_SUB_STREAM_IDS = frozenset(range(0x20, 0x40)) | {0xBD}


@dataclass
class IdxEntry:
    start_ms: int
    filepos: Optional[int] = None
    stream_id: str = ""


@dataclass
class Spu:
    data: bytes                 # 拼接后的完整 SPU 数据
    size: int                   # data[0:2]
    control_start: int          # data[2:4]
    pts: Optional[int]          # 90kHz 时钟 (来自 PES PTS)
    delay_ms: Optional[int]     # StopDisplay 给出的显示时长
    has_display: bool = False
    palette_map: tuple = (0, 1, 2, 3)   # 颜色槽 -> CLUT 索引
    alpha: tuple = (15, 15, 15, 15)
    start_col: int = 0
    end_col: int = 0
    start_row: int = 0
    end_row: int = 0
    addr_top: int = 0           # 上场像素数据字节偏移 (相对 SPU 起点)
    addr_bottom: int = 0        # 下场像素数据字节偏移


# ---------------------------------------------------------------------------
# idx 解析
# ---------------------------------------------------------------------------

def parse_idx(path: str):
    """解析 .idx 索引文件。

    返回 (entries, palette, size):
      entries: list[IdxEntry] (按起始时间排序, 多流时取条目最多的一组)
      palette: 16 个 (r,g,b) 或 None
      size: (宽, 高) 或 None
    """
    entries: list[IdxEntry] = []
    groups: dict[str, list[IdxEntry]] = {}
    palette = None
    size = None
    cur_id = ""

    with open(path, "r", encoding="utf-8", errors="replace") as f:
        for line in f:
            line = line.strip()
            if not line or line.startswith("#"):
                continue
            m = ID_RE.match(line)
            if m:
                cur_id = m.group(1).strip()
                continue
            if palette is None:
                m = PALETTE_RE.match(line)
                if m:
                    parts = [p.strip() for p in m.group(1).split(",")
                             if len(p.strip()) == 6]
                    if len(parts) >= 4:
                        palette = [tuple(int(p[i:i + 2], 16) for i in (0, 2, 4))
                                   for p in parts[:16]]
                    continue
            if size is None:
                m = SIZE_RE.match(line)
                if m:
                    size = (int(m.group(1)), int(m.group(2)))
                    continue
            m = TIMESTAMP_RE.search(line)
            if m:
                h, mi, s, ms = (int(g) for g in m.groups())
                start_ms = ((h * 60 + mi) * 60 + s) * 1000 + ms
                fp_m = FILEPOS_RE.search(line)
                filepos = int(fp_m.group(1), 16) if fp_m else None
                e = IdxEntry(start_ms, filepos, cur_id)
                entries.append(e)
                groups.setdefault(cur_id, []).append(e)

    if not entries:
        raise ValueError(f"idx 文件中没有找到任何 timestamp 条目: {path}")

    notes: list[str] = []

    # 多个字幕流 (不同 id) 时, 取条目最多的一组
    if len(groups) > 1:
        main_id = max(groups, key=lambda k: len(groups[k]))
        dropped = ", ".join(f"id={k or '(无)'}:{len(v)}条"
                            for k, v in groups.items() if k != main_id)
        notes.append(f"idx 含多个字幕流, 仅处理条目最多的一组 (忽略: {dropped})")
        entries = groups[main_id]

    # 去重重复时间戳的条目: 部分 idx (BDSup2Sub 生成) 会把同一字幕列两次 —
    # 一次在主体流的正常位置, 一次在文件末尾的重复块。若不去掉, 排序后重复
    # 条目与主条目相邻, 按 filepos 分区会把主条目的区间撑大, 导致大量解析失败。
    # 保留文件顺序中的第一条 (通常为主体副本)。
    seen: set[int] = set()
    unique: list[IdxEntry] = []
    dup_count = 0
    for e in entries:
        if e.start_ms in seen:
            dup_count += 1
            continue
        seen.add(e.start_ms)
        unique.append(e)
    if dup_count:
        notes.append(f"idx 含 {dup_count} 条重复时间戳 (同一字幕重复出现), 已去重")
    entries = unique

    parse_idx._last_note = "; ".join(notes) if notes else None

    entries.sort(key=lambda e: e.start_ms)
    return entries, palette, size


# ---------------------------------------------------------------------------
# .sub (MPEG 节目流) 解析
# ---------------------------------------------------------------------------

def _be16(data: bytes, off: int) -> int:
    return (data[off] << 8) | data[off + 1]





def _scan_subtitle_pes(buf: bytes, lo: int, hi: int):
    """扫描 [lo, hi) 区间内的字幕 PES 包。

    返回 [(stream_id, pts_or_None, payload_bytes), ...] (按出现顺序)。
    按起始码顺序游走, PES 按声明长度跳过, 避免把像素数据误当前缀码。
    """
    out = []
    pos = lo
    n = len(buf)
    hi = min(hi, n)
    while pos + 9 <= hi:
        if buf[pos] != 0 or buf[pos + 1] != 0 or buf[pos + 2] != 1:
            pos += 1
            continue
        sid = buf[pos + 3]
        if sid not in _SUB_STREAM_IDS:
            # 打包头 (0xBA)/系统头 (0xBB)/填充 (0xBE, 0xBF) 等: 跳 4 字节继续找
            pos += 4
            continue
        pes_len = _be16(buf, pos + 4) if pos + 6 <= n else 0
        hdr = buf[pos + 8] if pos + 8 < n else 0
        p0 = pos + 9 + hdr
        if pes_len > 0:
            p1 = min(pos + 6 + pes_len, hi)
        else:
            # 长度 0 = 无界: 找到下一个起始码为止
            p1 = p0
            q = max(p0, pos + 6)
            while q + 3 < hi:
                if buf[q] == 0 and buf[q + 1] == 0 and buf[q + 2] == 1:
                    break
                q += 1
            p1 = q
        if p1 <= p0:
            pos = p1 if p1 > pos else pos + 4
            continue
        pts = None
        if (buf[pos + 7] & 0x80) and hdr >= 5 and pos + 14 <= n:
            b = buf[pos + 9:pos + 14]
            pts = (((b[0] >> 1) & 0x07) << 30 | b[1] << 22 |
                   ((b[2] >> 1) & 0x7F) << 15 | b[3] << 7 | ((b[4] >> 1) & 0x7F))
        out.append((sid, pts, bytes(buf[p0:p1])))
        pos = p1 if p1 > pos else pos + 4
    return out


def _parse_spu(data: bytes, pts: Optional[int]) -> Optional[Spu]:
    """校验并解析一个拼接好的 SPU。结构不合法时返回 None。"""
    if len(data) < 8:
        return None
    size = _be16(data, 0)
    # 大小字段应约等于数据长度 (允许偶数填充带来的 ±2 字节误差)
    if size < 8 or abs(size - len(data)) > 2:
        return None
    ctrl = _be16(data, 2)
    if ctrl < 4 or ctrl >= size:
        return None

    spu = Spu(data=data, size=size, control_start=ctrl, pts=pts, delay_ms=None)
    palette_map = [0, 1, 2, 3]
    alpha = [15, 15, 15, 15]
    area = None
    addr = None
    has_disp = False
    delay_ms = None

    x = ctrl
    seen = set()
    n = len(data)
    while x not in seen and x + 4 <= n:
        seen.add(x)
        delay = _be16(data, x)
        nxt = _be16(data, x + 2)
        off = x + 4
        while off + 1 < n:
            cmd = data[off]
            off += 1
            if cmd == 0xFF:
                break
            elif cmd in (0x00, 0x01):          # 菜单/开始显示
                has_disp = True
            elif cmd == 0x02:                  # 停止显示: 时长 = delay*1024/90 ms
                has_disp = True
                d = int(round(delay * 1024 / 90.0))
                if 0 < d <= 600_000:
                    delay_ms = d
            elif cmd == 0x03 and off + 2 <= n:  # 调色板映射
                b0, b1 = data[off], data[off + 1]
                off += 2
                palette_map = [b0 >> 4, b0 & 0xF, b1 >> 4, b1 & 0xF]
            elif cmd == 0x04 and off + 2 <= n:  # alpha
                b0, b1 = data[off], data[off + 1]
                off += 2
                alpha = [b0 >> 4, b0 & 0xF, b1 >> 4, b1 & 0xF]
            elif cmd == 0x05 and off + 6 <= n:  # 显示区域
                a = int.from_bytes(data[off:off + 3], "big")
                b = int.from_bytes(data[off + 3:off + 6], "big")
                area = (a >> 12, a & 0xFFF, b >> 12, b & 0xFFF)
                off += 6
            elif cmd == 0x06 and off + 4 <= n:  # 像素数据地址 (上/下场)
                addr = (_be16(data, off), _be16(data, off + 2))
                off += 4
            else:
                break  # 未知命令: 放弃本序列的剩余命令
        if nxt == x or nxt == 0 or not (4 <= nxt < n):
            break
        x = nxt

    if not has_disp or area is None or addr is None:
        return None

    # 像素地址必须落在像素区内: 0 <= addr_top < addr_bottom <= control_start
    if not (0 <= addr[0] < addr[1] <= ctrl):
        return None

    spu.has_display = True
    spu.palette_map = tuple(palette_map)
    spu.alpha = tuple(alpha)
    spu.start_col, spu.end_col, spu.start_row, spu.end_row = area
    spu.addr_top, spu.addr_bottom = addr
    spu.delay_ms = delay_ms
    return spu


def _build_spu(pes_list, pts: Optional[int]) -> Optional[Spu]:
    """把一组 PES payload 拼接成 SPU。依次尝试两种首字节约定, 以校验为准。"""
    if not pes_list:
        return None
    first_sid = pes_list[0][0]
    # 主约定: 0xBD (BDSup2Sub 风格) 跳过 payload 首字节流标记; 0x20-0x3F 不跳
    primary_skip = (first_sid == 0xBD)
    for skip in (primary_skip, not primary_skip):
        # SPU 总长声明在其 (流标记后的) 头 2 字节; 累计到声明长度即停止拼接并
        # 截断, 避免把区间尾部的多余数据 (如文件末尾的重复字幕块) 一起拼进来。
        head = next((pl for _s, _p, pl in pes_list if pl), b"")
        declared = 0
        if len(head) >= 3:
            d = _be16(head, 1 if skip else 0)
            if d >= 8:
                declared = d
        buf = bytearray()
        for _sid, _pts, payload in pes_list:
            if not payload:
                continue
            buf += payload[1:] if skip else payload
            if declared and len(buf) >= declared:
                del buf[declared:]
                break
        spu = _parse_spu(bytes(buf), pts)
        if spu is not None:
            return spu
    return None


def _assemble_spus(sub: bytes, entries: list, log: Callable[[str], None]):
    """从 .sub 数据组装字幕列表。返回 [(start_ms, Spu), ...] (按时间排序)。"""
    result = []
    n = len(sub)
    if n == 0:
        return result

    if entries and all(e.filepos is not None for e in entries):
        # 模式 A: idx 提供 filepos -> 区间取 [filepos, 文件顺序中下一个更大的
        # filepos)。边界按 filepos 值排序而非依赖 idx 条目顺序: 个别 idx 的
        # filepos 并非按字幕顺序排列 (如末尾重复块), 按条目顺序取区间会算错。
        fp_sorted = sorted({e.filepos for e in entries})
        for i, e in enumerate(entries):
            lo = e.filepos
            j = bisect.bisect_right(fp_sorted, lo)
            hi = fp_sorted[j] if j < len(fp_sorted) else n
            if hi <= lo:
                continue
            pes = _scan_subtitle_pes(sub, lo, hi)
            if not pes:
                continue
            pts = next((p for _s, p, _d in pes if p is not None), None)
            spu = _build_spu(pes, pts)
            if spu is not None:
                result.append((e.start_ms, spu))
            else:
                log(f"  [警告] 第 {i + 1} 条字幕 (filepos {lo:#x}) 解析失败, 已跳过")
    else:
        # 模式 B: 无 filepos -> 按带 PTS 的 PES 分组 (每个 PTS 开启新字幕)
        pes = _scan_subtitle_pes(sub, 0, n)
        if not pes:
            return result
        groups = []
        cur = []
        cur_pts = None
        for sid, pts, payload in pes:
            if pts is not None:
                if cur:
                    groups.append((cur, cur_pts))
                cur = []
                cur_pts = pts
            cur.append((sid, pts, payload))
        if cur:
            groups.append((cur, cur_pts))
        if all(p is None for _g, p in groups) and len(groups) > 1:
            raise ValueError("既没有 filepos 也没有可用的 PTS, 无法确定字幕边界")
        for gi, (grp, pts) in enumerate(groups):
            spu = _build_spu(grp, pts)
            if spu is None:
                log(f"  [警告] 第 {gi + 1} 组 PES 解析失败, 已跳过")
                continue
            start_ms = None
            if pts is not None:
                start_ms = pts // 90
            if start_ms is None and gi < len(entries):
                start_ms = entries[gi].start_ms
            if start_ms is None:
                log(f"  [警告] 第 {gi + 1} 组字幕无可用时间信息, 已跳过")
                continue
            # 有 idx 时交叉校验 PTS 与 timestamp, 偏差过大以 idx 为准
            if gi < len(entries) and pts is not None \
                    and abs(start_ms - entries[gi].start_ms) > 5000:
                start_ms = entries[gi].start_ms
            result.append((start_ms, spu))

    result.sort(key=lambda t: t[0])
    return result


# ---------------------------------------------------------------------------
# SPU -> 灰度图像
# ---------------------------------------------------------------------------

def _auto_palette(spu: Spu):
    """idx 无调色板时: 给用到的 CLUT 索引分配灰阶 (参考常见做法)。"""
    pal = [(0, 0, 0)] * 16
    used = sorted({spu.palette_map[s] for s in range(4) if spu.alpha[s] > 0})
    if not used:
        return pal
    if len(used) == 1:
        pal[used[0]] = (128, 128, 128)
        return pal
    step = (224 - 64) // (len(used) - 1)
    for i, c in enumerate(used):
        g = 64 + i * step
        pal[c] = (g, g, g)
    return pal


def render_spu(spu: Spu, palette: Optional[list]) -> Optional["np.ndarray"]:
    """渲染 SPU 为白底黑字灰度图 (H, W) uint8, 与 PGS 管线 render_cue 输出一致。

    像素为 2bpp 四色 RLE (上/下两场交错); alpha=0 的颜色槽视为透明背景。
    """
    if np is None:
        raise RuntimeError("需要 numpy")
    w = spu.end_col - spu.start_col + 1
    h = spu.end_row - spu.start_row + 1
    if w <= 0 or h <= 0 or w > 4096 or h > 4096:
        return None

    data = spu.data
    n = len(data)
    ctrl = spu.control_start
    slots = np.full((h, w), -1, dtype=np.int8)   # -1 = 未写入 (透明)

    def read_nibble(nib: int) -> int:
        """读取一个 nibble。nib 为 nibble 索引: 字节 = nib >> 1, 偶数索引 = 高 nibble。"""
        byte = nib >> 1
        if byte >= n or byte >= ctrl:   # 不越过控制序列 (与参考实现一致的守卫)
            return 0
        b = data[byte]
        return (b >> 4) & 0xF if (nib & 1) == 0 else b & 0xF

    # 两场交错解码 (与 mplayer spudec_process_data 相同的算法):
    #   上场流 [addr_top, addr_bottom) 提供第 0,2,4,... 行;
    #   下场流 [addr_bottom, control_start) 提供第 1,3,5,... 行;
    #   两个游标各自独立前进, 每行结束处将刚用过的游标补齐到偶数 nibble
    #   (落单时补一个 nibble); 颜色槽 = 3 - (rle & 3), 即 RLE 颜色 0 对应
    #   调色板映射的最后一个槽 (通常 alpha=0, 即背景/透明色)。
    cursors = [spu.addr_top * 2, spu.addr_bottom * 2]   # nibble 游标
    c0_limit = spu.addr_bottom * 2
    c1_limit = ctrl * 2
    oddness = 0
    x = 0
    y = 0
    while (cursors[0] < c0_limit and cursors[1] < c1_limit and y < h):
        cur = cursors[oddness]
        rle = read_nibble(cur)
        cur += 1
        if rle < 4:
            if rle == 0:
                rle = (rle << 4) | read_nibble(cur)
                cur += 1
                if rle < 4:
                    rle = (rle << 4) | read_nibble(cur)
                    cur += 1
            rle = (rle << 4) | read_nibble(cur)
            cur += 1
        cursors[oddness] = cur
        color = 3 - (rle & 3)
        length = rle >> 2
        x_old = x
        x += length
        row = y
        if length == 0 or x >= w:
            # EndOfLine 或行溢出: 截断到行尾, 补齐 nibble, 切换到另一场游标
            length += w - x
            if cursors[oddness] % 2:
                cursors[oddness] += 1
            oddness ^= 1
            x = 0
            y += 1
        if length > 0 and row < h:
            take = min(length, w - x_old)
            if take > 0:
                slots[row, x_old:x_old + take] = color

    if not (slots >= 0).any():
        return None

    if palette is None:
        palette = _auto_palette(spu)

    # 颜色槽 -> CLUT -> RGB -> 亮度; alpha=0 的槽透明 (保持白底)
    lum = np.full(4, -1.0)
    for s in range(4):
        if spu.alpha[s] == 0:
            continue
        clut = spu.palette_map[s]
        if 0 <= clut < len(palette):
            r, g, b = palette[clut]
            lum[s] = 0.299 * r + 0.587 * g + 0.114 * b

    mask = np.zeros((h, w), dtype=bool)
    lumf = np.zeros((h, w), dtype=np.float32)
    for s in range(4):
        if lum[s] < 0:
            continue
        sel = slots == s
        if sel.any():
            lumf[sel] = lum[s]
            mask |= sel
    if not mask.any():
        return None

    # 亮度归一化 + 极性判断 (目标: 白底黑字, 与 render_cue 一致)
    vals = lumf[mask]
    lo, hi = float(vals.min()), float(vals.max())
    out = np.full((h, w), 255, dtype=np.uint8)
    if hi - lo < 1.0:
        out[mask] = 0
    else:
        norm = (vals - lo) / (hi - lo) * 255.0
        if float(vals.mean()) > 128.0:
            norm = 255.0 - norm
        out[mask] = norm.astype(np.uint8)

    # 裁剪到内容包围盒 (+5px 边距), 再补 24px 白边供检测模型定位
    ys, xs = np.where(out < 250)
    if len(ys) == 0:
        return None
    m = 5
    y0, y1 = max(int(ys.min()) - m, 0), min(int(ys.max()) + m + 1, h)
    x0, x1 = max(int(xs.min()) - m, 0), min(int(xs.max()) + m + 1, w)
    out = out[y0:y1, x0:x1]
    out = np.pad(out, ((24, 24), (24, 24)), constant_values=255)
    return out


# ---------------------------------------------------------------------------
# 顶层转换流程
# ---------------------------------------------------------------------------

def convert_vobsub_to_srt(sub_path: str,
                          idx_path: Optional[str],
                          ocr,
                          log: Callable[[str], None] = print,
                          min_score: float = 0.50,
                          progress: Callable[[int, int], None] = lambda a, b: None,
                          bilingual: str = "keep") -> list:
    """完整流程: VobSub (idx+sub) -> OCR -> SrtEntry 列表。

    idx_path 为 None 时进入 .sub 独立模式 (按 PTS 分组 + 自动调色板)。
    """
    entries, palette, size = [], None, None
    if idx_path:
        entries, palette, size = parse_idx(idx_path)
        note = getattr(parse_idx, "_last_note", None)
        if note:
            log(f"  {note}")
        desc = f"{len(entries)} 条时间戳"
        if size:
            desc += f", 画面 {size[0]}x{size[1]}"
        desc += ", 含调色板" if palette else ", 无调色板 (自动灰阶)"
        log(f"解析 idx: {desc}")
    else:
        log("未提供 idx: 按 PES PTS 分组字幕, 调色板自动分配")

    with open(sub_path, "rb") as f:
        sub = f.read()
    log(f"解析 .sub 图像数据 ({len(sub):,} 字节) ...")

    timed = _assemble_spus(sub, entries, log)
    if not timed:
        raise ValueError("未能从 .sub 中解析出任何字幕 (SPU) — 文件可能损坏或格式不受支持")
    log(f"共解析出 {len(timed)} 条字幕图像")

    raw_entries: list[SrtEntry] = []
    skipped = 0
    total = len(timed)

    for i, (start_ms, spu) in enumerate(timed):
        # 结束时间: StopDisplay 时长优先, 否则下一条起始时间, 最后 +2s
        end_ms = None
        if spu.delay_ms and 100 <= spu.delay_ms <= 10_000:
            end_ms = start_ms + spu.delay_ms
        elif i + 1 < len(timed):
            end_ms = timed[i + 1][0]
        if end_ms is None:
            end_ms = start_ms + 2000
        end_ms = max(end_ms, start_ms + MIN_DURATION_MS)

        img = render_spu(spu, palette)
        if img is None:
            skipped += 1
        else:
            text, score = ocr.recognize(img)
            text = text.strip()
            if bilingual == "top":
                text = text.split("\n", 1)[0].strip()
            elif bilingual == "bottom":
                text = text.rsplit("\n", 1)[-1].strip()
            if not text:
                skipped += 1
            else:
                raw_entries.append(SrtEntry(0, start_ms, end_ms, text))
        progress(i + 1, total)

    result = dedupe_merge(raw_entries)
    log(f"OCR 完成: {len(result)} 条字幕 (空白/无效 {skipped})")
    return result