# sup2srt — 蓝光 PGS (.sup) / DVD VobSub (.idx+.sub) 字幕转 SRT/ASS 工具

> 作者: **shan8901**

将蓝光原盘/BD 中的 **PGS 图形字幕**（.sup 文件）与 DVD 的 **VobSub 图形字幕**
（.idx + .sub 文件对）通过 **离线 PaddleOCR** 识别为文本字幕（.srt），全程无需
联网。支持 **中文 / 英文 / 日文 / 法语 / 西班牙语 / 德语 / 意大利语 / 葡萄牙语 /
韩语**，按字幕语言切换专用识别模型（PP-OCRv5 mobile 系列），模型全部内嵌在可
执行文件中。

除纯文本 `.srt` 外，PGS 字幕还可输出 **ASS 特效还原** 格式：利用 PGS 的显示
定位坐标 (PCS) 与像素颜色 (PDS) 还原字幕的 **屏幕位置、文字颜色、实心底色块、
淡入淡出** 等视觉效果（详见下文"ASS 特效还原模式"）。

## 功能特性

- 完整 PGS 解析：PDS/ODS/PCS/END、RLE 解码、对象裁剪、分片合并、重复显示集去重
- 完整 VobSub 解析：idx 索引 + MPEG 节目流 .sub（SPU 包、两场交错 RLE、
  16 色 CLUT、alpha、显示区域、StopDisplay 时长），兼容 BDSup2Sub 与经典
  两种 PES 约定；无 idx 的裸 .sub 也可按 PES 时间戳独立转换
- 多语言识别（按语言选择识别模型），按文本框位置自动合并视觉行
- 智能时间轴：以下一条字幕出现时间作为结束时间，未闭合的尾部字幕补 2 秒；
  VobSub 优先使用 SPU 内 StopDisplay 给出的真实时长
- 低置信度过滤（默认阈值 0.5，可调），空白/失败字幕跳过
- 双模式：命令行批处理 + 图形界面（支持把文件/文件夹直接拖入窗口）
- 双语字幕处理：保留双行（默认）/ 仅保留上行 / 仅保留下行
- 输出 UTF-8 (BOM) + CRLF 的 .srt，兼容主流播放器与剪辑软件
- **ASS 特效还原模式**（仅 PGS）：还原屏幕定位坐标、文字/底块颜色、实心底色块
  与淡入淡出时间轴，尽量保留原图形字幕的视觉效果

## 识别语言与模型

| 语言 | 识别模型 |
|---|---|
| 中文 / 英文 / 日文 / 繁中（默认） | `PP-OCRv5_mobile_rec`（统一模型） |
| 法语 / 西班牙语 / 德语 / 意大利语 / 葡萄牙语 | `latin_PP-OCRv5_mobile_rec` |
| 韩语 | `korean_PP-OCRv5_mobile_rec` |

文本检测模型 `PP-OCRv5_mobile_det` 为所有语言通用。转换时请选择与
字幕相同的语言，识别模型才会正确加载。

## VobSub (idx+sub) 字幕说明

DVD  rip 常见的 VobSub 字幕由一对文件组成：`.idx`（文本索引：每条字幕的
起始时间、在 .sub 中的字节偏移、16 色调色板、画面尺寸）与 `.sub`（MPEG
节目流封装的位图数据）。本工具直接解析二进制，无需先转成 PGS：

- **添加 `.idx` 或 `.sub` 任意一个即可**：存在同名 `.idx` 时自动配对；
  只有 `.idx` 而缺 `.sub` 会报错提示；
- **只有裸 `.sub`（无 idx）也能转换**：按 PES 包内的 PTS 时间戳自动分组
  字幕，调色板自动分配灰阶（识别率略低于有 idx 的情况）；
- 目录/批量模式下，同名 `.idx` 与 `.sub` 自动去重，不会重复转换；
- idx 含多个字幕流（多音轨/多语字幕）时，默认处理条目最多的一组；
- idx 含重复时间戳条目时自动去重（个别 BDSup2Sub 生成的 idx 会把同一字幕
  在主体流和文件末尾重复块各写一次，去重后不影响结果）；
- 字幕时长优先取 SPU 内 StopDisplay 命令的真实显示时长，缺失时回退到
  下一条字幕的起始时间。

## ASS 特效还原模式

指定 `-f ass`（或在界面选择"ASS 特效还原"）时，PGS 字幕输出为 `.ass`，尽量
还原原图形字幕的视觉效果：

- **屏幕位置**：读取 PGS 显示集命令 (PCS) 的显示坐标，用 `\pos` 把字幕定位到
  原画面位置（片尾演职员表、角标等不再一律堆在底部）；
- **文字颜色**：从 PGS 调色板 (PDS) 取主导色写入字幕主色；
- **实心底色块**：当字幕叠在大块实形色块上（如字幕条底衬），用 ASS
  BorderStyle=4 绘制不透明底块；
- **淡入淡出**：分析对象在显示集中透明度的渐变，用 `\fad` 还原淡入淡出；
- **字号**：按 OCR 文本框高度估算字号。

注意：
- ASS 还原依赖 OCR 文本识别结果，识别不出的区域（如底部浅灰艺术字）对应字幕
  会缺失，与 SRT 模式相同；
- VobSub (.idx+.sub) 无定位/颜色信息，`-f ass` 会自动回退为 SRT 并提示；
- 还原的位置/颜色为基于像素分析的近似值，可能与原片略有差异。

## 使用方法

### 图形界面

