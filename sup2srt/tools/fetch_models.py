"""
fetch_models.py — 下载 PaddleOCR (PP-OCRv5 mobile) 模型并整理到 models/ 目录。

检测模型语言通用, 识别模型按语言各一份:
  models/PP-OCRv5_mobile_det/         检测 (所有语言通用, ~5 MB)
  models/PP-OCRv5_mobile_rec/         中/英/日/繁 统一识别 (~16 MB)
  models/latin_PP-OCRv5_mobile_rec/   法/西/德/意/葡 等拉丁语系 (~8 MB)
  models/korean_PP-OCRv5_mobile_rec/  韩语 (~13 MB)

首次运行会触发 paddlex 从官方源下载模型到 ~/.paddlex/official_models,
然后复制到项目 models/ 供离线分发与打包。

用法: .venv\\Scripts\\python.exe tools\\fetch_models.py
"""
from __future__ import annotations

import os
import shutil
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
MODELS = os.path.join(ROOT, "models")

WANT = [
    "PP-OCRv5_mobile_det",
    "PP-OCRv5_mobile_rec",
    "latin_PP-OCRv5_mobile_rec",
    "korean_PP-OCRv5_mobile_rec",
]


def trigger_download():
    """实例化 PaddleOCR 触发各模型下载 (已缓存则跳过)。"""
    from paddleocr import PaddleOCR
    print("[fetch] 触发模型下载 (若已缓存则跳过) ...")
    pairs = [
        ("PP-OCRv5_mobile_det", "PP-OCRv5_mobile_rec"),
        ("PP-OCRv5_mobile_det", "latin_PP-OCRv5_mobile_rec"),
        ("PP-OCRv5_mobile_det", "korean_PP-OCRv5_mobile_rec"),
    ]
    for det, rec in pairs:
        PaddleOCR(
            text_detection_model_name=det,
            text_recognition_model_name=rec,
            device="cpu",
            use_textline_orientation=False,
            use_doc_orientation_classify=False,
            use_doc_unwarping=False,
        )
    print("[fetch] 下载/校验完成")


def find_cached(name: str):
    home = os.path.expanduser("~")
    cache = os.path.join(home, ".paddlex", "official_models", name)
    if os.path.isdir(cache):
        return cache
    # 备用搜索
    root = os.path.join(home, ".paddlex")
    for dirpath, dirnames, _ in os.walk(root):
        if os.path.basename(dirpath) == name:
            return dirpath
    return None


def copy_model(src: str, dst_name: str):
    dst = os.path.join(MODELS, dst_name)
    if os.path.abspath(src) == os.path.abspath(dst):
        print(f"[fetch] {dst_name} 已就位")
        return
    os.makedirs(MODELS, exist_ok=True)
    if os.path.isdir(dst):
        shutil.rmtree(dst)
    shutil.copytree(src, dst, ignore=shutil.ignore_patterns(".cache", "__pycache__"))
    size = sum(os.path.getsize(os.path.join(dp, f))
               for dp, _, fs in os.walk(dst) for f in fs)
    print(f"[fetch] {dst_name} <- {src} ({size / 1e6:.1f} MB)")


def main():
    os.makedirs(MODELS, exist_ok=True)
    trigger_download()
    for name in WANT:
        src = find_cached(name)
        if not src:
            print(f"[fetch] 错误: 缓存中未找到 {name}")
            sys.exit(1)
        copy_model(src, name)
    print("[fetch] 完成。models/ 目录内容:")
    total = 0
    for n in sorted(os.listdir(MODELS)):
        p = os.path.join(MODELS, n)
        s = sum(os.path.getsize(os.path.join(dp, f))
                for dp, _, fs in os.walk(p) for f in fs)
        total += s
        print(f"    {n}  ({s / 1e6:.1f} MB)")
    print(f"[fetch] 模型总计 {total / 1e6:.1f} MB")


if __name__ == "__main__":
    main()