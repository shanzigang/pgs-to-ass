# -*- mode: python ; coding: utf-8 -*-
"""sup2srt.spec — 生成 sup2srt.exe (控制台/CLI) 与 sup2srt-gui.exe (窗口/GUI)。

模型内嵌: models/ 目录整体打包进 exe, 运行时离线可用。
"""
import os
from PyInstaller.utils.hooks import collect_all, copy_metadata

root = os.path.abspath(SPECPATH)
models_src = os.path.join(root, "models")

p_datas, p_bins, p_hidden = [], [], []
for pkg in ("paddleocr", "paddlex", "paddle"):
    d, b, h = collect_all(pkg)
    p_datas += d
    p_bins += b
    p_hidden += h

# 打包所有已安装包的 dist-info 元数据:
# paddlex 在创建 pipeline 时用 importlib.metadata 检查 extras 依赖,
# 缺元数据会报 "A dependency error occurred during pipeline creation"。
import importlib.metadata as _md
meta_datas = []
_seen = set()
for _dist in _md.distributions():
    try:
        _name = _dist.metadata["Name"]
    except Exception:
        continue
    if not _name or _name.lower() in _seen:
        continue
    _seen.add(_name.lower())
    try:
        meta_datas += copy_metadata(_name)
    except Exception:
        pass

# 去掉测试/文档类文件, 减小体积
def keep(path):
    low = str(path).lower().replace("\\", "/")
    for junk in ("/tests/", "/testing/", "/docs/", "/doc/", "/examples/",
                 "/test_", "_test.py", "/benchmarks/", "/third_party/"):
        if junk in low:
            return False
    return True

p_datas = [(s, t) for s, t in p_datas if keep(s)]
p_bins = [(s, t) for s, t in p_bins if keep(s)]

datas = [(models_src, "models")] + p_datas + meta_datas
binaries = p_bins
hiddenimports = p_hidden + [
    "src", "src.app", "src.converter", "src.ocr_engine", "src.sup_parser",
    "src.vobsub_parser", "src.track_builder", "src.ass_writer",
    "src.ass_pipeline",
    # paddlex[ocr] 运行时依赖 (部分为条件导入, PyInstaller 静态分析可能漏收)
    "bs4", "soupsieve", "einops", "ftfy", "jinja2", "markupsafe",
    "pyclipper", "shapely", "pypdfium2", "bidi", "imagesize",
]

excludes = [
    "torch", "torchvision", "torchaudio", "matplotlib", "IPython", "jupyter",
    "notebook", "pytest", "scikit-learn", "sklearn", "onnx", "onnxruntime",
]

a = Analysis(
    [os.path.join(root, "launcher.py")],
    pathex=[root],
    binaries=binaries,
    datas=datas,
    hiddenimports=hiddenimports,
    hookspath=[],
    hooksconfig={},
    runtime_hooks=[],
    excludes=excludes,
    win_no_prefer_redirects=False,
    win_private_assemblies=False,
    cipher=None,
    noarchive=False,
)
pyz = PYZ(a.pure, a.zipped_data, cipher=None)

for _name, _console in (("sup2srt", True), ("sup2srt-gui", False)):
    exe = EXE(
        pyz,
        a.scripts,
        a.binaries,
        a.zipfiles,
        a.datas,
        [],
        name=_name,
        debug=False,
        bootloader_ignore_signals=False,
        strip=False,
        upx=False,
        upx_exclude=[],
        runtime_tmpdir=None,
        console=_console,
        disable_windowed_traceback=False,
        argv_emulation=False,
        target_arch=None,
        codesign_identity=None,
        entitlements_file=None,
    )