双击 `sup2srt-gui.exe`，添加 `.sup` 或 VobSub 的 `.idx` / `.sub` 文件
（可多选、可添加整个目录），**也可以直接把文件或文件夹拖进窗口**。在"识别
语言"下拉框中选择字幕语言；在"输出格式"下拉框中选择 **SRT 纯文本** 或 **ASS
特效还原**（ASS 仅对 PGS/.sup 有效）；如果片源是双语字幕（同一屏上下两行），可在"双语
字幕"下拉框中选择"保留双行 / 仅保留上行 / 仅保留下行"。选择输出目录（留空
则与源文件同目录），点击"开始转换"。转换过程中，进度条与状态栏会实时走动；
界面下方的深色日志区会每隔约 5% 输出一行进度（百分比 / 当前文件 / 当前字幕
序号），并同步显示完整转换日志。

### 命令行

```bat
sup2srt.exe 电影.sup                     :: 输出 电影.srt (同目录)
sup2srt.exe 电影.sup -o D:\out\电影.srt  :: 指定输出文件
sup2srt.exe D:\bd_subtitles              :: 批量转换目录下所有字幕文件
sup2srt.exe a.sup b.sup c.sup -o D:\out  :: 多文件 + 输出目录
sup2srt.exe 电影.sup --min-score 0.7     :: 提高置信度阈值 (0~1)
sup2srt.exe 法语电影.sup --lang fr       :: 指定字幕语言
sup2srt.exe 双语电影.sup --bilingual top :: 双语字幕只保留上行
sup2srt.exe 电影.idx --lang de           :: VobSub: 自动配对同名 .sub
sup2srt.exe 电影.sub --lang de           :: VobSub: 有同名 .idx 则自动使用
sup2srt.exe 电影.sup -f ass              :: 输出 电影.ass (特效还原, 仅 PGS)
sup2srt.exe 韩语电影.sup -f ass --lang ko :: 韩语 PGS -> ASS 特效还原
```

`-f/--format` 可用值：`srt`（默认，纯文本字幕）、`ass`（特效还原字幕，仅对
`.sup`/PGS 有效；VobSub 无定位/颜色信息，会自动回退为 SRT 并提示）。

`--lang` 可用值：`zh`（中/英/日，默认）、`latin`（法/西/德/意/葡）、
`korean`（韩语）；也接受 `fr` / `es` / `de` / `it` / `pt` / `ko` / `ja` /
`en` 等常见别名。同一批文件使用同一语言；混语种文件请分批转换。

`--bilingual` 可用值：`keep`（默认，同屏两行写入同一条字幕）、`top`
（只保留上行）、`bottom`（只保留下行）——只需要其中一种语言时使用。

## 从源码运行

```bat
build.bat          :: 一键: 建环境 → 装依赖 → 下模型 → 打包 exe
```

或手动开发模式运行：

```bat
python -m venv .venv
.venv\Scripts\pip install -r requirements.txt
.venv\Scripts\python tools\fetch_models.py   :: 下载 PP-OCRv5 mobile 模型到 models/
.venv\Scripts\python -m src.app 文件.sup --lang fr
```

## 目录结构

```
sup2srt/
├─ src/
│  ├─ sup_parser.py     PGS 二进制解析 (段/ODS/RLE/显示集)
│  ├─ vobsub_parser.py  VobSub idx/sub 解析、SPU 解码渲染、OCR 流程
│  ├─ converter.py      显示集→字幕分组、渲染、写 SRT
│  ├─ track_builder.py  PGS 轨道/片段/同屏重叠帧分组 (ASS 用)
│  ├─ ass_pipeline.py   ASS 特效还原流水线 (定位/颜色/底块/淡变/字号)
│  ├─ ass_writer.py     ASS 头部/样式/事件写出
│  ├─ ocr_engine.py     PaddleOCR 封装 (离线模型加载, 多语言)
│  └─ app.py            CLI + GUI 入口
├─ models/              PP-OCRv5 mobile det + 3 个语种 rec (~42MB, 随 exe 内嵌)
├─ tools/               模型下载 / 测试 / 合成 SUP 样例 / 多语言验证 / VobSub 实证
├─ sup2srt.spec         PyInstaller 配置
├─ build.bat            一键构建
└─ requirements.txt     依赖清单
```

## 已知限制与说明

- **paddlepaddle 必须使用 3.2.2**：3.3.x 在纯 CPU 推理时会触发
  oneDNN/PIR 崩溃（`ConvertPirAttribute2RuntimeAttribute`）。环境变量
  `FLAGS_use_mkldnn=0` 无效；实测构造 PaddleOCR 时传 `enable_mkldnn=False`
  可绕过（3.3.1 验证），但会失去 oneDNN CPU 加速使推理变慢，故不采用。
- 首次启动需解压内嵌模型，约需数秒至十几秒，属正常现象。
- 艺术字、花字、低分辨率字幕的识别率会下降；可通过 `--min-score`
  过滤低质量结果。
- 语言选择决定识别模型：选错语言（如用法语字幕配中文模型）会明显
  降低识别率。目前内嵌 中/英/日、拉丁语系、韩语 三类模型；如需其他
  文种（俄语/阿拉伯语/泰语等），到 paddlex 模型库下载对应
  `*_PP-OCRv5_mobile_rec` 放入 `models/`，并在 `src/ocr_engine.py` 的
  `LANG_MODELS` / `LANG_OPTIONS` 中登记即可。
- 打包后的 exe 为单文件（onefile），体积较大（含 Paddle 运行时）；
  如被杀毒软件误报，请添加信任或改用 `--onedir` 方式构建。

## 许可

仅供个人学习研究使用。

---

作者: **shan8901**