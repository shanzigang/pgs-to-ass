"""
make_sample_sup.py — 生成用于自测的合成 .sup 文件。

用 PIL 把文字渲染成位图, 按 PGS 格式编码 (PG 头 + PDS/WDS/ODS/PCS/END),
包含: 中英混排字幕、同一字幕的重复显示集(测试合并)、清屏段。

用法: python tools/make_sample_sup.py [输出.sup]
"""
from __future__ import annotations

import os
import struct
import sys

from PIL import Image, ImageDraw, ImageFont

VIDEO_W, VIDEO_H = 1920, 1080
PTS_HZ = 90_000

# 调色板: 0=透明, 1=白字 (Y=235)
PALETTE = {
    0: (0x10, 0x80, 0x80, 0x00),   # Y, Cr, Cb, alpha=0 -> 透明
    1: (0xEB, 0x7F, 0x7F, 0xFF),   # 白色文字
}


def find_font(size: int) -> ImageFont.FreeTypeFont:
    candidates = [
        r"C:\Windows\Fonts\msyh.ttc",     # 微软雅黑
        r"C:\Windows\Fonts\msyhbd.ttc",
        r"C:\Windows\Fonts\simhei.ttf",
        r"C:\Windows\Fonts\arial.ttf",
    ]
    for p in candidates:
        if os.path.exists(p):
            return ImageFont.truetype(p, size)
    return ImageFont.load_default(size)


def render_text_image(text: str, font_size: int = 56):
    """渲染白字(索引1)到透明背景, 返回 (width, height, 索引像素列表)。

    注意: PGS 是 1-bit 调色板索引位图, 抗锯齿灰度必须二值化为 0/1。
    """
    font = find_font(font_size)
    dummy = Image.new("L", (8, 8))
    d = ImageDraw.Draw(dummy)
    bbox = d.textbbox((0, 0), text, font=font)
    w = bbox[2] - bbox[0] + 8
    h = bbox[3] - bbox[1] + 8
    img = Image.new("L", (w, h), 0)
    d = ImageDraw.Draw(img)
    d.text((4 - bbox[0], 4 - bbox[1]), text, fill=255, font=font)
    img = img.point(lambda v: 1 if v > 110 else 0)
    return w, h, list(img.tobytes())


def rle_encode(pixels: list, width: int, height: int) -> bytes:
    """PGS RLE 编码 (与 sup_parser.decode_rle 互逆)。"""
    out = bytearray()
    x = y = 0
    run_color = -1
    run_len = 0

    def flush():
        nonlocal run_color, run_len
        if run_len == 0:
            return
        c, l = run_color, run_len
        while l > 16383:
            _emit(c, 16383)
            l -= 16383
        _emit(c, l)
        run_len = 0

    def _emit(c: int, l: int):
        if c == 0:
            if l == 1:
                out.extend(b"\x00\x01")
            elif l <= 63:
                out.extend(bytes([0x00, l]))
            else:
                out.extend(bytes([0x00, 0x40 | (l >> 8), l & 0xFF]))
        else:
            if l == 1:
                out.extend(bytes([c]))
            elif l <= 63:
                out.extend(bytes([0x00, 0x80 | l, c]))
            else:
                out.extend(bytes([0x00, 0xC0 | (l >> 8), l & 0xFF, c]))

    for p in pixels:
        if p == run_color:
            run_len += 1
        else:
            flush()
            run_color, run_len = p, 1
            # flush 后 run_len 被清零, 重新计数当前像素
            run_len = 1
        x += 1
        if x == width:
            flush()
            out += b"\x00\x00"  # 行结束
            x = 0
            run_color = -1
    flush()
    if x != 0:
        out += b"\x00\x00"
    return bytes(out)


def seg(seg_type: int, payload: bytes, pts: int = 0) -> bytes:
    return b"PG" + struct.pack(">II", pts, 0) + bytes([seg_type]) + \
        struct.pack(">H", len(payload)) + payload


def build_pds(pts: int) -> bytes:
    payload = bytes([0, 0])  # palette_id=0, version=0
    for idx in sorted(PALETTE):
        payload += bytes([idx]) + bytes(PALETTE[idx])
    return seg(0x14, payload, pts)


def build_wds(pts: int, w: int, h: int, x: int, y: int) -> bytes:
    payload = bytes([1]) + struct.pack(">BHHHH", 1, x, y, w, h)
    return seg(0x17, payload, pts)


def build_ods(pts: int, object_id: int, w: int, h: int, pixels: list) -> bytes:
    rle = rle_encode(pixels, w, h)
    payload = struct.pack(">HBB", object_id, 0, 0xC0) + \
        struct.pack(">I", len(rle) + 4)[1:] + struct.pack(">HH", w, h) + rle
    return seg(0x15, payload, pts)


def build_pcs(pts: int, comp_number: int, objects: list,
              state: int = 0x00, palette_update: bool = True) -> bytes:
    """objects: list of (object_id, window_id, x, y)"""
    payload = struct.pack(">HHBH", VIDEO_W, VIDEO_H, 0x10, comp_number) + \
        bytes([state, 0x80 if palette_update else 0x00, 0]) + \
        bytes([len(objects)])
    for (oid, wid, x, y) in objects:
        payload += struct.pack(">HBBHH", oid, wid, 0x00, x, y)
    return seg(0x16, payload, pts)


def build_end(pts: int = 0) -> bytes:
    return seg(0x80, b"", pts)


def main(out_path: str = "sample.sup"):
    subtitles = [
        # (文字, 开始秒, 结束秒)
        ("Hello World 你好世界", 1.0, 4.0),
        ("The second subtitle 第二条字幕", 5.0, 8.0),
        ("Final line 最后一行", 9.0, 11.0),
    ]

    data = bytearray()
    comp_number = 0
    for i, (text, t0, t1) in enumerate(subtitles):
        pts0 = int(t0 * PTS_HZ)
        pts1 = int(t1 * PTS_HZ)
        w, h, pixels = render_text_image(text)
        comp_number += 1
        oid = 100 + i
        x = (VIDEO_W - w) // 2
        y = VIDEO_H - h - 60

        state = 0x80 if i == 0 else 0x00  # 首个为 epoch start
        data += build_pcs(pts0, comp_number, [(oid, 1, x, y)], state=state)
        data += build_wds(pts0, w, h, x, y)
        data += build_pds(pts0)
        data += build_ods(pts0, oid, w, h, pixels)
        data += build_end(pts0)

        if i == 1:
            # 重复显示同一对象 (不产生新 ODS) — 测试分组合并
            comp_number += 1
            data += build_pcs(pts0 + PTS_HZ, comp_number, [(oid, 1, x, y)])
            data += build_wds(pts0 + PTS_HZ, w, h, x, y)
            data += build_end(pts0 + PTS_HZ)

        # 清屏
        comp_number += 1
        data += build_pcs(pts1, comp_number, [])
        data += build_end(pts1)

    with open(out_path, "wb") as f:
        f.write(bytes(data))
    print(f"已生成 {out_path} ({len(data)} 字节, {len(subtitles)} 条字幕)")


if __name__ == "__main__":
    main(sys.argv[1] if len(sys.argv) > 1 else "sample.sup")