"""临时测试: 双语字幕 (同屏上下两行) — 验证 keep/top/bottom 三种模式。

用法: .venv\\Scripts\\python.exe tools\\_test_bilingual.py
"""
from __future__ import annotations

import os
import re
import sys
import tempfile

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
sys.path.insert(0, os.path.join(ROOT, "tools"))

from make_sample_sup import (  # noqa: E402
    VIDEO_W, VIDEO_H, PTS_HZ,
    build_pcs, build_wds, build_pds, build_ods, build_end,
)
from verify_e2e import render  # noqa: E402

FONT = r"C:\Windows\Fonts\arial.ttf"
TOP = "Good morning everyone"
BOTTOM = "Le déjeuner est très bien"


def build_bilingual_sup(path, t0=1.0, t1=4.0):
    """同一显示集内放两个对象: 上行英文, 下行法语。"""
    wt, ht, pt = render(TOP, FONT)
    wb, hb, pb = render(BOTTOM, FONT)
    pts0, pts1 = int(t0 * PTS_HZ), int(t1 * PTS_HZ)
    x1 = (VIDEO_W - wt) // 2
    y1 = VIDEO_H - ht - 180          # 上行
    x2 = (VIDEO_W - wb) // 2
    y2 = VIDEO_H - hb - 60           # 下行
    data = bytearray()
    data += build_pcs(pts0, 1, [(100, 1, x1, y1), (101, 1, x2, y2)], state=0x80)
    data += build_wds(pts0, wt, ht, x1, y1)
    data += build_wds(pts0, wb, hb, x2, y2)
    data += build_pds(pts0)
    data += build_ods(pts0, 100, wt, ht, pt)
    data += build_ods(pts0, 101, wb, hb, pb)
    data += build_end(pts0)
    data += build_pcs(pts1, 2, [])
    data += build_end(pts1)
    with open(path, "wb") as f:
        f.write(bytes(data))


def norm(s):
    return re.sub(r"\s+", " ", s).strip()


def main():
    from src.app import run_conversion

    tmp = tempfile.mkdtemp(prefix="sup2srt_bi_")
    sup = os.path.join(tmp, "bilingual.sup")
    build_bilingual_sup(sup)

    results = {}
    for mode in ("keep", "top", "bottom"):
        out_dir = os.path.join(tmp, f"out_{mode}")
        os.makedirs(out_dir, exist_ok=True)
        ok_n, fail_n = run_conversion([sup], out_dir, log=lambda m: None,
                                      lang="latin", bilingual=mode)
        got = ""
        p = os.path.join(out_dir, "bilingual.srt")
        if ok_n and os.path.isfile(p):
            with open(p, encoding="utf-8-sig") as f:
                got = norm(f.read())
        results[mode] = got
        print(f"[{mode:<6}] {got!r}")

    keep, top, bot = results["keep"], results["top"], results["bottom"]
    checks = [
        ("keep 两行都保留", norm(TOP) in keep and norm(BOTTOM) in keep),
        ("top 只保留上行", norm(TOP) in top and norm(BOTTOM) not in top),
        ("bottom 只保留下行", norm(BOTTOM) in bot and norm(TOP) not in bot),
    ]
    all_ok = True
    for name, ok in checks:
        print(f"[{'OK ' if ok else 'FAIL'}] {name}")
        all_ok = all_ok and ok
    print("\n结论:", "双语处理全部通过" if all_ok else "存在失败")
    return 0 if all_ok else 1


if __name__ == "__main__":
    sys.exit(main())