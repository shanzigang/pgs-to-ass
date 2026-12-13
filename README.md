# pgs-to-ass

把蓝光 **PGS（.sup）** / DVD **VobSub（.idx+.sub）** 图形字幕，离线转换为**文本字幕**：

- **SRT**：纯文本字幕；
- **ASS**：尽量还原原片特效的"效果字幕"——竖排、倾斜、分栏/双层卡、混排字号、
  颜色、半透明底块、淡入淡出、精确坐标与宽度收缩。

不依赖任何在线服务，OCR 使用 **PaddleOCR（PP-OCRv5）**，模型随仓库附带，可完全离线运行。

## 特性

- **通用转换工具**：不针对任何单一字幕硬编码，所有排版均从像素结构自动推断。
- **复杂排版还原**：
  - 竖排文字（按连通域聚类为单列）；
  - 倾斜文字（主空间组 PCA + 拉长率守卫，避免误判水平为倾斜）；
  - 分栏 / 双层卡（每行独立 `\fscx` 收缩，防止溢出）；
  - 混排字号、多色文本（按颜色分离连通域，整段 OCR 后按阅读顺序切字，保证文字正确性）；
- **坐标与尺寸**：以像素级几何（连通域 + OCR 行框）计算位置、字号与宽度，配合 `\pos`/`\an`/`\fscx` 还原；
- **底块与淡入淡出**：重建半透明/不透明背景块（`\p1` 矢量）与 `\fade` 时间轴；
- **离线 exe**：可用 PyInstaller 打包为单文件可执行程序，内嵌模型。

## 目录结构

```
sup2srt/
  launcher.py            # PyInstaller 入口（CLI / GUI 二合一）
  sup2srt.spec           # PyInstaller 打包配置
  requirements.txt       # 运行/构建依赖
  src/
    app.py               # CLI + GUI 入口
    sup_parser.py        # PGS (.sup) 解析
    vobsub_parser.py     # VobSub (.idx/.sub) 解析
    ocr_engine.py        # PaddleOCR 封装
    ass_pipeline.py      # 核心：像素结构 -> ASS 特效事件
    ass_writer.py        # ASS 写出
    track_builder.py     # 轨道/事件组装
    converter.py         # 总调度
  models/                # 离线 OCR 模型（PP-OCRv5 det/rec, 含中/韩/拉丁）
  tools/                 # 开发/校验/对比脚本（make_compare、run_* 等）
effect_compare/          # 原字幕 vs ASS 渲染的逐条对比图（供评估）
```

## 使用示例

### 命令行

```bash
# PGS -> 特效 ASS
python -m src.app input.sup -f ass -o output.ass

# PGS -> 纯文本 SRT
python -m src.app input.sup -f srt -o output.srt

# 指定语言 / 双语处理
python -m src.app input.sup -f ass --lang zh --bilingual keep -o output.ass
```

或直接使用打包好的 exe：

```bash
sup2srt.exe input.sup -f ass -o output.ass
sup2srt-gui.exe          # 无参数打开图形界面，拖拽文件即可
```

### 参数说明

| 参数 | 说明 |
|------|------|
| `inputs` | `.sup` / `.idx` / `.sub` 文件或包含它们的目录 |
| `-o, --output` | 输出 `.srt`/`.ass` 文件或目录（默认与输入同目录同名） |
| `-f, --format` | `srt`（默认）或 `ass`（特效还原，仅 `.sup`） |
| `--lang` | `zh`（默认）/`latin`/`korean` 等 |
| `--bilingual` | 双语同屏两行：`keep`（默认）/`top`/`bottom` |
| `--min-score` | OCR 置信度阈值 0~1（默认 0.5） |

## 效果对比

`effect_compare/` 目录提供了原始字幕帧与转换后 ASS 经 libass 渲染的逐条对比图
（文件名即时间码），可直接核对文字、底图尺寸与坐标。

## 渲染提示

ASS 特效使用了标准 libass 标签（`\pos`、`\an`、`\fscx`、`\frz`、`\p1`、`\fade` 等）。
请使用 **libass** 渲染（ffmpeg `-vf ass`、mpv、MPC-BE、或 PotPlayer 启用 libass），
部分播放器内建渲染器对 `\fscx` 等支持不完整，会显示为未收缩。

## 构建 exe

```bash
pip install -r requirements.txt
pyinstaller sup2srt.spec --noconfirm
# 产物在 sup2srt/dist/：sup2srt.exe（CLI）与 sup2srt-gui.exe（GUI）
```

## 说明

- 仓库附带的 `.sup` / `.ass` 与 `effect_compare/` 示例来自影片《The Yellow Sea (2010)》，
  仅用于演示与评估，版权属原权利人。
- OCR 模型来自 PaddleOCR（Apache-2.0）。