"""test_parse.py — 解析 sintel.sup 与合成 sample.sup, 渲染前几条字幕为 PNG。"""
import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))

from PIL import Image
from src.converter import group_cues, render_cue, fmt_timestamp
from src.sup_parser import parse_sup_file


def main(sup_path, out_dir):
    os.makedirs(out_dir, exist_ok=True)
    sets = parse_sup_file(sup_path)
    cues = group_cues(sets)
    print(f"{sup_path}: {len(sets)} 显示集 -> {len(cues)} 条字幕")
    shown = 0
    for i, cue in enumerate(cues):
        img = render_cue(cue)
        if img is None:
            print(f"  [{i}] {fmt_timestamp(cue.start_ms)} -> 无法渲染 (空对象?)")
            continue
        if shown < 6:
            p = os.path.join(out_dir, f"cue{i:03d}_{fmt_timestamp(cue.start_ms).replace(':', '-').replace(',', '.')}.png")
            Image.fromarray(img).save(p)
            print(f"  [{i}] {fmt_timestamp(cue.start_ms)} -> {fmt_timestamp(cue.end_ms)} "
                  f"图 {img.shape[1]}x{img.shape[0]} -> {p}")
            shown += 1
        else:
            break
    print(f"共渲染示例 {shown} 张")


if __name__ == "__main__":
    base = os.path.join(os.path.dirname(__file__), "..")
    sintel = r"C:\Users\user\AppData\Local\Temp\pgs_ref\sintel.sup"
    main(sintel, os.path.join(base, "out", "png_sintel"))
    sample = os.path.join(base, "out", "sample.sup")
    if os.path.exists(sample):
        main(sample, os.path.join(base, "out", "png_sample"))