"""
ocr_engine.py — PaddleOCR 离线识别封装 (多语言)。

模型随软件分发 (models/ 目录), 运行时完全离线:
  - 开发模式: 模型位于项目根目录 models/
  - 打包模式: 模型位于 PyInstaller 解包目录 _MEIPASS/models/

检测模型 PP-OCRv5_mobile_det 为语言通用; 识别模型按语言切换:
  zh     中文/英文/日文/繁中  -> PP-OCRv5_mobile_rec       (统一模型)
  latin  法/西/德/意/葡 等拉丁语系 -> latin_PP-OCRv5_mobile_rec
  korean 韩语                -> korean_PP-OCRv5_mobile_rec
"""
from __future__ import annotations

import os
import sys

# 检测模型 (语言通用)
DET_MODEL_NAME = "PP-OCRv5_mobile_det"
DET_MODEL_DIR = "PP-OCRv5_mobile_det"

# 语言键 -> (识别模型名, 识别模型子目录)
LANG_MODELS = {
    "zh":     ("PP-OCRv5_mobile_rec",       "PP-OCRv5_mobile_rec"),
    "latin":  ("latin_PP-OCRv5_mobile_rec", "latin_PP-OCRv5_mobile_rec"),
    "korean": ("korean_PP-OCRv5_mobile_rec", "korean_PP-OCRv5_mobile_rec"),
}

# 界面/命令行可选语言: (显示名, 语言键)。法/西/德/意/葡共用 latin 模型。
LANG_OPTIONS = [
    ("中文 / English / 日本語 (默认)", "zh"),
    ("Français  法语", "latin"),
    ("Español  西班牙语", "latin"),
    ("Deutsch  德语", "latin"),
    ("Italiano  意大利语", "latin"),
    ("Português  葡萄牙语", "latin"),
    ("한국어  韩语", "korean"),
]

DEFAULT_LANG = "zh"


def resource_root() -> str:
    """返回资源根目录 (打包后为 _MEIPASS)。"""
    if getattr(sys, "frozen", False):
        return getattr(sys, "_MEIPASS", os.path.dirname(sys.executable))
    # src/ocr_engine.py -> 项目根目录
    return os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def models_dir() -> str:
    return os.path.join(resource_root(), "models")


def lang_label(lang: str) -> str:
    """语言键 -> 简短显示名 (用于日志)。"""
    for label, key in LANG_OPTIONS:
        if key == lang:
            return label
    return lang


