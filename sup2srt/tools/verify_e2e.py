"""
verify_e2e.py — 多语言端到端验证:
生成 法/西/韩/中 四个合成 .sup -> 走 run_conversion 真实流程 -> 比对 SRT 内容。

用法: .venv\\Scripts\\python.exe tools\\verify_e2e.py
"""
from __future__ import annotations

import os
import re
import sys
import tempfile

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)          # 供 import src.*
sys.path.insert(0, os.path.join(ROOT, "tools"))

from PIL import Image, ImageDraw, ImageFont  # noqa: E402
from make_sample_sup import (  # noqa: E402
    VIDEO_W, VIDEO_H, PTS_HZ,
    build_pcs, build_wds, build_pds, build_ods, build_end, rle_encode,
)

FONTS = {
    "fr": r"C:\Windows\Fonts\arial.ttf",
    "es": r"C:\Windows\Fonts\arial.ttf",
    "ko": r"C:\Windows\Fonts\malgun.ttf",
    "zh": r"C:\Windows\Fonts\msyh.ttc",
}

CASES = [
    # (键, CLI --lang 值, 渲染文本, 期望出现在 SRT 中的文本)
    ("fr", "fr", "Le déjeuner est très bien", "Le déjeuner est très bien"),
    ("es", "es", "¿Cómo está? La mañana", "¿Cómo está? La mañana"),
    ("ko", "ko", "안녕하세요 세계", "안녕하세요 세계"),
    ("zh", "zh", "你好 世界", "你好"),
]


def render(text, font_path, size=56):
    font = ImageFont.truetype(font_path, size)
    d = ImageDraw.Draw(Image.new("L", (8, 8)))
    x0, y0, x1, y1 = d.textbbox((0, 0), text, font=font)
    w, h = x1 - x0 + 8, y1 - y0 + 8
    img = Image.new("L", (w, h), 0)
    ImageDraw.Draw(img).text((4 - x0, 4 - y0), text, fill=255, font=font)
    # PGS 是 1-bit 索引位图: 抗锯齿灰度必须二值化为 0/1, 否则产生非法调色板索引
    img = img.point(lambda v: 1 if v > 110 else 0)
    return w, h, list(img.tobytes())


def build_sup(path, text, font_path, t0=1.0, t1=4.0):
    w, h, pixels = render(text, font_path)
    pts0, pts1 = int(t0 * PTS_HZ), int(t1 * PTS_HZ)
    x, y = (VIDEO_W - w) // 2, VIDEO_H - h - 60
    data = bytearray()
    data += build_pcs(pts0, 1, [(100, 1, x, y)], state=0x80)
    data += build_wds(pts0, w, h, x, y)
    data += build_pds(pts0)
    data += build_ods(pts0, 100, w, h, pixels)
    data += build_end(pts0)
    data += build_pcs(pts1, 2, [])
    data += build_end(pts1)
    with open(path, "wb") as f:
        f.write(bytes(data))


def norm(s):
    return re.sub(r"\s+", " ", s).strip()


def main():
    from src.app import run_conversion

    tmp = tempfile.mkdtemp(prefix="sup2srt_e2e_")
    all_ok = True
    for key, lang_arg, text, expect in CASES:
        sup = os.path.join(tmp, f"test_{key}.sup")
        out_dir = os.path.join(tmp, f"out_{key}")
        os.makedirs(out_dir, exist_ok=True)
        build_sup(sup, text, FONTS[key])
        ok_n, fail_n = run_conversion([sup], out_dir, log=lambda m: None,
                                      lang=lang_arg)
        srt_path = os.path.join(out_dir, f"test_{key}.srt")
        got = ""
        if ok_n and os.path.isfile(srt_path):
            with open(srt_path, encoding="utf-8-sig") as f:
                got = norm(f.read())
        ok = (fail_n == 0) and (norm(expect) in got)
        all_ok = all_ok and ok
        print(f"[{'OK ' if ok else 'FAIL'}] --lang {lang_arg:<6} 期望包含: {expect!r}")
        print(f"       SRT 内容: {got!r}")
    print("\n结论:", "端到端全部通过 ✓" if all_ok else "存在失败 ✗")
    return 0 if all_ok else 1


if __name__ == "__main__":
    sys.exit(main())