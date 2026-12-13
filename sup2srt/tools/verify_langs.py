"""
verify_langs.py — 验证 korean / latin 识别模型对韩、法、西的实际效果。

检测模型 PP-OCRv5_mobile_det 语言通用, 仅切换识别模型:
  韩语  -> korean_PP-OCRv5_mobile_rec
  法/西 -> latin_PP-OCRv5_mobile_rec
首次运行会触发 paddlex 从官方源下载对应识别模型。
"""
from __future__ import annotations
import os
import numpy as np
from PIL import Image, ImageDraw, ImageFont

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
MODELS = os.path.join(ROOT, "models")
DET_DIR = os.path.join(MODELS, "PP-OCRv5_mobile_det")

FONT_KO = r"C:\Windows\Fonts\malgun.ttf"
FONT_LATIN = r"C:\Windows\Fonts\arial.ttf"


def render(text, font_path, size=52):
    font = ImageFont.truetype(font_path, size)
    tmp = ImageDraw.Draw(Image.new("RGB", (8, 8)))
    x0, y0, x1, y1 = tmp.textbbox((0, 0), text, font=font)
    w, h = x1 - x0 + 48, y1 - y0 + 48
    img = Image.new("RGB", (w, h), "white")
    d = ImageDraw.Draw(img)
    d.text((24 - x0, 24 - y0), text, fill="black", font=font)
    return np.array(img)


def parse(result):
    texts, scores = [], []
    for res in result or []:
        data = res
        if hasattr(data, "keys"):
            data = dict(data)
            if "res" in data and "rec_texts" not in data:
                inner = data["res"]
                data = dict(inner) if hasattr(inner, "keys") else inner
        for t, s in zip(data.get("rec_texts") or [], data.get("rec_scores") or []):
            if (t or "").strip():
                texts.append(t.strip())
                scores.append(float(s))
    return texts, scores


def main():
    from paddleocr import PaddleOCR

    cases = [
        ("korean_PP-OCRv5_mobile_rec", FONT_KO,
         "안녕하세요 세계", "안녕하세요 세계"),
        ("latin_PP-OCRv5_mobile_rec", FONT_LATIN,
         "Le déjeuner est très bien", "Le déjeuner est très bien"),
        ("latin_PP-OCRv5_mobile_rec", FONT_LATIN,
         "¿Cómo está? La mañana", "¿Cómo está? La mañana"),
    ]

    # 每种识别模型只加载一次
    engines = {}
    all_ok = True
    for rec_name, font, text, expect in cases:
        if rec_name not in engines:
            print(f"[load] {rec_name} ...")
            engines[rec_name] = PaddleOCR(
                text_detection_model_name="PP-OCRv5_mobile_det",
                text_detection_model_dir=DET_DIR,
                text_recognition_model_name=rec_name,
                use_textline_orientation=False,
                use_doc_orientation_classify=False,
                use_doc_unwarping=False,
                device="cpu",
            )
        img = render(text, font)
        texts, scores = parse(engines[rec_name].predict(img))
        got = " ".join(texts)
        ok = (got == expect)
        all_ok = all_ok and ok
        sc = f"{sum(scores)/len(scores):.3f}" if scores else "0"
        print(f"  [{'OK ' if ok else 'FAIL'}] 期望: {expect}")
        print(f"         识别: {got}  (置信度 {sc})")

    print("\n结论:", "全部通过 ✓" if all_ok else "存在失败 ✗")


if __name__ == "__main__":
    main()