class OcrEngine:
    """延迟加载的 PaddleOCR 封装, 按语言加载对应识别模型 (带缓存)。"""

    def __init__(self, log=print, lang: str = DEFAULT_LANG):
        self.log = log
        self.default_lang = lang if lang in LANG_MODELS else DEFAULT_LANG
        self._engines: dict[str, object] = {}  # lang -> PaddleOCR 实例

    # -- 加载 ------------------------------------------------------------
    def _load_engine(self, lang: str):
        if lang in self._engines:
            return self._engines[lang]
        if lang not in LANG_MODELS:
            lang = DEFAULT_LANG

        mdir = models_dir()
        det_dir = os.path.join(mdir, DET_MODEL_DIR)
        rec_name, rec_subdir = LANG_MODELS[lang]
        rec_dir = os.path.join(mdir, rec_subdir)
        if not os.path.isdir(det_dir) or not os.path.isdir(rec_dir):
            raise RuntimeError(
                f"未找到 OCR 模型目录: {mdir}\n"
                f"需要 {DET_MODEL_DIR} 与 {rec_subdir}; 请运行 tools/fetch_models.py 下载。")

        # 离线运行所需的环境设置
        os.environ.setdefault("PADDLE_PDX_MODEL_SOURCE", "local")
        os.environ.setdefault("FLAGS_cpu", "1")

        self.log(f"加载 PaddleOCR 模型 [{lang_label(lang)}] "
                 f"({rec_name}) ...")
        from paddleocr import PaddleOCR
        import logging
        logging.getLogger("PaddleOCR").setLevel(logging.ERROR)

        engine = PaddleOCR(
            text_detection_model_name=DET_MODEL_NAME,
            text_recognition_model_name=rec_name,
            text_detection_model_dir=det_dir,
            text_recognition_model_dir=rec_dir,
            use_textline_orientation=False,
            use_doc_orientation_classify=False,
            use_doc_unwarping=False,
            device="cpu",
            cpu_threads=os.cpu_count() or 4,
        )
        self._engines[lang] = engine
        self.log("PaddleOCR 加载完成")
        return engine

    # 兼容旧接口
    def _ensure_loaded(self):
        self._load_engine(self.default_lang)

    # -- 识别 ------------------------------------------------------------
    @staticmethod
    def _merge_lines(items):
        """按 y 坐标把文本框聚类为视觉行, 行内按 x 排序。

        items: list of (text, score, box[x1,y1,x2,y2])
        返回按阅读顺序排列的 [(行文本, 平均分数, 行包围盒[x1,y1,x2,y2])]。
        """
        if not items:
            return []
        # 按 y 中心排序, 垂直重叠超过 50% 的归为同一行
        items = sorted(items, key=lambda it: (it[2][1] + it[2][3]) / 2)
        rows = []  # list of list[(text, score, box)]
        for it in items:
            placed = False
            for row in rows:
                ref = row[0][2]
                ref_cy = (ref[1] + ref[3]) / 2
                ref_h = max(1.0, ref[3] - ref[1])
                cy = (it[2][1] + it[2][3]) / 2
                h = max(1.0, it[2][3] - it[2][1])
                # 中心垂直距离小于两者高度的 60% 视为同行
                if abs(cy - ref_cy) < 0.6 * min(ref_h, h):
                    row.append(it)
                    placed = True
                    break
            if not placed:
                rows.append([it])
        result = []
        for row in rows:
            row.sort(key=lambda it: it[2][0])
            text = " ".join(t for t, _, _ in row)
            score = sum(s for _, s, _ in row) / len(row)
            x1 = min(it[2][0] for it in row)
            y1 = min(it[2][1] for it in row)
            x2 = max(it[2][2] for it in row)
            y2 = max(it[2][3] for it in row)
            result.append((text, score, [x1, y1, x2, y2]))
        return result

    def _predict_items(self, img, lang: str = None) -> list:
        """跑一次检测+识别, 返回合并前的原始检测框 [(text, score, box)]。"""
        lang = lang or self.default_lang
        engine = self._load_engine(lang)
        import numpy as np

        bgr = np.stack([img, img, img], axis=-1)
        try:
            results = engine.predict(bgr)
        except Exception as exc:
            self.log(f"  OCR 异常: {exc}")
            return []
        return self._extract_items(results)

    def recognize_items(self, img, lang: str = None) -> list:
        """返回原始检测框 (合并前), 供混合字号拆分使用。"""
        return self._predict_items(img, lang)

    def recognize_lines(self, img, lang: str = None) -> tuple:
        """识别灰度图, 返回 (行列表, 平均置信度)。

        行列表: [(行文本, 分数, 行包围盒[x1,y1,x2,y2]), ...] 自上而下。
        供 ASS 输出按行框高度估算字号; recognize() 只返回合并文本。
        """
        items = self._predict_items(img, lang)
        lines = self._merge_lines(items)
        score = sum(s for _, s, _ in lines) / len(lines) if lines else 0.0
        return lines, score

    def recognize_lines_and_items(self, img, lang: str = None) -> tuple:
        """一次推理同时返回 (行列表, 原始检测框, 平均置信度)。"""
        items = self._predict_items(img, lang)
        lines = self._merge_lines(items)
        score = sum(s for _, s, _ in lines) / len(lines) if lines else 0.0
        return lines, items, score

    @staticmethod
    def _extract_items(results):
        """从 PaddleOCR 预测结果提取 [(text, score, box[x1,y1,x2,y2]), ...]。"""
        import numpy as np
        items = []
        for res in results or []:
            # paddleocr 3.x: 结果为 dict-like; 识别数据在顶层或嵌套的 "res" 键下
            try:
                data = res
                if hasattr(data, "keys"):
                    data = dict(data)
                    if "res" in data and "rec_texts" not in data:
                        inner = data["res"]
                        data = dict(inner) if hasattr(inner, "keys") else inner
                rec_texts = data.get("rec_texts") or []
                rec_scores = data.get("rec_scores") or []
                boxes = data.get("rec_boxes")
                if boxes is None:
                    polys = data.get("rec_polys") or data.get("dt_polys") or []
                    boxes = []
                    for p in polys:
                        arr = np.array(p)
                        boxes.append([arr[:, 0].min(), arr[:, 1].min(),
                                      arr[:, 0].max(), arr[:, 1].max()])
                else:
                    boxes = [list(map(float, b)) for b in boxes]
            except Exception:
                continue
            for t, s, b in zip(rec_texts, rec_scores, boxes):
                t = (t or "").strip()
                if t:
                    items.append((t, float(s), b))
        return items

    def recognize(self, img, lang: str = None) -> tuple:
        """识别灰度图 (H, W) uint8, 返回 (文本, 平均置信度)。

        lang 缺省时使用构造时的 default_lang。
        """
        lang = lang or self.default_lang
        engine = self._load_engine(lang)
        import numpy as np

        # PaddleOCR 期望三通道; 灰度复制成三通道最稳妥
        bgr = np.stack([img, img, img], axis=-1)

        try:
            results = engine.predict(bgr)
        except Exception as exc:  # 单张失败不应中断整体
            self.log(f"  OCR 异常: {exc}")
            return "", 0.0

        items = self._extract_items(results)
        if not items:
            return "", 0.0
        # 按视觉行合并 (同行空格连接, 行间换行)
        lines = self._merge_lines(items)
        text = "\n".join(t for t, _, _ in lines)
        score = sum(s for _, s, _ in lines) / len(lines)
        return text, score

    def close(self):
        self._engines.clear()