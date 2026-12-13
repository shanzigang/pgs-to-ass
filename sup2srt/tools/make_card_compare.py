# -*- coding: utf-8 -*-
"""把 _vtw_pgs.png (PGS 真值) 与 _vtw_ass.png (新 ASS 渲染) 裁到双层卡区域,
上下拼接成对比图, 加标签, 存 _card_compare.png。"""
import os

import numpy as np
from PIL import Image, ImageDraw, ImageFont

HERE = os.path.dirname(os.path.abspath(__file__))
GRAY = 128
Y0, Y1 = 100, 380          # 卡片所在 video y 带 (上下留边)


def load(name):
    return np.array(Image.open(os.path.join(HERE, name)).convert("RGB"))


def ink_bbox(img):
    reg = img[Y0:Y1].astype(int)
    ink = np.abs(reg - GRAY).max(axis=2) > 30
    ys, xs = np.where(ink)
    if len(xs) == 0:
        return None
    return int(xs.min()), int(ys.min()) + Y0, int(xs.max()), int(ys.max()) + Y0


def get_font(size):
    for fp in (r"C:\Windows\Fonts\msyh.ttc", r"C:\Windows\Fonts\msyhbd.ttc",
               r"C:\Windows\Fonts\arial.ttf"):
        try:
            return ImageFont.truetype(fp, size)
        except Exception:
            continue
    return ImageFont.load_default()


def main():
    pgs, ass = load("_vtw_pgs.png"), load("_vtw_ass.png")
    b1, b2 = ink_bbox(pgs), ink_bbox(ass)
    print("PGS ink bbox (card band):", b1)
    print("ASS ink bbox (card band):", b2)
    if b1 is None or b2 is None:
        raise SystemExit("卡片区域无墨水 — 渲染可能为空")
    x_min = min(b1[0], b2[0])
    x_max = max(b1[2], b2[2])
    pad = 24
    cx0 = max(0, x_min - pad)
    cx1 = min(1920, x_max + pad)
    print(f"裁剪 x:[{cx0},{cx1}]  y:[{Y0},{Y1}]")

    W = cx1 - cx0
    H = Y1 - Y0
    label_h = 46
    gap = 8
    canvas = Image.new("RGB", (W, (H + label_h) * 2 + gap), (30, 30, 30))
    draw = ImageDraw.Draw(canvas)
    font = get_font(30)

    def paste(img_arr, label, y_off):
        crop = Image.fromarray(img_arr[Y0:Y1, cx0:cx1])
        draw.rectangle([0, y_off, W, y_off + label_h], fill=(30, 30, 30))
        draw.text((12, y_off + 6), label, fill=(255, 255, 255), font=font)
        canvas.paste(crop, (0, y_off + label_h))

    paste(pgs, "1) PGS 原始特效 (sup.png 目标)", 0)
    paste(ass, "2) ASS 重建 (修复后渲染)", label_h + H + gap)

    out = os.path.join(HERE, "_card_compare.png")
    canvas.save(out)
    print("saved:", out, canvas.size)


if __name__ == "__main__":
    main()